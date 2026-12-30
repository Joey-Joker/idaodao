"""Bounded original Atlas condition definitions through a supplied RPM callback.

No process access, native calls or writes. Caller owns process/build/role guards.
This reads the proven minimum 0x1c-byte row prefix, not an inferred row stride.
"""
import hashlib
import struct

CONDITION_IDS=(9,10001,10002,10004,10005,10006,11600,11603,11616,11617,13104,13105)
WORLD_VA=0x6EE5058
TABLE_OFFSET=0x7B8


def read_atlas_conditions(rd,base,*,byte_limit=1024*1024):
    """Return the 12 literal Jiangnan Atlas conditions, or explicit missing IDs.

    Getter 1FA8A40: sentinel=table+B8, root=sentinel+10; node key+20,
    row pointer+28. Comparator 7F5260 is signed less-than. Importantly this
    native tree stores the greater-key branch at +0 and smaller at +8.
    """
    if type(base)is not int or not 0x10000<=base<0x800000000000:
        raise ValueError('Atlas condition module base')
    if type(byte_limit)is not int or not 1<=byte_limit<=1024*1024:
        raise ValueError('Atlas condition byte budget')
    remaining=byte_limit
    def read(p,n):
        nonlocal remaining
        if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<n<=65536 or n>remaining or p+n>0x800000000000:
            raise ValueError('Atlas condition read bounds')
        remaining-=n
        result=rd(p,n)
        if not isinstance(result,bytes)or len(result)!=n:
            raise ValueError('Short Atlas condition read')
        return result
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    world=u64(base+WORLD_VA-0x400000)
    if not world:raise ValueError('Original world unavailable')
    table=u64(world+TABLE_OFFSET)
    if not table:raise ValueError('Original condition table unavailable')
    sentinel=table+0xB8
    root=u64(sentinel+0x10)
    rows=[];missing=[];nodes={}
    for requested in CONDITION_IDS:
        current=root;seen=set();lower=-(1<<31)-1;upper=1<<31
        while current:
            if current==sentinel or current in seen or len(seen)>=128:
                raise ValueError('Atlas condition tree cycle/depth')
            seen.add(current)
            raw=read(current,0x30)
            old=nodes.setdefault(current,raw)
            if old!=raw:raise ValueError('Atlas condition tree changed')
            greater,smaller=struct.unpack_from('<QQ',raw)
            key=struct.unpack_from('<i',raw,0x20)[0]
            if not lower<key<upper:raise ValueError('Atlas condition tree ordering')
            if key==requested:
                address=struct.unpack_from('<Q',raw,0x28)[0]
                prefix=read(address,0x1C)
                row_id=struct.unpack_from('<i',prefix)[0]
                if row_id!=requested:raise ValueError('Atlas condition row ID mismatch')
                kind,p1,p2,p3=struct.unpack_from('<4i',prefix,0xC)
                rows.append(dict(id=requested,condition_type=kind,parameters=[p1,p2,p3],
                    address=hex(address),node=hex(current),raw=prefix.hex(),
                    raw_sha256=hashlib.sha256(prefix).hexdigest()))
                break
            if key<requested:lower=key;current=greater
            else:upper=key;current=smaller
        else:missing.append(requested)
    # Detect pointer/tree mutation as well as changes in traversed nodes/rows.
    if u64(base+WORLD_VA-0x400000)!=world or u64(world+TABLE_OFFSET)!=table or u64(sentinel+0x10)!=root:
        raise ValueError('Original Atlas condition table changed')
    for p,raw in nodes.items():
        if read(p,len(raw))!=raw:raise ValueError('Atlas condition tree changed')
    for row in rows:
        if read(int(row['address'],16),0x1C).hex()!=row['raw']:
            raise ValueError('Atlas condition row changed')
    return dict(schema='original-atlas-condition-prefix-rpm-v1',read_only=True,
        requested=list(CONDITION_IDS),missing=missing,rows=rows,world=hex(world),
        table=hex(table),root=hex(root),source_table=TABLE_OFFSET,
        row_prefix_size=0x1C,bytes_read=byte_limit-remaining,
        limitations=['Condition kind/parameters are original resource data, not a claim that a player satisfies them.',
                      'No strings, full row stride, achievements or current weather are inferred.'])
