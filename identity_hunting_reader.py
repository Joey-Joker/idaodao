"""Supplied-RPM read callback only. Does not open a process or execute code."""
import hashlib,struct
REWARD_IDS=(530032,530033,530034,2210005,2210006,2210009,10520038)
CAPTURE_IDS=tuple(range(30102001,30102009))+(30101001,30101002,30101003)

def read_hunting_mode_buffs(rd,base,*,byte_limit=16*1024*1024):
    """Find actual original Buff IDs whose native type(+70) is1140.

    Native48C2C00 table world2F0/hash90, original Add/Remove consumer
    1A0F9A4/1A0FE9C. Type1140 is deliberately NOT treated as a Buff ID.
    Supplied read callback only; no process opening or native execution.
    """
    remaining=byte_limit
    def read(p,n):
        nonlocal remaining
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>remaining:raise ValueError('hunting buff read bounds')
        remaining-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('short hunting buff read')
        return b
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    world=u64(base+0x6ae5058);manager=u64(world+0x2f0);header=read(manager+0x90,24)
    buckets,count=struct.unpack_from('<QI',header,8)
    if not 1<=count<=100000:raise ValueError('hunting buff hash bucket bounds')
    def text(p):
        if not p:return ''
        chunks=[]
        for i in range(0,4096,16):
            b=read(p+i,16);chunks.append(b)
            if b'\0'in b:return b''.join(chunks).split(b'\0',1)[0].decode('utf8','strict')
        raise ValueError('hunting buff text bounds')
    seen=set();rows=[]
    for i in range(count):
        node=u64(buckets+i*8);chain=0
        while node:
            if node in seen:break
            seen.add(node);chain+=1
            if chain>10000 or len(seen)>100000:raise ValueError('hunting buff hash node bounds')
            b=read(node,24);bid=struct.unpack_from('<I',b)[0];definition,nextnode=struct.unpack_from('<QQ',b,8)
            if definition:
                prefix=read(definition,0xc0)
                if struct.unpack_from('<I',prefix,0)[0]!=bid:raise ValueError('hunting buff row ID mismatch')
                if struct.unpack_from('<I',prefix,0x70)[0]==1140:
                    rows.append(dict(id=bid,type=1140,raw=prefix.hex(),raw_sha256=hashlib.sha256(prefix).hexdigest(),
                        name=text(struct.unpack_from('<Q',prefix,8)[0]),description=text(struct.unpack_from('<Q',prefix,16)[0])))
            node=nextnode
    if u64(base+0x6ae5058)!=world or u64(world+0x2f0)!=manager or read(manager+0x90,24)!=header:raise ValueError('hunting buff owner changed')
    return dict(schema='original-hunting-mode-buff-type-rpm-v1',read_only=True,rows=rows,scanned=len(seen),bytes_read=byte_limit-remaining)

