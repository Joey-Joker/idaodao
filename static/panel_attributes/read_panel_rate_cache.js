// Pure reads only. No calls, hooks, writes or automatic execution.
function readPanelRateSnapshot(base) {
 const at=v=>base.add(v-0x400000);
 const p=at(0x67efa30).readPointer();
 const hex=(q,n)=>Array.from(new Uint8Array(q.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
 const constants={};
 for(const [name,address] of [['divisor',0x582fa88],['tooltip_multiplier',0x582e504],['lower_epsilon',0x582e364]])
  constants[name]={address:String(at(address)),value:at(address).readFloat(),raw:hex(at(address),4)};
 const result={constants,base_data:String(p),scope:'Original native panel constants and existing cache; no evaluated combat claims'};
 if(p.isNull()){result.error='Native self panel has not cached base data';return result;}
 const hi=(p.add(0x10).readU32()^0xa59cf5b6)>>>0,lo=(p.add(0x14).readU32()^0xa59cf5b6)>>>0;
 result.actor_hex='0x'+hi.toString(16).padStart(8,'0')+lo.toString(16).padStart(8,'0');
 result.revision=p.add(8).readU32();result.rows=[];
 for(const [label,index] of [['hit',37],['block',38],['crit',39],['tenacity',40],['crit_multiple',41]]){
  const q=p.add(0x948+index*13);
  result.rows.push({label,wire_type:index,stored_type:q.readU8(),basic:q.add(1).readS32(),merged:q.add(5).readS32(),transformable:q.add(9).readS32(),raw:hex(q,13)});
 }
 const q=p.add(0x8e0+5*13);result.primary5_tenacity_tooltip={stored_type:q.readU8(),basic:q.add(1).readS32(),merged:q.add(5).readS32(),transformable:q.add(9).readS32()};
 return result;
}
