"""只读琅纹商店固定货架或周限购自选盒奖励链的原物品策略。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
MARKET=HERE/'static/market/market_catalog.json'


def capture(read,base,proof,exe_hash,request):
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);table=u64(world+0x230)
    head=read(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',head)
    if not 0<begin<=end<=capacity or(end-begin)%0x6e8 or(end-begin)//0x6e8>100000:
        raise ValueError('NormalItem original table bounds')
    wanted=set(request['item_ids']);rows={}
    for address in range(begin,end,0x6e8):
        tid=struct.unpack('<I',read(address,4))[0]
        if tid not in wanted:continue
        raw=read(address,0x6e8);row=dict(id=tid,kind='normal',raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
        for name,off in(('binding',0x98),('expire_type',0x1bc),('expire_duration',0x1c0),('count_limit_id',0x1e0),
                         ('expire_type2',0x1ec),('expire_duration2',0x1f0)):
            row[name]=struct.unpack_from('<i',raw,off)[0]
        for name,off in(('expire_cron_bytes',0x1c8),('expire_cron2_bytes',0x1f8)):
            a,b,c=struct.unpack_from('<QQQ',raw,off)
            if not a<=b<=c or c-a>65536:raise ValueError('Original item expiry vector bounds')
            row[name]=b-a
        if str(tid)in rows or read(address,0x6e8)!=raw:raise ValueError('Original item duplicate or changed')
        rows[str(tid)]=row
    if u64(world_slot)!=world or u64(world+0x230)!=table or read(table+0x78,24)!=head:
        raise ValueError('Original NormalItem table changed')
    return dict(conditions=dict(capture_complete=True),item_policies=rows,missing_items=sorted(wanted-set(map(int,rows))),
        stable=True,request=request)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    parser.add_argument('--scope',choices=('normal','weekly'),default='normal');args=parser.parse_args()
    market=json.loads(MARKET.read_bytes());shelves=list(range(11068,11086))if args.scope=='normal'else[11067,11095]
    if not set(shelves)<=set(market['shops']['4226']['shelf_ids']):raise ValueError('Original18 shelf scope changed')
    item_ids={market['shelves'][str(k)]['item_id']for k in shelves};paths=[Path(__file__),MARKET,Path(original.__file__)]
    if args.scope=='weekly':
        selects=HERE/'static/gifts/select_gift_catalog.json';paths.append(selects)
        selected=json.loads(selects.read_bytes())['items']
        item_ids.update(g['template_id']for tid in list(item_ids)for c in selected[str(tid)]['choices']for g in c['grants'])
    request=dict(shop_id=4226,shelf_ids=shelves,item_ids=sorted(item_ids))
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,source_hashes=lambda request:
        {str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace)(args.session)
    result['schema']='owned-langwen-exchange-item-policies-v1'
    dest=HERE/('static/mall/langwen_exchange_item_policies_20261111.json'if args.scope=='normal'else'static/mall/langwen_weekly_item_policies_20261111.json')
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('read_only',result['read_only'],'items',len(result['item_policies']),'missing',result['missing_items'])
