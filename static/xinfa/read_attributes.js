'use strict';
// Passive bounded reads. Original 3043170/30432AA and 23FF6D0 prove this
// world+568 lookup table/vector+78/80/stride210. No native calls or writes.
(() => {
 const mod=Process.getModuleByName('WuXia_Client_dx12.exe'),base=mod.base;
 const world=base.add(0x6ae5058).readPointer(),table=world.add(0x568).readPointer();
 if(table.isNull())throw Error('original additional attribute table unavailable');
 const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer();
 const bytes=end.sub(begin).toInt32(),count=bytes/0x210;
 if(begin.isNull()||!Number.isInteger(count)||count<1||count>50000)throw Error('additional attribute table bounds '+count);
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
 let rtti=null;try{const vt=table.readPointer(),col=vt.sub(8).readPointer();rtti=base.add(col.add(12).readU32()).add(16).readUtf8String();}catch(e){rtti=String(e);}
 let rows=[];
 for(let i=0;i<count;i++){
  const p=begin.add(i*0x210);
  // 3043410 labels demonstrate these exact integer offsets in the same
  // accumulated 210-byte layout populated by 3042BB0 from source rows.
  rows.push({id:p.readS32(),raw:hex(p,0x210),primary:{Lidao:p.add(0x54).readS32(),Qijin:p.add(0x58).readS32(),Gengu:p.add(0x5c).readS32(),Dongcha:p.add(0x60).readS32(),Shenfa:p.add(0x64).readS32(),Renjin:p.add(0x68).readS32()}});
  if(rows.length===100){send({kind:'xinfa_additional_attribute_rows',rows});rows=[];}
 }
 if(rows.length)send({kind:'xinfa_additional_attribute_rows',rows});
 send({kind:'xinfa_additional_attribute_done',count,stride:0x210,table:String(table),rtti,scope:'complete original world+568 table; raw fields authoritative; primary labels static3043410'});
})();
