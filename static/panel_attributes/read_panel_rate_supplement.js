// Pure memory reads only; no calls, writes, hooks, or automatic execution.
function readPanelRateSupplement(base) {
 const at=v=>base.add(v-0x400000);
 const hex=(q,n)=>Array.from(new Uint8Array(q.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
 const constants={};
 for(const [name,v] of [['tooltip_fraction_divisor',0x582fd98],['tooltip_percent_multiplier',0x582fc24],['percentage_divisor',0x582fa88]])
  constants[name]={address:String(at(v)),raw:hex(at(v),4),value:at(v).readFloat()};
 const p=at(0x67efa30).readPointer(),result={constants,base_data:String(p),rows:[]};
 if(p.isNull()){result.error='Self panel has not cached base data';return result;}
 result.revision=p.add(8).readU32();
 for(let index=42;index<=48;index++){
  const q=p.add(0x948+index*13);
  result.rows.push({wire_type:index,stored_type:q.readU8(),basic:q.add(1).readS32(),merged:q.add(5).readS32(),transformable:q.add(9).readS32(),raw:hex(q,13)});
 }
 return result;
}
