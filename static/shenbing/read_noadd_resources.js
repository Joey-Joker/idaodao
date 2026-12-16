// Passive reads only. Restore full Logic argument vectors and CastSkill/subSkill
// dependencies for the37 No-Add skills. No evaluator/game calls or attachment.
(() => {
 'use strict';
 const initial=globalThis.SHENBING_NOADD_IDS||Array.from({length:32},(_,i)=>122501869+i).concat([202663011,202663111,202663211,202663311,202664011]);
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,world=base.add(0x6ae5058).readPointer();
 const manager=world.add(0x190).readPointer(),hash=manager.add(0x90),buckets=hash.add(8).readPointer(),bucketCount=hash.add(16).readU32();
 let budget=4*1024*1024;
 const readHex=(p,n)=>{if(n<0||n>65536||n>budget)throw Error('NoAdd byte budget');budget-=n;return Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');};
 const cstring=(p,max=512)=>{
  if(p.isNull())return null;
  let size=0;
  while(size<max){const n=Math.min(16,max-size);if(n>budget)throw Error('NoAdd byte budget');budget-=n;
   const data=new Uint8Array(p.add(size).readByteArray(n)),zero=data.indexOf(0);
   if(zero>=0)return p.readUtf8String(size+zero);size+=n;
  }throw Error('NoAdd string bound');
 };
 const vec=(p,stride,max)=>{
  const begin=p.readPointer(),end=p.add(8).readPointer(),cap=p.add(16).readPointer();
  const n=Number(end.sub(begin).toString());
  if(end.compare(begin)<0||cap.compare(end)<0||!Number.isSafeInteger(n)||n%stride||n>stride*max||(n&&begin.isNull()))throw Error('NoAdd vector bounds');
  return {begin,count:n/stride};
 };
 const definitions=new Map(),seen=new Set();let scanned=0;
 try{
  if(!Array.isArray(initial)||initial.length>100||initial.some(x=>!Number.isInteger(x)||x<1||x>0x7fffffff))throw Error('NoAdd IDs');
  if(buckets.isNull()||bucketCount<1||bucketCount>1000000)throw Error('NoAdd hash bounds');
  for(let i=0;i<bucketCount;i++){
   let node=buckets.add(i*8).readPointer();
   for(let j=0;!node.isNull();j++){
    if(j>=10000||scanned>=500000)throw Error('NoAdd hash scan bound');
    if(seen.has(String(node)))break;seen.add(String(node));scanned++;
    definitions.set(node.readU32(),node.add(8).readPointer());node=node.add(16).readPointer();
   }
  }
  const todo=initial.map(id=>[id,0]),done=new Set(),rows=[],missing=[],errors=[];
  const add=(id,depth)=>{if(Number.isInteger(id)&&id>0&&id<=0x7fffffff&&depth<=6&&!done.has(id))todo.push([id,depth]);};
  const expression=(pointer,depth)=>{
   if(pointer.isNull())return {pointer:String(pointer),frames:[]};
   const frames=vec(pointer.add(0x50),0x30,128),result={pointer:String(pointer),frame_count:frames.count,frames:[]};
   for(let i=0;i<frames.count;i++){
    const p=frames.begin.add(i*0x30),frame={index:i};
    for(const [key,offset] of [['conditions',0],['operations',0x18]]){
     const cells=vec(p.add(offset),0x28,512);frame[key]=[];
     for(let j=0;j<cells.count;j++){
      const cell=cells.begin.add(j*0x28),name=cstring(cell.readPointer(),128),args=vec(cell.add(0x10),0x10,64);
      const operation={index:j,name,raw:readHex(cell,0x28),arguments:[]};
      for(let k=0;k<args.count;k++){
       const arg=args.begin.add(k*0x10),value=arg.add(8).readPointer(),item={index:k,type:String(arg.readU64()),raw:readHex(arg,16)};
       try{item.text=cstring(value,512);}catch(error){item.text_error=String(error);}
       operation.arguments.push(item);
      }
      if(name==='CastSkill'){
       const text=(operation.arguments[2]||{}).text;
       if(typeof text==='string'&&/^[1-9][0-9]*$/.test(text))add(Number(text),depth+1);
      }
      frame[key].push(operation);
     }
    }
    result.frames.push(frame);
   }
   return result;
  };
  while(todo.length){
   if(done.size>=512)throw Error('NoAdd dependency bound');
   const [id,depth]=todo.shift();if(done.has(id))continue;done.add(id);
   const p=definitions.get(id);if(!p||p.isNull()){missing.push(id);continue;}
   const row={id,depth,definition:String(p)};
   try{
    row.raw=readHex(p,0x1a8);row.group_id=p.add(8).readU32();row.rank_word=p.add(0x28).readU32();
    row.behavior_id=p.add(0x1a0).readU32();row.word_1a4=p.add(0x1a4).readU32();
    row.header_words=Array.from({length:32},(_,i)=>p.add(i*4).readU32());
    const sub=vec(p.add(0x80),4,512);row.subskills=Array.from({length:sub.count},(_,i)=>sub.begin.add(i*4).readS32());
    row.subskills.forEach(id=>add(id,depth+1));
    row.functions={};for(const [name,offset] of [['Add',0x180],['PreCast',0x188],['Logic',0x190]])row.functions[name]=expression(p.add(offset).readPointer(),depth);
   }catch(error){row.error=String(error);errors.push(id);}
   rows.push(row);
  }
  for(let i=0;i<rows.length;i+=20)send({kind:'shenbing_noadd_rows',rows:rows.slice(i,i+20)});
  const table=world.add(0x1a8).readPointer(),ui=vec(table.add(0x78),0x100,100000),uiRows=[];
  for(let i=0;i<ui.count;i++){
   const p=ui.begin.add(i*0x100),id=p.readU32();if(!done.has(id))continue;
   const row={id,raw:readHex(p,0x100)};
   try{row.name=p.add(0x14).readU32()&0x80000000?cstring(p.add(8).readPointer(),512):p.add(8).readUtf8String(16).split('\0')[0];}
   catch(error){row.name_error=String(error);}
   uiRows.push(row);
  }
  for(let i=0;i<uiRows.length;i+=30)send({kind:'shenbing_noadd_ui_rows',rows:uiRows.slice(i,i+30)});
  send({kind:'shenbing_noadd_done',requested:initial,scanned,definitions:definitions.size,rows:rows.length,missing,errors,ui_total:ui.count,ui_rows:uiRows.length,remaining_byte_budget:budget});
 }catch(error){send({kind:'shenbing_noadd_error',error:String(error)});send({kind:'shenbing_noadd_done',failed:true,errors:[String(error)]});}
})();
