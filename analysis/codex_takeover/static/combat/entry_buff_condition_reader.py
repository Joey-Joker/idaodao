"""Fixed source-bound Buff IDs/groups; supplied RPM only, never evaluates QS.

All hash membership is scanned and reread. ID and group namespaces stay distinct.
Four MiB/ten seconds include immutable verification; QS exhaustion is explicit.
"""
from pathlib import Path
import hashlib,json,struct,time
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
REQUEST=HERE/'career_enhancement_missing_requests.json'
REQUEST_SHA='edb05586a3597160f4e49a33af9a5fda147042d8523d58f9e7d2bc7d0750c9a1'
MAX_BYTES=4*1024*1024;MAX_SECONDS=10.;MAX_NODES=30000;MAX_BUCKETS=65536
FUNCTION_OFFSETS=dict(PersistFunc=0x28,SkillOutFunc=0x30,BuffOutFunc=0x38,BuffInFunc=0x40,
    ShowBehaviorFunc=0x48,ShowIconFunc=0x50,CanUseItemFunc=0x58,SetDisapperableFunc=0x60,BreakSkillBehaviorFunc=0x68)

def load_request():
    raw=REQUEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=REQUEST_SHA:raise ValueError('Fixed Buff request SHA changed')
    d=json.loads(raw);ref=d['source'];source=(CORE/ref['path']).read_bytes()
    if ref['path']!='static/combat/career_enhancement_resources.json' or hashlib.sha256(source).hexdigest()!=ref['sha256']:
        raise ValueError('Enhancement source binding changed')
    for field,n in (('exact_buff_ids',49),('buff_group_references',17)):
        if len(d[field])!=n or d[field]!=sorted(set(d[field])) or any(type(x)is not int or not 0<x<2**31 for x in d[field]):raise ValueError('Fixed Buff request shape')
    return d

class QSBound(Exception):pass

