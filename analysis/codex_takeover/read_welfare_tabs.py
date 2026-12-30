"""只读当前客户端节日福利与资讯表，不加载资源、不调用游戏函数。"""
import argparse,hashlib,json,struct,types
from pathlib import Path
import read_entry_buff_conditions as original
from static.calendar.resources_read_weekly_rewards import BoundedRead,MAX_BYTES,MAX_SECONDS
HERE=Path(__file__).resolve().parent
def capture(read,base,proof,exe_hash,request):
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);stable=[]
    def ints(raw,off):
        a,b,c=struct.unpack_from('<QQQ',raw,off)
        if not a<=b<=c or(b-a)%4 or b-a>1024:raise ValueError('福利日期数组范围不符')
        return list(struct.unpack('<'+str((b-a)//4)+'i',read(a,b-a)))if b>a else[]
    def text(raw,off):
        s=raw[off:off+16];n=struct.unpack_from('<I',s,8)[0]if s[15]&128 else 15-s[15]
        if not 0<=n<=16384:raise ValueError('福利字符串范围不符')
        return(read(struct.unpack_from('<Q',s)[0],n)if s[15]&128 else s[:n]).decode('utf8')
    result={}
    for name,slot,vec,stride in(('festival',0x19b8,0x20,0x108),('latest',0x1e08,0x28,0xc0)):
        obj=u64(world+slot);head=read(obj+vec,24);a,b,c=struct.unpack('<QQQ',head)
        if not a<=b<=c or(b-a)%stride or(b-a)//stride>2048:raise ValueError(name+'福利资源表范围不符')
        stable.append((slot,obj,vec,head));rows=[]
        for p in range(a,b,stride):
            r=read(p,stride);row=dict(id=struct.unpack_from('<i',r)[0],raw_hex=r.hex())
            if name=='festival':
                row.update(name=text(r,8),valid=r[0x18],reward_type=struct.unpack_from('<i',r,0x1c)[0],reward_id=struct.unpack_from('<i',r,0x20)[0],reward_count=struct.unpack_from('<i',r,0x24)[0],bound=r[0x28],notice=r[0x29],notice_time=ints(r,0x30),start=ints(r,0x48),end=ints(r,0x60),description=text(r,0xd8),tips=text(r,0xf0))
            else:
                row.update(title=text(r,8),image=text(r,0x30),sub_image=text(r,0x40),jump_type=struct.unpack_from('<i',r,0x50)[0],jump_ui=text(r,0x58),jump_url=text(r,0x68),description=text(r,0x78),notice=r[0x88],start=ints(r,0x90),end=ints(r,0xa8))
            rows.append(row)
        result[name]=rows
    growth=u64(world+0x428)
    result['growth_layout_probe']=dict(address=hex(growth),raw_header=read(growth,0xc0).hex(),semantics_verified=False)
    head=read(growth+0x20,24);a,b,c=struct.unpack('<QQQ',head)
    # 原反射最后iQuestId在0xcc，行长0xd0；直接等级向量在对象+0x20。
    if not a<=b<=c or(b-a)%0xd0 or(b-a)//0xd0>256:raise ValueError('修为上限等级表范围不符')
    stable.append((0x428,growth,0x20,head));limits=[]
    for pos in range(a,b,0xd0):
        raw=read(pos,0xd0);limits.append(dict(level=struct.unpack_from('<i',raw)[0],maximum=struct.unpack_from('<Q',raw,0x10)[0]))
    if [r['level']for r in limits]!=list(range(1,len(limits)+1)):raise ValueError('修为上限等级顺序不符')
    result['xiuwei_limits']=limits
    wanted={r['reward_id']for r in result['festival']if r['reward_type']==1};rewards={}
    obj=u64(world+0xfd8);head=read(obj+0x78,24);a,b,c=struct.unpack('<QQQ',head)
    if not a<=b<=c or(b-a)%0x140 or(b-a)//0x140>100000:raise ValueError('节日通用奖励表范围不符')
    stable.append((0xfd8,obj,0x78,head))
    arrays={'item_ids':0x10,'item_counts':0x28,'item_bind':0x40,'money_types':0x58,'money_counts':0x70,'title_ids':0x90,'achievement_ids':0xa8,'force_ids':0xc0,'force_points':0xd8,'score_types':0xf0,'score_counts':0x108}
    scalars={'friendly_value':4,'friendly_op_type':8,'friendly_op_id':12,'xiuwei':0x88,'tongxin_exp':0x120,'mentor_points':0x124}
    for p in range(a,b,0x140*64):
        block=read(p,min(0x140*64,b-p))
        for off in range(0,len(block),0x140):
            raw=block[off:off+0x140];key=struct.unpack_from('<i',raw)[0]
            if key in wanted:rewards[str(key)]=dict(id=key,**{k:ints(raw,v)for k,v in arrays.items()},**{k:struct.unpack_from('<i',raw,v)[0]for k,v in scalars.items()})
    if wanted!=set(map(int,rewards)):raise ValueError('节日通用奖励配置缺失')
    result['common_rewards']=rewards
    if u64(world_slot)!=world:raise ValueError('福利世界资源指针改变')
    for slot,obj,vec,head in stable:
        if u64(world+slot)!=obj or read(obj+vec,24)!=head:raise ValueError('福利资源表发生改变')
    return dict(conditions=dict(capture_complete=True),tables=result)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);args=p.parse_args()
    ns=dict(original.run.__globals__);ns.update(load_request=lambda:{},capture=capture,BoundedRead=BoundedRead,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS,source_hashes=lambda request:{Path(__file__).name:hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    result=types.FunctionType(original.run.__code__,ns)(args.session)
    out=HERE/'static/welfare'/(args.session+'_tabs_growth_resources.json');out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(out)
