// Offline session repair: retain ListenServer behavior, enable native UI tick.
// UseListenServer is deliberately checked by other networking consumers; only
// the known rendering-loop call at 1cec94e is allowed to see false here.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000), caller=at(0x1cec953);
const expected=[0x0f,0xb6,0x41,0x50,0xc3];
const bytes=Array.from(new Uint8Array(at(0x1b27b20).readByteArray(5)));
if(bytes.some((v,i)=>v!==expected[i]))throw Error('Listen UI gate bytes do not match');
let changed=0;
Interceptor.attach(at(0x1b27b20),{onEnter(){
 this.ui=this.returnAddress.equals(caller);
 if(this.ui&&typeof globalThis.__offlineNpcTerrainTick==='function'){
  try{globalThis.__offlineNpcTerrainTick();}catch(e){send({kind:'npc_terrain_tick_error',error:String(e)});}
 }
},onLeave(r){
 if(this.ui && r.toInt32()!==0){r.replace(0);changed++;if(changed===1)send({kind:'listen_ui_tick_repair_active',caller:String(caller)});}
}});
setTimeout(()=>send({kind:'listen_ui_tick_repair_count',changed}),5000);
send({kind:'listen_ui_tick_repair_ready'});
})();
