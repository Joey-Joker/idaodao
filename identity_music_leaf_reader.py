"""Frozen next-batch music skill literals; supplied read callback only."""
from pathlib import Path
import json,hashlib,struct,re,copy
from static.identity.skill_effect_reader import read_identity_skills
ROOT=Path(__file__).resolve().parent
PATH=ROOT/'static/identity/music_leaf_request.json'
LEAF_LITERALS=(3000011,3000018,3000023,3000043,3000049,3000073,3000074,
 3000083,3000084,3000085,3000086,3000095,3000096,3001030,3001031)
BUFF_FUNCTIONS={'PersistFunc':0x28,'SkillOutFunc':0x30,'BuffOutFunc':0x38,
 'BuffInFunc':0x40,'ShowBehaviorFunc':0x48,'ShowIconFunc':0x50,
 'CanUseItemFunc':0x58,'SetDisapperableFunc':0x60,'BreakSkillBehaviorFunc':0x68}

def provenance():
 data=json.loads(PATH.read_bytes())
 if data.get('schema')!='original-music-frozen-leaf-request-v1'or tuple(data['requested_literals'])!=LEAF_LITERALS:raise ValueError('music next-leaf literal scope changed')
 for source in data['sources']:
  if hashlib.sha256((ROOT/source['file']).read_bytes()).hexdigest()!=source['sha256']:raise ValueError('original music leaf provenance source changed')
 if set(data['provenance'])!={str(i)for i in LEAF_LITERALS}:raise ValueError('missing music leaf provenance')
 return data

