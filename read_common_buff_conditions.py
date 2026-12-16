"""Optional Buff capture derived ONLY from this session's complete joint Common61 QS.

Only --session; no arbitrary IDs, paths or addresses. No automatic process start.
An empty literal set records not_needed and performs no RPM.
"""
from pathlib import Path
import argparse,copy,hashlib,json,re,types
import read_joint_skill_conditions as joint
import read_entry_buff_conditions as owned
from static.combat import entry_buff_condition_reader as fixed
HERE=Path(__file__).resolve().parent

def source_path(token):
    owned.validate_session(token);return HERE/'static/learning'/(token+'_joint_learning.json')

def validate_joint(d,token,manifest,expected_sources):
    ids=next(b['skill_ids']for b in manifest['batches']if b['name']=='learning')
    if (type(d)is not dict or d.get('schema')!='owned-joint-static-skill-conditions-v1'or d.get('session')!=token or
        d.get('batch')!='learning'or d.get('read_only')is not True or d.get('capture_complete')is not True or
        d.get('method')!='ReadProcessMemory'or d.get('sources')!=expected_sources or
        d.get('native_before')!=d.get('native_after')or type(d.get('native_before'))is not dict or
        d.get('native_calls')is not False or d.get('process_writes')is not False or d.get('resource_loading')is not False or
        d.get('max_rpm_bytes')!=1024*1024 or d.get('max_rpm_seconds')!=10 or
        type(d.get('bytes_read'))is not int or not 0<d['bytes_read']<=1024*1024):raise ValueError('Exact session complete Common61 source provenance required')
    c=d.get('conditions',{})
    if (c.get('stable')is not True or c.get('read_only')is not True or c.get('truncated')is not False or
        c.get('requested')!=ids or c.get('missing')!=[]or c.get('expression_errors')!=[]or
        len(c.get('rows',[]))!=61 or {r.get('id')for r in c['rows']}!=set(ids)):
        raise ValueError('Complete stable exact Common61 original QS required')
    for row in c['rows']:
        if set(row.get('functions',{}))!=set(joint.read_joint_conditions.__globals__['FUNCTION_OFFSETS']):raise ValueError('All eight original QS slots required')
        raw=bytes.fromhex(row['raw_hex'])
        if len(raw)!=row['raw_size']or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or int.from_bytes(raw[:4],'little')!=row['id']:
            raise ValueError('Common original raw row provenance mismatch')
        for f in row['functions'].values():
            if f.get('error')or f.get('unread')or 'frames'not in f:raise ValueError('Unknown or partial original QS source')
    return d

def derive(d):
    ids=set();groups=set();refs=[];unresolved=[]
    for row in d['conditions']['rows']:
        for function,fn in row['functions'].items():
            for fr in fn['frames']:
                for part in('conditions','operations'):
                    for cell in fr[part]:
                        name=cell['operation_name'];values=[a.get('value')for a in cell['arguments']]
                        if name not in('AddBuff','IsHaveBuff'):continue
                        kind='ID'if name=='AddBuff'else values[1]if len(values)>1 else None
                        value=values[2]if len(values)>2 else None
                        item=dict(skill_id=row['id'],function=function,frame=fr['index'],part=part,
                            cell_index=cell['index'],operation=name,kind=kind,literal=value,arguments=values)
                        if kind not in('ID','Group')or type(value)is not str or re.fullmatch('[1-9][0-9]{0,9}',value)is None or int(value)>=2**31:
                            unresolved.append(item);continue
                        (ids if kind=='ID'else groups).add(int(value));refs.append(item)
    if len(ids)+len(groups)>64:raise ValueError('Derived Common Buff64 reference bound')
    return dict(schema='derived-session-common-buff-requests-v1',exact_buff_ids=sorted(ids),buff_group_references=sorted(groups),
        references=refs,unresolved=unresolved,source_kind='same_session_complete_Common61_original8QS')

def read_derived(rd,base,request):
    # Reuse the frozen pure algorithm in an isolated Python globals dictionary.
    # Only its trusted request loader is bound to this validated derived set;
    # neither the original module nor its fixed49 successful proof is modified.
    if request.get('schema')!='derived-session-common-buff-requests-v1':raise ValueError('Derived Common request required')
    source=copy.deepcopy(request);source['source']=copy.deepcopy(request['source'])
    namespace=dict(fixed.read_entry_buffs.__globals__);namespace['load_request']=lambda:copy.deepcopy(source)
    reader=types.FunctionType(fixed.read_entry_buffs.__code__,namespace,'read_derived_common_buffs',fixed.read_entry_buffs.__defaults__)
    reader.__kwdefaults__=dict(fixed.read_entry_buffs.__kwdefaults__)
    result=reader(rd,base);result['schema']='derived-common-buff-conditions-v1';result['request_sha256']=request['derived_sha256']
    result.pop('enhancement_source',None);result['common_source']=copy.deepcopy(request['source']);return result

