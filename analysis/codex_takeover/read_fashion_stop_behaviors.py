"""Three source-declared fashion stop behaviors; strict owned RPM only."""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as owned_reader
from static.combat import basic_attack_motion_reader as original_motion
from read_gaibang_phase_resources import validate_behavior_guards
from read_basic_attack_motion_resources import validate_buff_guards,validate_keyevent_guards

HERE=Path(__file__).resolve().parent
PAIRS=((20182637,20182734),(20182660,20182770),(20182816,20182834))
SOURCES=tuple(HERE/'static/mall/fashion_resources'/name for name in(
    'ecf7116d434d4b1eb65593a35afe7236_books_skills.json',
    '236576dce2314172a51f36a00cf33a63_buff_skills.json'))
BEHAVIOR_PROOF=HERE/'static/combat/gaibang_behavior_lookup_native.json'
DETAILED_LAYOUT=HERE/'static/mall/fashion_resources/fashion_stop_weapon_layout_20261111.json'


def request():
    rows={}
    for p in SOURCES:
        d=json.loads(p.read_bytes())
        if not d['capture_complete']or not d['conditions']['skills']['capture_complete']:
            raise ValueError('Original fashion stop source incomplete')
        rows.update({r['id']:r for r in d['conditions']['skills']['rows']})
    if any(s not in rows or rows[s]['behaviorID']!=b for s,b in PAIRS):
        raise ValueError('Original fashion stop skill/behavior references changed')
    return dict(pairs=[list(p)for p in PAIRS])


def capture(rd,base,proof,exe_hash,request):
    owned_reader.validate_code_guards(rd,base,proof,exe_hash)
    bp=json.loads(BEHAVIOR_PROOF.read_bytes());sha=hashlib.sha256(owned_reader.PROOF.read_bytes()).hexdigest()
    validate_behavior_guards(rd,base,bp,sha,exe_hash)
    batch='fashion_stop_behaviors'
    namespace=dict(original_motion.read_basic_motion.__globals__,BATCHES=(batch,),PAIRS={batch:PAIRS})
    if request['detailed']:
        layout=json.loads(DETAILED_LAYOUT.read_bytes())
        if layout['exe_sha256']!=exe_hash:raise ValueError('Original stop weapon layout build changed')
        for g in layout['guards']:
            expected=bytes.fromhex(g['hex'])
            if rd(base+int(g['va'],16)-0x400000,len(expected))!=expected:raise ValueError('Original stop weapon field guard changed')
        namespace.update(TYPED=dict(original_motion.TYPED),BUFF_BATCH=batch,KEYFRAME_BATCHES=frozenset((batch,)))
        namespace['TYPED'].update({c['type']:(int(c['vtable'],16),c['size'])for c in layout['classes']})
        validate_buff_guards(rd,base,exe_hash);validate_keyevent_guards(rd,base,exe_hash)
    reader=types.FunctionType(original_motion.read_basic_motion.__code__,namespace)
    reader.__kwdefaults__=original_motion.read_basic_motion.__kwdefaults__
    result=reader(rd,base,batch)
    if request['detailed']:
        strings={}
        def string(p):
            if not p:return None
            raw=b''
            for off in range(0,4096,16):
                chunk=rd(p+off,16);strings[p+off,16]=chunk;raw+=chunk
                if b'\0'in chunk:return raw.split(b'\0',1)[0].decode('utf8')
            raise ValueError('Original stop weapon string bounds')
        import struct
        for r in result['rows']:
            for el in r['elements']:
                for gr in el['groups']:
                    for st in gr['strikes']:
                        for cs in st['cases']:
                            for ev in cs['events']:
                                b=bytes.fromhex(ev['raw_hex'])
                                if ev['type']==23:
                                    ev.update(weapon=string(struct.unpack_from('<Q',b,24)[0]),entity_id=struct.unpack_from('<i',b,32)[0],
                                        visible=b[36],revert=b[37],listen_interrupt=b[38],control_cloth=b[39],cloth_visible=b[40])
                                if ev['type']==26:
                                    ev.update(pause_unit_ready=b[20],pause_unit_ready_sync=b[21],weapon=string(struct.unpack_from('<Q',b,24)[0]),
                                        animation_message=string(struct.unpack_from('<Q',b,32)[0]),sync_to_mount=b[44],switch_by_time_config_id=struct.unpack_from('<i',b,48)[0])
        for(p,n),raw in strings.items():
            if rd(p,n)!=raw:raise ValueError('Original stop weapon string changed')
    unknown=[dict(skill=r['skill'],behavior=r['behavior'],type=ev['type'],rtti=ev['rtti'])
        for r in result['rows']for el in r['elements']for gr in el['groups']for st in gr['strikes']for cs in st['cases']
        for ev in cs['events']if ev['raw_size']==8]
    result['unknown_event_layouts']=unknown
    result['capture_complete']=not result['missing_skills']and not result['missing_behaviors']and not unknown
    owned_reader.validate_code_guards(rd,base,proof,exe_hash);validate_behavior_guards(rd,base,bp,sha,exe_hash)
    return dict(conditions=result)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--detailed',action='store_true');args=parser.parse_args();req=dict(request(),detailed=args.detailed)
    paths=[Path(__file__),*SOURCES,BEHAVIOR_PROOF,owned_reader.PROOF,HERE/'read_entry_buff_conditions.py',
        HERE/'read_gaibang_phase_resources.py',HERE/'static/combat/basic_attack_motion_reader.py']
    if args.detailed:paths.extend([DETAILED_LAYOUT,HERE/'read_basic_attack_motion_resources.py',HERE/'static/combat/basic_keyevent_layout_20261102.json',HERE/'static/combat/shaolin_buff_behavior_layout_20261102.json'])
    hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(owned_reader.run.__code__,dict(owned_reader.run.__globals__,load_request=lambda:req,source_hashes=hashes,capture=capture))
    result=runner(args.session);p=HERE/'static/mall/fashion_resources'/(args.session+('_fashion_stop_behaviors_v2.json'if args.detailed else'_fashion_stop_behaviors.json'))
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(p),capture_complete=result['capture_complete'],events=result['conditions']['events'],unknown=result['conditions']['unknown_event_layouts']),ensure_ascii=False))


if __name__=='__main__':main()
