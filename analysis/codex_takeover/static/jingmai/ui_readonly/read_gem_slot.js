// Bounded reads of native loaded state. No calls, hooks, writes or UI automation.
(() => {
 const b=Process.getModuleByName('WuXia_Client_dx12.exe').base,ac=b.add(0x6ef0dc0-0x400000);
 const rows=ac.add(0xf28).readPointer(),end=ac.add(0xf30).readPointer(),count=end.sub(rows).toInt32()/0xf0;
 // The vector includes heart-book topologies as well as meridian slots;
 // original slot indices are u16, rather than a 146-row-only vector.
 if(!Number.isInteger(count)||count<0||count>65535)throw Error('topology bounds '+count);
 const slots=[[3,0],[3,1],[3,2],[10,0],[10,1]].map(([channel,position])=>{
  const index=ac.add(0x1e8f8+(channel*25+position)*2).readU16();
  if(index>=count)return {channel,position,index};
  const p=rows.add(index*0xf0);
  return {channel,position,index,header_i32:Array.from({length:12},(_,i)=>p.add(i*4).readS32()),page_slots_raw:Array.from(new Uint8Array(p.add(0x2c).readByteArray(0xa0)))};
 });
 const n=ac.add(0xff4).readS32();if(n<0||n>350)throw Error('gem count bounds');
 const gems=Array.from({length:Math.min(n,10)},(_,i)=>{const p=ac.add(0xff8+i*33);return {position:p.readU16(),attachments:Array.from({length:10},(_,j)=>[p.add(2+j*2).readU8(),p.add(3+j*2).readU8()]),group:p.add(22).readU16(),level:p.add(24).readU8(),exp:p.add(25).readS32()};});
 const page=ac.add(0x1e2a0).readS32();if(page<0||page>9)throw Error('page bound');
 const selected=ac.add(0xe0+page*0x169),sn=selected.readU8();if(sn>90)throw Error('selection bound');
 const selections=Array.from({length:sn},(_,i)=>{const p=selected.add(1+i*4);return {channel:p.readU8(),position:p.add(1).readU8(),group:p.add(2).readU16()};});
 send({kind:'gem_slot_native_state',page,topology_count:count,slots,gems,selections});
})();
