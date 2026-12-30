'use strict';
// Standalone read-only enumeration. No hooks, NativeFunction, game calls or writes.
// Parent can load in the existing approved observer; this file does not attach.
const itemMod = Process.getModuleByName('WuXia_Client_dx12.exe');
const itemVA = va => itemMod.base.add(va-0x400000);
const itemWanted = new Set([10101007,10102007,10101008,10102008,10901027,10901020,6201256,6202256,6202001,6202002]);
const itemPattern = /金疮|金创|药|丹|膏|止血|回春|补血|治疗|potion|jinchuang|huixue/i;
function itemText(row, offset) {
  // Fixed-length readUtf8String(1024) validates unrelated bytes after NUL and
  // can reject an otherwise valid short string. Stop at the first NUL instead.
  try { const p=row.add(offset).readPointer(); return p.isNull()?'':p.readUtf8String(); }
  catch (_) { return null; }
}
function itemHex(p,n) {
  try {return Array.from(new Uint8Array(p.readByteArray(n))).map(v=>v.toString(16).padStart(2,'0')).join('');}
  catch(e) {return {error:String(e)};}
}
function itemStringProbe(row,offset) {
  try {
    const p=row.add(offset).readPointer();
    const r={offset,pointer:p.toString(),rawSlot:itemHex(row.add(offset),8)};
    if(p.isNull())return r;
    r.head64=itemHex(p,64);r.prefix16=itemHex(p.sub(16),16);
    try {r.utf8=p.readUtf8String();}catch(e){r.utf8Error=String(e);}
    // Raw evidence only: don't reinterpret arbitrary bytes as a UTF16 name.
    return r;
  } catch(e) {return {offset,error:String(e)};}
}
function itemRow(p) {
  const r={pointer:p.toString(),id:p.readU32(),name:itemText(p,8)};
  for (const [name,offset] of Object.entries({levelMin:0x18,levelMax:0x1c,useNum:0xbc,
      skillEffect:0xf0,packMax:0x280,extParamType:0x284,typeParam:0x288,
      equipCareer:0x2cc,durability:0x2ec})) r[name]=p.add(offset).readS32();
  r.cooldown=p.add(0x150).readFloat();
  r.useCondition=itemText(p,0xc0);r.otherEffect=itemText(p,0xd8);r.explain=itemText(p,0x4d0);
  r.head96=itemHex(p,96);
  r.cooldownVectors=[0x158,0x170,0x188].map(offset=>{
    try {
      const begin=p.add(offset).readPointer(),end=p.add(offset+8).readPointer();
      const count=Number(end.sub(begin).toString())/4;
      if(!Number.isInteger(count)||count<0||count>128) return {offset,error:'invalid vector count',count};
      return {offset,count,values:Array.from({length:count},(_,i)=>begin.add(i*4).readFloat())};
    }catch(e){return {offset,error:String(e)};}
  });
  r.stringProbes=[8,0xc0,0xd8,0x4d0].map(o=>itemStringProbe(p,o));
  return r;
}
let itemAttempts=0;
function itemStart() {
  try {
    const world=itemVA(0x6ee5058).readPointer();
    if (world.isNull()) throw new Error('world absent');
    const manager=world.add(0x230).readPointer();
    if (manager.isNull()) throw new Error('item manager absent');
    const first=manager.add(0x78).readPointer(),end=manager.add(0x80).readPointer();
    const bytes=Number(end.sub(first).toString()),count=bytes/0x6e8;
    if (first.isNull() || !Number.isInteger(count) || count<=0 || count>500000) throw new Error('invalid item range '+count);
    send({kind:'native_item_resource_range',manager:manager.toString(),first:first.toString(),end:end.toString(),count,stride:0x6e8});
    try {
      const cdTable=world.add(0x2050).readPointer();
      const begin=cdTable.add(0x20).readPointer(),end=cdTable.add(0x28).readPointer();
      const cdCount=Number(end.sub(begin).toString())/8;
      if(!Number.isInteger(cdCount)||cdCount<0||cdCount>10000) throw new Error('invalid CD mapping count '+cdCount);
      send({kind:'native_skill_item_cd_table',table:cdTable.toString(),count:cdCount,
        rows:Array.from({length:cdCount},(_,i)=>({itemId:begin.add(i*8).readS32(),skillId:begin.add(i*8+4).readS32()}))});
    }catch(e){send({kind:'native_skill_item_cd_table_error',error:String(e)});}
    let i=0,matches=0,errors=0;
    function batch() {
      const stop=Math.min(i+1000,count);
      const ids=[];
      for (;i<stop;i++) {
        try {
          const p=first.add(i*0x6e8),id=p.readU32(),name=itemText(p,8);
          ids.push(id);
          const medicineRange=id>=2002000 && id<2002100;
          const likelyHeal=p.add(0xbc).readS32()===1 && p.add(0x18).readS32()<=1 &&
            /(?:回复|恢复).{0,12}(?:气血|内息)|(?:气血|内息).{0,12}(?:回复|恢复)/.test(itemText(p,0x4d0)||'');
          if(i<3 || itemWanted.has(id) || medicineRange || likelyHeal || (name && itemPattern.test(name))) {
            // Cap verbose matches without stopping the scan for requested IDs.
            if(matches<200 || itemWanted.has(id) || medicineRange || likelyHeal) {send({kind:'native_item_resource',index:i,...itemRow(p)});matches++;}
          }
        } catch(_) {errors++;}
      }
      send({kind:'native_item_id_batch',endIndex:i,ids});
      if(i<count) setTimeout(batch,10);
      else send({kind:'native_item_resource_done',count,matches,errors});
    }
    batch();
  } catch(e) {
    if(++itemAttempts<30) setTimeout(itemStart,2000);
    else send({kind:'native_item_resource_error',error:String(e),attempts:itemAttempts});
  }
}
setTimeout(itemStart,1000);
