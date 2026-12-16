// 离线 ListenServer 未初始化的服务器秒偏移；只接入既有主线程 tick。
(() => {'use strict';
 const config=__OFFLINE_NETWORK_CLOCK_CONFIG__;
 const expected='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063';
 if(config.exe_sha256!==expected||!Number.isSafeInteger(config.offset_seconds))throw Error('offline network clock configuration');
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const previous=globalThis.__offlineNpcTerrainTick;
 const guards=[[0x2daf513,'ff1537111002'],[0x2daf537,'48038300010000']];
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join('');
 let completed=null,lastGuardReport='',failed=false;
 globalThis.__offlineNpcTerrainTick=function(){
  if(typeof previous==='function')previous.apply(this,arguments);
  if(failed)return;
  let holder=null;
  try{
   holder=at(0x67efa28).readPointer();
   if(holder.isNull()){completed=null;return;}
   if(completed!==null&&holder.equals(completed))return;
   // 启动早期原代码仍可能保持加壳字节，等既有主线程加载完成后再验证。
   for(const [va,want]of guards){
    const observed=hex(at(va),want.length/2);
    if(observed!==want){
     const key=va.toString(16)+':'+observed;
     if(key!==lastGuardReport){lastGuardReport=key;send({kind:'offline_network_clock_waiting',site:va,expected:want,observed});}
     return;
    }
   }
   const current=holder.add(0x100).readS64();
   if(current.toString()!=='0'){
    completed=holder;
    send({kind:'offline_network_clock_preserved',network:String(holder),offset_seconds:current.toString()});return;
   }
   const wallOffset=holder.add(0xf8).readS64();
   if(!at(0x67efa28).readPointer().equals(holder))throw Error('network holder changed before clock initialization');
   holder.add(0x100).writeS64(config.offset_seconds);
   if(holder.add(0x100).readS64().toString()!==String(config.offset_seconds)
      ||holder.add(0xf8).readS64().toString()!==wallOffset.toString())throw Error('network clock write verification');
   completed=holder;
   send({kind:'offline_network_clock_initialized',network:String(holder),offset_seconds:config.offset_seconds,
    wall_offset_seconds:wallOffset.toString(),policy:'epoch_seconds_minus_GetTickCount64_seconds'});
  }catch(error){
   failed=true;
   const detail='offline network clock initialization '+String(holder)+': '+String(error);
   send({kind:'offline_network_clock_error',error:detail});throw Error(detail);
  }
 };
})();
