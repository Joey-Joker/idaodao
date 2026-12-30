"""Next-batch original music effect-chain reader. Supplied read callback only.

Group literals select original definitions by row+70; they are never treated
as Buff IDs. No process access, attachment, call, hook or write is performed.
"""
import hashlib,struct
from static.identity.skill_effect_reader import read_identity_skills
BUFF_GROUPS=(340016,340022,340023)
BUFF_IDS=(340088,340089)
CHILD_SKILLS=(3000001,3000007,3000008,2149101)
FUNCTIONS={'PersistFunc':0x28,'SkillOutFunc':0x30,'BuffOutFunc':0x38,
 'BuffInFunc':0x40,'ShowBehaviorFunc':0x48,'ShowIconFunc':0x50,
 'CanUseItemFunc':0x58,'SetDisapperableFunc':0x60,'BreakSkillBehaviorFunc':0x68}

def read_music_effect_resources(rd,base,*,byte_limit=64*1024*1024,extra_exact_buff_ids=()):
 if type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('music effect module base')
 if type(byte_limit)is not int or not 1<=byte_limit<=64*1024*1024:raise ValueError('music effect byte budget')
 if(type(extra_exact_buff_ids)is not tuple or any(type(v)is not int for v in extra_exact_buff_ids)or
    extra_exact_buff_ids not in((),(100015,))):raise ValueError('extra exact Buff scope must be empty or hunter literal100015 only')
 requested_ids=set(BUFF_IDS)|set(extra_exact_buff_ids)
 remaining=byte_limit
 def read(p,n):
  nonlocal remaining
  if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<n<=65536 or n>remaining or p+n>0x800000000000:raise ValueError('music effect read bounds')
  remaining-=n;b=rd(p,n)
  if not isinstance(b,bytes)or len(b)!=n:raise ValueError('short music effect read')
  return b
 def u64(p):return struct.unpack('<Q',read(p,8))[0]
 def text(p,maximum=2048):
  if not p:return ''
  raw=b''
  for i in range(0,maximum,16):
   chunk=read(p+i,16);raw+=chunk
   if b'\0'in chunk:return raw.split(b'\0',1)[0].decode('utf8','strict')
  raise ValueError('music effect unterminated string')
 def vector(raw,offset,stride,maximum):
  b,e,c=struct.unpack_from('<QQQ',raw,offset)
  if b==e==c==0:return 0,0
  if not b or e<b or c<e or (e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('music effect vector bounds')
  return b,(e-b)//stride
 def expression(p):
  if not p:return {'pointer':'0x0','frames':[]}
  raw=read(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
  out={'pointer':hex(p),'vtable':hex(vt),'header':raw.hex(),'frames':[]}
  if vt!=base+0x556fbf8-0x400000:
   out['unparsed']='not original QSCompiledExpression vtable';return out
  out['rtti']='.?AVQSCompiledExpression@@'
  b,n=vector(raw,0x50,48,64)
  for i in range(n):
   raw_frame=read(b+i*48,48);frame={'index':i,'raw':raw_frame.hex()}
   for label,offset in(('conditions',0),('operations',24)):
    tb,tn=vector(raw_frame,offset,40,256);terms=[]
    for j in range(tn):
     cell=read(tb+j*40,40);ab,an=vector(cell,16,16,64);args=[]
     for k in range(an):
      arg=read(ab+k*16,16);flag,ptr=struct.unpack('<QQ',arg)
      args.append(dict(flag=flag,value=text(ptr),raw=arg.hex()))
     terms.append(dict(operation_name=text(struct.unpack_from('<Q',cell)[0],128),raw=cell.hex(),arguments=args))
    frame[label]=terms
   out['frames'].append(frame)
  return out
 at=lambda va:base+va-0x400000
 world=u64(at(0x6ee5058));manager=u64(world+0x2f0);header=read(manager+0x90,24)
 buckets,bn=struct.unpack_from('<QI',header,8)
 if not buckets or not 0<bn<=100000:raise ValueError('music effect Buff hash bounds')
 seen=set();rows=[];errors=[];ids_found=set();extra_found=set();groups={str(k):[]for k in BUFF_GROUPS}
 for start in range(0,bn,8192):
  heads=read(buckets+start*8,min(8192,bn-start)*8)
  for(head,)in struct.iter_unpack('<Q',heads):
   node=head;chain=0
   while node:
    if node in seen:break
    seen.add(node);chain+=1
    if len(seen)>100000 or chain>10000:raise ValueError('music effect Buff node bounds')
    h=read(node,24);bid,p,node=struct.unpack('<I4xQQ',h)
    if not p:continue
    prefix=read(p,0x78);actual=struct.unpack_from('<I',prefix)[0];group,level=struct.unpack_from('<ii',prefix,0x70)
    if actual!=bid:raise ValueError('music effect Buff key mismatch')
    if bid not in requested_ids and group not in BUFF_GROUPS:continue
    if any(row['id']==bid for row in rows):raise ValueError('music effect duplicate Buff ID')
    if len(rows)>=128:raise ValueError('music effect matched row bound')
    raw=prefix+read(p+0x78,0x48)
    row=dict(id=bid,group=group,level=level,raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
      name=text(struct.unpack_from('<Q',raw,8)[0]),description=text(struct.unpack_from('<Q',raw,16)[0]),
      matches=dict(exact_id=bid in BUFF_IDS,extra_exact_id=bid in extra_exact_buff_ids,
                   group_literal=group if group in BUFF_GROUPS else None),functions={})
    for name,offset in FUNCTIONS.items():
     try:row['functions'][name]=expression(struct.unpack_from('<Q',raw,offset)[0])
     except Exception as error:row['functions'][name]={'error':str(error)};errors.append(dict(id=bid,function=name,error=str(error)))
    rows.append(row)
    if bid in BUFF_IDS:ids_found.add(bid)
    if bid in extra_exact_buff_ids:extra_found.add(bid)
    if group in BUFF_GROUPS:groups[str(group)].append(bid)
 if u64(at(0x6ee5058))!=world or u64(world+0x2f0)!=manager or read(manager+0x90,24)!=header:raise ValueError('music effect Buff owner changed')
 # This parser distinguishes actual IDs and group_at8 in its output. Never
 # infer a child by multiplying a group or synthesizing a skill rank.
 skills=read_identity_skills(read,base,list(CHILD_SKILLS),full_ids=CHILD_SKILLS,
                            byte_limit=remaining,node_limit=500000,row_limit=128)
 if u64(at(0x6ee5058))!=world or u64(world+0x2f0)!=manager or read(manager+0x90,24)!=header:raise ValueError('music effect owner changed during skill read')
 return dict(schema='original-music-effect-chain-resources-v1',read_only=True,
  requested_buff_ids=list(BUFF_IDS),requested_buff_groups=list(BUFF_GROUPS),buff_rows=rows,
  requested_extra_exact_buff_ids=list(extra_exact_buff_ids),
  extra_exact_buff_rows=[r for r in rows if r['matches']['extra_exact_id']],
  missing_extra_exact_buff_ids=sorted(set(extra_exact_buff_ids)-extra_found),
  buff_group_to_actual_ids={k:sorted(v)for k,v in groups.items()},
  missing_buff_ids=sorted(set(BUFF_IDS)-ids_found),missing_buff_groups=[int(k)for k,v in groups.items()if not v],
  expression_errors=errors,skills=skills,bytes_read=byte_limit-remaining,scanned_buff_nodes=len(seen),
  scope='2140000 Group340016/22/23;2149001 ID340088/89;exact CastSkill3000001/7/8/2149101;optional hunter exact100015;no group-as-BuffID alias')
