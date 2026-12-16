"""固定旧限时模板与同名原衣柜候选的模型/条件/说明采证；不授予收藏。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as guard
import read_timed_equipment_resources as equipment

HERE=Path(__file__).resolve().parent
SCOPE=HERE/'static/items/timed_fashion_alias_candidates_20261112.json'
FASHION=HERE/'static/mall/fashion_resources/fashion_catalog.json'

def capture(read,base,proof,exe_hash,request):
    result=equipment.capture(read,base,proof,exe_hash,request)
    def q(address):return struct.unpack('<Q',read(address,8))[0]
    def vector(raw,offset):
        begin,end,capacity=struct.unpack_from('<QQQ',raw,offset);size=end-begin
        if size<0 or size%4 or size>4096 or not 0<=begin<=end<=capacity:raise ValueError('Original fashion comparison vector bounds')
        if not size:return []
        value=read(begin,size)
        if read(begin,size)!=value:raise ValueError('Original fashion comparison vector changed')
        return list(struct.unpack('<'+'i'*(size//4),value))
    def string(pointer):
        if not pointer:return ''
        if pointer<0x10000:raise ValueError('Original fashion comparison string pointer')
        value=b''
        for offset in range(0,4096,32):
            block=read(pointer+offset,32);end=block.find(b'\0')
            value+=block if end<0 else block[:end]
            if end>=0:break
        else:raise ValueError('Original fashion comparison string length')
        if read(pointer,len(value)+1)!=value+b'\0':raise ValueError('Original fashion comparison string changed')
        return value.decode('utf-8')
    world=q(base+0x6ae5058);table=q(world+0x298);head=read(table+0x78,24)
    begin,end,capacity=struct.unpack('<QQQ',head)
    if not 0<begin<=end<=capacity or(end-begin)%0x6e8 or(end-begin)//0x6e8>100000:raise ValueError('Original fashion comparison table bounds')
    extra={}
    for address in range(begin,end,0x6e8):
        tid=str(struct.unpack('<I',read(address,4))[0])
        if tid not in result['items']:continue
        raw=bytes.fromhex(result['items'][tid]['raw_hex'])
        extra[tid]=dict(categories=vector(raw,0x1a0),spells=vector(raw,0x440),decorators=vector(raw,0x428),
            properties=[struct.unpack_from('<i',raw,o)[0]for o in(0x3c8,0x3d4,0x3e0)],
            conditions=[struct.unpack_from('<ii',raw,o)for o in(0x3cc,0x3d8)],
            strings={name:string(struct.unpack_from('<Q',raw,offset)[0])for name,offset in
                (('explain',0x4d0),('background',0x4d8),('special_explain',0x510))})
        if read(address,len(raw))!=raw:raise ValueError('Original fashion comparison row changed')
    if read(table+0x78,24)!=head or q(world+0x298)!=table or set(extra)!=set(result['items']):raise ValueError('Original fashion comparison scope changed')
    result['equivalence_fields']=extra
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    candidates=json.loads(SCOPE.read_bytes())['items'];fashion=json.loads(FASHION.read_bytes())
    if len(candidates)!=197 or any(len(r['candidates'])!=1 for r in candidates.values()):raise ValueError('Original 197 name-candidate scope changed')
    wanted={int(k)for k in candidates}|{r['candidates'][0]['item_id']for r in candidates.values()}|{8109958}
    if not 197<len(wanted)<=400:raise ValueError('Original timed/canonical comparison bounds')
    for row in candidates.values():
        c=row['candidates'][0]
        if fashion['by_item'].get(str(c['item_id']))!=c['fashion_ids']:raise ValueError('Original wardrobe candidate changed')
    request=dict(item_ids=sorted(wanted));paths=[Path(__file__),Path(guard.__file__),Path(equipment.__file__),SCOPE,FASHION,equipment.CATALOG]
    namespace=dict(guard.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    out=HERE/'static/items'/(args.session+'_timed_fashion_equivalence.json')
    if out.exists():raise FileExistsError('Owned fashion comparison already exists')
    result=types.FunctionType(guard.run.__code__,namespace)(args.session);result['schema']='owned-timed-fashion-equivalence-v1'
    with out.open('x',encoding='utf-8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(read_only=result['read_only'],stable=result['stable'],items=len(result['items']),bytes=result['bytes_read']),ensure_ascii=False))