def run(token):
    owned.validate_session(token);p=source_path(token);raw=p.read_bytes()
    if len(raw)>8*1024*1024:raise ValueError('Common61 source artifact8MiB bound')
    manifest=joint.load_manifest();joint_sources=joint.source_hashes(manifest)
    d=validate_joint(json.loads(raw),token,manifest,joint_sources);request=derive(d)
    source=dict(path=str(p.relative_to(HERE)).replace('\\','/'),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    request['source']=source;request['derived_sha256']=hashlib.sha256(json.dumps(request,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    # The ownership record is required even for a no-RPM not_needed result.
    import offline_prototype as session
    record=session.load_record(session.RUNS/(token+'.json'));game=owned.validate_record(record,token,session.EXE,session.EXPECTED_EXE)
    if d.get('game')!=game or d.get('owner')!=record['owner']or d.get('exe_sha256')!=session.EXPECTED_EXE:
        raise ValueError('Common61 belongs to another owned process/session')
    if session.sha(session.EXE)!=session.EXPECTED_EXE:raise ValueError('Exact executable SHA256 required')
    for key in('owner','game'):
        handle=session.owned_handle(record[key])
        if not handle:raise ValueError('Common61 owned PID/image/creation changed')
        session.close(handle)
    if not request['exact_buff_ids']and not request['buff_group_references']:
        if p.read_bytes()!=raw or joint.source_hashes(joint.load_manifest())!=joint_sources:raise ValueError('Derived Common source changed')
        return dict(schema='owned-optional-common-buff-conditions-v1',session=token,read_only=True,status='not_needed',
            request=request,bytes_read=0,rpm_calls=0,capture_complete=True,reason='No explicit numeric AddBuff/IsHaveBuff ID/Group literals')
    def hashes(ignored):
        # Includes the input artifact itself and every original source.
        result=owned.source_hashes(fixed.load_request())
        for path in(Path(__file__),p,HERE/'read_joint_skill_conditions.py',HERE/'static/learning/joint_condition_reader.py'):
            result[str(path.relative_to(HERE)).replace('\\','/')]=hashlib.sha256(path.read_bytes()).hexdigest()
        result.update(joint_sources);return result
    def capture(rd,base,proof,exe_hash,ignored):
        if hex(base)!=d.get('module_base'):raise ValueError('Common61 native module identity changed')
        guards=owned.validate_code_guards(rd,base,proof,exe_hash)
        result=read_derived(rd,base,request);owned.validate_code_guards(rd,base,proof,exe_hash)
        if int(result['world'],16)!=d['native_before']['world']:raise ValueError('Common61 native world changed')
        return dict(conditions=result,native_lookup_code_guards=guards)
    # Existing owned read-only open/identity/budget/final-close path is reused
    # without mutating that module's globals or changing any old collector.
    ns=dict(owned.run.__globals__);ns.update(capture=capture,source_hashes=hashes)
    runner=types.FunctionType(owned.run.__code__,ns,'run_optional_common_buffs',owned.run.__defaults__)
    result=runner(token)
    if result['game']!=d['game']or result['owner']!=d['owner']:raise ValueError('Common61 owned identity changed')
    if p.read_bytes()!=raw or joint.source_hashes(joint.load_manifest())!=joint_sources:raise ValueError('Derived Common source changed')
    result.update(schema='owned-optional-common-buff-conditions-v1',request=request,status='captured')
    return result

def output_paths(token):
    owned.validate_session(token);p=HERE/'static/combat'/(token+'_common_buff_conditions.json');return p,p.with_suffix('.error.json')

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    out,error=output_paths(args.session)
    if out.exists()or error.exists():raise FileExistsError('Optional capture already exists; refusing overwrite')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as stream:json.dump(dict(read_only=True,session=args.session,error=repr(exc)[:4096]),stream,ensure_ascii=False,indent=2)
        raise
    with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(str(out))

if __name__=='__main__':main()
