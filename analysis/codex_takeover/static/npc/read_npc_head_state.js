// Pure read only. No native calls/hooks/writes. Source layout:
// NpcProperty.bShowNamePanel+1A4 reflection493A9F5..493AA1D;
// 58D consumer1D0B354..1D0B457 writes name into base component+D0.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
 const actors=new Set(globalThis.NPC_HEAD_RIDS||['726611441560162','829136233986616']);
 const ids=new Set(globalThis.NPC_HEAD_TEMPLATE_IDS||[20104701,80037]);
 function sso(p){const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t;if(n<0||n>4096)return null;return n?(t&128?p.readPointer():p).readUtf8String(n):'';}
 function str(p){const q=p.readPointer();if(q.isNull())return null;for(let n=0;n<4096;n++)if(q.add(n).readU8()===0)return q.readUtf8String(n);return null;}
 try{
  const world=at(0x6ee5058).readPointer(),t=world.add(0x2f8).readPointer(),b=t.add(0x78).readPointer(),e=t.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x288,rows=[];
  if(!Number.isInteger(n)||n<0||n>200000)throw Error('NpcTable bounds');
  for(let i=0;i<n;i++){const p=b.add(i*0x288),id=p.readU32();if(ids.has(id))rows.push({id,name:safe(()=>str(p.add(0x10))),title:safe(()=>str(p.add(0x18))),showNamePanel:p.add(0x1a4).readU8(),npcType:p.add(0x30).readS32(),npcShowType:p.add(0x34).readS32()});}
  send({kind:'npc_head_resource_state',rows});
  const types=at(0x64396a0).add(8).readPointer(),components=[];
  for(const category of [1,2]){
   const m=types.add(category*8).readPointer(),count=m.add(0x18).readU32(),buckets=m.add(0x10).readPointer();
   if(count<1||count>100000)continue;const sentinel=buckets.add(count*8).readPointer(),seen=new Set();
   for(let i=0;i<count;i++){let q=buckets.add(i*8).readPointer();while(!q.isNull()&&!q.equals(sentinel)&&!seen.has(String(q))&&seen.size<10000){seen.add(String(q));const actor=q.readU64().toString();if(actors.has(actor)){const p=q.add(8).readPointer();components.push({actor,category,component:String(p),vtable:safe(()=>String(p.readPointer())),baseName:category===1?safe(()=>sso(p.add(0xd0))):null,aliveHealth114:category===1?safe(()=>(p.add(0x114).readU32()^0xa59cf5b6)|0):null,headHpCur:category===1?safe(()=>(p.add(0x118).readU32()^0xa59cf5b6)|0):null,headHpMax:category===1?safe(()=>(p.add(0x11c).readU32()^0xa59cf5b6)|0):null});}q=q.add(0x10).readPointer();}}
  }
  send({kind:'npc_head_component_state',components});
  const mgr=at(0x67efa10).readPointer(),groups=[];
  for(let i=0;i<18;i++){const p=safe(()=>mgr.add(i*8).readPointer());if(p===null||p.isNull())continue;groups.push({index:i,object:String(p),groupName:safe(()=>sso(p.add(8))),defaultPath:safe(()=>sso(p.add(0x28))),vtable:safe(()=>String(p.readPointer()))});}
  send({kind:'npc_head_setting_groups',manager:String(mgr),groups});
 }catch(e){send({kind:'npc_head_state_error',error:String(e)});}
})();
