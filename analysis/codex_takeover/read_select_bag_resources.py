"""Bounded ReadProcessMemory-only snapshot of original choice rewards/bags.

Exact owned session, binary hash and process identity checked before and after.
No injection, hooks, native function calls, writes to game or start/stop.
"""
import argparse,ctypes as c,datetime,hashlib,json,re,struct
from ctypes import wintypes as w
from pathlib import Path
import offline_prototype as owned
from read_panel_attributes import MODULEENTRY32W

BAGS=(10901020,10901021,10901022,10901023,10901024,10901025,10901026,10901027,
      9554009,9554007,9554008,9554026,9554051,9554069,9554077)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);args=ap.parse_args()
    if not re.fullmatch('[a-f0-9]{32}',args.session):raise ValueError('session identity')
    path=owned.RUNS/(args.session+'.json');record=owned.load_record(path)
    if record.get('state')!='running' or not record.get('game'):raise ValueError('Owned running game required')
    target=record['game'];check=owned.owned_handle(target)
    if not check:raise ValueError('Owned process not running')
    owned.close(check)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Unsupported client hash')
    source=owned.HERE/'static/gifts/item_gift_rows.json'
    rows=json.loads(source.read_text(encoding='utf8'))['items']
    choices=[r for r in rows.values() if re.fullmatch(r'\s*ItemUseSelectMultiReward\(\s*\)\s*;?\s*',r['other_effect'])]
    reward_ids={v for r in choices for v in r['use_rewards']}
    if not 0<len(choices)<=1000 or not 0<len(reward_ids)<=10000:raise ValueError('Choice scope changed')
    api=owned.api
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    rpm=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    left=160*1024*1024;stable=[]
    def rd(p,n):
        nonlocal left
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Global resource read bound')
        left-=n;buf=c.create_string_buffer(n);got=c.c_size_t()
        owned.checked(rpm(handle,p,buf,n,c.byref(got)))
        if got.value!=n:raise ValueError('Partial read')
        return buf.raw
    def u64(p):return struct.unpack('<Q',rd(p,8))[0]
    def table(world,off,stride,cap):
        t=u64(world+off);raw=rd(t+0x78,24);b,e,capacity=struct.unpack('<QQQ',raw)
        if not b or e<b or capacity<e or(e-b)%stride or(e-b)//stride>cap or capacity-b>cap*stride*8:raise ValueError('Table vector bounds')
        stable.append((world+off,t,t+0x78,raw))
        return b,(e-b)//stride
    def ints(raw,off):
        b,e,cap=struct.unpack_from('<QQQ',raw,off);n=e-b
        if n<0 or n%4 or n>4096*4 or cap<e or cap-b>4096*4*8:raise ValueError('Integer vector bounds')
        return list(struct.unpack('<'+str(n//4)+'i',rd(b,n))) if n else []
    def txt(p):
        if not p:return ''
        out=b''
        for i in range(0,8192,16):
            part=rd(p+i,16);out+=part
            if b'\0'in part:return out.split(b'\0',1)[0].decode('utf8')
        raise ValueError('String bound')
    expected={k:target[k] for k in ('exe','created')}
    try:
        if owned.identity(handle)!=expected:raise ValueError('Process identity changed')
        snap=snapshot(0x8|0x10,target['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            entry=MODULEENTRY32W();entry.dwSize=c.sizeof(entry);ok=first(snap,c.byref(entry));base=None
            while ok:
                if Path(entry.szExePath).resolve()==owned.EXE.resolve():base=entry.modBaseAddr;break
                ok=following(snap,c.byref(entry))
            if base is None:raise ValueError('Owned module missing')
        finally:owned.close(snap)
        worldptr=base+0x6ee5058-0x400000;world=u64(worldptr)
        rewards={};b,n=table(world,0xfd8,0x140,100000)
        vecs={'item_ids':0x10,'item_counts':0x28,'item_bind':0x40,'money_types':0x58,'money_counts':0x70,
              'title_ids':0x90,'achievement_ids':0xa8,'force_ids':0xc0,'force_points':0xd8,'score_types':0xf0,'score_counts':0x108}
        fields={'friendly_value':4,'friendly_op_type':8,'friendly_op_id':12,'xiuwei':0x88,'tongxin_exp':0x120,'mentor_points':0x124}
        for start in range(0,n,200):
            raw=rd(b+start*0x140,min(200,n-start)*0x140)
            for j in range(len(raw)//0x140):
                r=raw[j*0x140:(j+1)*0x140];tid=struct.unpack_from('<i',r)[0]
                if tid not in reward_ids:continue
                if str(tid)in rewards:raise ValueError('Duplicate requested reward')
                rewards[str(tid)]=dict(id=tid,**{k:ints(r,o)for k,o in vecs.items()},
                    **{k:struct.unpack_from('<i',r,o)[0]for k,o in fields.items()},need_notify=r[0x138],raw_hex=r.hex())
        # One explicitly authorized offline guarantee-only source; read its
        # real binding/expiry policy before enabling that separate rule.
        wanted=set(BAGS)|{45110104}|{r['id']for r in choices}|{v for r in rewards.values()for v in r['item_ids']}
        policies={};bag_rows={}
        for offset,kind in ((0x230,'normal'),(0x298,'equipment')):
            b,n=table(world,offset,0x6e8,100000)
            for start in range(0,n,30):
                raw=rd(b+start*0x6e8,min(30,n-start)*0x6e8)
                for j in range(len(raw)//0x6e8):
                    r=raw[j*0x6e8:(j+1)*0x6e8];tid=struct.unpack_from('<i',r)[0]
                    if tid not in wanted:continue
                    if str(tid)in policies:raise ValueError('Duplicate target item identity')
                    pol=dict(id=tid,kind=kind,binding=struct.unpack_from('<i',r,0x98)[0],
                        characteristics=ints(r,0x1a0),count_limit_id=struct.unpack_from('<I',r,0x1e0)[0],
                        expire_type=struct.unpack_from('<i',r,0x1bc)[0],expire_duration=struct.unpack_from('<i',r,0x1c0)[0],
                        expire_type2=struct.unpack_from('<i',r,0x1ec)[0],expire_duration2=struct.unpack_from('<i',r,0x1f0)[0])
                    for key,off in (('expire_cron_bytes',0x1c8),('expire_cron2_bytes',0x1f8)):
                        x,y,z=struct.unpack_from('<QQQ',r,off)
                        if y<x or z<y or z-x>65536:raise ValueError('Expiry vector bounds')
                        pol[key]=y-x
                    policies[str(tid)]=pol
                    if tid in BAGS:
                        out=dict(pol,raw_hex=r.hex(),sex=ints(r,0x50),careers=ints(r,0x20),use_rewards=ints(r,0x110),cost_item_counts=ints(r,0x130))
                        for key,off in (('name',8),('condition',0xc0),('effect',0xc8),('other_effect',0xd8),('other_batch_effect',0xe0),('client_effect',0xe8),('explain',0x4d0)):
                            out[key]=txt(struct.unpack_from('<Q',r,off)[0])
                        for key,off in (('min_level',0x18),('max_level',0x1c),('use_num',0xbc),('preprocess',0xd0),('skill',0xf0),('quest',0xf4),('extra_type',0xf8),('extra_param',0xfc),('batch_max',0x100),('choose_num',0x108),('cost_item_id',0x12c),('gift_drop_ctrl',0x148),('reward_id',0x14c)):
                            out[key]=struct.unpack_from('<i',r,off)[0]
                        out.update(active_open=r[0xab],multi_select=r[0x104],cost_item=r[0x128],cooldown=struct.unpack_from('<f',r,0x150)[0]);bag_rows[str(tid)]=out
        ext=[];t=u64(world+0x598);h=rd(t+0x20,24);b,e,cap=struct.unpack('<QQQ',h)
        if e<b or cap<e or(e-b)%8 or cap-b>80000:raise ValueError('Original ExtItem vector bounds')
        for p in range(b,e,8):
            tid,value=struct.unpack('<ii',rd(p,8));ext.append(dict(id=tid,value=value))
        if u64(world+0x598)!=t or rd(t+0x20,24)!=h:raise ValueError('ExtItem table changed')
        if u64(worldptr)!=world:raise ValueError('World changed during read')
        for p,t,v,h in stable:
            if u64(p)!=t or rd(v,24)!=h:raise ValueError('Resource table changed during read')
        if owned.identity(handle)!=expected:raise ValueError('Process identity changed during read')
        out=dict(schema='tianya-choice-bag-resources-v1',read_only=True,method='ReadProcessMemory',session=path.stem,game=target,
            exe_sha256=owned.EXPECTED_EXE,module_base=hex(base),source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            requested_choice_items=sorted(r['id']for r in choices),requested_rewards=sorted(reward_ids),requested_item_policies=sorted(wanted),
            rewards=rewards,item_policies=policies,bags=bag_rows,ext_items=ext,missing_rewards=sorted(reward_ids-{int(x)for x in rewards}),
            missing_items=sorted(wanted-{int(x)for x in policies}),bytes_read=160*1024*1024-left,stable=True)
    finally:owned.close(handle)
    dest=owned.HERE/'static/gifts'/('choice_bag_resources_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(path=str(dest),rewards=len(rewards),policies=len(policies),bags=len(bag_rows),missing_rewards=len(out['missing_rewards'])),ensure_ascii=False))

if __name__=='__main__':
    try:main()
    except Exception as error:
        (owned.HERE/'static/gifts/choice_bag_reader.error.json').write_text(json.dumps(dict(error=repr(error))),encoding='utf8')
        raise
