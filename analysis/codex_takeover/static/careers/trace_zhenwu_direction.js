// One bounded read-only hook: resolve the native direction-event actor indices.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;let count=0,finishing=false;
 Interceptor.attach(base.add(0x3718c10-0x400000),{onEnter(a){try{
  const d=a[1],skill=d.add(0x88).readU32();if(![18101501,18102201].includes(skill)||count>=9)return;
  const b=d.readPointer(),e=d.add(8).readPointer(),n=e.sub(b).toInt32();if(n<0||n>64*8||n%8)throw Error('actor index bounds');
  count++;send({kind:'zhenwu_direction_indices',skill,routine:a[0].add(0x217).readU16(),flow:d.add(0x90).readU16(),caster:String(d.add(0x18).readU64()),cooperator:String(d.add(0x20).readU64()),actors:Array.from({length:n/8},(_,i)=>String(b.add(i*8).readU64()))});
  if(count>=3&&!finishing){finishing=true;setTimeout(()=>send({kind:'zhenwu_direction_probe_done',count}),1500);}
 }catch(e){send({kind:'zhenwu_direction_probe_error',error:String(e)});}}});
 send({kind:'zhenwu_direction_probe_ready',hook:0x3718c10,cap:9});
})();
