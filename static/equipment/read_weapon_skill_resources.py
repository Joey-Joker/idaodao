"""Read the source-bound town weapon skill closure and its Buff definitions."""
from pathlib import Path
import argparse,hashlib,json,sys,types
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as original


def capture(rd,base,proof,exe_hash,request):
    from static.shenbing import active_resource_reader as skills
    namespace=dict(skills.read_active_resources.__globals__,load_request=lambda:request)
    reader=types.FunctionType(skills.read_active_resources.__code__,namespace)
    reader.__kwdefaults__=skills.read_active_resources.__kwdefaults__
    data=reader(rd,base)
    if not data['capture_complete']:raise ValueError('Incomplete town weapon skill closure')
    from static.shenbing import advanced_effect_reader as decos
    namespace=dict(decos.read_advanced_decos.__globals__,IDS=tuple(request['decorators']))
    reader=types.FunctionType(decos.read_advanced_decos.__code__,namespace)
    reader.__kwdefaults__=decos.read_advanced_decos.__kwdefaults__
    decorator_data=reader(rd,base)
    if decorator_data['missing']or decorator_data['expression_errors']:raise ValueError('Incomplete weapon decorators')
    ids=set()
    for row in [*data['rows'],*decorator_data['rows']]:
        for fn in row['functions'].values():
            for frame in fn['frames']:
                for op in frame['conditions']+frame['operations']:
                    args=[a['value']for a in op['arguments']]
                    if op['operation_name']=='AddBuff':ids.add(int(args[2]))
                    elif op['operation_name']=='IsHaveBuff'and args[1]=='ID':ids.add(int(args[2]))
    from static.combat import entry_buff_condition_reader as buffs
    namespace=dict(buffs.read_entry_buffs.__globals__,load_request=lambda:dict(exact_buff_ids=sorted(ids),buff_group_references=[],source=request['source']))
    reader=types.FunctionType(buffs.read_entry_buffs.__code__,namespace)
    reader.__kwdefaults__=buffs.read_entry_buffs.__kwdefaults__
    buff_data=reader(rd,base)
    from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
    cooldowns=read_skill_cd_bindings(rd,base,request['cooldown_ids'])
    return dict(conditions=dict(capture_complete=data['capture_complete']and buff_data['capture_complete'],
        skills=data,buffs=buff_data,cooldowns=cooldowns,decorators=decorator_data['rows']))



def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);args=p.parse_args()
    source=HERE/(args.session+'_weapon_resources.json');raw=source.read_bytes()
    original_capture=json.loads(raw)['conditions'];old=original_capture['skills']['rows']
    hidden=[original_capture['items'][str(tid)]for tid in range(6009300,6009308)]
    town=sorted(r['id']for r in old if r['group_at8']==2500400)
    request=dict(skill_ids=sorted(set(town)|{sid for r in hidden for sid in r['spells']}),cooldown_ids=town,
        decorators=sorted({251021149,251021150,251021106}|{did for r in hidden for did in r['decorators']}),
        source=dict(path=str(source.relative_to(CORE)),sha256=hashlib.sha256(raw).hexdigest()))
    sources=lambda request:{'static/equipment/read_weapon_skill_resources.py':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    bounds=dict(original.BoundedRead.__call__.__globals__,MAX_BYTES=32*1024*1024,MAX_SECONDS=45)
    init=types.FunctionType(original.BoundedRead.__init__.__code__,bounds);init.__kwdefaults__=original.BoundedRead.__init__.__kwdefaults__
    bounded=type('WeaponSkillRead',(),{'__init__':init,'__call__':types.FunctionType(original.BoundedRead.__call__.__code__,bounds)})
    namespace=dict(original.run.__globals__,load_request=lambda:request,source_hashes=sources,capture=capture,BoundedRead=bounded,MAX_BYTES=32*1024*1024,MAX_SECONDS=45)
    runner=types.FunctionType(original.run.__code__,namespace)
    destination=HERE/(args.session+'_weapon_skills.json')
    try:result=runner(args.session)
    except Exception as error:
        destination.with_suffix('.error.json').write_text(json.dumps(dict(error=repr(error))),encoding='utf8');raise
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(destination)


if __name__=='__main__':main()
