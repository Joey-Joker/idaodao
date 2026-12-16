"""Bounded supplied-rd activity resource snapshot. Never attaches or calls native."""
import struct,math,hashlib
DROP_IDS=(4615,4616,4617,4618,4621,4622,4623,4624,4627,4628,4629,4630)
NPC_IDS=(30103109,30103159,1300171,1300172,30101026)
SKILL_IDS=(900403,910006,910007,910008,910009,910010,910101,910102,910103,910104,910105)

def read_treasure_resources(rd,base,*,byte_limit=128*1024*1024):
 left=byte_limit;nodes=0
 def read(p,n):
  nonlocal left
  if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('Treasure supplied-read bounds')
  left-=n;b=rd(p,n)
  if len(b)!=n:raise ValueError('Short treasure resource read')
  return b
 def q(p):return struct.unpack('<Q',read(p,8))[0]
 def vector(p,stride,cap,reader=None):
  nonlocal nodes
  header=read(p,24);b,e,c=struct.unpack('<QQQ',header)
  if e<b or c<e or (e-b)%stride or e-b>cap*stride or c-b>cap*stride*8 or(e>b and not b):raise ValueError('Treasure original vector bounds')
  count=(e-b)//stride;rows=[]
  if reader:
   for i in range(count):
    nodes+=1
    if nodes>25000:raise ValueError('Treasure nested node cap')
    rows.append(reader(b+i*stride,i))
  if read(p,24)!=header:raise ValueError('Treasure vector changed')
  return {'begin':hex(b),'end':hex(e),'count':count,'stride':stride,'rows':rows}
 def fields(p,stride,int_fields=(),bool_fields=(),prob_fields=()):
  raw=read(p,stride);out={'address':hex(p),'raw_hex':raw.hex(),'raw_sha256':hashlib.sha256(raw).hexdigest()}
  for key,off in int_fields:out[key]=struct.unpack_from('<i',raw,off)[0]
  for key,off in bool_fields:
   n=raw[off]
   if n not in(0,1):raise ValueError('Treasure original bool invalid')
   out[key]=bool(n)
  for key,off in prob_fields:
   n=struct.unpack_from('<f',raw,off)[0]
   if not math.isfinite(n)or not 0<=n<=1:raise ValueError('Treasure original probability invalid')
   out[key]=n;out[key+'_raw_bits']=struct.unpack_from('<I',raw,off)[0]
  return out
 def item(p,i):return dict(index=i,**fields(p,0x58,[(k,o)for k,o in [('m_nID',0x20),('m_enType',0x24),('m_nItemID',0x28),('m_enMoneyType',0x2c),('m_nCount',0x30),('m_nExtCount',0x34),('m_nWeight',0x3c),('m_nIndepDropCtrlId',0x40),('m_nValueLevelMin',0x44),('m_nValueLevelMax',0x48),('m_eEquipPosition',0x4c)]],[('m_bBound',0x38)]))
 def itemgroup(p,i):
  out=fields(p,0x68,[('m_nID',0x20),('m_nRound',0x28),('m_nItemListId',0x30),('m_iBoundSvrLevel',0x34),('m_iBoundSealLevel',0x38),('m_nDropCtrlId',0x5c),('m_iMinSvrLevel',0x60),('m_iMaxSvrLevel',0x64)],[('m_bBound',0x2c),('m_bPracticePlayDeco',0x58)],[('m_fPosibility',0x24)])
  out.update(index=i,items=vector(p+0x40,0x58,1024,item));return out
 def parcel(p,i):
  out=fields(p,0x58,[('m_nID',0x20),('m_eDurationType',0x24),('m_nEntityID',0x2c),('m_enParcelType',0x30),('m_nItemGroupListId',0x38)],[('m_bBound',0x34)],[('m_fPosibility',0x28)])
  out.update(index=i,item_groups=vector(p+0x40,0x68,256,itemgroup));return out
 world=q(base+0x6ee5058-0x400000)
 if not world:raise ValueError('Treasure original world unavailable')
 table=q(world+0x970)
 drop={'loaded':bool(table),'requested_ids':list(DROP_IDS),'rows':[],'missing_ids':list(DROP_IDS)}
 if table:
  head=vector(table+0x78,0x80,10000);begin=int(head['begin'],16);found=set()
  for i in range(head['count']):
   p=begin+i*0x80;ident=struct.unpack('<i',read(p+0x20,4))[0]
   if ident not in DROP_IDS:continue
   if ident in found:raise ValueError('Duplicate requested original drop ID')
   found.add(ident)
   out=fields(p,0x80,[('m_nID',0x20),('m_eGroupType',0x24),('m_enDispatchMode',0x2c),('m_iBoundSvrLevel',0x3c),('m_iBoundSealLevel',0x40),('m_ePracticePlayType',0x44)],[('m_bBound',0x38)],[('m_fPosibility',0x28)])
   out.update(index=i,parcels=vector(p+0x48,0x58,64,parcel));drop['rows'].append(out)
  if q(world+0x970)!=table or vector(table+0x78,0x80,10000)['begin']!=head['begin']or vector(table+0x78,0x80,10000)['end']!=head['end']:raise ValueError('Treasure drop table changed')
  drop.update(total_count=head['count'],stable=True,missing_ids=[v for v in DROP_IDS if v not in found])
 def ptrstring(p):
  p=q(p)
  if not p:return None
  b=b''
  for i in range(0,512,32):
   b+=read(p+i,32)
   if b'\0'in b:return b.split(b'\0',1)[0].decode('utf8',errors='strict')
  raise ValueError('Treasure NPC string bound')
 npc_table=q(world+0x2f8);npcs={'loaded':bool(npc_table),'requested_ids':list(NPC_IDS),'rows':[],'missing_ids':list(NPC_IDS)}
 if npc_table:
  head=vector(npc_table+0x78,0x288,200000);start=int(head['begin'],16);found=set();stride=0x288;batch_rows=100
  for first in range(0,head['count'],batch_rows):
   count=min(batch_rows,head['count']-first);raw=read(start+first*stride,count*stride)
   for j in range(count):
    ident=struct.unpack_from('<I',raw,j*stride)[0]
    if ident not in NPC_IDS:continue
    if ident in found:raise ValueError('Duplicate requested original NPC ID')
    found.add(ident);p=start+(first+j)*stride;record=raw[j*stride:(j+1)*stride]
    out={'id':ident,'source_index':first+j,'raw_hex':record.hex(),'raw_sha256':hashlib.sha256(record).hexdigest(),
      'symbol':ptrstring(p+8),'name':ptrstring(p+0x10),'level':struct.unpack_from('<i',record,0x24)[0],
      'attribute_template_id':struct.unpack_from('<i',record,0x28)[0],'type':struct.unpack_from('<i',record,0x30)[0],
      'avatar_id':struct.unpack_from('<i',record,0xc4)[0],'selectable':record[0x27c]}
    npcs['rows'].append(out)
  newer=vector(npc_table+0x78,0x288,200000)
  if q(world+0x2f8)!=npc_table or newer['begin']!=head['begin']or newer['end']!=head['end']:raise ValueError('Treasure NPC table changed')
  npcs.update(total_count=head['count'],stable=True,missing_ids=[v for v in NPC_IDS if v not in found])
 if q(base+0x6ee5058-0x400000)!=world:raise ValueError('Treasure world changed')
 return {'schema':'original-treasure-activity-resources-v1','read_only':True,'drop_groups':drop,'npc_templates':npcs,'nodes':nodes,'remaining_byte_budget':left,
  'evidence':'read_cached_npc_drop_nested.js proven offsets; read_npc_definitions.js; ID equality and stable exact existing headers; no load/execute attempted'}
