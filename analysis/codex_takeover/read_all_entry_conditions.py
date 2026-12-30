"""Fixed six-batch owned metadata runner. CLI accepts only --session.

Each hidden spawned helper invokes the unchanged owned batch run(), with
anchor checks before/after. Parent deadlines terminate only that helper,
never the game. No input,game writes,restarts,resource loads or retries.
"""
from pathlib import Path
import argparse,hashlib,json,math,multiprocessing,time
import read_entry_condition_batch as single
from static.combat.entry_condition_batch_reader import BATCH_NAMES,MANIFEST_SHA256,load_manifest

HERE=Path(__file__).resolve().parent
TOTAL_SECONDS=60.;BATCH_SECONDS=10.;MAX_MESSAGE=8*1024*1024
SOURCE_PATHS=('read_all_entry_conditions.py','read_entry_condition_batch.py',
    'static/combat/entry_condition_batch_reader.py','static/combat/entry_condition_manifest.json',
    'static/combat/gaibang_skill_lookup_native.json',
    'static/combat/gaibang_skill_condition_reader.py','read_gaibang_skill_conditions.py')

def source_hashes():
    return {name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()for name in SOURCE_PATHS}

def owned_snapshot(token):
    """Host/Portal/Store guards only;the batch's native guard remains unchanged."""
    import offline_prototype as owned
    single.validate_session(token);record=owned.load_record(owned.RUNS/(token+'.json'))
    single.validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Owned executable changed')
    for key in('owner','game'):
        handle=owned.owned_handle(record[key])
        if not handle:raise ValueError('Owned process image/creation changed')
        owned.close(handle)
    info,state=single.portal_snapshot();doc,store_sha=single.store_snapshot()
    scope=single.validate_scope(info,state,doc,record)
    return dict(session=token,owner=record['owner'],game=record['game'],root=record['root'],
        exe_sha256=record['game_sha256'],portal_scope=scope,store_sha256=store_sha)

def require_same(anchor,snapshot):
    if type(snapshot)is not dict or (anchor is not None and snapshot!=anchor):raise ValueError('Owner/process/actor/public scene/Store changed between fixed batches')
    return snapshot

def _worker(channel,token,batch,anchor):
    before=after=data=None
    try:
        before=owned_snapshot(token);require_same(anchor,before)
        channel.send_bytes(json.dumps(dict(kind='scope',before=before)).encode())
        data=single.run(token,batch)
        after=owned_snapshot(token);require_same(before,after);require_same(anchor,after)
        channel.send_bytes(json.dumps(dict(kind='result',before=before,after=after,data=data)).encode())
    except Exception as error:
        channel.send_bytes(json.dumps(dict(kind='error',error=repr(error)[:4096],before=before,after=after,data=data)).encode())
    finally:channel.close()

def run_fixed_batch(token,batch,anchor,deadline):
    """A process boundary prevents a blocked old read from running past budget."""
    if batch not in BATCH_NAMES:raise ValueError('Fixed batch enum')
    ctx=multiprocessing.get_context('spawn');receive,send=ctx.Pipe(duplex=False)
    process=ctx.Process(target=_worker,args=(send,token,batch,anchor),daemon=True)
    # Windows spawn inherits this hidden runner's console;no new console/UI.
    before=None;started=time.monotonic();process.start();send.close()
    try:
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0:return dict(kind='error',error='Fixed batch/total deadline expired',before=before,after=None,data=None,timed_out=True)
            if receive.poll(min(.05,remaining)):
                try:msg=json.loads(receive.recv_bytes(MAX_MESSAGE))
                except EOFError:return dict(kind='error',error='Read helper exited without final result',before=before,after=None,data=None)
                if msg.get('kind')=='scope':before=msg['before'];continue
                if msg.get('kind')not in('result','error'):raise ValueError('Unexpected fixed helper message')
                msg['worker_seconds']=time.monotonic()-started;return msg
            if not process.is_alive()and not receive.poll():
                return dict(kind='error',error='Read helper exited without result',before=before,after=None,data=None)
    finally:
        if process.is_alive():process.terminate()
        process.join(timeout=2)
        if process.is_alive():process.kill();process.join(timeout=1)
        receive.close()

def artifact_path(token,batch):
    single.validate_session(token)
    if batch not in BATCH_NAMES:raise ValueError('Fixed batch enum')
    return HERE/'static/combat'/(token+'_entry_conditions_'+batch+'.json')

