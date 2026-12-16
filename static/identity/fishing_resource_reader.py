"""Supplied ReadProcessMemory callback only. No process/native calls or writes.

Root may batch this into its owned one-shot reader. This module never executes a
capture by import. Region layout is from1F75B40/1F78E00; item layout from retained
read_item_resources.js; skill reader is the existing audited pure helper.
"""
import hashlib,struct

def read_fishing_region_groups(rd,base,expected_map,area_ids,*,byte_limit=8*1024*1024):
    ids=sorted(set(area_ids))
    if not ids or len(ids)>4096 or any(type(i)is not int or not 0<i<2**31 for i in ids):raise ValueError('Bounded exact area IDs required')
    left=byte_limit
    def read(p,n):
        nonlocal left
        if not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Fishing region read bounds')
        left-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('Short fishing region read')
        return b
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    at=lambda va:base+va-0x400000
    map_id=struct.unpack('<I',read(at(0x67ef9e4),4))[0]
    if map_id!=expected_map:raise ValueError('Owned current map changed')
    manager=u64(at(0x67efab8))
    if not manager:raise ValueError('Current area manager unavailable')
    header=read(manager,0xa0);buckets,count=struct.unpack_from('<QI',header,0x38)
    if not buckets or not 1<=count<=1000000:raise ValueError('Area manager hash bounds')
    sentinel=u64(buckets+count*8);rows=[];missing=[]
    for aid in ids:
        node=u64(buckets+(aid%count)*8);seen=set();found=None
        while node and node!=sentinel:
            if node in seen or len(seen)>=10000:raise ValueError('Area hash chain bounds')
            seen.add(node);raw=read(node,0xb0)
            key=struct.unpack_from('<i',raw)[0]
            if key==aid:found=(node,raw);break
            node=struct.unpack_from('<Q',raw,0xa8)[0]
        if found is None:missing.append(aid);continue
        node,raw=found;group=raw[8:0xa8]
        begin,end,cap=struct.unpack_from('<QQQ',group,8)
        size=end-begin
        if size<0 or size%0x60 or size>4096*0x60 or cap<end or cap-begin>16384*0x60:raise ValueError('Area OneArea vector bounds')
        values=[]
        for i in range(size//0x60):
            row=read(begin+i*0x60,0x60)
            area_id,shape,x,y,z=struct.unpack_from('<5i',row)
            if area_id!=aid or shape not in (0,1):raise ValueError('Area resource identity/shape mismatch')
            width,height,radius=struct.unpack_from('<3i',row,0x20)
            values.append(dict(area_id=area_id,shape=shape,x=x,y=y,z=z,half_x=height,half_y=width,radius=radius,
                               enable_region_height=row[0x14],region_height=struct.unpack_from('<i',row,0x18)[0],
                               region_height2=struct.unpack_from('<i',row,0x1c)[0],raw=row.hex()))
        rows.append(dict(area_id=aid,node=hex(node),group_id=struct.unpack_from('<i',group)[0],plane=struct.unpack_from('<i',group,4)[0],
                         raw_group=group.hex(),rows=values))
    if u64(at(0x67efab8))!=manager or struct.unpack('<I',read(at(0x67ef9e4),4))[0]!=expected_map:raise ValueError('Area manager/map changed during read')
    return dict(schema='original-fishing-area-rpm-v1',read_only=True,map_id=map_id,manager=hex(manager),manager_header=header.hex(),bucket_count=count,
                requested=ids,missing=missing,groups=rows,bytes_read=byte_limit-left)

def read_fishing_skill_resources(rd,base):
    from static.identity.skill_effect_reader import read_identity_skills
    # Exact original Lua literal IDs, no synthetic rank/variant arithmetic.
    return read_identity_skills(rd,base,[97085,97086,97087,97088],full_ids=[97085,97086,97087,97088])

def read_fishing_item_resources(rd,base,*,byte_limit=128*1024*1024,table_offsets=(0x230,),include_all_identity=False):
    requested={4024004,4024005,4024006,4024007,4024008,4024010,4024014,4024015,4024016,4024017,4024018,4024019,4024020,4024021,4024025,88113,88115}
    left=byte_limit
    def read(p,n):
        nonlocal left
        if not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Fishing item read bounds')
        left-=n;b=rd(p,n)
        if len(b)!=n:raise ValueError('Short fishing item read')
        return b
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    if not table_offsets or any(v not in (0x230,0x298,0x2b0)for v in table_offsets)or len(set(table_offsets))!=len(table_offsets):raise ValueError('Original item table literal offsets')
    if type(include_all_identity)is not bool:raise ValueError('Identity equipment scope flag')
    world=u64(base+0x6ee5058-0x400000)
    def text(p):
        if not p:return ''
        out=b''
        for i in range(0,2048,16):
            part=read(p+i,16);out+=part
            if b'\0'in part:return out.split(b'\0',1)[0].decode('utf-8','strict')
        raise ValueError('Fishing item string bounds')
    rows=[];stride=0x6e8;tables=[];total=0
    def vector(raw,off,maximum=128):
        b,e=struct.unpack_from('<QQ',raw,off);n=e-b
        if n<0 or n%4 or n>maximum*4:raise ValueError('Equipment qualification vector bounds')
        return list(struct.unpack('<'+str(n//4)+'i',read(b,n)))if n else []
    for table_offset in table_offsets:
      table=u64(world+table_offset)
      if not table:
        tables.append(dict(offset=table_offset,error='null native table'));continue
      begin,end=struct.unpack('<QQ',read(table+0x78,16));size=end-begin
      if size<0 or size%stride or not 0<=size//stride<=100000 or size>left:raise ValueError('Original ItemTable row bounds')
      count=size//stride;total+=count;tables.append(dict(offset=table_offset,pointer=hex(table),count=count))
      for start in range(0,count,32):
        block=read(begin+start*stride,min(32,count-start)*stride)
        for i in range(0,len(block),stride):
            raw=block[i:i+stride];tid=struct.unpack_from('<I',raw)[0]
            if tid not in requested and not(include_all_identity and table_offset==0x2b0):continue
            entry=dict(id=tid,index=start+i//stride,source_table=table_offset,kind='normal'if table_offset==0x230 else 'equipment',name=text(struct.unpack_from('<Q',raw,8)[0]),
                             min_level=struct.unpack_from('<i',raw,0x18)[0],max_level=struct.unpack_from('<i',raw,0x1c)[0],
                             ext_type=struct.unpack_from('<i',raw,0x284)[0],type_param=struct.unpack_from('<i',raw,0x288)[0],
                             raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
            if table_offset!=0x230:
                s32=lambda o:struct.unpack_from('<i',raw,o)[0]
                entry['equipment']=dict(positions=vector(raw,0x2a8),position_places=vector(raw,0x290),durability=s32(0x2ec),sex=vector(raw,0x50),careers=vector(raw,0x20),
                    martial_art_demand=vector(raw,0x20),job_demand=vector(raw,0x38),sex_demand=vector(raw,0x50),binding=s32(0x98),trade_bound=raw[0x9c],
                    use_condition=text(struct.unpack_from('<Q',raw,0xc0)[0]),use_condition_fail_tip=text(struct.unpack_from('<Q',raw,0xc8)[0]),preprocess_type=s32(0xd0),
                    extra_effect_type=s32(0xf8),expire_type=s32(0x1bc),expire_duration=s32(0x1c0),count_limit_id=struct.unpack_from('<I',raw,0x1e0)[0],
                    expire_type2=s32(0x1ec),expire_duration2=s32(0x1f0),stack_limit=s32(0x280),ext_param_type=s32(0x284),type_param=s32(0x288),
                    equip_career=s32(0x2cc),equip_careers=vector(raw,0x2d0),outside_avatar=raw[0x2c8],durable_type=s32(0x2e8),
                    property1=s32(0x3c8),attr_cond2=s32(0x3cc),attr_cond_param2=s32(0x3d0),property2=s32(0x3d4),attr_cond3=s32(0x3d8),attr_cond_param3=s32(0x3dc),property3=s32(0x3e0),
                    set_id=struct.unpack_from('<I',raw,0x4f4)[0],condition_types=vector(raw,0x618),equip_ext_type=s32(0x678),
                    characteristics=vector(raw,0x1a0,64))
            rows.append(entry)
    return dict(schema='original-fishing-item-rpm-v1',read_only=True,requested=sorted(requested),missing=sorted(requested-{r['id']for r in rows}),rows=rows,tables=tables,scanned=total,bytes_read=byte_limit-left)

def read_fishing_equipment_resources(rd,base,*,include_all_identity=False):
    """Exact retained weapon-reader table offsets: Equipment298/IdentityEquip2B0."""
    return read_fishing_item_resources(rd,base,table_offsets=(0x298,0x2b0),include_all_identity=include_all_identity)
