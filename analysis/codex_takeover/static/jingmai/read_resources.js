// Pure bounded normal-acupoint snapshot. No native calls, hooks, writes.
(() => {
 const b=Process.getModuleByName('WuXia_Client_dx12.exe').base,w=b.add(0x6ae5058).readPointer();
 for(const offset of [0x510,0x518])try{
  const mgr=w.add(offset).readPointer(),start=mgr.add(0x78).readPointer(),end=mgr.add(0x80).readPointer(),bytes=end.sub(start).toInt32();
  if(bytes<=0||bytes>32000000)throw Error('vector bounds '+bytes);
  const stride=bytes/12543;
  if(!Number.isInteger(stride)||stride<0x80||stride>0x1000)throw Error('original12543 row/stride mismatch '+bytes);
  const ids=Array.from({length:6},(_,i)=>start.add(i*stride).readS32());
  if(ids.join(',')!=='1,101,102,103,104,105')throw Error('original row identity mismatch '+ids);
  send({kind:'jingmai_resource_header',offset,stride,count:12543,bytes});
  for(let i=0;i<12543;i+=30){const rows=[];for(let j=i;j<Math.min(i+30,12543);j++){
    const p=start.add(j*stride);rows.push({id:p.readS32(),raw:Array.from(new Uint8Array(p.readByteArray(stride))).map(v=>v.toString(16).padStart(2,'0')).join('')});
   }send({kind:'jingmai_resource_rows',rows});}
  send({kind:'jingmai_resource_done',offset,count:12543});return;
 }catch(e){send({kind:'jingmai_resource_candidate',offset,error:String(e)});}
 send({kind:'jingmai_resource_error',error:'No identity-matched original table'});
})();
