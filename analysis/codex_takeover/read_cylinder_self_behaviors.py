"""Six fixed original self actions and their declared gender/Buff behaviors; RPM only."""
from pathlib import Path
import argparse,hashlib,inspect,json,struct,types
import read_entry_buff_conditions as owned
import read_fashion_stop_behaviors as skills
import read_pendant_buff_behaviors as buffs

HERE=Path(__file__).resolve().parent
PAIRS=((20200709,20200709),(20200714,20200714),(20162407,20162021),(20182872,20182871),(20200902,20200861),(20200914,20200915),(0,20200717),(0,20200718))
LAYOUTS=tuple(HERE/'static/mall/fashion_resources'/n for n in('fashion_stop_weapon_layout_20261111.json','starlight_switch_weapon_layout_20261112.json','agua_event_layouts_20261112_v2.json'))
TOKEN='257c35db26c247d3a6c4b34645eec809'

def request():
    import literal_skill_books as source
    rows=source.material()['rows']
    if any(rows[s]['behaviorID']!=b for s,b in PAIRS if s):raise ValueError('Original fixed root behavior reference changed')
    frames=rows[20200714]['functions']['PreCastFunc']['frames']
    values=[[(o['operation_name'],[a['value']for a in o['arguments']])for o in f['operations']]for f in frames]
    if values!=[[('ChangeSkillBehavior',['20200717','ST_DEFAULT'])],[('ChangeSkillBehavior',['20200718','ST_DEFAULT'])]]:raise ValueError('Original gender behavior reference changed')
    if source.buff_material()[400690]['behavior']!=400624:raise ValueError('Original dance Buff behavior changed')
    return dict(pairs=[list(p)for p in PAIRS],buff_ids=[400624],detailed=True)

def motion_reader():
    original=skills.original_motion.read_basic_motion
    text=inspect.getsource(original)
    start=text.index('  definition=lookup(sb,sc,sid,\'skill\')')
    end=text.index('  rows.append(row);bp=lookup',start)
    old=text[start:end]
    # A declared ChangeSkillBehavior references a behavior without a FullSkill.
    # Preserve this distinction; never synthesize or modify native FullSkill data.
    replacement='  if sid:\n'+''.join(' '+line+'\n'for line in old.rstrip('\n').splitlines())
    replacement+="  else:\n   row=dict(skill=None,behavior=bid,elements=[],source_kind='Original20200714_PreCast_ChangeSkillBehavior',source_root=20200714)\n"
    namespace=dict(original.__globals__)
    exec(compile(text[:start]+replacement+text[end:],'<fixed-original-gender-behavior-reader>','exec'),namespace)
    return namespace['read_basic_motion']

def capture(rd,base,proof,exe_hash,req):
    typed=dict(skills.original_motion.TYPED)
    for p in LAYOUTS:
        d=json.loads(p.read_bytes())
        if d['exe_sha256']!=exe_hash:raise ValueError('Fixed original event layout build changed')
        for g in d['guards']:
            raw=bytes.fromhex(g['hex'])
            if rd(base+int(g['va'],16)-0x400000,len(raw))!=raw:raise ValueError('Original cylinder event layout guard changed')
        for c in d['classes']:
            pair=(int(c['vtable'],16),c['size'])
            if c['type']in typed and typed[c['type']]!=pair:raise ValueError('Original event layout disagreement')
            typed[c['type']]=pair
    proxy=types.SimpleNamespace(read_basic_motion=motion_reader(),TYPED=typed)
    readskills=types.FunctionType(skills.capture.__code__,dict(skills.capture.__globals__,PAIRS=PAIRS,original_motion=proxy))
    a=readskills(rd,base,proof,exe_hash,req)['conditions']
    readbuff=types.FunctionType(buffs.capture.__code__,dict(buffs.capture.__globals__,IDS=(400624,),DETAILED_LAYOUT=LAYOUTS[-1]))
    b=readbuff(rd,base,proof,exe_hash,req)['conditions']
    for row in a['rows']:
        for el in row['elements']:
            for group in el['groups']:
                for strike in group['strikes']:
                    for case in strike['cases']:
                        for event in case['events']:
                            if event['type']==13:event.pop('duration',None);event['has_duration']=False
    for row in b['rows']:
        for case in row['cases']:
            for phase in case['phases']:
                for event in phase['events']:
                    if event['type']==13:event.pop('duration',None);event['has_duration']=False
    inventory_complete=not a['missing_skills']and not a['missing_behaviors']and not b['missing']
    return dict(conditions=dict(schema='original-six-cylinder-self-behaviors-v1',skills=a,buffs=b,inventory_complete=inventory_complete,capture_complete=a['capture_complete']and b['capture_complete'],read_only=True,stable=True))

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);args=p.parse_args()
    if args.session!=TOKEN:raise ValueError('Only the explicitly current owned session is authorized for this capture')
    import offline_prototype as session
    record=session.load_record(session.RUNS/(TOKEN+'.json'))
    if record.get('state')!='running'or record.get('game',{}).get('pid')!=73312 or record['game']['created']!=134388964351355436 or record.get('owner',{}).get('pid')!=98136 or record['owner']['created']!=134388964212842815:raise ValueError('Fixed supplied current owner/game record changed; no read attempted')
    req=request()
    import literal_skill_books as source
    paths=[Path(__file__),Path(owned.__file__),Path(skills.__file__),Path(buffs.__file__),source.CAPTURE,source.BUFF_CAPTURE,owned.PROOF,skills.BEHAVIOR_PROOF,skills.DETAILED_LAYOUT,buffs.LAYOUT,*LAYOUTS,HERE/'read_gaibang_phase_resources.py',HERE/'read_basic_attack_motion_resources.py',HERE/'static/combat/basic_attack_motion_reader.py',HERE/'static/combat/basic_keyevent_layout_20261102.json',HERE/'static/combat/shaolin_buff_behavior_layout_20261102.json']
    hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:req,source_hashes=hashes,capture=capture))
    out=HERE/'static/mall/fashion_resources'/(TOKEN+'_cylinder_self_behaviors.json')
    if out.exists():raise FileExistsError('One fixed capture already exists')
    result=runner(TOKEN)
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(file=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),complete=result['capture_complete'],inventory_complete=result['conditions']['inventory_complete'],bytes=result['bytes_read'],calls=result['rpm_calls'],seconds=result['rpm_elapsed_seconds'],missing_skills=result['conditions']['skills']['missing_skills'],missing_behaviors=result['conditions']['skills']['missing_behaviors'],missing_buffs=result['conditions']['buffs']['missing'],unknown_skill_events=result['conditions']['skills']['unknown_event_layouts'],unknown_buff_events=result['conditions']['buffs']['unknown_event_layouts']),ensure_ascii=False))

if __name__=='__main__':main()
