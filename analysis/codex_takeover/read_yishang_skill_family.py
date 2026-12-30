"""按已知原宜裳行为引用枚举关联技能；只读，不赋予发现项权限。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/fashion_resources/ecf7116d434d4b1eb65593a35afe7236_books_skills.json'


def capture(rd,base,proof,exe_hash,request):
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=q(base+0x6ae5058);manager=q(world+0x190)
    header=rd(manager+0x98,16);buckets,count=struct.unpack_from('<QI',header)
    if not buckets or not 1<=count<=1000000:raise ValueError('Original SkillData hash bounds')
    heads=rd(buckets,count*8);seen=set();selected={}
    for head, in struct.iter_unpack('<Q',heads):
        node=head
        while node:
            if node in seen or len(seen)>=300000:raise ValueError('Original SkillData cycle/node bound')
            seen.add(node);sid,pointer,nxt=struct.unpack('<I4xQQ',rd(node,24))
            behavior=struct.unpack('<I',rd(pointer+0x1a0,4))[0]
            if behavior in request['behavior_ids']:selected[sid]=dict(definition=hex(pointer),behavior=behavior)
            node=nxt
    if rd(manager+0x98,16)!=header or rd(buckets,count*8)!=heads:raise ValueError('Original SkillData hash changed')
    from static.shenbing import active_resource_reader as skills
    req=dict(skill_ids=sorted(selected),source=request['source'])
    reader=types.FunctionType(skills.read_active_resources.__code__,dict(skills.read_active_resources.__globals__,
        load_request=lambda:req,MAX_BYTES=32*1024*1024,MAX_ROWS=2048))
    reader.__kwdefaults__=dict(skills.read_active_resources.__kwdefaults__,max_seconds=20.)
    data=reader(rd,base)
    from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
    cooldowns=read_skill_cd_bindings(rd,base,sorted(selected))
    return dict(conditions=dict(skills=data,cooldowns=cooldowns,selected=selected,scanned=len(seen),
        capture_complete=data['capture_complete']))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    raw=SOURCE.read_bytes();rows={r['id']:r for r in json.loads(raw)['conditions']['skills']['rows']}
    # 这些是已捕获主动作/通用子动作的真实behaviorID，不使用相邻ID范围。
    request=dict(behavior_ids=sorted({rows[s]['behaviorID']for s in(20200842,)}|{20200841}),
        source=dict(path=str(SOURCE.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()))
    paths=[Path(__file__),SOURCE,HERE/'static/shenbing/active_resource_reader.py']
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    bounds=dict(original.BoundedRead.__call__.__globals__,MAX_BYTES=64*1024*1024,MAX_SECONDS=60)
    init=types.FunctionType(original.BoundedRead.__init__.__code__,bounds);init.__kwdefaults__=original.BoundedRead.__init__.__kwdefaults__
    bounded=type('YishangFamilyRead',(),{'__init__':init,'__call__':types.FunctionType(original.BoundedRead.__call__.__code__,bounds)})
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,
        source_hashes=sources,capture=capture,BoundedRead=bounded,MAX_BYTES=64*1024*1024,MAX_SECONDS=60))
    result=runner(args.session);path=HERE/'static/mall/fashion_resources'/(args.session+'_yishang_family.json')
    with path.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(path)


if __name__=='__main__':main()
