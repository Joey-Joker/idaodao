"""只读核对原始礼包表和商城物品时效，不注入、不调用游戏函数。"""
import argparse,ctypes as c,hashlib,json,re,struct
from ctypes import wintypes as w
from pathlib import Path
import offline_prototype as owned
from read_panel_attributes import MODULEENTRY32W

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);args=ap.parse_args()
    if not re.fullmatch('[a-f0-9]{32}',args.session):raise ValueError('session identity')
    record=owned.load_record(owned.RUNS/(args.session+'.json'))
    if record['state']!='running':raise ValueError('Running owned game required')
    target=record['game'];check=owned.owned_handle(target)
    if not check:raise ValueError('Owned process not running')
    owned.close(check)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Unsupported client hash')
    audit=json.loads((owned.HERE/'static/mall/full_audit_20261111.json').read_bytes())
    wanted={r['id']for r in audit['item_details']}
    for row in audit['item_details']:
        if row['use']=='gift_rule_pending':
            wanted.update(int(tid)for tid in re.findall(r'(?:AddGoods|AddEquip)\(\s*(\d+)',row['script']))
    api=owned.api
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    rpm=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    left=160*1024*1024;stable=[];stable_vectors=[];nested_nodes=0
    def rd(p,n):
        nonlocal left
        if not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Resource read bound')
        left-=n;buf=c.create_string_buffer(n);got=c.c_size_t()
        owned.checked(rpm(handle,p,buf,n,c.byref(got)))
        if got.value!=n:raise ValueError('Partial resource read')
        return buf.raw
    def u64(p):return struct.unpack('<Q',rd(p,8))[0]
    def ints(raw,off):
        b,e,cap=struct.unpack_from('<QQQ',raw,off);n=e-b
        if n<0 or n%4 or n>4096*4 or cap<e or cap-b>4096*4*8:raise ValueError('Resource array bounds')
        return list(struct.unpack('<'+str(n//4)+'i',rd(b,n)))if n else []
    def table(world,off,vec,stride,*,addresses=False):
        p=u64(world+off);header=rd(p+vec,24);b,e,cap=struct.unpack('<QQQ',header)
        if e<b or cap<e or(e-b)%stride or(e-b)//stride>100000 or cap-b>100000*stride*8:raise ValueError('Resource table bounds')
        stable.append((world+off,p,p+vec,header))
        for start in range(0,(e-b)//stride,max(1,65536//stride)):
            n=min(65536//stride,(e-b)//stride-start);raw=rd(b+start*stride,n*stride)
            for j in range(n):
                row=raw[j*stride:(j+1)*stride]
                yield (b+(start+j)*stride,row)if addresses else row
    def nested_rows(owner,raw,levels):
        nonlocal nested_nodes
        if not levels:return {}
        name,off,stride,limit=levels[0];header=raw[off:off+24];b,e,cap=struct.unpack('<QQQ',header)
        if e<b or cap<e or(e-b)%stride or(e-b)//stride>limit or cap-b>limit*stride*8:raise ValueError('Nested drop vector bounds')
        stable_vectors.append((owner+off,header));rows=[]
        for index in range((e-b)//stride):
            nested_nodes+=1
            if nested_nodes>20000:raise ValueError('Nested drop total node bound')
            address=b+index*stride;child=rd(address,stride)
            rows.append(dict(raw_hex=child.hex(),**nested_rows(address,child,levels[1:])))
            if name=='items':wanted.add(struct.unpack_from('<i',child,0x28)[0])
        return {name:rows}
    expected={k:target[k]for k in('exe','created')}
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
        worldptr=base+0x6ee5058-0x400000;world=u64(worldptr);controls=[];drops=[];policies={};rewards={};discardable={}
        # MoneyLimitInfo reflection: nLevel+0, nBagMax+8, nBagMaxBound+0x10.
        # Keep the complete original row so unidentified currencies are not guessed.
        money_limits=[dict(level=struct.unpack_from('<i',r)[0],
            bag_max=struct.unpack_from('<q',r,8)[0],bag_max_bound=struct.unpack_from('<q',r,0x10)[0],
            raw_hex=r.hex())for r in table(world,0xd88,0x20,0x770)]
        key_boxes=[]
        for r in table(world,0x1bf0,0x20,0x58):
            box=dict(id=struct.unpack_from('<i',r)[0],box_id=struct.unpack_from('<i',r,4)[0],
                key_ids=ints(r,8),key_counts=ints(r,0x20),binding=struct.unpack_from('<i',r,0x38)[0],
                drop_ids=ints(r,0x40),raw_hex=r.hex())
            if not len(box['key_ids'])==len(box['key_counts'])==len(box['drop_ids']):raise ValueError('Original key-box parallel arrays')
            key_boxes.append(box);wanted.update(box['key_ids']);wanted.add(box['box_id'])
        random_ids={tid for box in key_boxes for tid in box['drop_ids']}
        random_ids.update(int(tid)for row in audit['item_details']for tid in re.findall(r'LuaActorUseRandomBox\(\s*(\d+)',row.get('script')or''))
        npc_ids=[];npc_matches=[]
        for address,r in table(world,0x970,0x78,0x80,addresses=True):
            tid=struct.unpack_from('<i',r,0x20)[0];npc_ids.append(tid)
            if tid in random_ids:
                npc_matches.append(dict(id=tid,raw_hex=r.hex(),**nested_rows(address,r,
                    [('parcels',0x48,0x58,64),('item_groups',0x40,0x68,256),('items',0x40,0x58,1024)])))
        npc_drop_client=dict(ids=npc_ids,matches=npc_matches,requested_ids=sorted(random_ids),
            missing_ids=sorted(random_ids-set(npc_ids)),nested_nodes=nested_nodes)
        for r in table(world,0x1be0,0x20,0x28):
            controls.append(dict(id=struct.unpack_from('<i',r)[0],type=struct.unpack_from('<i',r,4)[0],
                drop_ids=ints(r,8),put_back_refresh=r[0x20],raw_hex=r.hex()))
        for r in table(world,0x1be8,0x20,0x60):
            names=('id','type','reward_id','prob','guarantee_num')
            d=dict(zip(names,struct.unpack_from('<5i',r)))
            d.update(guarantee_cycle=r[0x14],show_tips=r[0x15],
                **dict(zip(('step_left','step_right','step_length','step_inc_prob'),struct.unpack_from('<4i',r,0x18))),
                expired=r[0x28],generic_not_put_back=r[0x29],limit_type=struct.unpack_from('<i',r,0x2c)[0],
                limit_level_intervals=ints(r,0x30),limit_reward_ids=ints(r,0x48),raw_hex=r.hex());drops.append(d)
        reward_ids={d['reward_id']for d in drops}|{i for d in drops for i in d['limit_reward_ids']}
        vecs={'item_ids':0x10,'item_counts':0x28,'item_bind':0x40,'money_types':0x58,'money_counts':0x70,
              'title_ids':0x90,'achievement_ids':0xa8,'force_ids':0xc0,'force_points':0xd8,'score_types':0xf0,'score_counts':0x108}
        fields={'friendly_value':4,'friendly_op_type':8,'friendly_op_id':12,'xiuwei':0x88,'tongxin_exp':0x120,'mentor_points':0x124}
        for r in table(world,0xfd8,0x78,0x140):
            tid=struct.unpack_from('<i',r)[0]
            if tid not in reward_ids:continue
            rewards[str(tid)]=dict(id=tid,**{k:ints(r,o)for k,o in vecs.items()},
                **{k:struct.unpack_from('<i',r,o)[0]for k,o in fields.items()},need_notify=r[0x138],raw_hex=r.hex())
            wanted.update(rewards[str(tid)]['item_ids'])
        gift_rows=json.loads((owned.HERE/'static/gifts/item_gift_rows.json').read_bytes())['items']
        pending=list(wanted)
        while pending:
            source=gift_rows.get(str(pending.pop()))
            if source is None:continue
            children={int(tid)for tid in re.findall(r'(?:AddGoods|AddEquip)\(\s*(\d+)',source['other_effect'])}
            pending.extend(children-wanted);wanted.update(children)
        for offset,kind in((0x230,'normal'),(0x298,'equipment'),(0x2b0,'identity_equipment')):
            for r in table(world,offset,0x78,0x6e8):
                tid=struct.unpack_from('<i',r)[0]
                if r[0xa4]not in(0,1)or str(tid)in discardable:raise ValueError('Original discard policy identity/boolean')
                discardable[str(tid)]=bool(r[0xa4])
                if tid not in wanted:continue
                pol=dict(id=tid,kind=kind,binding=struct.unpack_from('<i',r,0x98)[0],raw_sha256=hashlib.sha256(r).hexdigest())
                for key,off in(('expire_type',0x1bc),('expire_duration',0x1c0),('expire_type2',0x1ec),('expire_duration2',0x1f0),('count_limit_id',0x1e0)):
                    pol[key]=struct.unpack_from('<i',r,off)[0]
                for key,off in(('expire_cron_bytes',0x1c8),('expire_cron2_bytes',0x1f8)):
                    b,e,cap=struct.unpack_from('<QQQ',r,off)
                    if e<b or cap<e or cap-b>65536:raise ValueError('Item expiry bounds')
                    pol[key]=e-b
                policies[str(tid)]=pol
        if u64(worldptr)!=world or owned.identity(handle)!=expected:raise ValueError('Owned resource identity changed')
        for p,t,v,h in stable:
            if u64(p)!=t or rd(v,24)!=h:raise ValueError('Resource table changed during read')
        for p,h in stable_vectors:
            if rd(p,24)!=h:raise ValueError('Nested resource vector changed during read')
        out=dict(schema='tianya-mall-original-resource-audit-v1',read_only=True,method='ReadProcessMemory',
            session=args.session,game=target,exe_sha256=owned.EXPECTED_EXE,controls=controls,drops=drops,rewards=rewards,
            missing_rewards=sorted(reward_ids-{int(k)for k in rewards}),item_policies=policies,discardable_items=discardable,
            missing_item_policies=sorted(wanted-{int(k)for k in policies}),money_limits=money_limits,
            key_boxes=key_boxes,npc_drop_client=npc_drop_client)
        dest=owned.HERE/'static/mall/original_resource_audit_20261111.json'
        dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps(dict(controls=len(controls),drops=len(drops),rewards=len(rewards),missing_rewards=len(out['missing_rewards']),item_policies=len(policies),discard_policies=len(discardable),money_limits=len(money_limits),key_boxes=len(key_boxes),npc_drop_groups=len(npc_ids),random_groups_matched=len(npc_matches),missing=len(out['missing_item_policies']),output=str(dest)),ensure_ascii=False))
    finally:owned.close(handle)

if __name__=='__main__':main()
