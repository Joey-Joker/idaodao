"""Five fixed cached-resource batches; supplied-reader only, no process APIs.

Unknown event objects expose only their vtable and bounded original-image RTTI.
Only independently proved motion layouts expose body fields. No native function,
getter, script or resource loader is invoked, and no automatic combo is inferred.
"""
import hashlib,math,struct,time

BATCHES=('later_basic_motion','gaibang_transition_phases','shaolin_basic_damage_sources','gaibang_keyframes','shaolin_basic_buff_ids')
BUFF_BATCH='shaolin_basic_buff_ids'
KEYFRAME_BATCHES=frozenset(('shaolin_basic_damage_sources','gaibang_keyframes'))
PAIRS={
 'later_basic_motion':((18101301,181013),(18101401,181014),(16105201,161052),(16105301,161053),(17100201,171002),(17100301,171003)),
 'gaibang_transition_phases':((13118101,131181),(13118201,131182),(13118401,131184),(13118301,131183),(13118501,131185)),
 'shaolin_basic_damage_sources':((11001101,11001101),(11001201,11001201),(11001301,11001301)),
 'gaibang_keyframes':((13118101,131181),(13118201,131182),(13118301,131183)),
 'shaolin_basic_buff_ids':((11001101,11001101),(11001201,11001201),(11001301,11001301))}
TYPED={0:(0x5380140,20),3:(0x537fa20,24),5:(0x537fa50,40),6:(0x537fa38,56),80:(0x537f708,24)}
READ_LIMIT=960*1024

