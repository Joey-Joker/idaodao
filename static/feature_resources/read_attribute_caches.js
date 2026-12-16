// Bounded read-only snapshot of the exact destination arrays in2f91990.
function snapshotAttributeCaches(base) {
  const actor=base.add(0x63efa30).readPointer();
  const read=(start,count)=>{
    const rows=[];
    for(let i=0;i<count;i++){
      const p=actor.add(start+i*13);
      rows.push({index:i,storedType:p.readU8(),basic:p.add(1).readS32(),merged:p.add(5).readS32(),transformable:p.add(9).readS32()});
    }
    return rows;
  };
  return {actor:String(actor),primary:read(0x8e0,8),fight:read(0x948,169)};
}
try{send({kind:'attribute_cache_snapshot',snapshot:snapshotAttributeCaches(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(e){send({kind:'attribute_cache_error',error:String(e)});}
