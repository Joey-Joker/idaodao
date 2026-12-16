"""Owned fixed3 cached-jump behavior RPM;only --session,no live execution now.

Role selection is permitted:resource tables only,no MainPlayer/Portal/Store
access. No injection/native calls/resource loading/input or gameplay writes.
Exact owned session,image,PID creation,source SHA and code guards are checked
before/after;aggregate RPM<=1MiB and10s. Missing cache is explicit,never loaded.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,time
from ctypes import wintypes as w
from read_gaibang_phase_resources import validate_session,validate_record,validate_code_guards,validate_behavior_guards,BoundedRead,MAX_BYTES,MAX_SECONDS
from read_joint_skill_conditions import verify_record_unchanged
from static.movement.jump_motion_reader_20261103 import read_jump_motion,BEHAVIORS,AUDITED_READER_SHA,DERIVED_ROLL_READER_SHA

HERE=Path(__file__).resolve().parent
REQUEST=HERE/'static/movement/jump_motion_request_20261103.json'
SOURCE_PATHS=('read_jump_motion_resources.py','static/movement/jump_motion_reader_20261103.py',
    'read_gaibang_phase_resources.py','read_joint_skill_conditions.py','read_tiger_tail_skill_conditions.py')


def load_manifest():
    raw=REQUEST.read_bytes()
    if len(raw)>65536:raise ValueError('Fixed jump manifest size bound')
    doc=json.loads(raw)
    if(doc.get('schema')!='fixed-three-jump-behavior-resource-request-v1'or doc.get('read_only')is not True
        or doc.get('behavior_ids')!=list(BEHAVIORS)or doc.get('limits')!=dict(rpm_bytes=1048576,reader_bytes=983040,seconds=10,node_chain=128)
        or doc.get('requested_views')!=dict(usages=[32,1],strike_types=[0,1],filter=False)):
        raise ValueError('Exact fixed3 jump request scope required')
    sources=doc.get('sources')
    if type(sources)is not list or not 8<=len(sources)<=32:raise ValueError('Bounded exact jump source manifest required')
    seen=set()
    for item in sources:
        relative=item.get('path');path=(HERE/relative).resolve()if type(relative)is str else None
        if path is None or not path.is_relative_to(HERE.resolve())or relative in seen:raise ValueError('Local unique manifest source required')
        seen.add(relative)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item.get('sha256'):raise ValueError('Bound jump manifest source changed:'+relative)
    if hashlib.sha256((HERE/'static/combat/basic_attack_motion_reader.py').read_bytes()).hexdigest()!=AUDITED_READER_SHA:
        raise ValueError('Audited typed reader source changed')
    if hashlib.sha256((HERE/'static/movement/roll_motion_reader_20261103.py').read_bytes()).hexdigest()!=DERIVED_ROLL_READER_SHA:
        raise ValueError('Audited fixed8 parent reader source changed')
    if original_rows()!=doc.get('original_rows'):raise ValueError('Original fixed3 full-row relation changed')
    return doc


def original_rows():
    import struct
    from native_first_jump import source
    material=source();rows=material['rows'];expected={1101091:11023,1101291:11024,1101391:11025}
    if set(rows)!=set(expected):raise ValueError('Exact original fixed3 source IDs required')
    out=[]
    for sid,bid in expected.items():
        row=rows[sid];raw=bytes.fromhex(row['raw_hex'])
        if(len(raw)!=0x238 or struct.unpack_from('<I',raw,0x1A0)[0]!=bid or row['behaviorID']!=bid
            or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']):raise ValueError('Full original jump behavior relation required')
        ops=[op for f in row['functions']['LogicFunc']['frames']for op in f['operations']]
        literals={}
        for name in('Soar','Slide'):
            matches=[o for o in ops if o['operation_name']==name]
            if len(matches)!=1:raise ValueError('Exact original jump motion source required')
            literals[name]=[a['value']for a in matches[0]['arguments']]
        out.append(dict(skill_id=sid,behavior_id=bid,raw_size=len(raw),raw_sha256=row['raw_sha256'],
            canonical_sha256=material['sha256'],capture_sha256=material['capture_sha256'],**literals))
    return out


def source_hashes(manifest):
    paths=[*SOURCE_PATHS,str(REQUEST.relative_to(HERE)),*[r['path']for r in manifest['sources']]]
    return{p:hashlib.sha256((HERE/p).read_bytes()).hexdigest()for p in sorted(set(paths))}


def view_summary(data):
    result=[]
    for row in data['rows']:
        for el in row['elements']:
            for group in el['groups']:
                for strike in group['strikes']:
                    for case in strike['cases']:
                        groups=case['movement_groups']
                        result.append(dict(behavior=row['behavior'],usage=el['usage'],signature=el['signature'],
                            actor_group=group['name'],strike_type=strike['strike_type'],strike_time=strike['time'],
                            case_type=case['case_type'],case_flags=bytes.fromhex(case['raw_hex'])[4:7].hex(),
                            cached_group_count=len(groups),group_cache_status='captured'if groups else'empty-unknown-materialization',
                            signed_group_lengths=[g['signed_length']for g in groups],
                            typed_motion=[{k:v for k,v in e.items()if k not in('rtti','raw_hex')}for e in case['events']if e['type']in(0,3,5,6,80)]))
    return result


def view_presence(data):
    rows={r['behavior']:r for r in data['rows']};out=[]
    for bid in BEHAVIORS:
        for usage in(32,1):
            if bid in data['missing_behaviors']:
                out.append(dict(behavior=bid,usage=usage,definition_captured=False,present=None,strike_types=None));continue
            elements=[e for e in rows[bid]['elements']if e['usage']==usage]
            kinds=sorted({s['strike_type']for e in elements for g in e['groups']if g['name']=='attacker'for s in g['strikes']})
            out.append(dict(behavior=bid,usage=usage,definition_captured=True,present=bool(elements),strike_types=kinds))
    return out


def capture(rd,base,proof,behavior_proof,exe_hash):
    manifest=load_manifest()
    raw=(HERE/'static/combat/gaibang_skill_lookup_native.json').read_bytes()
    if json.loads(raw)!=proof:raise ValueError('Exact original lookup proof required')
    proof_sha=hashlib.sha256(raw).hexdigest()
    guards=validate_code_guards(rd,base,proof,exe_hash)
    behavior_guards=validate_behavior_guards(rd,base,behavior_proof,proof_sha,exe_hash)
    data=read_jump_motion(rd,base)
    if(data.get('requested_behaviors')!=manifest['behavior_ids']or data.get('stable')is not True
        or data.get('read_only')is not True or data.get('truncated')is not False):raise ValueError('Exact immutable jump scope required')
    validate_code_guards(rd,base,proof,exe_hash);validate_behavior_guards(rd,base,behavior_proof,proof_sha,exe_hash)
    return dict(resources=data,view_summary=view_summary(data),view_presence=view_presence(data),
        native_lookup_code_guards=guards,native_behavior_code_guards=behavior_guards)


def run(token):
    validate_session(token)
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    manifest=load_manifest();sources=source_hashes(manifest)
    proof=json.loads((HERE/'static/combat/gaibang_skill_lookup_native.json').read_bytes())
    bp=json.loads((HERE/'static/combat/gaibang_behavior_lookup_native.json').read_bytes())
    path=owned.RUNS/(token+'.json');record=owned.load_record(path);game=validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact executable SHA required')
    def owned_pair():
        for key in('owner','game'):
            h=owned.owned_handle(record[key])
            if not h:raise ValueError('Exact owner/game PID image creation changed')
            owned.close(h)
    owned_pair();api=owned.api
    read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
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
                if seen>4096:raise ValueError('Module enumeration bound')
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if type(base)is not int or not base:raise ValueError('Exact owned main module absent')
        finally:owned.close(snap)
        def raw_read(address,size):
            buffer=c.create_string_buffer(size);got=c.c_size_t();owned.checked(read(handle,address,buffer,size,c.byref(got)))
            if got.value!=size:raise ValueError('Partial owned resource read')
            return buffer.raw
        rd=BoundedRead(raw_read);result=capture(rd,base,proof,bp,owned.EXPECTED_EXE)
        final=owned.load_record(path);validate_record(final,token,owned.EXE,owned.EXPECTED_EXE);verify_record_unchanged(record,final);owned_pair()
        if owned.identity(handle)!=expected or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Final executable/process identity changed')
        if source_hashes(manifest)!=sources:raise ValueError('Capture source changed during read')
        return dict(schema='owned-fixed-three-jump-motion-resources-v1',read_only=True,method='ReadProcessMemory',session=token,
            game=game,owner=record['owner'],module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,sources=sources,
            bytes_read=rd.bytes_read,rpm_calls=rd.calls,rpm_elapsed_seconds=rd.last_read_at-rd.started,
            max_rpm_bytes=MAX_BYTES,max_rpm_seconds=MAX_SECONDS,capture_complete=not result['resources']['missing_behaviors'],
            mainplayer_required=False,role_store_read=False,portal_read=False,native_calls=False,process_writes=False,resource_loading=False,**result)
    finally:owned.close(handle)


def output_paths(token):
    validate_session(token);out=HERE/'static/movement'/(token+'_jump_motion_resources.json')
    return out,out.with_suffix('.error.json')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    out,error=output_paths(args.session)
    if out.exists()or error.exists():raise FileExistsError('This session resource capture exists;refusing overwrite')
    claim=out.with_suffix('.claim.json')
    with claim.open('x',encoding='utf8')as f:json.dump(dict(session=args.session,read_only=True,sources=source_hashes(load_manifest())),f)
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as f:json.dump(dict(read_only=True,session=args.session,error=repr(exc)[:4096]),f,ensure_ascii=False,indent=2)
        raise
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(out)


if __name__=='__main__':main()
