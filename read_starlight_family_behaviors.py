"""Four fixed Starlight skill rows and only their explicit behaviors; owned RPM."""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as owned
import read_fashion_stop_behaviors as skills
HERE=Path(__file__).resolve().parent
PAIRS=((20200741,20200741),(20200790,0),(20200791,0),(20200792,0))
LAYOUT=HERE/'static/mall/fashion_resources/starlight_switch_weapon_layout_20261112.json'

def request():
    import literal_skill_books as books
    rows=books.material()['rows']
    if any(rows[s]['behaviorID']!=b for s,b in PAIRS):raise ValueError('Original Starlight behavior references changed')
    return dict(pairs=[list(p)for p in PAIRS],detailed=True)

def capture(rd,base,proof,exe_hash,req):
    layout=json.loads(LAYOUT.read_bytes())
    if layout['exe_sha256']!=exe_hash:raise ValueError('Original event layout build changed')
    for g in layout['guards']:
        expected=bytes.fromhex(g['hex'])
        if rd(base+int(g['va'],16)-0x400000,len(expected))!=expected:raise ValueError('Original Starlight event code changed')
    motion=skills.original_motion
    proxy=types.SimpleNamespace(read_basic_motion=motion.read_basic_motion,TYPED=dict(motion.TYPED))
    proxy.TYPED.update({c['type']:(int(c['vtable'],16),c['size'])for c in layout['classes']})
    reader=types.FunctionType(skills.capture.__code__,dict(skills.capture.__globals__,PAIRS=PAIRS,original_motion=proxy))
    result=reader(rd,base,proof,exe_hash,req)['conditions']
    zero=[r for r in result['rows']if r['behavior']==0]
    if [r['skill']for r in zero]!=[20200790,20200791,20200792]:raise ValueError('Original Starlight zero-behavior child contract changed')
    for r in zero:
        if r['elements']:raise ValueError('Unexpected original behavior0 resource')
        r['motion_status']='EXPLICIT_ZERO_BEHAVIOR_IN_ORIGINAL_FULLSKILL'
    result['zero_behavior_skills']=[r['skill']for r in zero]
    result['missing_behaviors']=[b for b in result['missing_behaviors']if b!=0]
    for r in result['rows']:
        for el in r['elements']:
            for gr in el['groups']:
                for st in gr['strikes']:
                    for cs in st['cases']:
                        for e in cs['events']:
                            if e['type']==13:e.pop('duration',None);e['has_duration']=False
    result['capture_complete']=not result['missing_skills']and not result['missing_behaviors']and not result['unknown_event_layouts']
    return dict(conditions=result)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args();req=request()
    import literal_skill_books as books
    paths=[Path(__file__),Path(owned.__file__),Path(skills.__file__),LAYOUT,books.CAPTURE,
        owned.PROOF,skills.BEHAVIOR_PROOF,skills.DETAILED_LAYOUT,HERE/'read_gaibang_phase_resources.py',
        HERE/'read_basic_attack_motion_resources.py',HERE/'static/combat/basic_attack_motion_reader.py',
        HERE/'static/combat/basic_keyevent_layout_20261102.json',HERE/'static/combat/shaolin_buff_behavior_layout_20261102.json']
    hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:req,source_hashes=hashes,capture=capture))
    result=runner(args.session);p=HERE/'static/mall/fashion_resources'/(args.session+'_starlight_family_behaviors_v2.json')
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(p),capture_complete=result['capture_complete'],unknown=result['conditions']['unknown_event_layouts'])))

if __name__=='__main__':main()
