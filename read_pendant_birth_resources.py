"""Read original resources explicitly referenced by the three panda BornEvents."""
from pathlib import Path
import argparse,hashlib,json,re,struct,types,xml.etree.ElementTree as ET
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/fashion_resources/pendant_npc_birth_20261111.json'


def capture(rd,base,proof,exe_hash,request):
    from static.shenbing import active_resource_reader as skills
    reader=types.FunctionType(skills.read_active_resources.__code__,dict(skills.read_active_resources.__globals__,load_request=lambda:request))
    reader.__kwdefaults__=skills.read_active_resources.__kwdefaults__
    data=reader(rd,base);ids=set(request['exact_buff_ids'])
    for row in data['rows']:
        for fn in row['functions'].values():
            for frame in fn['frames']:
                for op in frame['conditions']+frame['operations']:
                    values=[a['value']for a in op['arguments']]
                    if op['operation_name']=='AddBuff':ids.add(int(values[2]))
                    elif op['operation_name']=='IsHaveBuff'and values[1]=='ID':ids.add(int(values[2]))
        raw=bytes.fromhex(row['raw_hex']);header=raw[0x140:0x158];b,e,c=struct.unpack('<QQQ',header)
        if e<b or c<e or(e-b)%4 or e-b>4096:raise ValueError('Original born skill category bounds')
        row['additional_categories']=list(struct.unpack('<'+'i'*((e-b)//4),rd(b,e-b)))if e>b else[]
        if rd(int(row['definition'],16)+0x140,24)!=header:raise ValueError('Original born skill categories changed')
    from read_fashion_buff_resources import capture as buffs
    result=buffs(rd,base,proof,exe_hash,dict(request,exact_buff_ids=sorted(ids)))
    from static.combat import extra_buff_category_reader as extra
    definitions={str(r['id']):r for part in result['conditions']['parts']for r in part['rows']}
    reader=types.FunctionType(extra.read_extra_categories.__code__,dict(extra.read_extra_categories.__globals__,load_source=lambda:dict(definitions=definitions)))
    reader.__kwdefaults__=extra.read_extra_categories.__kwdefaults__
    categories=reader(rd,base)
    from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
    result['conditions'].update(skills=data,buff_categories=categories,cooldowns=read_skill_cd_bindings(rd,base,request['skill_ids']))
    result['conditions']['capture_complete'] &= data['capture_complete']and categories['capture_complete']
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--children',action='store_true');args=parser.parse_args()
    source_path=SOURCE.with_name('pendant_child_npc_birth_20261111.json')if args.children else SOURCE
    raw=source_path.read_bytes();source=json.loads(raw);buffs=set();skills=set();paths=[Path(__file__),source_path]
    expected={20186055,20186056,20186060}if args.children else{20186052,20186053,20186054}
    if {r['id']for r in source['rows']}!=expected:raise ValueError('Exact original panda templates required')
    for row in source['rows']:
        p=HERE/'static/mall/fashion_resources'/f'pendant_npc_{row["id"]}.original.xml';xml=p.read_bytes();paths.append(p)
        if hashlib.sha256(xml).hexdigest()!=row['sha256']:raise ValueError('Original NPC BornEvent source changed')
        root=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',xml))
        if int(root.attrib['dwNpcID'])!=row['id']:raise ValueError('Original NPC identity mismatch')
        actions=[dict(name=a.attrib['mName'],params=[p.attrib for p in a.iter('mParams')if'mName'in p.attrib])
            for a in root.iter('mAction')if'mName'in a.attrib]
        if actions!=row['actions'if args.children else'born_actions']:raise ValueError('Original NPC parsed BornEvent mismatch')
        for action in actions:
            values={p['mName']:p['mValue']for p in action['params']}
            if action['name']=='AddBuff':buffs.add(int(values['sBuffID']))
            elif action['name']=='CastSkill':skills.add(int(values['sSkillID']))
            else:raise ValueError('Unexpected original panda BornEvent operation')
    if args.children:
        parent=HERE/'static/mall/fashion_resources/c62a418f21b64bfc8f1b2cf24847d83c_pendant_birth_resources.json'
        data=json.loads(parent.read_bytes());paths.append(parent)
        row=next(r for r in data['conditions']['skills']['rows']if r['id']==20200830)
        linked={int(o['arguments'][1]['value'])for f in row['functions']['LogicFunc']['frames']for o in f['operations']if o['operation_name']=='RespawnMonsterByTarget'}
        if not data['capture_complete']or linked!=expected:raise ValueError('Original panda child template dependencies changed')
        skills.add(row['id'])
    request=dict(skill_ids=sorted(skills),exact_buff_ids=sorted(buffs),source=dict(path=str(source_path.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()))
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    namespace=dict(original.BoundedRead.__call__.__globals__,MAX_BYTES=16*1024*1024,MAX_SECONDS=30)
    init=types.FunctionType(original.BoundedRead.__init__.__code__,namespace);init.__kwdefaults__=original.BoundedRead.__init__.__kwdefaults__
    bounded=type('PendantBornRead',(),{'__init__':init,'__call__':types.FunctionType(original.BoundedRead.__call__.__code__,namespace)})
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,source_hashes=sources,
        capture=capture,BoundedRead=bounded,MAX_BYTES=16*1024*1024,MAX_SECONDS=30))
    result=runner(args.session);path=HERE/'static/mall/fashion_resources'/(args.session+('_pendant_child_birth_resources.json'if args.children else'_pendant_birth_resources.json'))
    with path.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(path)


if __name__=='__main__':main()
