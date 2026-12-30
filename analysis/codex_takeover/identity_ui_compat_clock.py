"""Original Atlas game-clock pure mirror and supplied-RPM snapshot, no native calls."""
import math,struct

def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]

def read_world_clock(rd,base,*,byte_limit=65536):
 left=byte_limit
 def read(p,n):
  nonlocal left
  if type(p)is not int or not 0x10000<=p<0x800000000000 or not 0<=n<=65536 or n>left:raise ValueError('World-clock read bounds')
  left-=n;b=rd(p,n)
  if len(b)!=n:raise ValueError('Short world-clock read')
  return b
 u64=lambda p:struct.unpack('<Q',read(p,8))[0]
 at=lambda va:base+va-0x400000
 world=u64(at(0x6ee5058));network=u64(at(0x67efa28));clock=u64(at(0x67f06a8))
 if not world or not network or not clock:raise ValueError('World-clock owner unavailable')
 table=u64(world+0x838);row=u64(table+0x20)
 if not table or not row:raise ValueError('World-clock resource unavailable')
 raw=read(row,0x20);period=struct.unpack_from('<i',raw,4)[0];begin,end,cap=struct.unpack_from('<QQQ',raw,8);size=end-begin
 if size<0 or size%4 or not 1<=size//4<=256 or cap<end or cap-begin>4096:raise ValueError('World-clock segment vector bounds')
 weights=list(struct.unpack('<'+str(size//4)+'i',read(begin,size)))
 duration_raw=read(clock+0x94,4);offset_raw=read(network+0xf8,8)
 if u64(at(0x67f06a8))!=clock or u64(at(0x67efa28))!=network or u64(world+0x838)!=table or u64(table+0x20)!=row or read(network+0xf8,8)!=offset_raw or read(clock+0x94,4)!=duration_raw:raise ValueError('World-clock owners changed')
 return dict(schema='original-atlas-world-clock-rpm-v1',read_only=True,period_minutes=period,segment_weights=weights,
   duration_seconds=struct.unpack('<f',duration_raw)[0],server_offset_seconds=struct.unpack('<q',offset_raw)[0],
   clock=hex(clock),network=hex(network),source_table=0x838,resource_header=raw.hex(),duration_raw=duration_raw.hex(),offset_raw=offset_raw.hex(),bytes_read=byte_limit-left)

def game_hour(snapshot,wall_epoch):
 """Mirror25470B0→2548C30→1F0C9CC without evaluating a target function.

 wall_epoch is an explicit host UTC Unix epoch second, as original time64.
 server_offset_seconds is the native connection+F8 signed correction. The game
 cycle is NOT wall-clock hour. Fractional operations round as SSE float32.
 """
 if type(snapshot)is not dict or snapshot.get('schema')!='original-atlas-world-clock-rpm-v1'or not snapshot.get('read_only'):raise ValueError('Original world-clock snapshot required')
 if type(wall_epoch)is not int or not 0<=wall_epoch<2**32:raise ValueError('World-clock epoch bounds')
 period=snapshot['period_minutes'];duration=snapshot['duration_seconds'];weights=snapshot['segment_weights'];offset=snapshot['server_offset_seconds']
 if type(period)is not int or not 0<period<=1440 or type(offset)is not int or abs(offset)>2**31:raise ValueError('World-clock resource bounds')
 if type(duration)not in(int,float)or not math.isfinite(duration)or duration<=0:raise ValueError('World-clock duration')
 if type(weights)is not list or not 1<=len(weights)<=256 or any(type(w)is not int or w<0 for w in weights)or sum(weights)!=100:raise ValueError('Original100-percent world-clock weights required')
 seconds_of_day=(wall_epoch+offset+28800)%86400
 remainder=seconds_of_day%(period*60)
 quotient=f32(f32(remainder)/f32(duration));fraction=f32(quotient-f32(math.trunc(quotient)));percent=f32(fraction*f32(100))
 index=12;total=0;part=f32(0)
 for index in range(12,len(weights)+12):
  before=total;weight=weights[index%len(weights)];total+=weight
  if f32(total)>percent:
   if not weight:raise ValueError('World-clock zero selected segment')
   part=f32(f32(percent-f32(before))/f32(weight));break
 else:index=len(weights)+12
 ratio=f32(f32(f32(index%len(weights))+part)/f32(len(weights)))
 return f32(f32(len(weights))*ratio)
