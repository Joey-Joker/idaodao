// Pure bounded client stBuff reads. No hooks, native calls or writes.
// The source data has UI/Persist callbacks, not server Buff lifetimes.
function readZhenwuBuffResources(base) {
 const world=base.add(0x6ae5058).readPointer(),manager=world.add(0x2f0).readPointer();
 const hash=manager.add(0x90),buckets=hash.add(8).readPointer(),count=hash.add(16).readU32();
 if(count<1||count>1000000)throw Error('Buff hash bounds');
 const wanted=new Set([180108,180101,180103,180106,180107,181403]),found=new Map(),seen=new Set();let scanned=0;
 outer:for(let i=0;i<count;i++){let node=buckets.add(i*8).readPointer();for(let j=0;!node.isNull();j++){
  if(j>=10000||scanned>=500000)throw Error('Buff scan bounds');
  if(seen.has(String(node)))break;seen.add(String(node));scanned++;
  const id=node.readU32();if(wanted.has(id))found.set(id,node.add(8).readPointer());
  node=node.add(16).readPointer();if(found.size===wanted.size)break outer;
 }}
 const names={PersistFunc:0x28,SkillOutFunc:0x30,BuffOutFunc:0x38,BuffInFunc:0x40,ShowBehaviorFunc:0x48,ShowIconFunc:0x50,CanUseItemFunc:0x58,SetDisapperableFunc:0x60,BreakSkillBehaviorFunc:0x68};
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
 const string=p=>{const q=p.readPointer();if(q.isNull())return null;const b=new Uint8Array(q.readByteArray(256)),n=b.indexOf(0);return q.readUtf8String(n<0?256:n);};
 const rows=[];
 for(const [id,p] of found){const r={id,definition:String(p),actualId:p.readU32(),raw:hex(p,0xc0),functions:[]};
  for(const [name,offset] of [['name',8],['description',16],['picture',24]])try{r[name]=string(p.add(offset));}catch(e){r[name+'Error']=String(e);}
  r.behavior=p.add(0x20).readU32();r.group=p.add(0x70).readS32();r.level=p.add(0x74).readS32();r.maxStack=p.add(0x78).readS32();
  r.categories=Array.from({length:4},(_,i)=>p.add(0x7c+i*4).readS32());
  r.flags={show:p.add(0xb0).readU8(),showSource:p.add(0xb1).readU8(),debuff:p.add(0xb2).readU8(),removable:p.add(0xb3).readU8(),highlight:p.add(0xb8).readU8()};
  for(const [name,offset] of Object.entries(names))try{const q=p.add(offset).readPointer(),f={name,offset,pointer:String(q),header:q.isNull()?null:hex(q,0x68)};
   if(!q.isNull())try{const col=q.readPointer().sub(8).readPointer(),type=base.add(col.add(12).readU32()).add(16);const bb=new Uint8Array(type.readByteArray(128)),n=bb.indexOf(0);f.rtti=type.readUtf8String(n<0?128:n);}catch(_){}
   r.functions.push(f);
  }catch(e){r.functions.push({name,offset,error:String(e)});}
  rows.push(r);
 }
 return {manager:String(manager),count,scanned,rows,missing:Array.from(wanted).filter(id=>!found.has(id))};
}
try{send({kind:'zhenwu_buff_snapshot',snapshot:readZhenwuBuffResources(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(e){send({kind:'zhenwu_buff_snapshot',error:String(e)});}