def save_batch(token,batch,data):
    path=artifact_path(token,batch);raw=json.dumps(data,ensure_ascii=False,indent=2).encode('utf8')
    if path.resolve().parent!=(HERE/'static/combat').resolve():raise ValueError('Fixed artifact directory')
    with path.open('xb')as output:output.write(raw)
    return dict(batch=batch,path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

def validate_data(data,token,batch,anchor,manifest):
    selected=next(b for b in manifest['batches']if b['name']==batch)
    if (type(data)is not dict or data.get('schema')!='owned-original79-entry-condition-batch-v1' or
        data.get('session')!=token or data.get('batch')!=batch or data.get('manifest_sha256')!=MANIFEST_SHA256 or
        data.get('read_only')is not True or data.get('stable')is not True or
        data.get('native_calls')is not False or data.get('process_writes')is not False or
        data.get('owner')!=anchor['owner']or data.get('game')!=anchor['game']or
        data.get('portal_store_before')!=anchor['portal_scope']or data.get('portal_store_after')!=anchor['portal_scope']or
        data.get('store_sha256_before')!=anchor['store_sha256']or data.get('store_sha256_after')!=anchor['store_sha256']):raise ValueError('Owned batch result scope/manifest mismatch')
    n=data.get('bytes_read');seconds=data.get('rpm_elapsed_seconds')
    if type(n)is not int or not 0<=n<=single.MAX_BYTES or type(seconds)not in(int,float)or not math.isfinite(seconds)or not 0<=seconds<=single.MAX_SECONDS:raise ValueError('Owned result RPM budget counters invalid')
    result=data.get('conditions',{})
    if result.get('requested')!=selected['skill_ids']or result.get('batch')!=batch or result.get('manifest_sha256')!=MANIFEST_SHA256:raise ValueError('Fixed batch original ID mismatch')
    if data.get('capture_complete')is True and (result.get('missing')or result.get('expression_errors')or
        {r.get('id')for r in result.get('rows',[])}!=set(selected['skill_ids'])):raise ValueError('Partial batch incorrectly marked complete')
    return n,seconds

def collect_all(token,*,run_batch=None,persist=None,hashes=None,clock=time.monotonic,manifest=None):
    """Testable orchestration;injection points are not CLI options."""
    single.validate_session(token);started=clock();deadline=started+TOTAL_SECONDS
    run_batch=run_batch or run_fixed_batch;persist=persist or save_batch
    hashes=hashes or source_hashes;manifest=manifest or load_manifest()
    initial_hashes=hashes();anchor=None
    report=dict(schema='owned-original79-entry-six-batch-summary-v1',read_only=True,session=token,
        status='partial',complete=False,expected_batches=list(BATCH_NAMES),completed_batches=[],artifacts=[],
        actual_total_bytes=0,actual_total_rpm_seconds=0.,bytes_accounting_complete=True,
        unreported_failed_batch_max_bytes=0,max_total_seconds=TOTAL_SECONDS,max_batch_seconds=BATCH_SECONDS,
        max_batch_rpm_bytes=single.MAX_BYTES,source_sha256=initial_hashes,manifest_sha256=MANIFEST_SHA256,
        batch_times=[],implicit_retries=0,game_writes=False,native_calls=False)
    try:
        for batch in BATCH_NAMES:
            if hashes()!=initial_hashes:raise ValueError('Collector source changed before next batch')
            now=clock()
            if now>=deadline:raise TimeoutError('Fixed60second total read window expired before next batch')
            result=run_batch(token,batch,anchor,min(deadline,now+BATCH_SECONDS))
            timing=dict(batch=batch,started_elapsed_seconds=now-started,
                deadline_elapsed_seconds=min(deadline,now+BATCH_SECONDS)-started,
                total_elapsed_seconds=clock()-started,wall_seconds=clock()-now,
                worker_seconds=result.get('worker_seconds'),kind=result.get('kind'),
                timed_out=result.get('timed_out',False),error=result.get('error'),accepted=False)
            report['batch_times'].append(timing)
            data=result.get('data');returned_bytes=data.get('bytes_read')if type(data)is dict else None
            returned_seconds=data.get('rpm_elapsed_seconds')if type(data)is dict else None
            if type(returned_bytes)is int and 0<=returned_bytes<=single.MAX_BYTES:
                report['actual_total_bytes']+=returned_bytes
            else:
                report.update(bytes_accounting_complete=False,unreported_failed_batch_max_bytes=single.MAX_BYTES)
            if type(returned_seconds)in(int,float)and math.isfinite(returned_seconds)and 0<=returned_seconds<=single.MAX_SECONDS:
                report['actual_total_rpm_seconds']+=returned_seconds
            require_same(anchor,result.get('before'))
            if anchor is None:anchor=result['before'];report['start_scope']=anchor
            # A changed/missing after-scope is never persisted as an accepted
            # batch. Earlier original artifacts remain,with no automatic retry.
            if result.get('after')is not None:require_same(anchor,result['after'])
            if result.get('kind')=='error'and data is None:
                report.update(bytes_accounting_complete=False,unreported_failed_batch_max_bytes=single.MAX_BYTES)
                raise RuntimeError(result.get('error','Fixed read helper failed'))
            if result.get('after')is None:raise ValueError('Missing final owned public scope')
            n,seconds=validate_data(data,token,batch,anchor,manifest)
            timing['rpm_seconds']=seconds
            if hashes()!=initial_hashes:raise ValueError('Collector source changed during batch')
            report['artifacts'].append(persist(token,batch,data))
            if result.get('kind')!='result'or data.get('capture_complete')is not True:
                raise ValueError(result.get('error','Batch contains missing/unknown original conditions'))
            if clock()-now>BATCH_SECONDS:raise TimeoutError('Fixed10second batch deadline reached;no further batches')
            if clock()>deadline:raise TimeoutError('Fixed60second total deadline reached;no further batches')
            report['completed_batches'].append(batch)
            timing['accepted']=True
        report.update(status='complete',complete=True,final_scope=anchor)
    except Exception as error:report['error']=repr(error)[:4096]
    report['elapsed_seconds']=clock()-started
    return report

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    token=single.validate_session(args.session);summary=HERE/'static/combat'/(token+'_entry_conditions_summary.json')
    existing=[p for p in [summary,*[artifact_path(token,b)for b in BATCH_NAMES]]if p.exists()]
    if existing:raise ValueError('Existing fixed batch/summary artifacts;refusing overwrite or implicit re-sampling')
    report=collect_all(token)
    with summary.open('x',encoding='utf8')as output:json.dump(report,output,ensure_ascii=False,indent=2)
    print(json.dumps(dict(status=report['status'],completed_batches=report['completed_batches'],
        actual_total_bytes=report['actual_total_bytes'],summary=str(summary)),ensure_ascii=False))
    return 0 if report['complete']else 1

if __name__=='__main__':raise SystemExit(main())
