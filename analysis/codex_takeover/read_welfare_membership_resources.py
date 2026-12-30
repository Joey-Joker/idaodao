"""只读本地离线客户端的天涯会员配置和所引用原奖励。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original
from static.calendar.resources_read_weekly_rewards import BoundedRead,MAX_BYTES,MAX_SECONDS
HERE=Path(__file__).resolve().parent;OUT=HERE/'static/welfare'

def capture(read,base,proof,exe_hash,request):
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    def ints(raw,off):
        a,b,c=struct.unpack_from('<QQQ',raw,off)
        if not a<=b<=c or (b-a)%4 or b-a>4096:raise ValueError('Membership int array bounds')
        return list(struct.unpack('<'+str((b-a)//4)+'i',read(a,b-a)))if b>a else []
    def text(raw,off):
        raw=raw[off:off+16];n=struct.unpack_from('<I',raw,8)[0]if raw[15]&128 else 15-raw[15]
        if not 0<=n<=8192:raise ValueError('Membership string bounds')
        return(read(struct.unpack_from('<Q',raw)[0],n)if raw[15]&128 else raw[:n]).decode('utf8')
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);stable=[]
    def rows(slot,offset,stride,maxcount):
        obj=u64(world+slot);head=read(obj+offset,24);a,b,c=struct.unpack('<QQQ',head)
        if not a<=b<=c or(b-a)%stride or(b-a)//stride>maxcount:raise ValueError('Membership table bounds')
        stable.append((slot,obj,offset,head))
        for p in range(a,b,stride*64):
            raw=read(p,min(stride*64,b-p))
            for i in range(0,len(raw),stride):yield raw[i:i+stride]
    configs=[]
    names=('level_daily_reward','level_reward','level_exp','multi_num','level_max_multiple','level_reduce_exp','level_limit_consume','level_benefit_num','level_gift_num')
    for raw in rows(0x1268,0x20,0x128,128):
        row=dict(id=struct.unpack_from('<i',raw)[0],daily_reward_max_day=struct.unpack_from('<i',raw,0xe0)[0],condition_lua=text(raw,0xf8),raw_hex=raw.hex())
        for i,k in enumerate(names):row[k]=ints(raw,8+24*i)
        a,b,c=struct.unpack_from('<QQQ',raw,0x110)
        if not a<=b<=c or(b-a)%16 or b-a>4096:raise ValueError('Membership conditions bounds')
        row['level_condition_lua']=[text(read(p,16),0)for p in range(a,b,16)];configs.append(row)
    wanted={v for row in configs for k in('level_daily_reward','level_reward')for v in row[k]if v}
    vecs={'item_ids':0x10,'item_counts':0x28,'item_bind':0x40,'money_types':0x58,'money_counts':0x70,'title_ids':0x90,'achievement_ids':0xa8,'force_ids':0xc0,'force_points':0xd8,'score_types':0xf0,'score_counts':0x108}
    scalars={'friendly_value':4,'friendly_op_type':8,'friendly_op_id':12,'xiuwei':0x88,'tongxin_exp':0x120,'mentor_points':0x124}
    rewards={}
    for raw in rows(0xfd8,0x78,0x140,100000):
        key=struct.unpack_from('<i',raw)[0]
        if key in wanted:rewards[str(key)]=dict(id=key,**{k:ints(raw,off)for k,off in vecs.items()},**{k:struct.unpack_from('<i',raw,off)[0]for k,off in scalars.items()},raw_hex=raw.hex())
    wanted_items={1002392,*[tid for r in rewards.values()for tid in r['item_ids']]}
    pools=[];vectors=[]
    def nested(raw,levels):
        if not levels:return{}
        name,off,stride,limit=levels[0];head=raw[off:off+24];a,b,c=struct.unpack('<QQQ',head)
        if not a<=b<=c or(b-a)%stride or(b-a)//stride>limit:raise ValueError('Membership gift vector bounds')
        values=[]
        for p in range(a,b,stride):
            row=read(p,stride);vectors.append((p,row));values.append(dict(raw_hex=row.hex(),**nested(row,levels[1:])))
            if name=='items'and struct.unpack_from('<i',row,0x24)[0]in(0,1):wanted_items.add(struct.unpack_from('<i',row,0x28)[0])
        return{name:values}
    wanted_pools={30328,*range(9310,9316),*range(377,383)}
    for raw in rows(0x970,0x78,0x80,100000):
        key=struct.unpack_from('<i',raw,0x20)[0]
        if key in wanted_pools:pools.append(dict(id=key,raw_hex=raw.hex(),**nested(raw,[('parcels',0x48,0x58,64),('item_groups',0x40,0x68,256),('items',0x40,0x58,1024)])))
    wanted_lists={struct.unpack_from('<i',bytes.fromhex(g['raw_hex']),0x30)[0]for p in pools for a in p['parcels']for g in a['item_groups']}-{0};lists=[]
    for raw in rows(0x1108,0x20,0x40,10000):
        key=struct.unpack_from('<i',raw,0x20)[0]
        if key in wanted_lists:lists.append(dict(id=key,raw_hex=raw.hex(),**nested(raw,[('items',0x28,0x58,1024)])))
    item_policies={}
    for slot,kind in((0x230,'normal'),(0x298,'equipment')):
        for raw in rows(slot,0x78,0x6e8,100000):
            key=struct.unpack_from('<i',raw)[0]
            if key not in wanted_items:continue
            row=dict(id=key,kind=kind,binding=struct.unpack_from('<i',raw,0x98)[0])
            for name,off in(('expire_type',0x1bc),('expire_duration',0x1c0),('expire_type2',0x1ec),('expire_duration2',0x1f0),('count_limit_id',0x1e0)):row[name]=struct.unpack_from('<i',raw,off)[0]
            for name,off in(('expire_cron_bytes',0x1c8),('expire_cron2_bytes',0x1f8)):
                a,b,c=struct.unpack_from('<QQQ',raw,off)
                if not a<=b<=c or b-a>65536:raise ValueError('Membership item expiry bounds')
                row[name]=b-a
            item_policies[str(key)]=row
    if u64(world_slot)!=world:raise ValueError('World changed')
    for slot,obj,offset,head in stable:
        if u64(world+slot)!=obj or read(obj+offset,24)!=head:raise ValueError('Membership table changed')
    for p,raw in vectors:
        if read(p,len(raw))!=raw:raise ValueError('Membership gift vector changed')
    return dict(conditions=dict(capture_complete=True),configs=configs,rewards=rewards,missing_rewards=sorted(wanted-set(map(int,rewards))),
        item_policies=item_policies,missing_items=sorted(wanted_items-set(map(int,item_policies))),npc_drop_client=dict(matches=pools,missing_ids=sorted(wanted_pools-{r['id']for r in pools})),external_drop_lists=dict(matches=lists,missing_ids=sorted(wanted_lists-{r['id']for r in lists})))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',required=True);args=p.parse_args()
    ns=dict(original.run.__globals__);ns.update(load_request=lambda:{},capture=capture,BoundedRead=BoundedRead,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS,
        source_hashes=lambda request:{Path(__file__).name:hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    result=types.FunctionType(original.run.__code__,ns)(args.session)
    out=OUT/(args.session+'_daily_gift_resources.json');out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(out)
