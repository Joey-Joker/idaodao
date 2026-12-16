// Pure snapshot of the real UI slots for the five fashion equipment items.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
try{
const ids=new Set([8109958,8109959,8109960,8109961,8109962]),mgr=at(0x67ef868).readPointer(),b=mgr.add(0x48).readPointer(),e=mgr.add(0x50).readPointer(),n=e.sub(b).toInt32()/8;
if(!Number.isInteger(n)||n<0||n>10000)throw Error('slot bounds '+n);
const rows=[];for(let i=0;i<n;i++){
const p=b.add(i*8).readPointer();if(p.isNull())continue;const id=safe(()=>p.add(0x70).readU32());if(!ids.has(id))continue;
const vt=p.readPointer();rows.push({index:i,slot:String(p),id,type:p.add(0x10).readU32(),kind:p.add(0x14).readU32(),guid:p.add(0x60).readU64().toString(),rightClick:String(vt.add(0x30).readPointer()),vtable:String(vt),disabled:safe(()=>p.add(0xb0).readU8())});
}send({kind:'fashion_ui_slot_snapshot',count:n,rows});
}catch(e){send({kind:'fashion_ui_slot_snapshot_failed',error:String(e)});}
})();
