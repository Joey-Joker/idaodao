"""Fixed owned yuan1 read-only snapshot; no input, native calls or writes."""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as original
PROOF=Path(__file__).with_name('jump_mount_rpm_guards.json')
ACTOR=281475032260659;LIMIT=65536
class BoundedRead(original.BoundedRead):
 def __call__(self,address,size):
  if self.bytes_read+size>LIMIT:raise ValueError('Fixed snapshot64KiB bound')
  return super().__call__(address,size)
def stamps(ignored):return{str(p.relative_to(CORE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in [Path(__file__),PROOF,CORE/'read_entry_buff_conditions.py']}
def capture(rd,base,proof,exe_hash,ignored):
 original.validate_code_guards(rd,base,proof,exe_hash)
 def at(va):return base+va-0x400000
 def u64(p):return struct.unpack('<Q',rd(p,8))[0]
 def ptr(p):
  if type(p)is not int or not 0x10000<=p<0x800000000000 or p%8:raise ValueError('Fixed pointer bounds')
  return p
 def guards():
  for g in json.loads(PROOF.read_bytes())['guards']:
   if rd(at(g['va']),16).hex()!=g['hex']:raise ValueError('Fixed transport/status original code changed')
 guards();world=ptr(u64(at(0x6ee5058)));actor=ptr(u64(world+0x130))
 if u64(actor)!=at(0x54aee18)or u64(actor+0x508)!=ACTOR:raise ValueError('Expected existing yuan1 MainPlayer')
 state=dict(mode=struct.unpack('<i',rd(actor+0x514,4))[0],alternate_physics=bool(u64(actor+0x580)),
            mount_flags=list(rd(actor+0x1519,2)),native_status={})
 tree=u64(actor+0x15a8)
 for wanted in(23,24):
  cur=u64(ptr(tree)+0x18)if tree else 0;seen=set();path=[];found=0
  while cur:
   ptr(cur)
   if cur in seen or len(seen)>=64:raise ValueError('Native status search bound')
   seen.add(cur);raw=rd(cur,40);key,count=struct.unpack_from('<ii',raw,32);path.append(key)
   if key==wanted:found=count;break
   cur=struct.unpack_from('<Q',raw,8 if key>wanted else 0)[0]
  state['native_status'][str(wanted)]=dict(count=found,path=path)
 # Original4936DD0 lookup at world+2F8 table+90; data type5 carries
 # the native transport ID at+C4 (1CF07C9..07D8). No resource getter call.
 manager=ptr(u64(world+0x2f8));root=u64(manager+0xa0);cur=root;seen=set();row=None
 while cur:
  ptr(cur)
  if cur in seen or len(seen)>=64:raise ValueError('Fixed behavior lookup bound')
  seen.add(cur);raw=rd(cur,48);key=struct.unpack_from('<i',raw,32)[0]
  if key==11028:
   p=ptr(struct.unpack_from('<Q',raw,40)[0]);head=rd(p,64);kind=struct.unpack_from('<i',head,0x30)[0]
   row=dict(id=11028,kind=kind,head_hex=head.hex())
   if kind==5:row['transport_id']=struct.unpack('<i',rd(p+0xc4,4))[0]
   break
  cur=struct.unpack_from('<Q',raw,8 if key>11028 else 0)[0]
 state['behavior11028']=row;state['behavior_nodes']=len(seen)
 if u64(world+0x130)!=actor or u64(actor+0x508)!=ACTOR:raise ValueError('Owned actor changed during snapshot')
 guards();return dict(conditions=dict(capture_complete=True,read_only=True,actor=ACTOR,**state))
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);args=ap.parse_args()
 ns=dict(original.run.__globals__);ns.update(capture=capture,source_hashes=stamps,BoundedRead=BoundedRead,MAX_BYTES=LIMIT)
 result=types.FunctionType(original.run.__code__,ns,'fixed_jump_mount_state',original.run.__defaults__)(args.session)
 out=Path(__file__).with_name(args.session+'_jump_mount_state.json')
 with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
 print(out)
if __name__=='__main__':main()
