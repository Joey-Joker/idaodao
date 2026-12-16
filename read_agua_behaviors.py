"""Fixed original Agua skill/buff behaviors; supplied owned RPM only."""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as owned
import read_fashion_stop_behaviors as skill_reader
import read_pendant_buff_behaviors as buff_reader

HERE=Path(__file__).resolve().parent
PAIRS=((20200948,20200948),(20200949,20200949))
IDS=(401060,)
EXTRA_LAYOUT=HERE/'static/mall/fashion_resources/agua_event_layouts_20261112_v2.json'


def request():
    import literal_skill_books as books
    rows=books.material()['rows'];buffs=books.buff_material()
    if any(rows[s]['behaviorID']!=b for s,b in PAIRS)or buffs[401060]['behavior']!=401060:
        raise ValueError('Original Agua behavior references changed')
    return dict(pairs=[list(p)for p in PAIRS],buff_ids=list(IDS),detailed=True)


def capture(rd,base,proof,exe_hash,req):
    layout=json.loads(EXTRA_LAYOUT.read_bytes())
    if layout['exe_sha256']!=exe_hash:raise ValueError('Original Agua event layout build changed')
    for g in layout['guards']:
        raw=bytes.fromhex(g['hex'])
        if rd(base+int(g['va'],16)-0x400000,len(raw))!=raw:raise ValueError('Original Agua event layout code changed')
    motion=skill_reader.original_motion
    patched=types.SimpleNamespace(read_basic_motion=motion.read_basic_motion,TYPED=dict(motion.TYPED))
    patched.TYPED.update({c['type']:(int(c['vtable'],16),c['size'])for c in layout['classes']})
    skill=types.FunctionType(skill_reader.capture.__code__,dict(skill_reader.capture.__globals__,PAIRS=PAIRS,original_motion=patched))
    buff=types.FunctionType(buff_reader.capture.__code__,dict(buff_reader.capture.__globals__,IDS=IDS,DETAILED_LAYOUT=EXTRA_LAYOUT))
    a=skill(rd,base,proof,exe_hash,req)['conditions'];b=buff(rd,base,proof,exe_hash,req)['conditions']
    all_events=[e for r in a['rows']for el in r['elements']for gr in el['groups']for st in gr['strikes']for cs in st['cases']for e in cs['events']]
    all_events.extend(e for r in b['rows']for cs in r['cases']for ph in cs['phases']for e in ph['events'])
    tracked={}
    for e in all_events:
        raw=bytes.fromhex(e['raw_hex']);kind=e['type']
        if kind==13:
            e.pop('duration',None);e.update(pause_unit_ready=raw[16],pause_unit_ready_sync=raw[17],
                fx_name_key=hex(struct.unpack_from('<Q',raw,56)[0]),has_duration=False)
        if kind==20:e.update(ref_count=struct.unpack_from('<i',raw,20)[0],hide_effects=raw[24],hide_selected=raw[25],hide_attack_area=raw[26],check_visible_when_hide_attack_area=raw[27],forbid_watch=raw[28],set_to_attach_and_link=raw[29])
        if kind==70:
            begin,end,cap=struct.unpack_from('<QQQ',raw,40)
            if end<begin or cap<end or(end-begin)%4 or end-begin>4096 or cap-begin>16384:raise ValueError('Original DynamicSkill int vector bounds')
            data=rd(begin,end-begin)if end>begin else b''
            tracked[begin,end-begin]=data
            e.update(active_distance=struct.unpack_from('<f',raw,20)[0],
                flags={name:raw[24+i]for i,name in enumerate(('add_for_self','greater_than_active_distance','enable_near_summon','hide_when_skill_cd','show_for_teammate','show_for_enemies','show_for_camera_effect','show_for_alliances','buff_owner_as_target','enable_without_select'))},
                skill_level_groups=list(struct.unpack('<'+'i'*((end-begin)//4),data)),skill_level_groups_raw=data.hex())
    for(p,n),raw in tracked.items():
        if n and rd(p,n)!=raw:raise ValueError('Original Agua dynamic skill vector changed')
    return dict(conditions=dict(schema='original-agua-fixed-behaviors-v1',skills=a,buffs=b,
        capture_complete=a['capture_complete']and b['capture_complete'],read_only=True,stable=True))


def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);args=p.parse_args();req=request()
    import literal_skill_books as books
    paths=[Path(__file__),Path(owned.__file__),Path(skill_reader.__file__),Path(buff_reader.__file__),
        owned.PROOF,skill_reader.BEHAVIOR_PROOF,skill_reader.DETAILED_LAYOUT,buff_reader.LAYOUT,buff_reader.DETAILED_LAYOUT,
        HERE/'read_gaibang_phase_resources.py',HERE/'read_basic_attack_motion_resources.py',
        HERE/'static/combat/basic_attack_motion_reader.py',HERE/'static/combat/basic_keyevent_layout_20261102.json',
        HERE/'static/combat/shaolin_buff_behavior_layout_20261102.json',Path(books.__file__),
        books.CAPTURE,books.TEMP_SKILL_CAPTURE,books.BUFF_CAPTURE,books.TEMP_BUFF_CAPTURE,EXTRA_LAYOUT]
    hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:req,source_hashes=hashes,capture=capture))
    result=runner(args.session);out=HERE/'static/mall/fashion_resources'/(args.session+'_agua_behaviors_v2.json')
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(out),capture_complete=result['capture_complete'],
        skill_unknown=result['conditions']['skills']['unknown_event_layouts'],buff_unknown=result['conditions']['buffs']['unknown_event_layouts'])))


if __name__=='__main__':main()
