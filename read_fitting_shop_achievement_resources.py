"""只读七个神池兑换门槛成就原定义，不读取角色完成状态。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
OUT=HERE/'static/fitting_lottery'
IDS=(37573,37816,37907,38030,38122,38253,38331)

def capture(read,base,proof,exe_hash,request):
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    def qstring(raw,offset):
        data=raw[offset:offset+16];tag=data[15]
        n=struct.unpack_from('<I',data,8)[0]if tag&128 else 15-tag
        if not 0<=n<=8192:raise ValueError('Original achievement text bounds')
        return (read(struct.unpack_from('<Q',data)[0],n)if tag&128 else data[:n]).decode('utf8')
    slot=base+0x6ee5058-0x400000;world=u64(slot);manager=u64(world+0x7b0)
    header=read(manager+0xe0,0x20);root=struct.unpack_from('<Q',header,0x10)[0];rows={}
    for tid in IDS:
        node=root;seen=set()
        for step in range(64):
            if node==0:raise ValueError('Required original shop achievement missing')
            if node in seen:raise ValueError('Original achievement tree cycle')
            seen.add(node);raw=read(node,0x30);key=struct.unpack_from('<i',raw,0x20)[0]
            if key==tid:
                pointer=struct.unpack_from('<Q',raw,0x28)[0];row=read(pointer,0xa0)
                if struct.unpack_from('<I',row)[0]!=tid:raise ValueError('Original achievement row identity')
                rows[str(tid)]=dict(id=tid,name=qstring(row,8),description=qstring(row,0x18),
                    achievement_type=struct.unpack_from('<i',row,0x3c)[0],
                    points=struct.unpack_from('<H',row,0x9a)[0],score=struct.unpack_from('<i',row,0x9c)[0],
                    source_pointer=hex(pointer),tree_steps=step+1,raw_prefix_hex=row.hex())
                break
            # 1FB1A50/7F5260: key<wanted goesnode+0, else goesnode+8.
            node=struct.unpack_from('<Q',raw,0 if key<tid else 8)[0]
        else:raise ValueError('Original achievement lookup depth bound')
    if u64(slot)!=world or u64(world+0x7b0)!=manager or read(manager+0xe0,0x20)!=header:
        raise ValueError('Original achievement definition source changed')
    return dict(conditions=dict(capture_complete=True),definitions=rows,requested_ids=list(IDS),stable=True,
        actor_achievement_state_read=False)

def run(token):
    paths=(Path(__file__),OUT/'shop_achievement_definition_metadata.txt',OUT/'shop_achievement_definition_lookup.txt',
           OUT/'shop_achievement_tree_compare_inner.txt')
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:{},capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace,'read_owned_shop_achievement_definitions',original.run.__defaults__)(token)
    result['schema']='owned-fitting-shop-achievement-definitions-v1';return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    original.validate_session(args.session);result=run(args.session)
    out=OUT/('shop_achievements_'+args.session+'.json')
    with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(out)