def read_entry_buffs(rd,base,*,clock=time.monotonic,max_seconds=10):
    if type(base)is not int or base<=0 or not 0<max_seconds<=10:raise ValueError('Bounded module/deadline required')
    request=load_request();wanted=set(request['exact_buff_ids']);groups=set(request['buff_group_references'])
    start=clock();deadline=start+max_seconds;used=0;limit=MAX_BYTES-65536
    immutable={};qs_bytes=0;reserved=0;terms=0
    def read(p,n):
        nonlocal used
        if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<=n<=65536 or p+n>0x800000000000 or used+n>limit or clock()>deadline:
            raise ValueError('Buff RPM address/4MiB/10second bound')
        used+=n;raw=rd(p,n)
        if type(raw)is not bytes or len(raw)!=n:raise ValueError('Partial supplied Buff RPM')
        if clock()>deadline:raise ValueError('Buff RPM10second deadline')
        return raw
    def large(p,n):return b''.join(read(p+i,min(65536,n-i))for i in range(0,n,65536))
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    u=lambda p:struct.unpack('<I',read(p,4))[0]
    world=q(base+0x6AE5058);manager=q(world+0x2F0)if world else 0
    if not manager:raise ValueError('Buff manager unavailable')
    buckets=q(manager+0x98);count=u(manager+0xA0)
    if not buckets or not 1<=count<=MAX_BUCKETS:raise ValueError('Buff hash bucket bound')
    heads=large(buckets,count*8);nodes={};members={};seen_ids={}
    for head in struct.unpack('<'+str(count)+'Q',heads):
        node=head;chain=set()
        while node:
            if node in chain or len(chain)>=1024:raise ValueError('Buff hash cyclic/chain bound')
            chain.add(node)
            if node in nodes:break
            if len(nodes)>=MAX_NODES:raise ValueError('Buff hash node bound')
            raw=read(node,24);sid,p,nxt=struct.unpack('<I4xQQ',raw)
            if not p or not 0<sid<2**31 or sid in seen_ids:raise ValueError('Buff null/duplicate/key bounds')
            actual=read(p,4);groupraw=read(p+0x70,4);group=struct.unpack('<i',groupraw)[0]
            if struct.unpack('<I',actual)[0]!=sid:raise ValueError('Buff key/definition mismatch')
            nodes[node]=(raw,p,actual,groupraw);seen_ids[sid]=(p,group);members[sid]=group;node=nxt
    selected=sorted(sid for sid,(p,g)in seen_ids.items()if sid in wanted or g in groups)
    if len(selected)>512:raise ValueError('Selected Buff/group member512 bound')
    # Reserve the exact full membership and prefix reread before any QS read.
    reserved=count*8+len(nodes)*32+len(selected)*0xC0+28
    prefixes={sid:read(seen_ids[sid][0],0xC0)for sid in selected}
    def qr(p,n):
        nonlocal qs_bytes
        key=(p,n)
        if key in immutable:return immutable[key]
        if used+n+reserved+qs_bytes+n>limit or clock()>deadline-1.5:raise QSBound('QS reserved immutable verification budget/deadline')
        raw=read(p,n);immutable[key]=raw;qs_bytes+=n;return raw
    def text(p,maximum=512):
        if not p:return None
        raw=b''
        for i in range(0,maximum,16):
            part=qr(p+i,min(16,maximum-i));raw+=part
            if b'\0'in part:return raw.split(b'\0',1)[0].decode('utf8')
        raise ValueError('QS unterminated bounded atom')
    def vec(raw,off,stride,maximum):
        b,e,c=struct.unpack_from('<QQQ',raw,off)
        if not b and not e and not c:return b,0
        if not b or e<b or c<e or(e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('QS vector bounds')
        return b,(e-b)//stride
    def expression(p):
        nonlocal terms
        if not p:return dict(pointer='0x0',null=True,frames=[])
        raw=qr(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
        if vt!=base+0x556FBF8-0x400000:raise ValueError('QS exact compiled-expression vtable mismatch')
        b,n=vec(raw,0x50,0x30,64);frames=[]
        for i in range(n):
            fr=qr(b+i*0x30,0x30);frame=dict(index=i,raw=fr.hex())
            for name,off in (('conditions',0),('operations',0x18)):
                pcell,ncell=vec(fr,off,0x28,256);cells=[]
                for j in range(ncell):
                    terms+=1
                    if terms>8192:raise QSBound('QS8192 term bound')
                    cell=qr(pcell+j*0x28,0x28);args,nargs=vec(cell,0x10,0x10,64);arguments=[]
                    for k in range(nargs):
                        arg=qr(args+k*16,16);flag,s=struct.unpack('<QQ',arg)
                        arguments.append(dict(index=k,flag=flag,value=text(s),raw=arg.hex()))
                    cells.append(dict(index=j,raw=cell.hex(),operation_name=text(struct.unpack_from('<Q',cell)[0],128),
                        word8=struct.unpack_from('<I',cell,8)[0],word12=struct.unpack_from('<I',cell,12)[0],arguments=arguments))
                frame[name]=cells
            frames.append(frame)
        return dict(pointer=hex(p),null=False,header=raw.hex(),vtable=hex(vt),frames=frames)
    rows=[];errors=[];qs_exhausted=False
    for sid in selected:
        raw=prefixes[sid];i=lambda off:struct.unpack_from('<i',raw,off)[0]
        functions={}
        for name,off in FUNCTION_OFFSETS.items():
            p=struct.unpack_from('<Q',raw,off)[0]
            try:
                if qs_exhausted and p:raise QSBound('QS not read after bounded partial stop')
                functions[name]=expression(p)
            except QSBound as exc:
                qs_exhausted=True;functions[name]=dict(pointer=hex(p),unread=True,error=str(exc));errors.append(dict(id=sid,function=name,error=str(exc)))
            except (ValueError,UnicodeError)as exc:
                functions[name]=dict(pointer=hex(p),error=str(exc));errors.append(dict(id=sid,function=name,error=str(exc)))
        rows.append(dict(id=sid,definition=hex(seen_ids[sid][0]),requested_id=sid in wanted,requested_group=i(0x70)in groups,
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),behavior=struct.unpack_from('<I',raw,0x20)[0],
            group=i(0x70),level=i(0x74),maxStack=i(0x78),categories=[i(0x7C+j*4)for j in range(4)],param=i(0xA8),
            flags={k:raw[o]for k,o in dict(show=0xB0,showSource=0xB1,debuff=0xB2,removable=0xB3,highlight=0xB8).items()},
            string_pointers={k:hex(struct.unpack_from('<Q',raw,o)[0])for k,o in dict(name=8,description=16,picture=24).items()},functions=functions))
    if large(buckets,count*8)!=heads:raise ValueError('Buff bucket heads changed')
    for node,(raw,p,actual,graw)in nodes.items():
        if read(node,24)!=raw or read(p,4)!=actual or read(p+0x70,4)!=graw:raise ValueError('Buff membership changed')
    for sid,raw in prefixes.items():
        if read(seen_ids[sid][0],0xC0)!=raw:raise ValueError('Selected Buff prefix changed')
    for(p,n),raw in immutable.items():
        if read(p,n)!=raw:raise ValueError('Buff QS source changed')
    if q(base+0x6AE5058)!=world or q(world+0x2F0)!=manager or q(manager+0x98)!=buckets or u(manager+0xA0)!=count:raise ValueError('Buff manager scope changed')
    missing=sorted(wanted-seen_ids.keys())
    return dict(schema='fixed-career-entry-buff-conditions-v1',read_only=True,stable=True,truncated=False,
        requested_ids=sorted(wanted),requested_groups=sorted(groups),missing_ids=missing,rows=rows,
        group_members={str(g):sorted(s for s,v in members.items()if v==g)for g in sorted(groups)},
        membership_complete=True,membership_index=[dict(id=s,group=g)for s,g in sorted(members.items())],
        scanned=len(nodes),bucket_count=count,world=hex(world),manager=hex(manager),buckets=hex(buckets),
        expression_errors=errors,qs_complete=not errors,capture_complete=not missing and not errors,
        read_bytes=used,read_byte_limit=limit,elapsed_seconds=clock()-start,function_offsets=FUNCTION_OFFSETS,
        request_sha256=REQUEST_SHA,enhancement_source=request['source'],
        layout_evidence='read_wudu_regeneration.js BuffMgr world+2F0/hash+90, node24,next10; BuffDef C0, nineQS28..68,group70,level74,categories7C,flagsB0; no lifetime interpretation',
        policy='Source metadata only; group membership never implies ID equality; QS is not executed; null, missing, unread and invalid remain distinct.')
