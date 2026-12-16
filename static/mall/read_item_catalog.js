// Pure read of existing typed item tables. No hooks, native calls or writes.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const safe=f=>{try{return f();}catch(e){return null;}};
 const world=at(0x6ee5058).readPointer();
 for(const [off,kind] of [[0x230,'normal'],[0x298,'equipment']]){
  try{
   const manager=world.add(off).readPointer(),b=manager.add(0x78).readPointer(),e=manager.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x6e8;
   if(!Number.isInteger(n)||n<0||n>100000)throw Error('invalid table bounds '+n);
   let rows=[];
   for(let i=0;i<n;i++){
    const p=b.add(i*0x6e8),id=p.readU32(),pack=p.add(0x280).readS32();
    rows.push({template_id:id,name:safe(()=>p.add(8).readPointer().readUtf8String()),source_table:off,kind,
     stack_limit:kind==='equipment'?1:pack,ext_param_type:p.add(0x284).readS32(),type_param:p.add(0x288).readS32(),
     durability:kind==='equipment'?p.add(0x2ec).readS32():null,
     sell_cost:p.add(0x88).readS32(),level_min:p.add(0x18).readS32()});
    if(rows.length===250){send({kind:'mall_item_resource_batch',rows});rows=[];}
   }
   if(rows.length)send({kind:'mall_item_resource_batch',rows});
   send({kind:'mall_item_resource_table_done',source_table:off,count:n});
  }catch(e){send({kind:'mall_item_resource_error',source_table:off,error:String(e)});}
 }
 send({kind:'mall_item_resource_done'});
})();
