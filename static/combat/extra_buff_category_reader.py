"""Fixed215 source-bound extra-category vectors, supplied RPM only."""
from pathlib import Path
import hashlib,json,struct,time
CORE=Path(__file__).resolve().parents[2]
# 此采集只绑定原215条快照；公共运行表可独立追加已恢复的Buff。
SOURCE=CORE/'static/combat/shared_buff_resources_fixed215.json'
SOURCE_SHA='884583d15dfc7590b293379ede8ceb0e61d4f77211b3569365ada3018d6b45e1'
LIMIT=512*1024

def load_source():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Fixed215 original Buff source changed')
    d=json.loads(raw)
    if d.get('schema')!='original-shared-buff-materials-v1'or len(d['definitions'])!=215:raise ValueError('Fixed215 original definitions required')
    return d

def read_extra_categories(rd,base,*,clock=time.monotonic):
    if type(base)is not int or base<=0:raise ValueError('Module base required')
    source=load_source();ids=sorted(int(s)for s in source['definitions']);started=clock();used=0
    def read(p,n):
        nonlocal used
        if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<=n<=4096 or used+n>480*1024 or clock()-started>10:
            raise ValueError('Extra-category address/480KiB/10second bound')
        used+=n;raw=rd(p,n)
        if type(raw)is not bytes or len(raw)!=n:raise ValueError('Partial supplied extra-category read')
        if clock()-started>10:raise ValueError('Extra-category10second deadline')
        return raw
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    u=lambda p:struct.unpack('<I',read(p,4))[0]
    world=q(base+0x6AE5058);manager=q(world+0x2F0)if world else 0
    if not manager:raise ValueError('Buff manager not loaded')
    buckets=q(manager+0x98);count=u(manager+0xA0)
    if not buckets or not 1<=count<=1000000:raise ValueError('Original Buff hash bounds')
    nodes={};heads={};records={};vectors={};missing=[];rows=[]
    for sid in ids:
        # Original48C2C00 calls the same8D4050->7DA420/729AD0 key hash and
        # unsigned modulo78EA80/6A9B00 audited for SkillData. Positive IDs only.
        index=sid%count;head=q(buckets+index*8)
        if index in heads and heads[index]!=head:raise ValueError('Buff bucket changed')
        heads[index]=head;node=head;seen=set();p=0
        while node:
            if node in seen or len(seen)>=128 or len(nodes)>=4096:raise ValueError('Bounded exact Buff chain/cycle')
            seen.add(node)
            if node not in nodes:nodes[node]=read(node,24)
            key,address,nxt=struct.unpack('<I4xQQ',nodes[node])
            if key==sid:p=address;break
            node=nxt
        if not p:missing.append(sid);continue
        raw=read(p,0xC0);actual=struct.unpack_from('<I',raw)[0];group=struct.unpack_from('<i',raw,0x70)[0]
        fixed=list(struct.unpack_from('<4i',raw,0x7C));old=source['definitions'][str(sid)]
        if actual!=sid or group!=old['group']or fixed!=old['categories']:raise ValueError('Original ID/group/fixed category changed')
        b,e,c=struct.unpack_from('<QQQ',raw,0x90)
        if not b and not e and not c:n=0
        elif not b or e<b or c<e or(e-b)%4 or e-b>256 or c-b>1024:raise ValueError('Original CategoryArray64 bounds')
        else:n=(e-b)//4
        values_raw=read(b,n*4)if n else b'';values=list(struct.unpack('<'+str(n)+'i',values_raw))if n else []
        records[p]=raw
        if n:vectors[(b,n*4)]=values_raw
        rows.append(dict(id=sid,group=group,definition=hex(p),fixed_categories=fixed,extra_categories=values,
            all_categories=sorted(set(fixed+values)),raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
            vector=dict(begin=hex(b),end=hex(e),capacity=hex(c),count=n,raw_hex=values_raw.hex()),
            lookup=dict(bucket=index,head=hex(head),node=hex(node)),original_source_raw_sha256=old['raw_sha256']))
    for p,raw in records.items():
        if read(p,0xC0)!=raw:raise ValueError('Extra-category Buff prefix changed')
    for(p,n),raw in vectors.items():
        if read(p,n)!=raw:raise ValueError('CategoryArray source changed')
    for p,raw in nodes.items():
        if read(p,24)!=raw:raise ValueError('Exact Buff lookup chain changed')
    for i,head in heads.items():
        if q(buckets+i*8)!=head:raise ValueError('Exact Buff lookup bucket changed')
    if q(base+0x6AE5058)!=world or q(world+0x2F0)!=manager or q(manager+0x98)!=buckets or u(manager+0xA0)!=count:raise ValueError('Extra-category manager scope changed')
    return dict(schema='original-fixed215-extra-buff-categories-v1',read_only=True,stable=True,truncated=False,
        requested=ids,missing=missing,capture_complete=not missing,rows=rows,scanned_nodes=len(nodes),bucket_count=count,
        read_bytes=used,max_bytes=480*1024,elapsed_seconds=clock()-started,
        source=dict(path=SOURCE.relative_to(CORE).as_posix(),sha256=SOURCE_SHA),
        method='exact_original_hash_lookup_and_immutable_vector_reread',native_calls=False,process_writes=False,
        layout='48C3FB9 CategoryArray vector+90;int32 element48C4088;2CBA120 checksfixed7C..88 thenvector90 begin/end via77E8D0/77ED80',
        policy='Only actual fixed215 IDs; no fabricated category mapping, skill mutation or QS execution.')
