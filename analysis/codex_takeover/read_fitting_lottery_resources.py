"""只读指定离线会话的原始神池活动、奖池及权重，不调用客户端函数。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
OUT=HERE/'static/fitting_lottery'

def capture(read,base,proof,exe_hash,request):
    if exe_hash!='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063':raise ValueError('Original executable identity')
    stable=[]
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    def table(global_va,stride,cap):
        slot=base+global_va-0x400000
        shared=u64(slot);obj=u64(shared)
        head=read(obj+0x78,24);begin,end,capacity=struct.unpack('<QQQ',head)
        if end<begin or capacity<end or (end-begin)%stride or capacity-begin>cap*stride*8:raise ValueError('Original table vector bounds')
        count=(end-begin)//stride
        if count>cap:raise ValueError('Original table count bounds')
        stable.append((slot,shared,obj,head))
        return begin,count
    def ints(raw,offset):
        begin,end,capacity=struct.unpack_from('<QQQ',raw,offset)
        if end<begin or capacity<end or (end-begin)%4 or capacity-begin>16384:raise ValueError('Original int vector bounds')
        return list(struct.unpack('<'+str((end-begin)//4)+'i',read(begin,end-begin))) if end>begin else []
    def qstring(raw,offset):
        data=raw[offset:offset+16];tag=data[15]
        length=struct.unpack_from('<I',data,8)[0] if tag&128 else 15-tag
        if not 0<=length<=8192:raise ValueError('Original QString size')
        return (read(struct.unpack_from('<Q',data)[0],length) if tag&128 else data[:length]).decode('utf8')
    begin,count=table(0x71666c8,0x1e8,256);lucky={}
    for i in range(count):
        raw=read(begin+i*0x1e8,0x1e8)
        row={name:struct.unpack_from('<i',raw,off)[0] for name,off in
             (('nId',0),('nOneSSRId',0x38),('nTenSSRId',0x3c),('nAnySSRId',0x40),('nExchangeShopId',0x98),
              ('nPrimaryFragmenItemId',0x9c),('nSecondaryFragmentItemId',0xa0),('eLuckyDrawType',0x1c8),
              ('nSeasonId',0x1d0),('eScoreType',0x1dc),('nLevelLimit',0x1e0))}
        row['string_fields_hex']={name:raw[off:off+16].hex() for name,off in (('sName',8),('sStartTime',0x18),('sEndTime',0x28))}
        row.update({name:qstring(raw,off) for name,off in (('sName',8),('sStartTime',0x18),('sEndTime',0x28))})
        row.update({name:ints(raw,off) for name,off in (('nMilestoneCountArray',0x68),('nMilestoneRewardArray',0x80))})
        row.update(bNormal=bool(raw[0x1cc]),bResultBinding=bool(raw[0x1d8]))
        lucky[str(row['nId'])]=row
    wanted=set(json.loads((OUT/'static_catalog.json').read_text(encoding='utf8'))['groups'])
    begin,count=table(0x71666b8,0x68,4096);groups={}
    for i in range(count):
        raw=read(begin+i*0x68,0x68);tid=struct.unpack_from('<i',raw)[0]
        if str(tid)not in wanted:continue
        row={name:struct.unpack_from('<i',raw,off)[0] for name,off in
             (('nId',0),('eOutputType',4),('eQuality',8),('nWeight',12),('nPriority',16),('nCondition',20),('nRewardId',24),
              ('eNoticeQuality',60),('nWeightAdjustCondtion',80),('nAdjustWeight',84),('iLimitNum',92),('nAchvId',96))}
        row.update({name:bool(raw[off]) for name,off in (('bNoPutBack',56),('bRare',57),('bShowOwned',58),('bBC',59),('bSpecialItem',88))})
        row['nOutputGroupArray']=ints(raw,32);groups[str(tid)]=row
    begin,count=table(0x71666a8,0x128,256);configs={}
    for i in range(count):
        raw=read(begin+i*0x128,0x128);tid=struct.unpack_from('<i',raw)[0]
        if str(tid)not in json.loads((OUT/'static_catalog.json').read_text(encoding='utf8'))['configs']:continue
        fields=json.loads((OUT/'cfg_row_fields.json').read_text())['fields'];row={}
        for field in fields:
            name=field['name'];off=field['offset']
            if name.startswith('s'):continue
            row[name]=ints(raw,off) if name.endswith('Array') else struct.unpack_from('<i',raw,off)[0]
        row['raw_hex']=raw.hex();configs[str(tid)]=row
    reward_ids={r['nRewardId'] for r in groups.values()}
    reward_ids.update(v for r in lucky.values() if str(r['nOneSSRId'])in configs for v in r['nMilestoneRewardArray'])
    begin,count=table(0x7166698,0x90,4096);rewards={}
    for i in range(count):
        raw=read(begin+i*0x90,0x90);tid=struct.unpack_from('<i',raw)[0]
        if tid not in reward_ids:continue
        row=dict(nId=tid,sDesc=qstring(raw,8))
        for name,off in (('nConditionArray',24),('eRewardTypeArray',48),('nRewardParam1Array',72),('nRewardParam2Array',96),('nRewardParam3Array',120)):
            row[name]=ints(raw,off)
        rewards[str(tid)]=row
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);commodity=u64(world+0xca0)
    head=read(commodity+0x78,24);begin,end,capacity=struct.unpack('<QQQ',head)
    if end<begin or capacity<end or (end-begin)%0x1e0 or (end-begin)//0x1e0>30000:raise ValueError('Commodity vector bounds')
    count=(end-begin)//0x1e0;goods={}
    for i in range(count):
        pointer=begin+i*0x1e0;tid=struct.unpack('<i',read(pointer,4))[0]
        if tid not in(10973,11043):continue
        raw=read(pointer,0x1e0)
        goods[str(tid)]=dict(id=tid,item_ids=ints(raw,0x30),item_counts=ints(raw,0x48),price=struct.unpack_from('<i',raw,0x60)[0],
            price_type=struct.unpack_from('<i',raw,0x64)[0],bound=bool(raw[0x78]),item_name=qstring(raw,0xb8),raw_hex=raw.hex())
    if u64(world_slot)!=world or u64(world+0xca0)!=commodity or read(commodity+0x78,24)!=head:raise ValueError('Commodity table changed')
    for slot,shared,obj,head in stable:
        if u64(slot)!=shared or u64(shared)!=obj or read(obj+0x78,24)!=head:raise ValueError('Original resource table changed')
    return dict(conditions=dict(capture_complete=True),lucky_draw=lucky,groups=groups,configs=configs,rewards=rewards,goods=goods,
        missing_rewards=sorted(reward_ids-{int(k)for k in rewards}),stable=True)

def run(token):
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:{},capture=capture,
        source_hashes=lambda request:{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (Path(__file__),OUT/'static_catalog.json',OUT/'lucky_row_metadata.txt',OUT/'group_row_metadata.txt')})
    runner=types.FunctionType(original.run.__code__,namespace,'run_owned_fitting_tables',original.run.__defaults__)
    result=runner(token);result['schema']='owned-fitting-lottery-tables-v1'
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    original.validate_session(args.session)
    result=run(args.session)
    dest=OUT/(args.session+'_full_resources.json')
    with dest.open('x',encoding='utf8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(dest)
