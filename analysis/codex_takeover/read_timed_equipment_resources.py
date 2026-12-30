"""只读已定位197种限时装备的原部位、条件、模型和完整行。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
SCOPE=HERE/'static/mall/timed_direct_quote_diagnostic_20261112.json'
CATALOG=HERE/'static/mall/item_catalog.json'


def capture(read,base,proof,exe_hash,request):
    def u64(address):return struct.unpack('<Q',read(address,8))[0]
    def vector(address):
        head=read(address,24);a,b,c=struct.unpack('<QQQ',head)
        if not 0<=a<=b<=c or(b-a)%4 or b-a>4096 or b>a and a<0x10000:raise ValueError('Original equipment integer vector bounds')
        raw=read(a,b-a)if b>a else b''
        if read(address,24)!=head or raw and read(a,b-a)!=raw:raise ValueError('Original equipment integer vector changed')
        return list(struct.unpack('<'+'i'*((b-a)//4),raw))
    def text(address):
        pointer=u64(address)
        if not pointer:return ''
        if pointer<0x10000:raise ValueError('Original equipment string pointer')
        value=b''
        for offset in range(0,4096,32):
            chunk=read(pointer+offset,32);end=chunk.find(b'\0')
            value+=chunk if end<0 else chunk[:end]
            if end>=0:break
        else:raise ValueError('Original equipment string length')
        if u64(address)!=pointer or read(pointer,len(value)+1)!=value+b'\0':raise ValueError('Original equipment string changed')
        return value.decode('utf-8')
    slot=base+0x6ee5058-0x400000;world=u64(slot);table=u64(world+0x298)
    header=read(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',header)
    if not 0<begin<=end<=capacity or(end-begin)%0x6e8 or(end-begin)//0x6e8>100000:raise ValueError('Original EquipmentTable bounds')
    wanted=set(request['item_ids']);rows={}
    for address in range(begin,end,0x6e8):
        tid=struct.unpack('<I',read(address,4))[0]
        if tid not in wanted:continue
        raw=read(address,0x6e8)
        if str(tid)in rows:raise ValueError('Duplicate original timed equipment')
        row=dict(id=tid,raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
        for name,offset in(('min_level',0x18),('max_level',0x1c),('binding',0x98),('preprocess',0xd0),
            ('extra_effect_type',0xf8),('expire_type',0x1bc),('expire_duration',0x1c0),('count_limit_id',0x1e0),
            ('expire_type2',0x1ec),('expire_duration2',0x1f0),('ext_param_type',0x284),('type_param',0x288),
            ('equip_career',0x2cc),('durable_type',0x2e8),('durability',0x2ec),('property1',0x3c8),
            ('property2',0x3d4),('property3',0x3e0),('set_id',0x4f4),('equip_type',0x548),('equip_ext_type',0x678),('fy_replace_id',0x680)):
            row[name]=struct.unpack_from('<i',raw,offset)[0]
        row['outside_avatar']=raw[0x2c8]
        row['vectors']={name:vector(address+offset)for name,offset in(('martial_art_demand',0x20),('job_demand',0x38),
            ('sex_demand',0x50),('position_places',0x290),('positions',0x2a8),('equip_careers',0x2d0),('condition_types',0x618))}
        row['strings']={name:text(address+offset)for name,offset in(('name',8),('use_condition',0xc0),
            ('use_condition_fail_tip',0xc8),('avatar_b',0x480),('avatar_c',0x488),('avatar_d',0x490),('avatar_z',0x498))}
        if read(address,0x6e8)!=raw:raise ValueError('Original timed equipment row changed')
        rows[str(tid)]=row
    if u64(slot)!=world or u64(world+0x298)!=table or read(table+0x78,24)!=header:raise ValueError('Original EquipmentTable changed')
    return dict(conditions=dict(capture_complete=True),stable=True,items=rows,missing_items=sorted(wanted-set(map(int,rows))),request=request)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    scope=json.loads(SCOPE.read_bytes());items=json.loads(CATALOG.read_bytes())['items']
    wanted=sorted({i['id']for p in scope['products']for i in p['items']if items[str(i['id'])]['kind']=='equipment'})
    if len(wanted)!=197:raise ValueError('Timed equipment scope changed')
    request=dict(item_ids=wanted);paths=[Path(__file__),Path(original.__file__),SCOPE,CATALOG,
        HERE/'static/mall/fashion_resources/item_fields.json',HERE/'static/equipment/read_equipment_catalog.js']
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    out=HERE/'static/items'/(args.session+'_timed_equipment_resources.json')
    if out.exists():raise FileExistsError('Original timed equipment capture already exists')
    result=types.FunctionType(original.run.__code__,namespace)(args.session);result['schema']='owned-timed-equipment-resources-v1'
    with out.open('x',encoding='utf-8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(read_only=result['read_only'],stable=result['stable'],items=len(result['items']),missing=result['missing_items'],bytes=result['bytes_read']),ensure_ascii=False))
