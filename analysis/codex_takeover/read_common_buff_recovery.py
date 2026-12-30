"""Fixed two-part recovery for the already captured5aa Common61 literal set.

Only --session (must equal the fixed source session). No game writes, retries,
arbitrary IDs/addresses/output paths or modifications to earlier evidence.
"""
from pathlib import Path
import argparse,copy,hashlib,json,re,types,time
import read_common_buff_conditions as original
HERE=Path(__file__).resolve().parent
SESSION='5aa04bf06ca9409c98864b9e1849ac20'
INPUT_SHA='7c5d8992c822a22dcda3c7cd59b27b986b5921d4b03296d85590f5b42db54b15'
MANIFEST=HERE/'static/combat/common_buff_recovery_manifest.json'
MANIFEST_SHA='c79853f385d760d77feadc3046cd7db6057db5b594484abf0e289d4c790acd56'
PARTS=('part1','part2')

def extract(d):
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
                        ref=dict(skill_id=row['id'],function=function,frame=fr['index'],part=part,
                            cell_index=cell['index'],operation=name,kind=kind,literal=value,arguments=values)
                        if kind not in('ID','Group')or type(value)is not str or re.fullmatch('[1-9][0-9]{0,9}',value)is None or int(value)>=2**31:
                            unresolved.append(ref);continue
                        (ids if kind=='ID'else groups).add(int(value));refs.append(ref)
    return ids,groups,refs,unresolved

def build_manifest():
    p=original.source_path(SESSION);raw=p.read_bytes()
    if len(raw)!=2046762 or hashlib.sha256(raw).hexdigest()!=INPUT_SHA:raise ValueError('Exact existing5aa Common61 evidence required')
    manifest=original.joint.load_manifest();sources=original.joint.source_hashes(manifest)
    d=original.validate_joint(json.loads(raw),SESSION,manifest,sources)
    ids,groups,refs,unresolved=extract(d)
    if len(ids)!=100 or len(groups)!=9:raise ValueError('Fixed100 ID/9 group original literal count changed')
    keys=[('ID',i)for i in sorted(ids)]+[('Group',i)for i in sorted(groups)];parts=[]
    for index,start in enumerate(range(0,len(keys),64)):
        selected=set(keys[start:start+64]);part=dict(name=PARTS[index],exact_buff_ids=sorted(i for kind,i in selected if kind=='ID'),
            buff_group_references=sorted(i for kind,i in selected if kind=='Group'),
            references=[r for r in refs if(r['kind'],int(r['literal']))in selected])
        parts.append(part)
    if [len(p['exact_buff_ids'])+len(p['buff_group_references'])for p in parts]!=[64,45]:raise ValueError('Exact recovery64/45 split required')
    return dict(schema='fixed-existing-common-buff-recovery-v1',read_only=True,session=SESSION,
        source=dict(path=str(p.relative_to(HERE)).replace('\\','/'),bytes=len(raw),sha256=INPUT_SHA),
        joint_sources=sources,game=d['game'],owner=d['owner'],module_base=d['module_base'],exe_sha256=d['exe_sha256'],
        counts=dict(exact_ids=100,groups=9,total=109),parts=parts,unresolved=unresolved,
        max_part_rpm_bytes=4194304,max_part_seconds=10,max_total_rpm_bytes=8388608,max_total_seconds=20,
        policy='Exact source literals only; each part<=64 ID/group keys; group is not ID; old cap/evidence unchanged; no retry.')

def load_manifest():
    raw=MANIFEST.read_bytes()
    if len(raw)>1024*1024 or hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA:raise ValueError('Frozen recovery manifest SHA mismatch')
    d=json.loads(raw)
    if d!=build_manifest():raise ValueError('Frozen recovery source/membership/provenance changed')
    return d

def output_paths(token,part):
    original.owned.validate_session(token)
    if token!=SESSION or part not in PARTS:raise ValueError('Fixed recovery session/part required')
    p=HERE/'static/combat'/(token+'_common_buff_recovery_'+part+'.json');return p,p.with_suffix('.error.json')

def source_hashes():
    paths=[Path(__file__),MANIFEST,HERE/'read_common_buff_conditions.py',HERE/'read_entry_buff_conditions.py',
        HERE/'static/combat/entry_buff_condition_reader.py']
    return {str(p.relative_to(HERE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}

def run_part(token,part):
    output_paths(token,part);manifest=load_manifest();frozen=source_hashes()
    selected=next(p for p in manifest['parts']if p['name']==part)
    request=dict(schema='derived-session-common-buff-requests-v1',exact_buff_ids=selected['exact_buff_ids'],
        buff_group_references=selected['buff_group_references'],references=selected['references'],unresolved=[],
        source_kind='frozen_same_session_Common61_recovery_part',recovery_part=part,recovery_manifest_sha256=MANIFEST_SHA)
    if not 0<len(request['exact_buff_ids'])+len(request['buff_group_references'])<=64:raise ValueError('Recovery original64 cap')
    # Reuse the unchanged owned optional path in an isolated globals mapping.
    # It still validates input Common61/source/PIDctime/exe/world/module and
    # uses the unchanged4MiB/10s frozen membership/QS algorithm.
    ns=dict(original.run.__globals__);ns['derive']=lambda d:copy.deepcopy(request)
    runner=types.FunctionType(original.run.__code__,ns,'run_fixed_common_buff_recovery_part',original.run.__defaults__)
    result=runner(token)
    if source_hashes()!=frozen:raise ValueError('Frozen recovery helper/manifest changed')
    if result.get('game')!=manifest['game']or result.get('owner')!=manifest['owner']or result.get('module_base')!=manifest['module_base']:
        raise ValueError('Recovery exact source native identity changed')
    result.update(schema='owned-fixed-common-buff-recovery-part-v1',part=part,recovery_sources=frozen,
        recovery_manifest_sha256=MANIFEST_SHA,source_capture_sha256=INPUT_SHA)
    return result

def run(token,*,clock=time.monotonic):
    # Individual completed parts are preserved before the next pass. Failure
    # stops subsequent passes and never silently repeats an existing part.
    start=clock();completed=[];total=0;complete=[]
    load_manifest()
    for part in PARTS:
        out,error=output_paths(token,part)
        if out.exists()or error.exists():raise FileExistsError('Recovery part already exists; refusing retry/overwrite')
        try:
            if clock()-start>20:raise ValueError('Recovery aggregate20second RPM window')
            result=run_part(token,part);total+=result['bytes_read']
            if total>8388608 or result['bytes_read']>4194304 or result['rpm_elapsed_seconds']>10:raise ValueError('Recovery per-part/aggregate RPM budget')
            with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
            completed.append(part);complete.append(result['capture_complete'])
        except Exception as exc:
            with error.open('x',encoding='utf8')as stream:json.dump(dict(read_only=True,session=token,part=part,error=repr(exc)[:4096],completed_parts=completed),stream,indent=2)
            raise
    return dict(schema='owned-fixed-common-buff-recovery-summary-v1',read_only=True,session=token,
        completed_parts=completed,actual_total_bytes=total,capture_complete=all(complete),
        recovery_manifest_sha256=MANIFEST_SHA,elapsed_wall_seconds=clock()-start)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    result=run(args.session);p=HERE/'static/combat'/(args.session+'_common_buff_recovery_summary.json')
    with p.open('x',encoding='utf8')as stream:json.dump(result,stream,indent=2)
    print(str(p))

if __name__=='__main__':main()
