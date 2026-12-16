"""Pure supplied-RPM callback for nine original vitality medicines; never attaches.

Item offsets follow static/items/read_item_resources.js. The combined expression
reader is independently bounded and never invokes target code. No restore amount
is inferred from name, tier or UI description.
"""
import hashlib,struct

ITEM_IDS=(9554016,9554017,9554018,9554019,9554020,9554021,9554052,9554057,9554070)

def read_vitality_items(rd,base,*,include_skills=True,byte_limit=96*1024*1024):
    if type(include_skills)is not bool:raise ValueError('Vitality skill scope')
    left=byte_limit
    def read(p,n):
        nonlocal left
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Vitality item read bounds')
        left-=n;value=rd(p,n)
        if len(value)!=n:raise ValueError('Short vitality item read')
        return value
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    def text(p):
        if not p:return ''
        out=b''
        for i in range(0,8192,16):
            part=read(p+i,16);out+=part
            if b'\0'in part:return out.split(b'\0',1)[0].decode('utf-8','strict')
        raise ValueError('Vitality item text bounds')
    def vector(raw,off,fmt='f',maximum=128):
        begin,end,cap=struct.unpack_from('<QQQ',raw,off);n=end-begin
        if n<0 or n%4 or n>maximum*4 or cap<end or cap-begin>maximum*16:raise ValueError('Vitality item cooldown vector bounds')
        return list(struct.unpack('<'+str(n//4)+fmt,read(begin,n)))if n else []
    world=u64(base+0x6ee5058-0x400000)
    if not world:raise ValueError('Original world unavailable')
    manager=u64(world+0x230)
    if not manager:raise ValueError('Original ItemTable unavailable')
    begin,end=struct.unpack('<QQ',read(manager+0x78,16));stride=0x6e8;size=end-begin
    if size<0 or size%stride or not 1<=size//stride<=100000 or size>left:raise ValueError('Vitality ItemTable bounds')
    rows=[]
    for start in range(0,size//stride,32):
        block=read(begin+start*stride,min(32,size//stride-start)*stride)
        for off in range(0,len(block),stride):
            raw=block[off:off+stride];tid=struct.unpack_from('<I',raw)[0]
            if tid not in ITEM_IDS:continue
            s32=lambda o:struct.unpack_from('<i',raw,o)[0]
            ptr=lambda o:struct.unpack_from('<Q',raw,o)[0]
            rows.append(dict(template_id=tid,source_table=0x230,index=start+off//stride,address=hex(begin+start*stride+off),
              name=text(ptr(8)),level_min=s32(0x18),level_max=s32(0x1c),use_num=s32(0xbc),skill_effect=s32(0xf0),
              use_condition=text(ptr(0xc0)),use_condition_fail_tip=text(ptr(0xc8)),other_effect=text(ptr(0xd8)),explain=text(ptr(0x4d0)),
              binding=s32(0x98),trade_bound=raw[0x9c],preprocess_type=s32(0xd0),extra_effect_type=s32(0xf8),
              cooldown=struct.unpack_from('<f',raw,0x150)[0],cooldown_vectors={hex(o):vector(raw,o)for o in(0x158,0x170,0x188)},
              characteristics=vector(raw,0x1a0,'i',64),count_limit_id=struct.unpack_from('<I',raw,0x1e0)[0],
              stack_limit=s32(0x280),ext_param_type=s32(0x284),type_param=s32(0x288),raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest()))
    cdrows=[];cd_error=None
    try:
        cd=u64(world+0x2050)
        if not cd:raise ValueError('Original SkillItemCDTable unavailable')
        first,last=struct.unpack('<QQ',read(cd+0x20,16));n=last-first
        if n<0 or n%8 or n>80000:raise ValueError('Original SkillItemCDTable bounds')
        for off in range(0,n,65536):
            for tid,sid in struct.iter_unpack('<ii',read(first+off,min(65536,n-off))):
                if tid in ITEM_IDS:cdrows.append(dict(template_id=tid,skill_id=sid))
    except ValueError as exc:cd_error=str(exc)
    skill_ids=sorted({r['skill_effect']for r in rows if r['skill_effect']>0})
    skills=None
    if include_skills and skill_ids:
        from static.identity.skill_effect_reader import read_identity_skills
        # Pass bounded callback so every heap/expression read shares this budget.
        skills=read_identity_skills(read,base,skill_ids,full_ids=skill_ids,byte_limit=left)
    return dict(schema='original-vitality-item-resource-rpm-v1',read_only=True,requested=list(ITEM_IDS),missing=sorted(set(ITEM_IDS)-{r['template_id']for r in rows}),
      item_table=hex(manager),scanned=size//stride,rows=rows,skill_item_cd=cdrows,skill_item_cd_error=cd_error,
      skills=skills,bytes_read=byte_limit-left)


def read_vitality_item_limits(rd,base,*,byte_limit=1024*1024):
    """Current ItemCountLimitTable, world+2E0; native24777D4 stride0x20.

    Reflection4B5E28B..4B5E723 defines the seven I32 fields. The eighth I32 at+1C is week_minute (native247823F); no reset
    defaults are inferred from old XML.
    """
    left=byte_limit
    def read(p,n):
        nonlocal left
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Vitality count-limit read bounds')
        left-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('Short vitality count-limit read')
        return b
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    world=u64(base+0x6ee5058-0x400000);table=u64(world+0x2e0)
    if not world or not table:raise ValueError('Native ItemCountLimitTable unavailable')
    header=read(table,0x38);begin,end,capacity=struct.unpack_from('<QQQ',header,0x20);size=end-begin
    if size<0 or size%0x20 or not 1<=size//0x20<=10000 or capacity<end or capacity-begin>0x20*40000:raise ValueError('Native ItemCountLimitTable bounds')
    rows=[]
    for pos in range(0,size,65536):
        block=read(begin+pos,min(65536,size-pos))
        for off in range(0,len(block),0x20):
            raw=block[off:off+0x20];fields=struct.unpack_from('<8i',raw)
            rows.append(dict(zip(('id','day_limit','week_limit','day_hour','day_minute','week_day','week_hour','week_minute'),fields),raw=raw.hex()))
    if len({r['id']for r in rows})!=len(rows):raise ValueError('Duplicate original item-count limit ID')
    return dict(schema='original-vitality-item-count-limits-rpm-v1',read_only=True,source_table=0x2e0,stride=0x20,header=header.hex(),
                rows=rows,requested=[5,10],missing=sorted({5,10}-{r['id']for r in rows}),bytes_read=byte_limit-left)


def read_vitality_item_details(rd,base,captured_rows,*,byte_limit=1024*1024):
    """Nine previously observed exact row indices: resolve qualification heaps.

    Does not trust retained pointer addresses. Re-reads the current table base and
    verifies every original ID at its retained index before reading its vectors.
    """
    if not isinstance(captured_rows,list)or len(captured_rows)!=len(ITEM_IDS):raise ValueError('Exact nine original vitality rows required')
    if {r['template_id']for r in captured_rows}!=set(ITEM_IDS):raise ValueError('Vitality original row identities')
    left=byte_limit
    def read(p,n):
        nonlocal left
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Vitality item detail bounds')
        left-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('Short vitality item detail')
        return b
    def text(p):
        if not p:return ''
        b=b''
        for i in range(0,8192,16):
            v=read(p+i,16);b+=v
            if b'\0'in v:return b.split(b'\0',1)[0].decode('utf-8','strict')
        raise ValueError('Vitality detail string bounds')
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    world=u64(base+0x6ee5058-0x400000);table=u64(world+0x230)
    begin,end=struct.unpack('<QQ',read(table+0x78,16));size=end-begin;stride=0x6e8
    if size<0 or size%stride or size>100000*stride:raise ValueError('Vitality detail table bounds')
    def vector(raw,off):
        b,e,c=struct.unpack_from('<QQQ',raw,off);n=e-b
        if n<0 or n%4 or n>256*4 or c<e or c-b>4096:raise ValueError('Vitality detail vector bounds')
        return list(struct.unpack('<'+str(n//4)+'i',read(b,n)))if n else []
    rows=[]
    for old in captured_rows:
        index=old['index']
        if type(index)is not int or not 0<=index<size//stride:raise ValueError('Original vitality row index bounds')
        raw=read(begin+index*stride,stride);tid=struct.unpack_from('<I',raw)[0]
        if tid!=old['template_id']:raise ValueError('Original vitality resource identity changed')
        rows.append(dict(template_id=tid,index=index,raw_sha256=hashlib.sha256(raw).hexdigest(),
            martial_art_demand=vector(raw,0x20),job_demand=vector(raw,0x38),sex_demand=vector(raw,0x50),
            batch_use_num_max=struct.unpack_from('<i',raw,0x100)[0],other_batch_effect=text(struct.unpack_from('<Q',raw,0xe0)[0]),
            other_client_effect=text(struct.unpack_from('<Q',raw,0xe8)[0]),gcd_group_ids=vector(raw,0x158)))
    return dict(schema='original-vitality-item-details-rpm-v1',read_only=True,rows=rows,bytes_read=byte_limit-left)
