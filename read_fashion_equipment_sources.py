"""只读核对当前问题外装及原宜裳子技能指定外装的装备效果来源。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
CATALOG=HERE/'static/mall/fashion_resources/fashion_catalog.json'
ITEMS=(8103159,8103263,8103293)


def capture(rd,base,proof,exe_hash,request):
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=q(base+0x6ae5058);table=q(world+0x298)
    header=rd(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',header)
    if not begin or end<begin or capacity<end or(end-begin)%0x6e8 or end-begin>100000*0x6e8:
        raise ValueError('Original EquipmentTable vector bounds')
    rows={}
    for pointer in range(begin,end,0x6e8):
        tid=struct.unpack('<I',rd(pointer,4))[0]
        if tid not in request['item_ids']:continue
        raw=rd(pointer,0x6e8);row=dict(id=tid,definition=hex(pointer),raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
        for name,offset in(('positions',0x2a8),('decorators',0x428),('spells',0x440),
                ('condition_spells',0x600),('condition_types',0x618),('condition_params',0x630)):
            b,e,c=struct.unpack_from('<QQQ',raw,offset)
            if e<b or c<e or(e-b)%4 or e-b>4096:raise ValueError('Original fashion equipment effect vector bounds')
            row[name]=list(struct.unpack('<'+'i'*((e-b)//4),rd(b,e-b)))if e>b else[]
        if rd(pointer,0x6e8)!=raw:raise ValueError('Original fashion equipment definition changed')
        rows[tid]=row
    if rd(table+0x78,24)!=header:raise ValueError('Original equipment table changed')
    if set(rows)!=set(request['item_ids']):raise ValueError('Missing exact original fashion equipment source')
    return dict(conditions=dict(rows=list(rows.values()),capture_complete=True))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--decos',action='store_true')
    parser.add_argument('--entry-decos',action='store_true');args=parser.parse_args()
    raw=CATALOG.read_bytes();known={r['item_id']for r in json.loads(raw)['fashions'].values()}
    if not set(ITEMS)<=known:raise ValueError('Original fashion equipment references changed')
    request=dict(item_ids=list(ITEMS),source=dict(path=str(CATALOG.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()))
    paths=[Path(__file__),CATALOG,HERE/'read_entry_buff_conditions.py']
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    bounds=dict(original.BoundedRead.__call__.__globals__,MAX_BYTES=16*1024*1024,MAX_SECONDS=60)
    init=types.FunctionType(original.BoundedRead.__init__.__code__,bounds);init.__kwdefaults__=original.BoundedRead.__init__.__kwdefaults__
    bounded=type('FashionEquipmentRead',(),{'__init__':init,'__call__':types.FunctionType(original.BoundedRead.__call__.__code__,bounds)})
    def decorator_capture(rd,base,proof,exe_hash,request):
        from static.shenbing import advanced_effect_reader as decos
        ids=tuple(sorted({r['spell_id']for r in json.loads(CATALOG.read_bytes())['fashions'].values()
            if r['item_id']in request['item_ids']and r['spell_id']}))
        if args.entry_decos:
            q=lambda p:struct.unpack('<Q',rd(p,8))[0]
            world=q(base+0x6ae5058);table=q(world+0x198)
            header=rd(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',header)
            if not begin or end<begin or capacity<end or(end-begin)%0x158 or end-begin>200000*0x158:
                raise ValueError('Original skill decorator vector bounds')
            selected=[]
            for p in range(begin,end,0x158):
                if struct.unpack('<i',rd(p+0x44,4))[0]!=0:continue
                b,e,c=struct.unpack('<QQQ',rd(p+0x48,24))
                if e<b or c<e or(e-b)%16 or e-b>16384:raise ValueError('Original decorator group string bounds')
                for at in range(b,e,16):
                    text=rd(at,16);size=struct.unpack_from('<I',text,8)[0]if text[15]&128 else 15-text[15]
                    if not 0<=size<=512:raise ValueError('Original decorator target string bounds')
                    value=rd(struct.unpack_from('<Q',text)[0],size)if text[15]&128 else text[:size]
                    if value==b'20200841':selected.append(struct.unpack('<I',rd(p,4))[0]);break
            if rd(table+0x78,24)!=header:raise ValueError('Original decorator table changed')
            ids=tuple(selected)
        reader=types.FunctionType(decos.read_advanced_decos.__code__,dict(decos.read_advanced_decos.__globals__,IDS=ids))
        reader.__kwdefaults__=decos.read_advanced_decos.__kwdefaults__
        data=reader(rd,base)
        return dict(conditions=dict(decorators=data,capture_complete=data['stable']and not data['expression_errors']))
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,
        source_hashes=sources,capture=decorator_capture if args.decos or args.entry_decos else capture,BoundedRead=bounded,MAX_BYTES=16*1024*1024,MAX_SECONDS=60))
    result=runner(args.session)
    suffix='_entry_decorators.json'if args.entry_decos else'_fashion_deco_candidates.json'if args.decos else'_equipment_sources.json'
    path=HERE/'static/mall/fashion_resources'/(args.session+suffix)
    with path.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(path)


if __name__=='__main__':main()
