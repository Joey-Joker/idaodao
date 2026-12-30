"""Fixed White Egret root20182907/Born Buff400719 and actual behavior references."""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as owned
import read_starlight_birth_buff as buff_reader
import read_fashion_stop_behaviors as skill_reader
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/fashion_resources/white_egret_dependency_facts_20261112.json'
LAYOUT=buff_reader.LAYOUT
PAIRS=((20182907,20182907),)

def request():
    d=json.loads(SOURCE.read_bytes());family=d['source_family'];r=family['npc']
    p=HERE/'static/mall/fashion_resources/white_egret_npc_20186031.original.xml'
    if family['book']['learns']!=[20182907]or r['id']!=20186031 or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:
        raise ValueError('Original White Egret source changed')
    actions=r['functions']['BornEventFunc']
    if len(actions)!=1 or actions[0]['name']!='AddBuff'or [p['mValue']for p in actions[0]['params']]!=['EventSource','EventSource','400719','0','1','0','1','None']:
        raise ValueError('Original White Egret fixed Born dependency changed')
    return dict(exact_buff_ids=[400719],pairs=[list(p)for p in PAIRS],detailed=True,
        source=dict(path=str(SOURCE.relative_to(HERE)),sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest()))

def capture(rd,base,proof,exe_hash,req):
    buffs=buff_reader.capture(rd,base,proof,exe_hash,req)['conditions']
    buffs['schema']='original-white-egret-birth-buff400719-v1'
    layout=json.loads(LAYOUT.read_bytes())
    if layout['exe_sha256']!=exe_hash:raise ValueError('Original White Egret event layout build changed')
    for g in layout['guards']:
        expected=bytes.fromhex(g['hex'])
        if rd(base+int(g['va'],16)-0x400000,len(expected))!=expected:raise ValueError('Original White Egret event guard changed')
    motion=skill_reader.original_motion
    proxy=types.SimpleNamespace(read_basic_motion=motion.read_basic_motion,TYPED=dict(motion.TYPED))
    proxy.TYPED.update({c['type']:(int(c['vtable'],16),c['size'])for c in layout['classes']})
    reader=types.FunctionType(skill_reader.capture.__code__,dict(skill_reader.capture.__globals__,PAIRS=PAIRS,original_motion=proxy))
    skills=reader(rd,base,proof,exe_hash,req)['conditions']
    for r in skills['rows']:
        for el in r['elements']:
            for gr in el['groups']:
                for st in gr['strikes']:
                    for cs in st['cases']:
                        for e in cs['events']:
                            if e['type']==13:e.pop('duration',None);e['has_duration']=False
    return dict(conditions=dict(schema='original-white-egret-fixed-resources-v1',buffs=buffs,skills=skills,
        capture_complete=buffs['capture_complete']and skills['capture_complete'],stable=True,read_only=True))

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args();req=request()
    paths=[Path(__file__),Path(owned.__file__),Path(buff_reader.__file__),Path(skill_reader.__file__),
        Path(buff_reader.definitions.__file__),Path(buff_reader.behavior.__file__),Path(buff_reader.categories.__file__),
        SOURCE,SOURCE.with_name('white_egret_npc_20186031.original.xml'),LAYOUT,owned.PROOF,buff_reader.behavior.LAYOUT,
        skill_reader.BEHAVIOR_PROOF,skill_reader.DETAILED_LAYOUT,HERE/'read_tiger_tail_skill_conditions.py',
        HERE/'read_gaibang_phase_resources.py',HERE/'read_basic_attack_motion_resources.py',
        HERE/'static/combat/entry_buff_condition_reader.py',HERE/'static/combat/basic_attack_motion_reader.py',
        HERE/'static/combat/basic_keyevent_layout_20261102.json',HERE/'static/combat/shaolin_buff_behavior_layout_20261102.json']
    hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:req,source_hashes=hashes,capture=capture))
    result=runner(a.session);out=HERE/'static/mall/fashion_resources'/(a.session+'_white_egret_resources.json')
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    c=result['conditions']
    print(json.dumps(dict(path=str(out),capture_complete=result['capture_complete'],
        buff_unknown=c['buffs'].get('behaviors',{}).get('unknown_event_layouts'),skill_unknown=c['skills']['unknown_event_layouts'])))

if __name__=='__main__':main()
