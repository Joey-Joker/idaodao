// 被动记录原生技能击杀事件，不调用游戏函数、不修改内存或伤害。
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=v=>base.add(v-0x400000),p=at(0x2cc6580);
 const expected='48895c2418555641564883ec20';
 const hex=Array.from(new Uint8Array(p.readByteArray(expected.length/2))).map(x=>x.toString(16).padStart(2,'0')).join('');
 if(hex!==expected)throw Error('native kill consumer signature mismatch');
 let count=0;
 Interceptor.attach(p,{onEnter(a){
  if(count++>=80)return;
  try{
   const d=a[1],idx=a[0].readU8(),first=d.readPointer(),end=d.add(8).readPointer();
   const size=end.sub(first).toInt32();if(size<0||size%8||size>66*8||idx>=size/8)throw Error('kill actor vector bounds');
   send({kind:'native_skill_kill',timeMs:Date.now(),skill:d.add(0x88).readU32(),flow:d.add(0x90).readU16(),
    caster:d.add(0x18).readU64().toString(),target:first.add(idx*8).readU64().toString(),serial:d.add(0xb0).readU64().toString()});
  }catch(e){send({kind:'error',where:'kill',error:String(e)});}
 }});
 send({kind:'kill_observer_ready',timeMs:Date.now(),readOnly:true});
})();
