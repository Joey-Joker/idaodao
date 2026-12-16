"""Fixed6 cached behaviors+11 tails, supplied-reader only, no process APIs.

Exact positive-ID buckets are proved by49F14D0->8D4050 and the prior SkillData
lookup. QS conditions reuse the unchanged original11-skill collector. Client
Lua remains source text, never evaluated. Unknown event objects retain only
their8-byte vtable: some native types are16B, so a guessed20/64B read is unsafe.
"""
import hashlib,math,struct,time
from static.combat.gaibang_skill_condition_reader import read_gaibang_conditions,SKILL_IDS

BEHAVIOR_IDS=(134001,134002,134004,134005,134006,134007)
READ_LIMIT=960*1024


def read_gaibang_phases(rd,base,*,max_seconds=10,clock=time.monotonic):
    if type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('Exact module base required')
    if type(max_seconds)not in(int,float) or not .1<=max_seconds<=10:raise ValueError('Phase read deadline bound')
    started=clock();deadline=started+max_seconds;remaining=READ_LIMIT;tracked={}
    def read(p,n,*,track=False):
        nonlocal remaining
        if clock()>deadline:raise ValueError('Gaibang phase10second deadline')
        if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<=n<=65536 or p+n>0x800000000000 or n>remaining:raise ValueError('Gaibang phase byte/address bounds')
        remaining-=n;raw=rd(p,n)
        if type(raw)is not bytes or len(raw)!=n:raise ValueError('Partial supplied phase read')
        if track:
            key=(p,n)
            if key in tracked and tracked[key]!=raw:raise ValueError('Phase resource changed while decoding')
            tracked[key]=raw
        return raw
    def u64(p,track=False):return struct.unpack('<Q',read(p,8,track=track))[0]
    def u32(p,track=False):return struct.unpack('<I',read(p,4,track=track))[0]
    def vector(p,stride,maximum):
        raw=read(p,24,track=True);b,e,c=struct.unpack('<QQQ',raw)
        if not b and not e and not c:return []
        if not b or e<b or c<e or (e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('Phase vector bounds')
        return list(range(b,e,stride))
    def source_string(p):
        if not p:return None
        raw=b''
        for off in range(0,8192,16):
            part=read(p+off,16,track=True);raw+=part
            if b'\0'in part:return raw.split(b'\0',1)[0].decode('utf8',errors='strict')
        raise ValueError('Client Lua source exceeds8192B')
    conditions=read_gaibang_conditions(read,base,max_seconds=max(.1,deadline-clock()),clock=clock)
    if conditions['missing'] or conditions['expression_errors']:raise ValueError('Complete fixed11 original condition resources required')
    world=u64(base+0x6ae5058,True);skill_manager=u64(world+0x190,True)
    tails=[]
    for r in conditions['rows']:
        definition=int(r['definition'],16)
        if read(definition,0x1a4,track=True).hex()!=r['raw_hex']:raise ValueError('Original skill prefix changed')
        raw=read(definition+0x21c,20,track=True);stage=struct.unpack_from('<I',raw)[0];s=raw[4:]
        flags=struct.unpack_from('<I',s,12)[0];value={"raw_hex":s.hex(),"flags":flags}
        if flags&0x80000000:
            pointer=struct.unpack_from('<Q',s)[0];value.update(storage='indirect',pointer=hex(pointer),value=source_string(pointer))
        else:
            value.update(storage='inline',value=s.split(b'\0',1)[0].decode('utf8',errors='strict'))
        tails.append(dict(id=r['id'],definition=r['definition'],client_lua_stage=stage,client_lua=value,
            raw_21c_to230_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
            source_evaluation=False,selection=r['selection'],functions=r['functions'],behavior_id=r['behaviorID']))
    manager=u64(world+0x1a0,True)
    if not manager:raise ValueError('Cached SkillBehavior manager unavailable')
    buckets=u64(manager+0xa0,True);count=u32(manager+0xa8,True)
    if not buckets or not 1<=count<=1000000:raise ValueError('Behavior hash header bounds')
    definitions={};lookup=[];nodes={}
    for bid in BEHAVIOR_IDS:
        index=bid%count;head=u64(buckets+index*8,True);node=head;seen=set();definition=0
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Exact behavior chain cyclic/over128')
            seen.add(node)
            if node not in nodes:nodes[node]=read(node,24,track=True)
            key,pointer,next_node=struct.unpack('<I4xQQ',nodes[node])
            if key==bid:definition=pointer;break
            node=next_node
        lookup.append(dict(id=bid,bucket_index=index,head=hex(head),node=hex(node)if definition else None))
        if definition:definitions[bid]=definition
    rows=[];total_events=0;animation_count=0;unknown_count=0
    for bid,p in definitions.items():
        raw=read(p,0x80,track=True);row=dict(id=bid,definition=hex(p),raw_hex=raw.hex(),
            raw_sha256=hashlib.sha256(raw).hexdigest(),elements=[])
        for el in vector(p+0x60,0x68,64):
            raw_el=read(el,0x68,track=True);usage,signature=struct.unpack_from('<II',raw_el)
            element=dict(usage=usage,signature=signature,raw_hex=raw_el.hex(),groups=[]);row['elements'].append(element)
            for name,off in (('attacker',8),('defender',0x20),('puppet',0x38),('affected',0x50)):
                group=dict(name=name,strikes=[]);element['groups'].append(group)
                for st in vector(el+off,0x60,64):
                    raw_st=read(st,0x60,track=True);at,kind=struct.unpack_from('<fI',raw_st)
                    if not math.isfinite(at):raise ValueError('Nonfinite original strike time')
                    strike=dict(time=at,strike_type=kind,raw_hex=raw_st.hex(),compact_cases=[]);group['strikes'].append(strike)
                    for cs in vector(st+0x48,0x58,32):
                        raw_case=read(cs,0x58,track=True)
                        case=dict(case_type=struct.unpack_from('<I',raw_case)[0],size_flags=list(raw_case[4:7]),
                            raw_hex=raw_case.hex(),events=[]);strike['compact_cases'].append(case)
                        atom=cs+8;ptr_rows=vector(atom+8,8,512);descriptors=vector(atom+0x20,4,128);pointers=[]
                        for q in ptr_rows:pointers.append(u64(q,True))
                        case['event_pointer_values']=[hex(p)for p in pointers];case['type_descriptors_raw_hex']=[]
                        consumed=0
                        for d in descriptors:
                            desc=read(d,4,track=True);typ=desc[0];n=struct.unpack_from('<H',desc,2)[0]
                            case['type_descriptors_raw_hex'].append(desc.hex())
                            if consumed+n>len(pointers):raise ValueError('Compact behavior event count bounds')
                            for address in pointers[consumed:consumed+n]:
                                total_events+=1
                                if total_events>4096:raise ValueError('Total behavior event bound')
                                if not address:raise ValueError('Null original event pointer')
                                # No unproved object overread for key/QS/etc events.
                                size=20 if typ==0 else 8;data=read(address,size,track=True)
                                event=dict(type=typ,address=hex(address),descriptor_raw_hex=desc.hex(),
                                    raw_hex=data.hex(),raw_size=size,vtable=hex(struct.unpack_from('<Q',data)[0]))
                                if typ==0:
                                    left,duration=struct.unpack_from('<ff',data,12)
                                    if not math.isfinite(left)or not math.isfinite(duration):raise ValueError('Nonfinite original Animation timing')
                                    event.update(signature=struct.unpack_from('<H',data,8)[0],enabled=data[10],
                                        left_time=left,time=duration,timing_layout='original_type0_Animation')
                                    animation_count+=1
                                else:
                                    event.update(timing_layout='unknown_type_specific_layout',
                                        unknown='Vtable8B only;no assumed common20B size/timing or callback execution.')
                                    unknown_count+=1
                                case['events'].append(event)
                            consumed+=n
                        if consumed!=len(pointers):raise ValueError('Unconsumed compact behavior event pointers')
        rows.append(row)
    # Recheck all fixed metadata/source/event bytes, including source text.
    for(p,n),raw in tracked.items():
        if read(p,n)!=raw:raise ValueError('Cached phase/source metadata changed after read')
    if u64(base+0x6ae5058)!=world or u64(world+0x190)!=skill_manager or u64(world+0x1a0)!=manager:raise ValueError('Original resource scope changed')
    return dict(schema='original-gaibang13400001-phase-resources-v1',read_only=True,
        requested_skills=list(SKILL_IDS),requested_behaviors=list(BEHAVIOR_IDS),stable=True,truncated=False,
        missing_behaviors=[i for i in BEHAVIOR_IDS if i not in definitions],conditions=conditions,
        skill_tails=tails,behaviors=dict(rows=rows,lookup=lookup,manager=hex(manager),buckets=hex(buckets),bucket_count=count,scanned_nodes=len(nodes)),
        summary=dict(events=total_events,type0_animations=animation_count,unknown_events=unknown_count),
        read_byte_limit=READ_LIMIT,read_bytes=READ_LIMIT-remaining,remaining_byte_budget=remaining,
        client_lua_evaluated=False,native_calls=False,process_writes=False,
        limits=['Original event/Animation times are source facts,not original server phase dispatch.',
            'Non-type0 objects expose only proved8-byte vtable;unknown timing/size/fields stay unknown.',
            'Client Lua source is retained,never compiled/evaluated.',
            'The original ordered child vector is neither forced first-child nor automatically executed by this collector.'])
