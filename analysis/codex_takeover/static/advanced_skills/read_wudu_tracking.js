// Pure helper; no automatic execution, native functions, hooks, writes or timers.
// Parent owns observation and supplies existing readAllCareerSkillSnapshot.
function readWuduTrackingResources(base) {
 const ids=[17110001,17110101,17110201,17110301,17104001,17104101,17104201,17104301,17131101,17121901,17101001,17102001];
 if(typeof readAllCareerSkillSnapshot!=='function')throw Error('Load pure career skill reader first');
 const world=base.add(0x6ae5058).readPointer();if(world.isNull())throw Error('No world');
 let budget=16*1024*1024,termBudget=16384;
 const hex=(p,n)=>{if(n<0||n>65536||n>budget)throw Error('byte budget');budget-=n;return Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');};
 const text=(p,max=256)=>{
  if(p.isNull())return null;let n=0;
  while(n<max){if(--budget<0)throw Error('text budget');if(p.add(n).readU8()===0)return p.readUtf8String(n);n++;}
  throw Error('unterminated bounded string');
 };
 const vec=(p,stride,max)=>{
  const b=p.readPointer(),e=p.add(8).readPointer(),size=e.sub(b).toInt32();
  if(size<0||size>stride*max||size%stride||(size>0&&b.isNull()))throw Error('vector bounds '+size+'/'+stride);
  return Array.from({length:size/stride},(_,i)=>b.add(i*stride));
 };
 const rtti=p=>{const vt=p.readPointer(),col=vt.sub(8).readPointer();return {vtableVA:String(vt.sub(base).add(0x400000)),class_name:text(base.add(col.add(12).readU32()).add(16),192)};};
 const expression=p=>{
  const result={pointer:String(p)};if(p.isNull())return result;
  try{Object.assign(result,rtti(p));if(result.class_name!=='.?AVQSCompiledExpression@@')throw Error('not QSCompiledExpression');
   result.header=hex(p,0x68);result.frames=[];
   for(const [i,fr] of vec(p.add(0x50),0x30,128).entries()){
    const frame={index:i,conditions:[],operations:[]};result.frames.push(frame);
    for(const [name,off] of [['conditions',0],['operations',0x18]])for(const cell of vec(fr.add(off),0x28,512)){
     if(--termBudget<0)throw Error('term budget');
     const item={pointer:String(cell),operation_name:text(cell.readPointer(),128),word8:cell.add(8).readU32(),word12:cell.add(12).readU32(),raw:hex(cell,0x28),arguments:[]};
     frame[name].push(item);
     // Exact read_zhenwu_precast.js layout: cell+10/+18 is a vector of
     // 16-byte literal cells, uint64 flag then UTF-8 source atom pointer.
     try{for(const [index,arg] of vec(cell.add(0x10),0x10,128).entries()){
      const row={index,flag:String(arg.readU64()),raw:hex(arg,0x10)};item.arguments.push(row);
      try{row.value=text(arg.add(8).readPointer(),512);}catch(e){row.error=String(e);}
     }}catch(e){item.argument_error=String(e);}
    }
   }
  }catch(e){result.error=String(e);}
  return result;
 };
 const hash=(mgr,off,wanted)=>{
  if(mgr.isNull())throw Error('null manager');const h=mgr.add(off),b=h.add(8).readPointer(),count=h.add(16).readU32();
  if(b.isNull()||count<1||count>1000000)throw Error('hash bounds');const found=new Map(),seen=new Set();let scanned=0;
  outer:for(let i=0;i<count;i++){let p=b.add(i*8).readPointer();for(let j=0;!p.isNull();j++){
   if(j>=10000||++scanned>500000)throw Error('hash traversal bounds');if(seen.has(String(p)))break;seen.add(String(p));
   const id=p.readU32();if(wanted.has(id))found.set(id,p.add(8).readPointer());p=p.add(16).readPointer();
   if(found.size===wanted.size)break outer;
  }}return {found,count,scanned};
 };
 const definitions=readAllCareerSkillSnapshot(base,ids);if(definitions.truncated)throw Error('skill definitions truncated');
 const statements=[];
 for(const row of definitions.rows){const p=ptr(row.definition),r={id:row.id,functions:{}};statements.push(r);
  for(const [name,off] of [['CostExtraFunc',0xf8],['NeedsCostExtraFunc',0x100],['NeedsStatusFunc',0x118],['SelectPositionFunc',0x120],['OnLearnFunc',0x180],['PreCastFunc',0x188],['LogicFunc',0x190],['ShowInDynamicFunc',0x198]])
   try{r.functions[name]=expression(p.add(off).readPointer());}catch(e){r.functions[name]={error:String(e)};}
 }
 const buffIds=new Set([171405,171101,171102,171041,1065]),dynamicBuffIds=new Set();
 for(const row of statements)for(const fn of Object.values(row.functions))for(const fr of fn.frames||[])for(const cell of [...fr.conditions,...fr.operations]){
  if(!['AddBuff','IsHaveBuff','DelBuff','RemoveBuff'].includes(cell.operation_name))continue;
  // Only explicit numeric argument atoms, including the known third AddBuff
  // operand; retain all candidates rather than executing conditional frames.
  const arg=(cell.arguments||[])[2];if(arg&&/^\d+$/.test(arg.value||'')){const id=Number(arg.value);if(id>0&&id<=0x7fffffff)dynamicBuffIds.add(id);}
 }
 for(const id of dynamicBuffIds)buffIds.add(id);if(buffIds.size>64)throw Error('buff ID bound');
 const buffTable=hash(world.add(0x2f0).readPointer(),0x90,buffIds),buffs=[];
 const buffFunctions={PersistFunc:0x28,SkillOutFunc:0x30,BuffOutFunc:0x38,BuffInFunc:0x40,ShowBehaviorFunc:0x48,ShowIconFunc:0x50,CanUseItemFunc:0x58,SetDisapperableFunc:0x60,BreakSkillBehaviorFunc:0x68};
 for(const [id,p] of buffTable.found){const row={id,definition:String(p),functions:{}};buffs.push(row);
  try{row.actual_id=p.readU32();row.raw=hex(p,0xc0);
   for(const [name,off] of [['name',8],['description',16],['picture',24]])try{row[name]=text(p.add(off).readPointer(),2048);}catch(e){row[name+'_error']=String(e);}
   row.behavior=p.add(0x20).readU32();row.group=p.add(0x70).readS32();row.level=p.add(0x74).readS32();row.maxStack=p.add(0x78).readS32();
   row.categories=Array.from({length:4},(_,i)=>p.add(0x7c+i*4).readS32());
   row.flags={show:p.add(0xb0).readU8(),showSource:p.add(0xb1).readU8(),debuff:p.add(0xb2).readU8(),removable:p.add(0xb3).readU8(),highlight:p.add(0xb8).readU8()};
   for(const [name,off] of Object.entries(buffFunctions))try{row.functions[name]=expression(p.add(off).readPointer());}catch(e){row.functions[name]={error:String(e)};}
  }catch(e){row.error=String(e);}
 }
 const behaviorIds=new Set();
 for(const row of definitions.rows)if(row.behaviorID)behaviorIds.add(row.behaviorID);
 for(const row of buffs)if(row.behavior)behaviorIds.add(row.behavior);
 if(behaviorIds.size>128)throw Error('behavior IDs bound');
 const bt=hash(world.add(0x1a0).readPointer(),0x98,behaviorIds),behaviors=[];
 for(const [id,p] of bt.found){const out={id,definition:String(p),header:hex(p,0x60),events:[]};behaviors.push(out);
  try{for(const el of vec(p.add(0x60),0x68,64))for(const [group,off] of [['attacker',8],['defender',0x20],['puppet',0x38],['affected',0x50]])
   for(const st of vec(el.add(off),0x60,64))for(const cs of vec(st.add(0x48),0x58,32)){
    const atom=cs.add(8),events=vec(atom.add(8),8,1024),types=vec(atom.add(0x20),4,128);let ix=0;
    for(const q of types){const type=q.readU8(),count=q.add(2).readU16();if(ix+count>events.length)throw Error('compact count bounds');
     for(let j=0;j<count;j++){
      if(out.events.length>=2048)throw Error('event budget');const ev=events[ix++].readPointer();
      const x={pointer:String(ev),group,usage:el.readU32(),strikeTime:st.readFloat(),strikeType:st.add(4).readU32(),caseType:cs.readU32(),type,
       signature:ev.add(8).readU16(),enabled:ev.add(10).readU8(),leftTime:ev.add(12).readFloat(),duration:ev.add(16).readFloat(),header:hex(ev,0x14)};
      out.events.push(x);try{Object.assign(x,rtti(ev));}catch(e){x.rtti_error=String(e);}
      // Same bounded64B diagnostic sample as the existing shadow reader.
      // This is NOT a proved object size or permission to interpret extra fields.
      try{x.untyped_sample64=hex(ev,0x40);}catch(e){x.sample_error=String(e);}
      if([0,1,23,24,25,95].includes(type)){
       x.pointer_string_candidates=[];for(const off of [0x18,0x20,0x28,0x30,0x38])try{
        const value=text(ev.add(off).readPointer(),256);if(value)x.pointer_string_candidates.push({offset:off,value});
       }catch(_){}
      }
      x.compiled_expression_candidates=[];
      for(const off of [0x18,0x20,0x28,0x30,0x38])try{
       const q=ev.add(off).readPointer();if(!q.isNull()&&q.readPointer().equals(base.add(0x556fbf8-0x400000)))
        x.compiled_expression_candidates.push({offset:off,unproven_member_boundary:true,expression:expression(q)});
      }catch(_){}
     }
    }
   }
  }catch(e){out.error=String(e);}
 }
 return {schema_version:1,read_only:true,requested_skill_ids:ids,definitions,statements,buffs,
  buff_missing:Array.from(buffIds).filter(id=>!buffTable.found.has(id)),behaviors,behavior_missing:Array.from(behaviorIds).filter(id=>!bt.found.has(id)),
  remaining_byte_budget:budget,scope:'Original parasite/poison/tracking Skill/Buff resources, exact source argument atoms and compact behavior evidence; no eligibility, duration or target policy guessed'};
}