def _add_buff_references(skills):
 """One expansion from original operations; never from conditions or names."""
 refs=[];unsupported=[];wanted=set()
 if skills.get('expression_errors'):raise ValueError('music leaf expressions incomplete before AddBuff expansion')
 for row in skills.get('rows',[]):
  raw=bytes.fromhex(row['raw']);sid=row['id'];group=row['group_at8']
  if(len(raw)!=0x1a4 or struct.unpack_from('<I',raw)[0]!=sid or struct.unpack_from('<I',raw,8)[0]!=group or
     struct.unpack_from('<I',raw,0x28)[0]!=row['rank']or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']):raise ValueError('music leaf original row/key/hash mismatch')
  parents=sorted(set(LEAF_LITERALS).intersection((sid,group)))
  if not parents:raise ValueError('music leaf row is outside frozen15 scope')
  for name,offset in(('Add',0x180),('PreCast',0x188),('Logic',0x190)):
   fn=row.get('functions',{}).get(name)
   if not fn or fn.get('error')or fn.get('pointer')!=hex(struct.unpack_from('<Q',raw,offset)[0]):raise ValueError('music leaf full original expression required')
   frames=fn.get('frames',[])
   if fn.get('frame_count')!=len(frames):raise ValueError('music leaf expression frame count')
   if fn['pointer']=='0x0':
    if frames:raise ValueError('null music leaf expression has frames')
    continue
   if fn.get('rtti')!='.?AVQSCompiledExpression@@':raise ValueError('music leaf expression class unverified')
   for fi,frame in enumerate(frames):
    if(frame.get('conditions_count')!=len(frame.get('conditions',[]))or frame.get('operations_count')!=len(frame.get('operations',[]))):raise ValueError('music leaf original frame incomplete')
    for oi,node in enumerate(frame['operations']):
     if node.get('operation_name')!='AddBuff':continue
     for value,length in((fn.get('header'),0x68),(frame.get('raw'),48),(node.get('raw'),40)):
      if type(value)is not str or len(bytes.fromhex(value))!=length:raise ValueError('music AddBuff original raw evidence incomplete')
     args=node.get('arguments',[])
     for arg in args:
      raw_arg=bytes.fromhex(arg['raw'])
      if len(raw_arg)!=16 or struct.unpack_from('<Q',raw_arg)[0]!=arg['flag']:raise ValueError('music AddBuff original argument evidence incomplete')
     origin=dict(parent_literals=parents,source_skill_id=sid,source_group_id=group,
       source_rank=row['rank'],function=name,frame_index=fi,operation_index=oi,
       skill_raw_sha256=row['raw_sha256'],function_header=fn.get('header'),
       frame_raw=frame.get('raw'),operation_raw=node.get('raw'),arguments=copy.deepcopy(args))
     arg=args[2]if len(args)>=3 else{}
     value=arg.get('value');flag=arg.get('flag')
     if(type(flag)is not int or flag!=0 or type(value)is not str or re.fullmatch(r'[0-9]{1,10}',value)is None or
        not 0<int(value)<2**31):
      unsupported.append(dict(origin,reason='third AddBuff operand is not a flag0 positive int32 decimal literal'))
      if len(refs)+len(unsupported)>2048:raise ValueError('music leaf AddBuff origin count bound')
      continue
     bid=int(value);wanted.add(bid)
     if len(wanted)>32:raise ValueError('music leaf one-hop AddBuff exceeds32 actual IDs')
     refs.append(dict(origin,buff_id=bid))
     if len(refs)+len(unsupported)>2048:raise ValueError('music leaf AddBuff origin count bound')
 return sorted(wanted),refs,unsupported

def _read_linked_buffs(read,base,wanted):
 if not wanted:return dict(rows=[],missing=[],expression_errors=[],owner_checked=False,skipped=True)
 u64=lambda p:struct.unpack('<Q',read(p,8))[0]
 world=u64(base+0x6ee5058-0x400000);manager=u64(world+0x2f0);header=read(manager+0x90,24)
 buckets,count=struct.unpack_from('<QI',header,8)
 if not buckets or not 0<count<=100000:raise ValueError('linked music Buff hash bounds')
 def text(p,maximum=2048):
  if not p:return ''
  raw=b''
  for off in range(0,maximum,16):
   chunk=read(p+off,16);raw+=chunk
   if b'\0'in chunk:return raw.split(b'\0',1)[0].decode('utf8','strict')
  raise ValueError('linked music Buff text bounds')
 def vector(raw,offset,stride,maximum):
  b,e,c=struct.unpack_from('<QQQ',raw,offset)
  if b==e==c==0:return 0,0
  if not b or e<b or c<e or(e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('linked music expression vector bounds')
  return b,(e-b)//stride
 def expression(p):
  if not p:return dict(pointer='0x0',frames=[])
  raw=read(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
  out=dict(pointer=hex(p),vtable=hex(vt),header=raw.hex(),frames=[])
  if vt!=base+0x556fbf8-0x400000:out['unparsed']='not original QSCompiledExpression vtable';return out
  out['rtti']='.?AVQSCompiledExpression@@';begin,n=vector(raw,0x50,48,64)
  for i in range(n):
   fraw=read(begin+i*48,48);frame=dict(index=i,raw=fraw.hex())
   for label,offset in(('conditions',0),('operations',24)):
    tb,tn=vector(fraw,offset,40,256);terms=[]
    for j in range(tn):
     cell=read(tb+j*40,40);ab,an=vector(cell,16,16,64);args=[]
     for k in range(an):
      arg=read(ab+k*16,16);flag,ptr=struct.unpack('<QQ',arg)
      args.append(dict(flag=flag,value=text(ptr),raw=arg.hex()))
     terms.append(dict(operation_name=text(struct.unpack_from('<Q',cell)[0],128),raw=cell.hex(),arguments=args))
    frame[label]=terms
   out['frames'].append(frame)
  return out
 wanted=set(wanted);seen=set();found={};errors=[]
 for start in range(0,count,8192):
  heads=read(buckets+start*8,min(8192,count-start)*8)
  for(head,)in struct.iter_unpack('<Q',heads):
   node=head;chain=0
   while node:
    if node in seen:break
    seen.add(node);chain+=1
    if len(seen)>100000 or chain>10000:raise ValueError('linked music Buff node bound')
    h=read(node,24);bid,p,node=struct.unpack('<I4xQQ',h)
    if bid not in wanted:continue
    if bid in found:raise ValueError('duplicate linked music Buff ID')
    raw=read(p,0xc0)
    if struct.unpack_from('<I',raw)[0]!=bid:raise ValueError('linked music Buff key/row mismatch')
    group,level=struct.unpack_from('<ii',raw,0x70)
    row=dict(id=bid,group=group,level=level,raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
     name=text(struct.unpack_from('<Q',raw,8)[0]),description=text(struct.unpack_from('<Q',raw,16)[0]),functions={})
    for name,offset in BUFF_FUNCTIONS.items():
     try:row['functions'][name]=expression(struct.unpack_from('<Q',raw,offset)[0])
     except Exception as error:row['functions'][name]={'error':str(error)};errors.append(dict(id=bid,function=name,error=str(error)))
    found[bid]=row
 if(u64(base+0x6ee5058-0x400000)!=world or u64(world+0x2f0)!=manager or read(manager+0x90,24)!=header):raise ValueError('linked music Buff owner/header changed')
 return dict(rows=[found[k]for k in sorted(found)],missing=sorted(wanted-set(found)),expression_errors=errors,
   owner_checked=True,skipped=False,stable=True,world=hex(world),manager=hex(manager),header=header.hex(),scanned_nodes=len(seen))

def read_music_leaf_resources(rd,base,*,byte_limit=64*1024*1024):
 if type(byte_limit)is not int or not 1<=byte_limit<=64*1024*1024:raise ValueError('music leaf read budget')
 if type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('music leaf module base')
 proof=provenance()
 remaining=byte_limit
 def read(p,n):
  nonlocal remaining
  if(type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<n<=65536 or
     p+n>0x800000000000 or n>remaining):raise ValueError('music unified leaf64MiB sub-budget/read bounds')
  remaining-=n;result=rd(p,n)
  if not isinstance(result,bytes)or len(result)!=n:raise ValueError('short unified music leaf read')
  return result
 rows=read_identity_skills(read,base,list(LEAF_LITERALS),full_ids=LEAF_LITERALS,
   byte_limit=byte_limit,node_limit=500000,row_limit=512)
 wanted,origins,unsupported=_add_buff_references(rows)
 linked=_read_linked_buffs(read,base,wanted)
 return dict(schema='original-music-frozen-leaf-capture-v1',read_only=True,skills=rows,
   requested_literals=list(LEAF_LITERALS),requested_literal_provenance=proof['provenance'],
   reused_complete_rows=proof['reuse_complete_rows'],
   add_buff_expansion=dict(schema='original-music-onehop-addbuff-expansion-v1',read_only=True,
    requested_buff_ids=wanted,reference_origins=origins,unsupported_references=unsupported,
    max_actual_buff_ids=32,recursive=False,**linked),
   bytes_read=byte_limit-remaining,remaining_sub_budget=remaining,
   meaning='Frozen15 complete SkillData only; one-hop flag0 positive decimal AddBuff operand3 only, at most32 actual Buff IDs; no CastSkill recursion or Group-as-ID')
