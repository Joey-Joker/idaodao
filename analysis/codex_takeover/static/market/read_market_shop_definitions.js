'use strict';
// Passive, bounded source metadata verification. No hooks, calls or state writes.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ee5058-0x400000).readPointer(),table=world.add(0x550).readPointer();
 const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer();
 const count=end.sub(begin).toInt32()/0x1e8;
 if(!Number.isInteger(count)||count<1||count>100000)throw Error('shop definition bounds '+count);
 const wanted=new Set(globalThis.MARKET_SHOP_IDS||[4150,4278]),rows=[];
 for(let i=0;i<count;i++){
   const p=begin.add(i*0x1e8),id=p.readU32();
   if(wanted.has(id))rows.push({id,refresh_type:p.add(0x130).readS32()});
 }
 send({kind:'market_shop_definitions',count,stride:0x1e8,rows});
})();
