// Pure current EquipSetTable bytes. No hooks/native calls/writes.
(() => {try {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ae5058).readPointer(),table=world.add(0x2a8).readPointer();
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join('');
 const out={world:String(world),table:String(table),header:hex(table,0x38),stride:0x148};
 send({kind:'equipment_set_header',snapshot:out});
 //242dba0 destructor proves object38 and vector+20;242db61 stride148.
 const begin=table.add(0x20).readPointer(),end=table.add(0x28).readPointer(),size=end.sub(begin).toInt32();
 out.begin=String(begin);out.end=String(end);out.size=size;
 if(size<0||size>4*1024*1024||size%0x148)throw Error('EquipSet vector bounds '+size);
 out.vector_hex=size?hex(begin,size):'';
 out.rows=[];
 for(let i=0;i<size/0x148;i++){
  const p=begin.add(i*0x148),row={id:p.readU32(),index:i,raw_hex:hex(p,0x148),vectors:[]};
  for(let off=0x30;off<=0xf0;off+=0x18)try{const b=p.add(off).readPointer(),e=p.add(off+8).readPointer(),n=e.sub(b).toInt32();
   if(n<0||n>65536)throw Error('set nested vector bounds');row.vectors.push({offset:off,size:n,hex:n?hex(b,n):''});
  }catch(e){row.vectors.push({offset:off,error:String(e)});}
  out.rows.push(row);
 }
 send({kind:'equipment_set_snapshot',snapshot:out});
}catch(e){send({kind:'equipment_set_snapshot',error:String(e)});}})();
