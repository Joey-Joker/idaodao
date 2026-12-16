"""Pure supplied-RPM callbacks: four MingYu items and three exact DROP headers.

No process opening, attach, execution, writes or runtime changes. Parent's owned
reader checks process/executable/actor identity before and after this callback.
"""
import struct,hashlib
BOX_IDS=(2220157,2220158,2220400,2220488)
DROP_IDS=(5400,5401,5402)

def read_cook_box_resources(rd,base,*,byte_limit=128*1024*1024):
    remaining=byte_limit
    def read(p,n):
        nonlocal remaining
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>remaining:raise ValueError('cook box supplied read bounds')
        remaining-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('cook box short supplied read')
        return b
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    def text(p):
        if not p:return ''
        parts=[]
        for off in range(0,16384,16):
            b=read(p+off,16);parts.append(b)
            if b'\0'in b:return b''.join(parts).split(b'\0',1)[0].decode('utf8','strict')
        raise ValueError('cook box text bound')
    def vector(raw,off):
        b,e,c=struct.unpack_from('<QQQ',raw,off);size=e-b
        if size<0 or size%4 or size>512 or c<e or c-b>2048:raise ValueError('cook box qualification vector bounds')
        return list(struct.unpack('<'+str(size//4)+'i',read(b,size)))if size else[]
    world=q(base+0x6ee5058-0x400000)
    if not world:raise ValueError('cook box world unavailable')
    table=q(world+0x230)
    if not table:raise ValueError('cook box ItemTable unavailable')
    header=read(table+0x78,24);begin,end,cap=struct.unpack('<QQQ',header);stride=0x6e8;size=end-begin
    if size<0 or size%stride or not 1<=size//stride<=100000 or cap<end or cap-begin>stride*400000 or size>remaining:
        raise ValueError('cook box ItemTable bounds')
    rows=[];seen=set()
    for start in range(0,size//stride,32):
        block=read(begin+start*stride,min(32,size//stride-start)*stride)
        for off in range(0,len(block),stride):
            raw=block[off:off+stride];tid=struct.unpack_from('<I',raw)[0]
            if tid not in BOX_IDS:continue
            if tid in seen:raise ValueError('duplicate original cook box template')
            seen.add(tid);s32=lambda o:struct.unpack_from('<i',raw,o)[0];ptr=lambda o:struct.unpack_from('<Q',raw,o)[0]
            rows.append(dict(template_id=tid,index=start+off//stride,name=text(ptr(8)),level_min=s32(0x18),level_max=s32(0x1c),binding=s32(0x98),
                use_num=s32(0xbc),use_condition=text(ptr(0xc0)),preprocess_type=s32(0xd0),other_effect=text(ptr(0xd8)),other_batch_effect=text(ptr(0xe0)),
                other_client_effect=text(ptr(0xe8)),skill_effect=s32(0xf0),extra_effect_type=s32(0xf8),batch_use_num_max=s32(0x100),
                count_limit_id=s32(0x1e0),stack_limit=s32(0x280),ext_param_type=s32(0x284),type_param=s32(0x288),explain=text(ptr(0x4d0)),
                martial_art_demand=vector(raw,0x20),job_demand=vector(raw,0x38),sex_demand=vector(raw,0x50),
                raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest()))
    if q(base+0x6ee5058-0x400000)!=world or q(world+0x230)!=table or read(table+0x78,24)!=header:raise ValueError('cook box ItemTable changed')
    from identity_vitality_items_reader import read_vitality_item_limits
    limits=read_vitality_item_limits(read,base,byte_limit=min(remaining,1024*1024))
    # Exact DROP existence and native scalar header. Referents are preserved as
    # header pointers only: this scope does NOT authorize random extra rewards.
    drop_table=q(world+0x970);drops=[];drop_count=None
    if drop_table:
        dh=read(drop_table+0x78,24);b,e,c=struct.unpack('<QQQ',dh);n=e-b
        if n<0 or n%0x80 or n>0x80*10000 or c<e or c-b>0x80*40000:raise ValueError('cook DROP table bounds')
        drop_count=n//0x80
        for first in range(0,drop_count,256):
            raw=read(b+first*0x80,min(256,drop_count-first)*0x80)
            for off in range(0,len(raw),0x80):
                record=raw[off:off+0x80];ident=struct.unpack_from('<I',record,0x20)[0]
                if ident in DROP_IDS:drops.append(dict(id=ident,index=first+off//0x80,raw=record.hex(),raw_sha256=hashlib.sha256(record).hexdigest()))
        if len({r['id']for r in drops})!=len(drops):raise ValueError('duplicate original cook DROP')
        if q(world+0x970)!=drop_table or read(drop_table+0x78,24)!=dh:raise ValueError('cook DROP table changed')
    if q(base+0x6ee5058-0x400000)!=world:raise ValueError('cook box world changed')
    return dict(schema='original-cook-box-resource-rpm-v1',read_only=True,rows=rows,missing=sorted(set(BOX_IDS)-seen),
        scanned=size//stride,source_table=0x230,stride=stride,item_limits=limits,
        drop_headers=dict(requested=list(DROP_IDS),rows=drops,missing=sorted(set(DROP_IDS)-{r['id']for r in drops}),total_count=drop_count,
            scope='Exact existence/header only; nested random contents not recovered by this callback'),bytes_read=byte_limit-remaining)
