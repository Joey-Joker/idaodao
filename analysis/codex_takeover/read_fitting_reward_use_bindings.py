"""只读七期神池纯AddGoods礼包93件目标装备的绑定、时效及扩展原配置。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
OUT=HERE/'static/fitting_lottery'

def capture(read,base,proof,exe_hash,request):
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);table=u64(world+0x298)
    head=read(table+0x78,24);begin,end,capacity=struct.unpack('<QQQ',head)
    if begin==0 or end<begin or capacity<end or (end-begin)%0x6e8 or (end-begin)//0x6e8>100000:
        raise ValueError('Original EquipmentTable vector bounds')
    wanted=set(request['equipment_target_ids']);rows={}
    for pointer in range(begin,end,0x6e8):
        tid=struct.unpack('<I',read(pointer,4))[0]
        if tid not in wanted:continue
        raw=read(pointer,0x6e8)
        if str(tid)in rows:raise ValueError('Duplicate requested original equipment')
        row=dict(id=tid,kind='equipment',source_table=0x298,definition=hex(pointer),
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
        for name,offset in (('binding',0x98),('extra_effect_type',0xf8),('extra_effect_param',0xfc),
            ('expire_type',0x1bc),('expire_duration',0x1c0),('count_limit_id',0x1e0),
            ('expire_type2',0x1ec),('expire_duration2',0x1f0),('ext_param_type',0x284),('type_param',0x288),
            ('durability_type',0x2e8),('durability',0x2ec),('trade_limit_time',0x6e0)):
            row[name]=struct.unpack_from('<i',raw,offset)[0]
        for name,offset in (('expire_cron',0x1c8),('expire_cron2',0x1f8)):
            b,e,c=struct.unpack_from('<QQQ',raw,offset)
            if e<b or c<e or c-b>65536:raise ValueError('Original equipment expiry vector bounds')
            row[name+'_bytes']=e-b
            row[name+'_raw_hex']=read(b,e-b).hex()if e>b else''
        row['mail_begin_expire']=raw[0x1e8];row['mail_begin_expire2']=raw[0x214]
        if read(pointer,0x6e8)!=raw:raise ValueError('Original equipment definition changed')
        rows[str(tid)]=row
    if u64(world_slot)!=world or u64(world+0x298)!=table or read(table+0x78,24)!=head:
        raise ValueError('Original equipment table changed')
    return dict(conditions=dict(capture_complete=True),rows=rows,
        missing=sorted(wanted-{int(k)for k in rows}),stable=True,table_stride=0x6e8,binding_offset=0x98)

def run(token,scope='draw'):
    request_path=OUT/('reward_use_request.json'if scope=='draw'else'reward_use_shop_request.json')
    request=json.loads(request_path.read_text(encoding='utf8'))
    if request['schema']!='tianya-fitting-reward-use-binding-request-v1' or len(request['equipment_target_ids'])!=(93 if scope=='draw'else 35):
        raise ValueError('Exact original reward binding read scope required')
    for source in request['sources']:
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('Original seven-season reward source changed')
    paths=(Path(__file__),request_path,HERE/'static/mall/fashion_resources/item_fields.json',OUT/'gift_binding_reflection.txt',
           OUT/'gift_common_item_metadata.txt',HERE/'read_select_bag_resources.py')
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace,'read_owned_fitting_reward_bindings',original.run.__defaults__)(token)
    result.update(schema='owned-fitting-reward-use-bindings-v1',request=request)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    parser.add_argument('--scope',choices=('draw','shop'),default='draw');args=parser.parse_args()
    original.validate_session(args.session);result=run(args.session,args.scope)
    prefix='reward_use_'if args.scope=='draw'else'reward_use_shop_'
    dest=OUT/(prefix+args.session+'_rows.json')
    with dest.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    doc=dict(schema='tianya-fitting-reward-use-bindings-v1',read_only=True,source_capture=dest.name,
        source_capture_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
        session=args.session,exe_sha256=result['exe_sha256'],sources=result['sources'],
        bindings={key:row['binding']for key,row in result['rows'].items()},item_policies=result['rows'],
        source_boxes=result['request']['source_boxes'],missing=result['missing'],
        boundary='Seven-season original pure AddGoods reward boxes only; no runtime service changes or automatic rule enabling.')
    with (OUT/(prefix+'bindings.json')).open('x',encoding='utf8')as stream:json.dump(doc,stream,ensure_ascii=False,indent=2)
    print(dest)
    print('Targets',len(doc['bindings']),'missing',len(doc['missing']))
