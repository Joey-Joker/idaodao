"""Pure bounded FullSkill RPM reader; caller supplies read-only rd(address,n).

No process operations, native calls, hooks or writes. Same offsets as the
already audited careers/read_all_career_skills.js; retains exact original
words/selection/cooldown/cost/behavior and declared-subskill closure only.
"""
import hashlib,struct,time


def read_dungeon_skills(rd, base, requested, *, max_requested=512, retain_raw=False, max_seconds=None, clock=time.monotonic):
    if type(max_requested) is not int or not 1<=max_requested<=4096:raise ValueError('skill request capacity bound')
    if type(retain_raw) is not bool:raise ValueError('raw retention flag')
    if max_seconds is not None and (type(max_seconds) not in (int,float) or not .1<=max_seconds<=20):raise ValueError('skill deadline bound')
    deadline=None if max_seconds is None else clock()+max_seconds
    def budget():
        if deadline is not None and clock()>deadline:raise ValueError('skill read deadline exceeded')
    requested=sorted(set(requested))
    if not requested or len(requested)>max_requested or any(type(v) is not int or not 0<v<2**31 for v in requested):
        raise ValueError('bounded exact skill IDs required')
    def u64(p):return struct.unpack('<Q',rd(p,8))[0]
    def u32(p):return struct.unpack('<I',rd(p,4))[0]
    def vec(p,floating=False):
        begin,end=struct.unpack('<QQ',rd(p,16));size=end-begin
        if size<0 or size>4096 or size%4:raise ValueError('skill vector bounds')
        if not size:return {'values':[]}
        return {'values':list(struct.unpack('<'+str(size//4)+('f' if floating else 'i'),rd(begin,size)))}
    world=u64(base+0x6ae5058)
    if not world:raise ValueError('world unavailable')
    manager=u64(world+0x190)
    if not manager:raise ValueError('skill manager unavailable')
    buckets=u64(manager+0x98);count=u32(manager+0xa0)
    if not buckets or not 1<=count<=1000000:raise ValueError('skill hash bounds')
    definitions={};seen=set();scanned=0
    # Single bucket-pointer read minimizes RPM calls, still bounded8MB.
    bucket_rows=struct.unpack('<'+str(count)+'Q',rd(buckets,8*count))
    for node in bucket_rows:
        chain=0
        while node:
            if node in seen:break
            if chain>=10000 or scanned>=500000:raise ValueError('skill hash scan truncated')
            if scanned%128==0:budget()
            seen.add(node);chain+=1;scanned+=1
            raw=rd(node,24)
            skill=struct.unpack_from('<I',raw)[0]
            definition,next_node=struct.unpack_from('<QQ',raw,8)
            if skill in definitions and definitions[skill]!=definition:
                raise ValueError('contradictory skill definition')
            definitions[skill]=definition;node=next_node
    rows=[];missing=[];done=set();todo=[(v,0) for v in requested]
    while todo:
        budget()
        skill,depth=todo.pop(0)
        if skill in done:continue
        if len(done)>=6000:raise ValueError('subskill closure truncated')
        done.add(skill);definition=definitions.get(skill)
        if not definition:missing.append(skill);continue
        raw=rd(definition,0x1a4)
        words=list(struct.unpack_from('<32I',raw))
        # A stale/incompatible definition pointer must not silently become row.
        if words[0]!=skill:raise ValueError('FullSkill record ID mismatch')
        i32=lambda o:struct.unpack_from('<i',raw,o)[0]
        f32=lambda o:struct.unpack_from('<f',raw,o)[0]
        ptr=lambda o:hex(struct.unpack_from('<Q',raw,o)[0])
        subs=vec(definition+0x80)
        row={'id':skill,'definition':hex(definition),'words':words,
          'group_at8':words[2],'byte_at28':raw[0x28],
          'subSkills':subs,'behaviorID':struct.unpack_from('<I',raw,0x1a0)[0],
          'costMP':i32(0xf4),'logicFunction':ptr(0x190),'preCastFunction':ptr(0x188),
          'selection':{'cooperatorType':i32(0xb0),'refPoint':i32(0xb4),'method':i32(0xb8),
             'connectivity':i32(0xbc),'modelType':i32(0xc0),'range':f32(0xd0),
             'identity':i32(0xec),'distanceMin':i32(0x108),'distanceMax':i32(0x10c)},
          'cdCheckType':i32(0x128),'cdLength':f32(0x12c),'noCDCount':i32(0x130),
          'gcdGroups':vec(definition+0x138),'gcdLengths':vec(definition+0x150,True),
          'gcdFactors':vec(definition+0x168,True)}
        rows.append(row)
        if retain_raw:row.update(raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),raw_size=len(raw))
        if subs['values']:
            if depth>=8:raise ValueError('subskill depth truncated')
            for sub in subs['values']:
                if type(sub) is not int or not 0<sub<2**31:raise ValueError('invalid declared subskill')
                todo.append((sub,depth+1))
    if u64(base+0x6ae5058)!=world or u64(world+0x190)!=manager:
        raise ValueError('resource world/manager changed during read')
    if u64(manager+0x98)!=buckets or u32(manager+0xa0)!=count:raise ValueError('skill hash header changed during read')
    return {'schema_version':1,'requested':requested,'scanned':scanned,'missing':sorted(missing),
        'truncated':False,'rows':rows,'scope':'exact FullSkill rows plus <=8-depth declared subSkills only; no compiled Logic execution'}
