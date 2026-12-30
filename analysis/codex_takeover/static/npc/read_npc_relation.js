// Pure component-registry read for the two original service NPCs and self.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const world=at(0x6ee5058).readPointer(),player=world.add(0x130).readPointer();
 const actors=new Set(['726611441560162','829136233986616',String(player.add(0x508).readU64())]);
 const types=at(0x64396a0).add(8).readPointer(),components=[];
 for(const category of [1,4]){
  const manager=types.add(category*8).readPointer();if(manager.isNull())continue;
  const count=manager.add(0x18).readU32(),buckets=manager.add(0x10).readPointer();
  if(count<1||count>100000)continue;const sentinel=buckets.add(count*8).readPointer(),seen=new Set();
  for(let i=0;i<count;i++){
   let q=buckets.add(i*8).readPointer();
   while(!q.isNull()&&!q.equals(sentinel)&&!seen.has(String(q))&&seen.size<10000){
    seen.add(String(q));const actor=String(q.readU64());
    if(actors.has(actor)){
     const p=q.add(8).readPointer();components.push({actor,category,component:String(p),vtable:String(p.readPointer()),
      fields:{f70:p.add(0x70).readU32(),f118:p.add(0x118).readU32(),f124:p.add(0x124).readU32(),f12c:p.add(0x12c).readU32()}});
    }
    q=q.add(0x10).readPointer();
   }
  }
 }
 const manager=world.add(0x2420).readPointer(),sentinel=manager.add(0x40),todo=[manager.add(0x48).readPointer()],seen=new Set(),camps=[];
 while(todo.length&&seen.size<4096){
  const node=todo.pop();if(node.isNull()||node.equals(sentinel)||seen.has(String(node)))continue;seen.add(String(node));
  const row=node.add(0x28);camps.push({id:row.readS32(),fields:Array.from({length:12},(_,i)=>row.add(i*4).readS32())});
  todo.push(node.readPointer(),node.add(8).readPointer());
 }
 const matrix=manager.add(0x38).readPointer(),relations=[];
 if(!matrix.isNull()){
  const begin=matrix.add(0x20).readPointer(),end=matrix.add(0x28).readPointer(),n=end.sub(begin).toInt32()/36;
  if(Number.isInteger(n)&&n>=0&&n<=4096)for(let i=0;i<n;i++)relations.push(Array.from({length:9},(_,j)=>begin.add(i*36+j*4).readS32()));
 }
 send({kind:'npc_relation_components',world:String(world),relation_manager:String(manager),components,camps,relations});
})();
