"""Bounded supplied-RPM reader of original shelves for exact identity supplies."""
import hashlib,struct
from identity_tools import rows as tools

def read_identity_supplies(rd,base,*,byte_limit=48*1024*1024):
 remaining=byte_limit
 def read(p,n):
  nonlocal remaining
  if type(p)is not int or p<0x10000 or not 0<=n<=65536 or n>remaining:raise ValueError('identity supply read bounds')
  remaining-=n;b=rd(p,n)
  if len(b)!=n:raise ValueError('short supply read')
  return b
 def u64(p):return struct.unpack('<Q',read(p,8))[0]
 def vector(raw,off):
  a,b,cap=struct.unpack_from('<QQQ',raw,off);n=b-a
  if n<0 or n%4 or n>16384 or b>cap:raise ValueError('supply source vector')
  return list(struct.unpack('<'+'i'*(n//4),read(a,n))) if n else []
 def text(p):
  if not p:return None
  parts=[]
  for i in range(0,4096,16):
   b=read(p+i,16);parts.append(b)
   if b'\0'in b:return b''.join(parts).split(b'\0',1)[0].decode('utf8')
  raise ValueError('supply source text bounds')
 def sso(raw,off):
  tag=raw[off+15];n=struct.unpack_from('<I',raw,off+8)[0] if tag&128 else 15-tag
  if not 0<=n<=4096:raise ValueError('supply SSO bounds')
  return (read(struct.unpack_from('<Q',raw,off)[0],n) if tag&128 else raw[off:off+n]).decode('utf8')
 from identity_vitality_items import Catalog
 from identity_cooking import catalog as cooking
 wanted=set(tools())|{int(k)for k in Catalog().data['items']}|{30102001+i for i in range(8)}|{2100123,10301022,40103052}|{int(k)for k in cooking().data['materials']}
 world=u64(base+0x6ee5058-0x400000);table=u64(world+0x558);header=read(table+0x78,24);begin,end,cap=struct.unpack('<QQQ',header);size=end-begin;stride=0x2a0
 if size<0 or size%stride or end>cap or not 1<=size//stride<=100000 or size>remaining:raise ValueError('supply table bounds')
 out=[]
 for index in range(0,size//stride,64):
  block=read(begin+index*stride,min(64,size//stride-index)*stride)
  for off in range(0,len(block),stride):
   raw=block[off:off+stride];tid=struct.unpack_from('<I',raw,4)[0]
   if tid not in wanted:continue
   i32=lambda n:struct.unpack_from('<i',raw,n)[0]
   ptr=lambda n:struct.unpack_from('<Q',raw,n)[0]
   source=dict(shelf_id=i32(0),item_id=tid,shop_ids=vector(raw,0x208),teji=[i32(8),i32(12)],
    costs=[dict(money_type=i32(n),cost_param1=i32(n+4),price_param1=vector(raw,n+8),cost_range=i32(n+0x20),cost_param2=vector(raw,n+0x28))for n in(0x10,0x50,0x90)],
    show_condition=text(ptr(0xd8)),buy_condition=text(ptr(0xe0)),time_limit_condition=i32(0xe8),confirm_condition=text(ptr(0x108)),
    bound=raw[0x120],max_buy_num=i32(0x128),limited=raw[0x12c],personal_limit=i32(0x190),combine_limit=raw[0x194],
    reference_price=raw[0x1b8],pack_num=i32(0x1bc),suit_subitems=vector(raw,0x1d8),sort_order=i32(0x23c),name=sso(raw,0x250))
   out.append(dict(source=source,raw=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),index=index+off//stride))
 if u64(base+0x6ee5058-0x400000)!=world or u64(world+0x558)!=table or read(table+0x78,24)!=header:raise ValueError('identity supply resource changed')
 return dict(schema='original-identity-supply-shelves-rpm-v1',read_only=True,source_table=0x558,stride=stride,total=size//stride,requested=sorted(wanted),rows=out,bytes_read=byte_limit-remaining)
