"""One of two fixed18+1 basic-QS owned static-resource RPM batches, role-selection allowed.

Only --session and a fixed --batch enum are accepted. No MainPlayer/Portal/Store read, game input,
resource loading, native call, injection or game writes. Result/error paths are
fixed and exclusive; a completed or failed session capture is never overwritten.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,time
from ctypes import wintypes as w
from read_tiger_tail_skill_conditions import validate_session,validate_record,validate_code_guards,BoundedRead,MAX_BYTES,MAX_SECONDS
from static.learning.resource_reader import resource_context
from static.combat.basic_attack_condition_reader import load_manifest,read_basic_conditions,BATCHES
HERE=Path(__file__).resolve().parent
REQUEST=HERE/'static/combat/basic_attack_condition_manifest.json'
PROOF=HERE/'static/combat/gaibang_skill_lookup_native.json'
READER=HERE/'static/combat/basic_attack_condition_reader.py'


def verify_record_unchanged(before,after):
    if after.get('state')!='running'or any(after.get(k)!=before.get(k)for k in('token','owner','game','root','game_sha256')):
        raise ValueError('Owned session/process record changed')


def source_hashes(request):
    paths=[Path(__file__),READER,REQUEST,PROOF,HERE/'read_tiger_tail_skill_conditions.py',HERE/'static/learning/resource_reader.py']
    paths.extend(HERE/ref['path']for ref in request['sources'])
    return {str(path.relative_to(HERE)).replace('\\','/'):hashlib.sha256(path.read_bytes()).hexdigest()for path in paths}


def capture(rd,base,proof,exe_hash,request,batch):
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic batch enum required')
    guards=validate_code_guards(rd,base,proof,exe_hash);before=resource_context(rd,base)
    data=read_basic_conditions(rd,base,batch);after=resource_context(rd,base)
    selected=next(b for b in request['batches']if b['name']==batch)
    if (before!=after or data.get('stable')is not True or data.get('read_only')is not True or data.get('truncated')is not False or
        data.get('requested')!=selected['skill_ids']or data.get('missing')or data.get('expression_errors')):
        raise ValueError('Exact complete immutable basic condition scope required:'+json.dumps(dict(batch=batch,missing=data.get('missing'),expression_errors=data.get('expression_errors'))))
    validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=data,native_before=before,native_after=after,native_lookup_code_guards=guards)


def run(token,batch):
    validate_session(token)
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic batch enum required')
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    request_raw=REQUEST.read_bytes();proof_raw=PROOF.read_bytes()
    if len(request_raw)>131072 or len(proof_raw)>32768:raise ValueError('Learning manifest/native proof size bound')
    request=load_manifest();proof=json.loads(proof_raw);sources=source_hashes(request)
    path=owned.RUNS/(token+'.json');record=owned.load_record(path);game=validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact executable SHA256 required')
    def owned_pair():
        for key in('owner','game'):
            h=owned.owned_handle(record[key])
            if not h:raise ValueError('Exact owned PID/image/creation changed')
            owned.close(h)
    owned_pair()
    api=owned.api;read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        expected={k:game[k]for k in('exe','created')}
        if owned.identity(handle)!=expected:raise ValueError('Read handle exact game identity required')
        snap=snapshot(0x8|0x10,game['pid'])
        if not snap or snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None;seen=0
            while ok:
                seen+=1
                if seen>4096:raise ValueError('Main module enumeration bound')
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if type(base)is not int or not base:raise ValueError('Exact owned main module absent')
        finally:owned.close(snap)
        def raw_read(address,size):
            buffer=c.create_string_buffer(size);got=c.c_size_t();owned.checked(read(handle,address,buffer,size,c.byref(got)))
            if got.value!=size:raise ValueError('Partial owned static-resource read')
            return buffer.raw
        rd=BoundedRead(raw_read);result=capture(rd,base,proof,owned.EXPECTED_EXE,request,batch)
        final=owned.load_record(path);validate_record(final,token,owned.EXE,owned.EXPECTED_EXE);verify_record_unchanged(record,final);owned_pair()
        if owned.identity(handle)!=expected or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Final executable/process identity changed')
        if source_hashes(request)!=sources:raise ValueError('Resource capture source changed')
        return dict(schema='owned-basic-static-skill-conditions-v1',read_only=True,method='ReadProcessMemory',session=token,batch=batch,
            game=game,owner=record['owner'],module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,sources=sources,
            bytes_read=rd.bytes_read,rpm_calls=rd.calls,rpm_elapsed_seconds=rd.last_read_at-rd.started,
            max_rpm_bytes=MAX_BYTES,max_rpm_seconds=MAX_SECONDS,capture_complete=not result['conditions']['missing']and not result['conditions']['expression_errors'],
            mainplayer_required=False,role_store_read=False,portal_read=False,native_calls=False,process_writes=False,resource_loading=False,**result)
    finally:owned.close(handle)


def output_paths(token,batch):
    validate_session(token)
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic batch enum required')
    out=HERE/'static/combat'/(token+'_basic_'+batch+'.json')
    return out,out.with_suffix('.error.json')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);parser.add_argument('--batch',required=True,choices=BATCHES);args=parser.parse_args(argv)
    out,error=output_paths(args.session,args.batch)
    if out.exists()or error.exists():raise FileExistsError('This session resource capture already exists;refusing overwrite')
    claim=out.with_suffix('.claim.json')
    with claim.open('x',encoding='utf8')as stream:json.dump(dict(session=args.session,batch=args.batch,read_only=True),stream)
    try:result=run(args.session,args.batch)
    except Exception as exc:
        with error.open('x',encoding='utf8')as stream:json.dump(dict(read_only=True,session=args.session,batch=args.batch,error=repr(exc)[:4096]),stream,ensure_ascii=False,indent=2)
        raise
    with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(str(out))


if __name__=='__main__':main()
