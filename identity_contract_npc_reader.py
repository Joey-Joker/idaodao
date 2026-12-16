"""Bounded supplied-RPM original NPC metadata, no attach/open/native execution.

Default25:14 actual contract publisher templates,10 lower-level treasure
templates, and the already proven original assassination broker20104578.
The parent may pass an explicit reviewed subset; at most64 IDs are accepted.
"""
import struct,hashlib
PUBLISHER_IDS=(1000003,1000009,1000015,1000021,1000048,1000049,1000050,1000052,1000054,
               20104717,20104718,20104719,20104726,20104727)
LOW_TREASURE_IDS=tuple(range(30103104,30103109))+tuple(range(30103154,30103159))
NPC_IDS=tuple(sorted((*PUBLISHER_IDS,*LOW_TREASURE_IDS,20104578)))

def read_npc_metadata(rd,base,ids=NPC_IDS,*,byte_limit=128*1024*1024):
    wanted=tuple(ids)
    if not 1<=len(wanted)<=64 or len(set(wanted))!=len(wanted)or any(type(i)is not int or not 0<i<2**31 for i in wanted):
        raise ValueError('exact bounded original NPC ID scope required')
    remaining=byte_limit
    def read(p,n):
        nonlocal remaining
        if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>remaining:raise ValueError('NPC supplied read bounds')
        remaining-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('NPC short supplied read')
        return b
    q=lambda p:struct.unpack('<Q',read(p,8))[0]
    def text(pointer):
        if not pointer:return None
        chunks=[]
        for off in range(0,1024,16):
            b=read(pointer+off,16);chunks.append(b)
            if b'\0'in b:return b''.join(chunks).split(b'\0',1)[0].decode('utf8','strict')
        raise ValueError('original NPC text bound')
    world=q(base+0x6ee5058-0x400000)
    if not world:raise ValueError('original NPC world unavailable')
    table=q(world+0x2f8)
    if not table:raise ValueError('original NpcTable unavailable')
    header=read(table+0x78,24);begin,end,cap=struct.unpack('<QQQ',header);stride=0x288;size=end-begin
    if(size<0 or size%stride or not 1<=size//stride<=200000 or cap<end or cap-begin>stride*800000 or size>remaining):
        raise ValueError('original NpcTable vector bounds')
    rows=[];found=set()
    for start in range(0,size//stride,100):
        block=read(begin+start*stride,min(100,size//stride-start)*stride)
        for off in range(0,len(block),stride):
            raw=block[off:off+stride];tid=struct.unpack_from('<I',raw)[0]
            if tid not in wanted:continue
            if tid in found:raise ValueError('duplicate requested original NPC ID')
            found.add(tid)
            rows.append(dict(id=tid,source_index=start+off//stride,raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
                symbol=text(struct.unpack_from('<Q',raw,8)[0]),name=text(struct.unpack_from('<Q',raw,0x10)[0]),
                level=struct.unpack_from('<i',raw,0x24)[0],attribute_template_id=struct.unpack_from('<i',raw,0x28)[0],
                type=struct.unpack_from('<i',raw,0x30)[0],avatar_id=struct.unpack_from('<i',raw,0xc4)[0],selectable=raw[0x27c]))
    if q(base+0x6ee5058-0x400000)!=world or q(world+0x2f8)!=table or read(table+0x78,24)!=header:
        raise ValueError('original NpcTable changed during read')
    return dict(schema='original-reviewed-npc-metadata-rpm-v1',read_only=True,requested=list(wanted),rows=rows,
        missing=sorted(set(wanted)-found),source_table=0x2f8,stride=stride,scanned=size//stride,header=header.hex(),
        bytes_read=byte_limit-remaining,evidence='retained original NpcTable reflection/layout; exact IDs, bounded pointer strings, stable owners/header; no load/execute')
