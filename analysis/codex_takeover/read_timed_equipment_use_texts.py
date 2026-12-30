"""只读197种已定位限时装备的原使用说明，沿用4MiB/10秒归属保护。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as guard
import read_timed_equipment_resources as equipment

HERE=Path(__file__).resolve().parent
FIELDS={'szTIPS2D':0x460,'szTypeTips':0x4e0,'szHowToUse':0x538}

def capture(read,base,proof,exe_hash,request):
    result=equipment.capture(read,base,proof,exe_hash,request)
    def u64(address):return struct.unpack('<Q',read(address,8))[0]
    def string(pointer):
        if not pointer:return ''
        if pointer<0x10000:raise ValueError('Original use text pointer')
        value=b''
        for offset in range(0,4096,32):
            chunk=read(pointer+offset,32);end=chunk.find(b'\0')
            value+=chunk if end<0 else chunk[:end]
            if end>=0:break
        else:raise ValueError('Original use text length')
        if read(pointer,len(value)+1)!=value+b'\0':raise ValueError('Original use text changed')
        return value.decode('utf-8')
    world=u64(base+0x6ee5058-0x400000);table=u64(world+0x298)
    head=read(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',head)
    if not 0<begin<=end<=capacity or(end-begin)%0x6e8 or(end-begin)//0x6e8>100000:raise ValueError('Original table bounds')
    texts={}
    for address in range(begin,end,0x6e8):
        tid=str(struct.unpack('<I',read(address,4))[0])
        if tid not in result['items']:continue
        raw=bytes.fromhex(result['items'][tid]['raw_hex'])
        if read(address,len(raw))!=raw:raise ValueError('Original equipment changed before use text read')
        texts[tid]={name:string(struct.unpack_from('<Q',raw,offset)[0])for name,offset in FIELDS.items()}
        if read(address,len(raw))!=raw:raise ValueError('Original equipment changed after use text read')
    if read(table+0x78,24)!=head or set(texts)!=set(result['items']):raise ValueError('Original use text scope changed')
    result['use_texts']=texts
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    scope=json.loads(equipment.SCOPE.read_bytes());catalog=json.loads(equipment.CATALOG.read_bytes())['items']
    wanted=sorted({i['id']for p in scope['products']for i in p['items']if catalog[str(i['id'])]['kind']=='equipment'})
    if len(wanted)!=197:raise ValueError('Original 197-item scope changed')
    metadata=HERE/'static/mall/fashion_resources/item_fields.json'
    fields=json.loads(metadata.read_bytes())
    for name,offset in FIELDS.items():
        if not any(f['name']==name and f['offset']==offset for f in fields):raise ValueError('Original use text field mapping')
    request=dict(item_ids=wanted)
    paths=[Path(__file__),Path(guard.__file__),Path(equipment.__file__),equipment.SCOPE,equipment.CATALOG,metadata]
    namespace=dict(guard.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    out=HERE/'static/items'/(args.session+'_timed_equipment_use_texts.json')
    if out.exists():raise FileExistsError('Original use text capture already exists')
    result=types.FunctionType(guard.run.__code__,namespace)(args.session);result['schema']='owned-timed-equipment-use-texts-v1'
    with out.open('x',encoding='utf-8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(read_only=result['read_only'],stable=result['stable'],items=len(result['use_texts']),bytes=result['bytes_read']),ensure_ascii=False))
