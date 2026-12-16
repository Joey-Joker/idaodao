"""Normalize two completed owned joint captures; static files only/no process.

Canonical output preserves original typed expressions and client source without
evaluation. Capture/source/identity/membership integrity must all agree.
"""
from pathlib import Path
from collections import Counter
import argparse,hashlib,json,struct,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from read_tiger_tail_skill_conditions import validate_session
from static.learning.joint_condition_reader import BATCHES,FUNCTION_OFFSETS,load_manifest,MANIFEST_SHA256


def normalize(documents,manifest):
    if len(documents)!=2:raise ValueError('Exactly two completed joint captures required')
    first=documents[0];rows={};captures=[]
    for batch,d in zip(BATCHES,documents):
        if (d.get('schema')!='owned-joint-static-skill-conditions-v1'or d.get('read_only')is not True or d.get('batch')!=batch or
            d.get('capture_complete')is not True or d.get('method')!='ReadProcessMemory'or
            d.get('process_writes')is not False or d.get('native_calls')is not False or d.get('role_store_read')is not False or
            type(d.get('bytes_read'))is not int or not 0<d['bytes_read']<=1048576 or
            type(d.get('rpm_elapsed_seconds'))not in(int,float)or not 0<=d['rpm_elapsed_seconds']<=10 or
            len(d.get('native_lookup_code_guards',[]))!=17):raise ValueError('Complete bounded read-only owned joint capture required')
        validate_session(d['session'])
        if any(d.get(k)!=first.get(k)for k in('session','game','owner','exe_sha256','module_base','native_before','native_after'))or d['native_before']!=d['native_after']:
            raise ValueError('Exact same owned immutable resource context across batches required')
        for path,sha in d['sources'].items():
            if Path(path).is_absolute()or'..'in Path(path).parts or hashlib.sha256((CORE/path).read_bytes()).hexdigest()!=sha:raise ValueError('Joint capture source changed:'+path)
        c=d['conditions'];expected=next(b['skill_ids']for b in manifest['batches']if b['name']==batch)
        if (c.get('manifest_sha256')!=MANIFEST_SHA256 or c.get('requested')!=expected or c.get('stable')is not True or
            c.get('truncated')is not False or c.get('missing')or c.get('expression_errors')or
            [r['id']for r in c['rows']]!=expected):raise ValueError('Exact complete joint batch rows required')
        for row in c['rows']:
            sid=row['id'];raw=bytes.fromhex(row['raw_hex']);ref=manifest['definitions'][str(sid)]
            if (len(raw)!=0x238 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or list(struct.unpack_from('<32I',raw))!=row['words']or
                row['words'][0]!=sid or row['group_at8']!=ref['group_at8']or row['byte_at28']!=ref['rank_byte']or
                row['behaviorID']!=ref['behavior_id']or row['subSkills']['values']!=ref['declared_children']or sid in rows or
                set(row['functions'])!=set(FUNCTION_OFFSETS)or row.get('client_lua_evaluated')is not False):raise ValueError('Original joint row integrity/membership mismatch')
            for function in row['functions'].values():
                if'error'in function or type(function.get('frames'))is not list:raise ValueError('Unread original QS expression')
            rows[sid]=row
        captures.append(dict(session=d['session'],batch=batch,bytes_read=d['bytes_read'],rpm_elapsed_seconds=d['rpm_elapsed_seconds'],sources=d['sources']))
    if set(rows)!={int(k)for k in manifest['definitions']}:raise ValueError('Complete original83 joint row union required')
    operations=Counter();conditions=Counter();by_id=[]
    for sid,row in sorted(rows.items()):
        slots={}
        for name,fn in row['functions'].items():
            entries=[]
            for frame in fn['frames']:
                fs={}
                for kind,counter in(('conditions',conditions),('operations',operations)):
                    fs[kind]=[]
                    for cell in frame[kind]:
                        counter[cell['operation_name']]+=1
                        fs[kind].append(dict(name=cell['operation_name'],args=[a['value']for a in cell['arguments']]))
                entries.append(fs)
            slots[name]=entries
        by_id.append(dict(id=sid,behavior=row['behaviorID'],children=row['subSkills']['values'],functions=slots,
            client_lua_stage=row['client_lua_stage'],client_lua=row['client_lua']))
    return dict(schema='canonical-original-joint-conditions-v1',read_only=True,stable=True,truncated=False,
        manifest_sha256=MANIFEST_SHA256,captures=captures,rows=list(rows.values()),
        summary=dict(rows=len(rows),condition_names=dict(conditions),operation_names=dict(operations)),
        audit=by_id,client_lua_evaluated=False,no_process_operations=True)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',required=True);a=p.parse_args(argv);validate_session(a.session)
    documents=[];refs=[]
    for batch in BATCHES:
        path=CORE/'static/learning'/f'{a.session}_joint_{batch}.json';raw=path.read_bytes()
        if len(raw)>8*1024*1024:raise ValueError('Joint static file bound')
        documents.append(json.loads(raw));refs.append(dict(path=str(path.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(raw).hexdigest()))
    out=normalize(documents,load_manifest());out['capture_files']=refs
    path=CORE/'static/learning/joint_conditions.json'
    with path.open('x',encoding='utf8')as stream:json.dump(out,stream,ensure_ascii=False,indent=2)
    print(json.dumps(out['summary'],ensure_ascii=False,indent=2))


if __name__=='__main__':main()
