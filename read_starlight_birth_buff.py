"""Only original NPC20186049 Born Buff400866 and its referenced behavior; owned RPM."""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as owned
import read_fashion_buff_resources as definitions
import read_pendant_buff_behaviors as behavior
from static.combat import extra_buff_category_reader as categories
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/fashion_resources/starlight_npc_birth_20261112.json'
LAYOUT=HERE/'static/mall/fashion_resources/starlight_sound_mood_layout_20261112_v2.json'

def request():
    d=json.loads(SOURCE.read_bytes());r=d['row']
    p=HERE/'static/mall/fashion_resources/starlight_npc_20186049.original.xml'
    if r['id']!=20186049 or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:raise ValueError('Original Starlight NPC source changed')
    actions=r['functions']['BornEventFunc']
    if len(actions)!=1 or actions[0]['name']!='AddBuff'or [p['mValue']for p in actions[0]['params']]!=['EventSource','EventSource','400866','0','1','0','1','None']:
        raise ValueError('Original Starlight Born Buff dependency changed')
    return dict(exact_buff_ids=[400866],source=dict(path=str(SOURCE.relative_to(HERE)),sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest()),detailed=True)

def capture(rd,base,proof,exe_hash,req):
    owned.validate_code_guards(rd,base,proof,exe_hash)
    defs=definitions.capture(rd,base,proof,exe_hash,req)['conditions']
    rows={str(r['id']):r for part in defs['parts']for r in part['rows']}
    if not defs['capture_complete']:return dict(conditions=dict(definitions=defs,capture_complete=False,read_only=True,stable=True))
    reader=types.FunctionType(categories.read_extra_categories.__code__,dict(categories.read_extra_categories.__globals__,load_source=lambda:dict(definitions=rows)))
    reader.__kwdefaults__=categories.read_extra_categories.__kwdefaults__
    cats=reader(rd,base)
    ids=tuple(sorted(set(r['behavior']for r in rows.values()if r['behavior'])))
    if len(ids)>1:raise ValueError('One fixed Starlight Buff may reference at most one behavior')
    if ids:
        reader=types.FunctionType(behavior.capture.__code__,dict(behavior.capture.__globals__,IDS=ids,DETAILED_LAYOUT=LAYOUT))
        effects=reader(rd,base,proof,exe_hash,req)['conditions']
        tracked={}
        def string(p):
            if not p:return None
            result=b''
            for offset in range(0,4096,16):
                raw=rd(p+offset,16);tracked[p+offset,16]=raw;result+=raw
                if b'\0'in raw:return result.split(b'\0',1)[0].decode('utf8')
            raise ValueError('Original Starlight effect string bound')
        for r in effects['rows']:
            for cs in r['cases']:
                for ph in cs['phases']:
                    for e in ph['events']:
                        raw=bytes.fromhex(e['raw_hex'])
                        if e['type']==13:
                            e.pop('duration',None);e['has_duration']=False
                            e.update(fx_name=string(struct.unpack_from('<Q',raw,56)[0]),fx_relative_name=string(struct.unpack_from('<Q',raw,64)[0]))
                        if e['type']==11:e['eve_path']=string(struct.unpack_from('<Q',raw,24)[0])
                        if e['type']==12 and len(raw)>8:e.update(sound_mood_id=struct.unpack_from('<i',raw,20)[0],sound_mood_enable=raw[24])
        for(p,n),raw in tracked.items():
            if rd(p,n)!=raw:raise ValueError('Original Starlight effect string changed')
    else:effects=dict(requested=[],rows=[],missing=[],unknown_event_layouts=[],capture_complete=True,inventory_complete=True,explicit_zero_behavior=True)
    refs=[]
    for r in rows.values():
        for name,fn in r['functions'].items():
            for frame in fn['frames']:
                for op in frame['conditions']+frame['operations']:
                    if op['operation_name']in('AddBuff','CastSkill','LearnSkill','IsHaveBuff','ClearBuff','DestructBuff'):
                        refs.append(dict(function=name,operation=op['operation_name'],arguments=[a['value']for a in op['arguments']]))
    owned.validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=dict(schema='original-starlight-birth-buff400866-v1',definitions=defs,categories=cats,behaviors=effects,
        function_references=refs,capture_complete=defs['capture_complete']and cats['capture_complete']and effects['capture_complete'],read_only=True,stable=True))

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args();req=request()
    paths=[Path(__file__),Path(owned.__file__),Path(definitions.__file__),Path(behavior.__file__),Path(categories.__file__),
        SOURCE,SOURCE.with_name('starlight_npc_20186049.original.xml'),LAYOUT,owned.PROOF,behavior.LAYOUT,
        HERE/'static/combat/entry_buff_condition_reader.py',HERE/'static/combat/basic_attack_motion_reader.py',HERE/'read_tiger_tail_skill_conditions.py']
    hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:req,source_hashes=hashes,capture=capture))
    result=runner(a.session);out=HERE/'static/mall/fashion_resources'/(a.session+'_starlight_birth_buff400866_v2.json')
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(out),capture_complete=result['capture_complete'],unknown=result['conditions'].get('behaviors',{}).get('unknown_event_layouts'))))

if __name__=='__main__':main()
