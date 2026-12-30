// Pure bounded table reads, no hooks or native calls. Root may include in one resource snapshot.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
const text=(p,o)=>safe(()=>p.add(o).readPointer().readUtf8String());
const vec=(p,o)=>safe(()=>{const b=p.add(o).readPointer(),e=p.add(o+8).readPointer(),n=e.sub(b).toInt32()/4;return n>=0&&n<100?Array.from({length:n},(_,i)=>b.add(4*i).readS32()):{invalidCount:n};});
const ids=new Set([6101001,6102001,6201001,6202001,6301001,6302001,6401001,6402001,6501001,6502001,6601001,6602001,6701001,6702001,6801001,6802001,6901001,6902001,7001001,7002001,7201001,7202001,7301001,7302001,7401001,7402001,7501001,7502001]);
for(const tableOffset of [0x298,0x2b0])try{
 const world=at(0x6ee5058).readPointer(),mgr=world.add(tableOffset).readPointer();
 const b=mgr.add(0x78).readPointer(),e=mgr.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x6e8;
 if(n<=0||n>500000||!Number.isInteger(n))throw Error('invalid count '+n);
 let found=0;
 for(let i=0;i<n;i++){
  const p=b.add(i*0x6e8),id=p.readU32();if(!ids.has(id))continue;
  send({kind:'career_equipment_row',tableOffset,id,name:text(p,8),minLevel:p.add(0x18).readS32(),martialArtDemand:vec(p,0x20),positions:vec(p,0x2a8),durability:p.add(0x2ec).readS32(),maleModel:text(p,0x480),femaleModel:text(p,0x490),smallModel:text(p,0x498),otherModel:text(p,0x4a0)});found++;
 }
 send({kind:'career_equipment_scan_done',tableOffset,n,found});
}catch(e){send({kind:'career_equipment_scan_error',tableOffset,error:String(e)});}
})();
