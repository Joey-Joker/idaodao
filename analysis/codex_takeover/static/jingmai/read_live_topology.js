// Pure bounded reads of QSAcupointData's already-loaded topology. No calls/hooks.
(() => {
 try {
  const b=Process.getModuleByName('WuXia_Client_dx12.exe').base;
  const data=b.add(0x6af0dc0),start=data.add(0xf28).readPointer(),end=data.add(0xf30).readPointer();
  const bytes=end.sub(start).toInt32(),stride=0xf0,count=bytes/stride;
  if(!Number.isInteger(count)||count<1||count>10000)throw Error('topology vector bounds '+bytes);
  send({kind:'jingmai_live_topology_header',count,stride});
  const rows=[];
  for(let channel of [1,2,3,4,5,6,7,8,9,10])for(let position=0;position<25;position++){
   const index=data.add(0x1e8f8+(channel*25+position)*2).readU16();
   if(index===65535)continue;
   if(index>=count)throw Error('topology index outside vector '+index);
   const p=start.add(index*stride);
   rows.push({channel,position,index,raw:Array.from(new Uint8Array(p.readByteArray(stride))).map(v=>v.toString(16).padStart(2,'0')).join('')});
  }
  send({kind:'jingmai_live_topology_rows',rows});
  send({kind:'jingmai_live_topology_done',count:rows.length});
  const world=b.add(0x6ae5058).readPointer(),table=world.add(0x520).readPointer();
  const gs=table.add(0x78).readPointer(),ge=table.add(0x80).readPointer(),gemBytes=ge.sub(gs).toInt32();
  const gemStride=gemBytes/4189;
  if(!Number.isInteger(gemStride)||gemStride<0x100||gemStride>0x1000)throw Error('gem table bounds '+gemBytes);
  const ids=Array.from({length:4},(_,i)=>gs.add(i*gemStride).readS32());
  if(ids.join(',')!=='65001,65002,65003,10101')throw Error('gem identity '+ids);
  send({kind:'jingmai_gem_resource_header',count:4189,stride:gemStride});
  for(let i=0;i<4189;i+=30){const batch=[];for(let j=i;j<Math.min(i+30,4189);j++){
    const p=gs.add(j*gemStride);batch.push({id:p.readS32(),raw:Array.from(new Uint8Array(p.readByteArray(gemStride))).map(v=>v.toString(16).padStart(2,'0')).join('')});
   }send({kind:'jingmai_gem_resource_rows',rows:batch});}
  send({kind:'jingmai_gem_resource_done',count:4189});
 }catch(e){send({kind:'jingmai_live_topology_error',error:String(e)});}
})();
