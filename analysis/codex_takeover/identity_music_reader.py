"""Bounded supplied-read callback for 17 native songs and 15 literal music Buffs.

No process opening, hooks, native calls, or writes. Caller owns process guards.
"""
import hashlib,struct,math
BUFF_IDS=tuple(range(340001,340016))
FUNCTIONS={'PersistFunc':0x28,'SkillOutFunc':0x30,'BuffOutFunc':0x38,
 'BuffInFunc':0x40,'ShowBehaviorFunc':0x48,'ShowIconFunc':0x50,
 'CanUseItemFunc':0x58,'SetDisapperableFunc':0x60,'BreakSkillBehaviorFunc':0x68}

def read_music_resources(rd,base,*,byte_limit=16*1024*1024):
 if type(base)is not int or not 0x10000<=base<0x800000000000:raise ValueError('music module base')
 if type(byte_limit)is not int or not 1<=byte_limit<=64*1024*1024:raise ValueError('music byte budget')
 remaining=byte_limit
 def read(p,n):
  nonlocal remaining
  if type(p)is not int or not 0x10000<=p<0x800000000000 or type(n)is not int or not 0<n<=65536 or n>remaining or p+n>0x800000000000:raise ValueError('music read bounds')
  remaining-=n;b=rd(p,n)
  if not isinstance(b,bytes)or len(b)!=n:raise ValueError('music short read')
  return b
 def u64(p):return struct.unpack('<Q',read(p,8))[0]
 def text(p,maximum=2048):
  if not p:return ''
  raw=b''
  for i in range(0,maximum,16):
   chunk=read(p+i,16);raw+=chunk
   if b'\0'in chunk:return raw.split(b'\0',1)[0].decode('utf8','strict')
  raise ValueError('music unterminated string')
 def vector(raw,off,stride,maximum):
  b,e,c=struct.unpack_from('<QQQ',raw,off)
  if b==e==c==0:return 0,0
  if not b or e<b or c<e or (e-b)%stride or e-b>stride*maximum or c-b>stride*maximum*4:raise ValueError('music vector bounds')
  return b,(e-b)//stride
 def expression(p):
  if not p:return {'pointer':'0x0','frames':[]}
  raw=read(p,0x68);vt=struct.unpack_from('<Q',raw)[0]
  result={'pointer':hex(p),'vtable':hex(vt),'header':raw.hex(),'frames':[]}
  if base<=vt<base+0x8000000:
   try:
    locator=u64(vt-8)
    if not base<=locator<base+0x8000000:raise ValueError('music RTTI locator outside module')
    descriptor=read(locator,24);type_rva=struct.unpack_from('<I',descriptor,12)[0]
    if not 0<type_rva<0x8000000:raise ValueError('music RTTI type outside module')
    result['rtti']=text(base+type_rva+16,256)
   except(Exception)as error:result['rtti_error']=str(error)
  if vt!=base+0x556fbf8-0x400000:
   result['unparsed']='vtable is not original QSCompiledExpression';return result
  b,n=vector(raw,0x50,0x30,64)
  for i in range(n):
   fraw=read(b+i*0x30,0x30);frame={}
   for name,off in (('conditions',0),('operations',24)):
    tb,tn=vector(fraw,off,40,256);terms=[]
    for j in range(tn):
     cell=read(tb+j*40,40);ab,an=vector(cell,16,16,64);args=[]
     for k in range(an):
      arg=read(ab+k*16,16);flag,ptr=struct.unpack('<QQ',arg)
      args.append({'flag':flag,'value':text(ptr),'raw':arg.hex()})
     terms.append({'operation_name':text(struct.unpack_from('<Q',cell)[0],128),'raw':cell.hex(),'arguments':args})
    frame[name]=terms
   result['frames'].append(frame)
  return result
 at=lambda va:base+va-0x400000
 world=u64(at(0x6ee5058));table=u64(world+0xa50);manager=u64(world+0x2f0)
 music_header=read(table+0x20,24);begin,count=vector(music_header,0,0xc8,32)
 rows=[];seen=set()
 for i in range(count):
  raw=read(begin+i*0xc8,0xc8);sid=struct.unpack_from('<I',raw,0x20)[0]
  if sid not in range(1,18)or sid in seen:raise ValueError('music row ID domain')
  seen.add(sid);pb,pn=vector(raw,0x38,24,16);prelude=[]
  for j in range(pn):
   phrase=read(pb+j*24,24);sb,sn=vector(phrase,0,4,7)
   notes=[v[0]for v in struct.iter_unpack('<i',read(sb,sn*4))]if sn else []
   if any(v not in range(7)for v in notes):raise ValueError('music note enum')
   prelude.append(notes)
  duration=struct.unpack_from('<f',raw,0x50)[0]
  if not math.isfinite(duration)or not 0<duration<=3600:raise ValueError('original music F32 duration bounds')
  rows.append({'id':sid,'raw':raw.hex(),'raw_sha256':hashlib.sha256(raw).hexdigest(),
   'prelude_enums':prelude,'rhythm_time':duration,
   'rhythm_buff':struct.unpack_from('<i',raw,0x54)[0],
   'rhythm_partner_buff':struct.unpack_from('<i',raw,0x58)[0],
   'qin_num':struct.unpack_from('<i',raw,0x5c)[0],
   'xiao_num':struct.unpack_from('<i',raw,0x60)[0],
   'max_proficiency':struct.unpack_from('<i',raw,0x64)[0],
   'add_proficiency':struct.unpack_from('<i',raw,0x68)[0],
   'cooldown_sec':struct.unpack_from('<i',raw,0x6c)[0],
   'quyi_cost':struct.unpack_from('<i',raw,0x70)[0]})
 header=read(manager+0x90,24);buckets,bn=struct.unpack_from('<QI',header,8)
 if not buckets or not 0<bn<=100000:raise ValueError('music Buff hash bounds')
 found={};nodes=set();errors=[]
 for start in range(0,bn,8192):
  for (head,)in struct.iter_unpack('<Q',read(buckets+start*8,min(8192,bn-start)*8)):
   node=head;chain=0
   while node:
    if node in nodes:break
    nodes.add(node);chain+=1
    if len(nodes)>100000 or chain>10000:raise ValueError('music Buff node bounds')
    h=read(node,24);bid,p,node=struct.unpack('<I4xQQ',h)
    if bid not in BUFF_IDS:continue
    if bid in found:raise ValueError('duplicate native music Buff')
    raw=read(p,0xc0)
    if struct.unpack_from('<I',raw)[0]!=bid:raise ValueError('music Buff key mismatch')
    r={'id':bid,'raw':raw.hex(),'raw_sha256':hashlib.sha256(raw).hexdigest(),
      'name':text(struct.unpack_from('<Q',raw,8)[0]),'description':text(struct.unpack_from('<Q',raw,16)[0]),
      'behavior_id':struct.unpack_from('<I',raw,0x20)[0],'type':struct.unpack_from('<I',raw,0x70)[0],'functions':{}}
    for name,off in FUNCTIONS.items():
     try:r['functions'][name]=expression(struct.unpack_from('<Q',raw,off)[0])
     except Exception as error:r['functions'][name]={'error':str(error)};errors.append({'id':bid,'function':name,'error':str(error)})
    found[bid]=r
 if u64(at(0x6ee5058))!=world or u64(world+0xa50)!=table or u64(world+0x2f0)!=manager or read(table+0x20,24)!=music_header or read(manager+0x90,24)!=header:raise ValueError('music resource owner changed')
 return {'schema':'original-music-buff-resources-v1','read_only':True,'music_rows':rows,
   'missing_music':sorted(set(range(1,18))-seen),'buff_rows':[found[k]for k in sorted(found)],
   'missing_buffs':sorted(set(BUFF_IDS)-set(found)),'expression_errors':errors,
   'bytes_read':byte_limit-remaining,'scanned_buff_nodes':len(nodes)}
