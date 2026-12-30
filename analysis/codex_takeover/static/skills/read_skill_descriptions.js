// Bounded read-only snapshot of native FullSkill text fields. No calls or writes.
(() => {try {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ae5058).readPointer(),manager=world.add(0x190).readPointer();
 const buckets=manager.add(0x98).readPointer(),count=manager.add(0xa0).readU32();
 if(count<1||count>1000000)throw Error('skill table bounds');
 const wanted=new Set(globalThis.DESCRIPTION_SKILL_IDS),rows=[],seen=new Set();let scanned=0;
 const text=p=>{const q=p.readPointer();if(q.isNull())return {pointer:String(q),text:''};
   const bytes=[];for(let i=0;i<16384;i++){let c=q.add(i).readU8();if(!c)break;bytes.push(c);}
   return {pointer:String(q),hex:bytes.map(x=>x.toString(16).padStart(2,'0')).join('')};};
 for(let i=0;i<count;i++)for(let node=buckets.add(i*8).readPointer(),j=0;!node.isNull();node=node.add(16).readPointer(),j++){
   if(j>10000||scanned++>500000)throw Error('skill chain bounds');
   if(seen.has(String(node)))break;seen.add(String(node));const id=node.readU32();
   if(!wanted.has(id))continue;
   const d=node.add(8).readPointer(),r={id,address:String(d)};
   for(const [name,off] of [['tips',0x1a8],['decorative',0x1b0],['name',0x1b8],['icon',0x1c0]])try{r[name]=text(d.add(off));}catch(e){r[name]={error:String(e)};}
   rows.push(r);
 }
 const decoManager=base.add(0x67f0ab0-0x400000).readPointer();
 const decoState={pointer:String(decoManager),ready:decoManager.add(0x1aa).readU8(),count:decoManager.add(0x3f1).readU32()};
 send({kind:'skill_description_snapshot',requested:[...wanted],scanned,rows,decoState});
}catch(e){send({kind:'skill_description_snapshot',error:String(e)});}})();