def read_hunting_trap_table(rd,base,*,byte_limit=1024*1024):
    """Original reflection1CB1D75 world318,48DDC01 vector78, row upper38.

   64B row includes16B QSSmallString at8; stride64 follows the final field at38
    plus4B and the original pointer/SSO8B alignment. Bounds
    fail closed; no native function is invoked or guessed pointer followed.
    """
    remaining=byte_limit
    def read(p,n):
        nonlocal remaining
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>remaining:raise ValueError('hunting trap read bounds')
        remaining-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('short hunting trap read')
        return b
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    world=u64(base+0x6ee5058-0x400000)
    if not world:raise ValueError('original hunting world missing')
    table=u64(world+0x318)
    if not table:raise ValueError('original AnimalTrapTable missing')
    header=read(table,0x90);begin,end,capacity=struct.unpack_from('<QQQ',header,0x78);size=end-begin;stride=0x40
    if size<0 or size%stride or not 1<=size//stride<=10000 or capacity<end or capacity-begin>stride*40000 or size>remaining:raise ValueError('original AnimalTrap vector bounds')
    rows=[]
    for start in range(0,size,65536):
        block=read(begin+start,min(65536,size-start))
        for offset in range(0,len(block),stride):
            raw=block[offset:offset+stride];tid=struct.unpack_from('<I',raw)[0];tag=raw[23]
            length=struct.unpack_from('<I',raw,16)[0]if tag&128 else 15-tag
            if not 0<=length<=8192:raise ValueError('original trap name bounds')
            text=read(struct.unpack_from('<Q',raw,8)[0],length)if tag&128 and length else raw[8:8+length]
            fields=dict(zip(('nEffectTimeSec','nEffectRange','nCaptureRate1','nCaptureRate2','nCaptureRatePreyer','nCaptureRateReptile','nCaptureRateRare','nCaptureLvLowerLimit','nCaptureLvUpperLimit'),struct.unpack_from('<9i',raw,0x18)))
            rows.append(dict(dwAnimalTrapID=tid,szGeneralDesc=text.decode('utf8','strict'),index=(start+offset)//stride,raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),**fields))
    if len({r['dwAnimalTrapID']for r in rows})!=len(rows):raise ValueError('original trap duplicate ID')
    if u64(base+0x6ee5058-0x400000)!=world or u64(world+0x318)!=table or read(table,0x90)!=header:raise ValueError('original trap table owner changed')
    return dict(schema='original-hunting-trap-table-rpm-v1',read_only=True,source_table=0x318,stride=stride,rows=rows,bytes_read=byte_limit-remaining)

def read_hunting_reward_items(rd,base,*,include_capture=False,include_skills=False,byte_limit=96*1024*1024):
    if type(include_capture)is not bool or type(include_skills)is not bool:raise ValueError('hunting capture read scope')
    wanted=set(REWARD_IDS)|set(CAPTURE_IDS if include_capture else())
    remaining=byte_limit
    def read(p,n):
        nonlocal remaining
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>remaining:raise ValueError('hunting reward read bounds')
        remaining-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('short hunting reward read')
        return b
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    def text(p):
        if not p:return ''
        parts=[]
        for n in range(0,8192,16):
            b=read(p+n,16);parts.append(b)
            if b'\0'in b:return b''.join(parts).split(b'\0',1)[0].decode('utf8','strict')
        raise ValueError('hunting reward string bounds')
    world=u64(base+0x6ee5058-0x400000)
    if not world:raise ValueError('original hunting world missing')
    table=u64(world+0x230);header=read(table+0x78,16);begin,end=struct.unpack('<QQ',header);size=end-begin;stride=0x6e8
    if size<0 or size%stride or not 1<=size//stride<=100000 or size>remaining:raise ValueError('original normal item table bounds')
    rows=[]
    for start in range(0,size//stride,32):
        block=read(begin+start*stride,min(32,size//stride-start)*stride)
        for off in range(0,len(block),stride):
            raw=block[off:off+stride];tid=struct.unpack_from('<I',raw)[0]
            if tid not in wanted:continue
            ptr=lambda o:struct.unpack_from('<Q',raw,o)[0]
            rows.append(dict(template_id=tid,index=start+off//stride,name=text(ptr(8)),explain=text(ptr(0x4d0)),
                use_condition=text(ptr(0xc0)),other_effect=text(ptr(0xd8)),skill_effect=struct.unpack_from('<I',raw,0xf0)[0],
                binding=struct.unpack_from('<i',raw,0x98)[0],stack_limit=struct.unpack_from('<i',raw,0x280)[0],
                ext_param_type=struct.unpack_from('<i',raw,0x284)[0],type_param=struct.unpack_from('<i',raw,0x288)[0],
                raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest()))
    if u64(base+0x6ee5058-0x400000)!=world or u64(world+0x230)!=table or read(table+0x78,16)!=header:raise ValueError('hunting item resource owner changed')
    skills=None;ids=sorted({r['skill_effect']for r in rows if r['skill_effect']>0})
    if include_skills and ids:
        from static.identity.skill_effect_reader import read_identity_skills
        skills=read_identity_skills(read,base,ids,full_ids=ids,byte_limit=remaining)
    return dict(schema='original-hunting-reward-candidates-rpm-v1',read_only=True,source_table=0x230,stride=stride,requested=sorted(wanted),
        missing=sorted(wanted-{r['template_id']for r in rows}),rows=rows,skills=skills,bytes_read=byte_limit-remaining)
