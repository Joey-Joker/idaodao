"""Pure callback RPM reader for the original derived spell->CD key cache.

No process calls/native execution/hooks/writes. Parent owns exact client and
snapshot identity. Mirrors original1A35800 lookup, not a naming heuristic.
"""
import math,struct


def read_skill_cd_bindings(rd, base, skill_ids):
    ids=sorted(set(skill_ids))
    if not ids or len(ids)>6000 or any(type(v) is not int or not 0<v<2**31 for v in ids):
        raise ValueError('bounded original spell IDs')
    u64=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=u64(base+0x6ae5058)
    if not world:raise ValueError('world unavailable')
    cache=u64(world+0x22a8)
    if not cache:raise ValueError('original skill CD cache unavailable')
    buckets=u64(cache+8);count=struct.unpack('<I',rd(cache+0x10,4))[0]
    if not buckets or not 1<=count<=1000000:raise ValueError('CD hash bounds')
    sentinel=u64(buckets+8*count)
    rows=[];missing=[]
    for skill in ids:
        node=u64(buckets+8*(skill%count));seen=set()
        while node and node!=sentinel:
            if node in seen or len(seen)>=10000:raise ValueError('CD hash chain cycle/truncated')
            seen.add(node);raw=rd(node,0x30)
            key=struct.unpack_from('<I',raw)[0]
            if key==skill:break
            node=struct.unpack_from('<Q',raw,0x28)[0]
        else:node=0
        if not node or node==sentinel:missing.append(skill);continue
        native_cd_ms,cd_id=struct.unpack_from('<ii',raw,8)
        begin,end=struct.unpack_from('<QQ',raw,0x10);length=end-begin
        if not 0<cd_id<2**31 or native_cd_ms<0:
            raise ValueError('invalid original derived CD row')
        if length<0 or length>3072 or length%12:raise ValueError('CD group vector bounds')
        groups=[]
        if length:
            for group,duration,factor in struct.iter_unpack('<iff',rd(begin,length)):
                if not math.isfinite(duration) or not math.isfinite(factor):
                    raise ValueError('CD group nonfinite resource')
                groups.append({'id':group,'duration_ms':duration,'factor':factor})
        rows.append({'id':skill,'cd_id':cd_id,'native_cd_ms':native_cd_ms,
            'groups':groups,'original_node':hex(node),
            'source':'World+22A8 original1B06900 derived cache; key is used by1A35800'})
    if u64(base+0x6ae5058)!=world or u64(world+0x22a8)!=cache:
        raise ValueError('CD cache context changed during read')
    return {'schema':'original-skill-cd-bindings','version':1,'requested':ids,
        'rows':rows,'missing':missing,'truncated':False,'read_only':True}
