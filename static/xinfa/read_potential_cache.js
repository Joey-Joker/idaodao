'use strict';
// Pure bounded reads: cache consumed by303E3F0. No calls/writes/hooks.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const manager=base.add(0x63f0c30).readPointer();
 if(manager.isNull()){send({kind:'xinfa_potential_cache_unavailable'});return;}
 const begin=manager.add(0x740).readPointer(),end=manager.add(0x748).readPointer();
 const count=end.sub(begin).toInt32()/0x2c;
 if(!Number.isInteger(count)||count<0||count>1000)throw Error('potential cache bounds '+count);
 const rows=[];
 for(let i=0;i<count;i++){
  const p=begin.add(i*0x2c);
  rows.push({id:p.readS32(),xinfa_id:p.add(4).readS32(),awake_level:p.add(8).readU8(),
   rate:p.add(0xc).readFloat(),primary5_native:[0x10,0x18,0x14,0x20,0x1c].map(o=>p.add(o).readS32()),
   unknown_tail:[p.add(0x24).readS32(),p.add(0x28).readS32()]});
 }
 send({kind:'xinfa_potential_cache_rows',count,rows});
})();
