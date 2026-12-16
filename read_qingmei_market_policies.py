"""只读原青梅令商店29个货架的普通/装备物品策略，不调用游戏或写入角色。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
MARKET=HERE/'static/market/market_catalog.json'


def capture(read,base,proof,exe_hash,request):
    def u64(address):return struct.unpack('<Q',read(address,8))[0]
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);wanted=set(request['item_ids']);rows={}
    for offset,kind in((0x230,'normal'),(0x298,'equipment')):
        table=u64(world+offset);header=read(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',header)
        if not 0<begin<=end<=capacity or(end-begin)%0x6e8 or(end-begin)//0x6e8>100000:
            raise ValueError('Original Qingmei item table bounds')
        for address in range(begin,end,0x6e8):
            tid=struct.unpack('<I',read(address,4))[0]
            if tid not in wanted:continue
            raw=read(address,0x6e8)
            if str(tid)in rows:raise ValueError('Duplicate original Qingmei item')
            row=dict(id=tid,kind=kind,raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
            for name,field in(('binding',0x98),('expire_type',0x1bc),('expire_duration',0x1c0),
                               ('count_limit_id',0x1e0),('expire_type2',0x1ec),('expire_duration2',0x1f0)):
                row[name]=struct.unpack_from('<i',raw,field)[0]
            for name,field in(('expire_cron_bytes',0x1c8),('expire_cron2_bytes',0x1f8)):
                a,b,c=struct.unpack_from('<QQQ',raw,field)
                if not a<=b<=c or c-a>65536:raise ValueError('Original Qingmei expiry vector bounds')
                row[name]=b-a
            if read(address,0x6e8)!=raw:raise ValueError('Original Qingmei item changed')
            rows[str(tid)]=row
        if u64(world+offset)!=table or read(table+0x78,24)!=header:raise ValueError('Original Qingmei table changed')
    if u64(world_slot)!=world:raise ValueError('Original table world changed')
    return dict(conditions=dict(capture_complete=True),item_policies=rows,
                missing_items=sorted(wanted-set(map(int,rows))),stable=True,request=request)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    market=json.loads(MARKET.read_bytes());shop=market['shops']['6001']
    if shop['attributes']['dwShopIDName']!='SHOP_Exchange_QingMeiLing'or len(shop['shelf_ids'])!=29:
        raise ValueError('Original Qingmei shop scope changed')
    request=dict(shop_id=6001,shelf_ids=shop['shelf_ids'],item_ids=sorted({market['shelves'][str(s)]['item_id']for s in shop['shelf_ids']}))
    paths=[Path(__file__),Path(original.__file__),MARKET]
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    out=HERE/'static/mall'/(args.session+'_qingmei_market_item_policies.json')
    if out.exists():raise FileExistsError('Original Qingmei capture already exists')
    result=types.FunctionType(original.run.__code__,namespace)(args.session)
    result['schema']='owned-qingmei-market-item-policies-v1'
    with out.open('x',encoding='utf-8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(read_only=result['read_only'],stable=result['stable'],items=len(result['item_policies']),
        missing=result['missing_items'],bytes=result['bytes_read'],path=str(out)),ensure_ascii=False))