def read_basic_motion(rd,base,batch,*,max_seconds=10,clock=time.monotonic):
 if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic motion batch required')
 if type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('Exact module base required')
 if type(max_seconds)not in(int,float)or not .1<=max_seconds<=10:raise ValueError('Bounded deadline required')
 deadline=clock()+max_seconds;remaining=READ_LIMIT;tracked={};nodes={};rttis={};total_events=0
 def read(p,n,track=True):
  nonlocal remaining
  if clock()>deadline:raise ValueError('Basic motion deadline')
  if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<=n<=65536 or p+n>0x800000000000 or n>remaining:raise ValueError('Basic motion byte/address bounds')
  remaining-=n;raw=rd(p,n)
  if type(raw)is not bytes or len(raw)!=n:raise ValueError('Partial supplied motion read')
  if track:
   if(p,n)in tracked and tracked[p,n]!=raw:raise ValueError('Motion resource changed during capture')
   tracked[p,n]=raw
  return raw
 def q(p):return struct.unpack('<Q',read(p,8))[0]
 def u(p):return struct.unpack('<I',read(p,4))[0]
 def finite(v):
  if not math.isfinite(v):raise ValueError('Nonfinite original resource')
  return v
 def vector(p,stride,maximum):
  b,e,c=struct.unpack('<QQQ',read(p,24))
  if not b and not e and not c:return []
  if not b or e<b or c<e or(e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('Motion vector bounds')
  return list(range(b,e,stride))
 def original(p,n):
  if not base<=p or p+n>base+0x8000000:raise ValueError('RTTI original image bounds')
  return read(p,n)
 def rtti(vtable):
  if vtable in rttis:return rttis[vtable]
  raw=original(vtable-8,8);col=struct.unpack('<Q',raw)[0];cr=original(col,24)
  signature,offset,constructor,td,cd,self_rva=struct.unpack('<6I',cr)
  if signature!=1 or base+self_rva!=col:raise ValueError('Original image-relative RTTI locator required')
  type_descriptor=base+td;original(type_descriptor,16);name=b''
  for i in range(128):
   part=original(type_descriptor+16+i,1)
   if part==b'\0':break
   name+=part
  else:raise ValueError('Bounded RTTI name unterminated')
  name=name.decode('ascii',errors='strict')
  if not name.startswith('.?A')or not name.endswith('@@'):raise ValueError('Original decorated RTTI name required')
  result=dict(vtable_va=hex(vtable-base+0x400000),vtable_minus8_raw=raw.hex(),col_va=hex(col-base+0x400000),
   col_raw=cr.hex(),type_descriptor_va=hex(type_descriptor-base+0x400000),rtti_name=name)
  rttis[vtable]=result;return result
 def lookup(buckets,count,key,label):
  node=q(buckets+(key%count)*8);seen=set()
  while node:
   if node in seen or len(seen)>=128:raise ValueError('Exact '+label+' chain cyclic/over128')
   seen.add(node)
   if node not in nodes:nodes[node]=read(node,24)
   actual,p,nxt=struct.unpack('<I4xQQ',nodes[node])
   if actual==key:return p
   node=nxt
  return 0
 world=q(base+0x6ae5058)
 if not world:raise ValueError('Static world unavailable')
 sm=q(world+0x190);bm=q(world+0x1a0)
 if not sm or not bm:raise ValueError('Cached resource managers unavailable')
 sb,sc=q(sm+0x98),u(sm+0xa0);bb,bc=q(bm+0xa0),u(bm+0xa8)
 if not sb or not bb or not 1<=sc<=1000000 or not 1<=bc<=1000000:raise ValueError('Exact resource hash bounds')
 rows=[];missing_skills=[];missing_behaviors=[]
 for sid,bid in PAIRS[batch]:
  definition=lookup(sb,sc,sid,'skill')
  if not definition:missing_skills.append(sid);continue
  raw=read(definition,0x238)
  if struct.unpack_from('<I',raw)[0]!=sid or struct.unpack_from('<I',raw,0x1a0)[0]!=bid:raise ValueError('Fixed skill/behavior mapping mismatch')
  group,sn,param=struct.unpack_from('<iif',raw,0x98);finite(param)
  row=dict(skill=sid,behavior=bid,definition=hex(definition),raw_fullskill_hex=raw.hex(),
   group=dict(type=struct.unpack_from('<i',raw,0x78)[0],id=group,sequence_number=sn,parameter=param,parameter_unit=None),
   direction=struct.unpack_from('<I',raw,0xc8)[0],direction_offset=finite(struct.unpack_from('<f',raw,0xcc)[0]),elements=[])
  rows.append(row);bp=lookup(bb,bc,bid,'behavior')
  if not bp:missing_behaviors.append(bid);row['motion_status']='UNKNOWN_CACHED_BEHAVIOR_MISSING';continue
  row['behavior_definition']=hex(bp);row['raw_behavior_hex']=read(bp,0x80).hex()
  for el in vector(bp+0x60,0x68,64):
   er=read(el,0x68);usage,signature=struct.unpack_from('<II',er)
   element=dict(usage=usage,signature=signature,raw_hex=er.hex(),groups=[]);row['elements'].append(element)
   for name,off in(('attacker',8),('defender',0x20),('puppet',0x38),('affected',0x50)):
    group_row=dict(name=name,strikes=[]);element['groups'].append(group_row)
    for st in vector(el+off,0x60,64):
     sr=read(st,0x60);at,kind=struct.unpack_from('<fI',sr);finite(at)
     strike=dict(time=at,strike_type=kind,raw_hex=sr.hex(),cases=[]);group_row['strikes'].append(strike)
     for cs in vector(st+0x48,0x58,32):
      cr=read(cs,0x58);ct=struct.unpack_from('<I',cr)[0]
      case=dict(case_type=ct,raw_hex=cr.hex(),is_default=name=='attacker'and usage==1 and kind==0 and ct==0,events=[],movement_groups=[])
      strike['cases'].append(case);atom=cs+8
      ptrs=[q(p)for p in vector(atom+8,8,512)];consumed=0
      for d in vector(atom+0x20,4,128):
       dr=read(d,4);typ=dr[0];number=struct.unpack_from('<H',dr,2)[0]
       if consumed+number>len(ptrs):raise ValueError('Compact descriptor pointer bounds')
       for p in ptrs[consumed:consumed+number]:
        total_events+=1
        if total_events>4096:raise ValueError('Total event bound')
        header=read(p,8);vt=struct.unpack('<Q',header)[0];proof=rtti(vt);size=8
        typed=((0x537f990,28)if typ==2 and batch==BUFF_BATCH else
               (0x537f840,16)if typ==49 and batch in KEYFRAME_BATCHES else TYPED.get(typ))
        if typed:
         expected,size=typed
         if vt!=base+expected-0x400000:raise ValueError('Typed event exact vtable mismatch')
        body=header if size==8 else read(p,size)
        event=dict(type=typ,address=hex(p),descriptor_raw_hex=dr.hex(),raw_hex=body.hex(),raw_size=size,rtti=proof)
        if typ==2 and size==28:
         event.update(typed_buff_id=struct.unpack_from('<i',body,0x14)[0],penetration=body[0x18],
          typed_layout='original_stBuffBehavior28_BuffID_i32_at14_Penetration_u8_at18')
        elif typ==49 and size==16:
         event.update(signature=struct.unpack_from('<H',body,8)[0],enabled=body[10],
          left_time=finite(struct.unpack_from('<f',body,12)[0]),typed_layout='original_KeyEvent16_no_duration')
        elif size>8:
         event.update(signature=struct.unpack_from('<H',body,8)[0],enabled=body[10],
          left_time=finite(struct.unpack_from('<f',body,12)[0]),duration=finite(struct.unpack_from('<f',body,16)[0]))
        if typ in(3,5,80):event['signed_length']=finite(struct.unpack_from('<f',body,0x14)[0])
        if typ==5:
         event.update(height=finite(struct.unpack_from('<f',body,0x18)[0]),weaken_scale=finite(struct.unpack_from('<f',body,0x1c)[0]),
          dynamic_curve=body[0x20],last_curve=body[0x21],scale_ratio=finite(struct.unpack_from('<f',body,0x24)[0]))
        if typ==6:
         event.update(dash_type=struct.unpack_from('<I',body,0x14)[0],target=struct.unpack_from('<I',body,0x18)[0],
          distance=finite(struct.unpack_from('<f',body,0x1c)[0]),max_distance=finite(struct.unpack_from('<f',body,0x20)[0]),
          rotate_angle=finite(struct.unpack_from('<f',body,0x24)[0]),vertical_approach=body[0x28],
          vertical_to_target=finite(struct.unpack_from('<f',body,0x2c)[0]),reference_position_type=struct.unpack_from('<I',body,0x30)[0],ignore_block=body[0x34])
        case['events'].append(event)
       consumed+=number
      if consumed!=len(ptrs):raise ValueError('Unconsumed event pointers')
      for mg in vector(atom+0x38,0x20,64):
       mr=read(mg,0x20);gt,length=struct.unpack_from('<If',mr);finite(length)
       members=[q(p)for p in vector(mg+8,8,128)]
       case['movement_groups'].append(dict(type=gt,signed_length=length,members=[hex(p)for p in members],raw_hex=mr.hex()))
  row['motion_status']='CAPTURED_NOT_YET_CLASSIFIED'
 # Includes RTTI and every observed header, pointer, descriptor and typed body.
 for(p,n),raw in tracked.items():
  if read(p,n,False)!=raw:raise ValueError('Immutable motion resource changed after read')
 return dict(schema='original-fixed-basic-motion-resources-v1',batch=batch,read_only=True,stable=True,truncated=False,
  requested_skills=[s for s,b in PAIRS[batch]],requested_behaviors=[b for s,b in PAIRS[batch]],rows=rows,
  missing_skills=missing_skills,missing_behaviors=missing_behaviors,events=total_events,
  context=dict(world=hex(world),skill_manager=hex(sm),behavior_manager=hex(bm),skill_buckets=hex(sb),skill_bucket_count=sc,behavior_buckets=hex(bb),behavior_bucket_count=bc),
  read_bytes=READ_LIMIT-remaining,read_byte_limit=READ_LIMIT,tracked_regions=len(tracked),
  native_calls=False,resource_loading=False,process_writes=False,
  limits=['No missing resource means zero motion.','Event type/RTTI is class identity, not an automatic scheduling relation.',
   'Unknown event body fields remain unknown; no adjacent-stage dispatch or original server timing inferred.'])
