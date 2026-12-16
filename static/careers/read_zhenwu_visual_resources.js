// One-shot resource reads only: no hooks, native calls, writes or timers.
// Expression layout follows static/advanced_skills/read_advanced_skills.js.
(() => {
 const skillIds=[18106001,18109501,18112301,18112201,18107001],configIds=[10,11,12,13,14];
 const result={kind:'zhenwu_visual_resources',schema_version:2,read_only:true,
  requested_skill_ids:skillIds,requested_config_ids:configIds,
  skills:[],buffs:[],behaviors:[],buff_behaviors:[],puppet_configs:[],references:[],unresolved_addbuff:[],
  missing:{skills:[],buffs:[],behaviors:[],buff_behaviors:[],puppet_configs:[]},errors:[]};
 let budget=32*1024*1024,termBudget=16384,eventCount=0;
 try {
  const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
  const world=base.add(0x6ae5058).readPointer();
  if(world.isNull())throw Error('No client world');
  const hex=(p,n)=>{
   if(n<0||n>65536||n>budget)throw Error('byte budget');budget-=n;
   return Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
  };
  const text=(p,max=256)=>{
   if(p.isNull())return null;
   for(let n=0;n<max;n++){
    if(--budget<0)throw Error('text budget');
    if(p.add(n).readU8()===0)return p.readUtf8String(n);
   }
   throw Error('unterminated bounded string');
  };
  const vec=(p,stride,max)=>{
   const b=p.readPointer(),e=p.add(8).readPointer(),bytes=e.sub(b);
   if(bytes.compare(ptr(stride*max))>0)throw Error('vector exceeds byte bound');
   const n=bytes.toInt32();
   if(n<0||n%stride||(n>0&&b.isNull()))throw Error('vector bounds '+n+'/'+stride);
   return Array.from({length:n/stride},(_,i)=>b.add(i*stride));
  };
  const rtti=p=>{
   const vt=p.readPointer(),col=vt.sub(8).readPointer();
   return {vtableVA:String(vt.sub(base).add(0x400000)),class_name:text(base.add(col.add(12).readU32()).add(16),192)};
  };
  const table=(manager,offset)=>{
   if(manager.isNull())throw Error('null resource manager');
   const h=manager.add(offset),b=h.add(8).readPointer(),count=h.add(16).readU32();
   if(b.isNull()||count<1||count>1000000)throw Error('hash bounds');
   const found=new Map(),seen=new Set();let scanned=0;
   for(let i=0;i<count;i++){
    let p=b.add(i*8).readPointer();
    for(let j=0;!p.isNull();j++){
     if(j>=10000||++scanned>500000)throw Error('hash traversal bounds');
     if(seen.has(String(p)))break;seen.add(String(p));
     found.set(p.readU32(),p.add(8).readPointer());p=p.add(16).readPointer();
    }
   }
   return {found,manager:String(manager),buckets:count,scanned};
  };
  const expression=p=>{
   const out={pointer:String(p),null:p.isNull(),frames:[]};
   if(p.isNull())return out;
   try {
    Object.assign(out,rtti(p));
    if(out.class_name!=='.?AVQSCompiledExpression@@')throw Error('not QSCompiledExpression');
    out.header=hex(p,0x68);
    for(const [index,frame]of vec(p.add(0x50),0x30,128).entries()){
     const row={index,raw:hex(frame,0x30),conditions:[],operations:[]};out.frames.push(row);
     for(const [name,offset]of [['conditions',0],['operations',0x18]]){
      for(const cell of vec(frame.add(offset),0x28,512)){
       if(--termBudget<0)throw Error('expression term budget');
       const item={pointer:String(cell),operation_name:text(cell.readPointer(),128),
        word8:cell.add(8).readU32(),word12:cell.add(12).readU32(),raw:hex(cell,0x28),arguments:[]};
       row[name].push(item);
       for(const [argumentIndex,arg]of vec(cell.add(0x10),0x10,128).entries()){
        item.arguments.push({index:argumentIndex,flag:String(arg.readU64()),raw:hex(arg,0x10),
         value:text(arg.add(8).readPointer(),2048)});
       }
      }
     }
    }
   }catch(error){out.error=String(error);}
   return out;
  };
  const pendingBuffs=new Set([180001,180018,180019,181501,181503,180005]);
  const addBuffReferences=(owner,functions)=>{
   for(const [callback,fn]of Object.entries(functions)){
    if(fn.error)result.errors.push({owner,callback,error:fn.error});
    for(const frame of fn.frames)for(const cell of [...frame.conditions,...frame.operations]){
     if(cell.operation_name==='CastSkill'){
      const value=cell.arguments[2]&&cell.arguments[2].value;
      if(/^\d+$/.test(value||'')){
       const id=Number(value);
       if(!skillIds.includes(id)){if(skillIds.length>=64)throw Error('CastSkill closure exceeds 64 resources');skillIds.push(id);}
      }
     }
     if(cell.operation_name!=='AddBuff')continue;
     const ref={owner,callback,frame:frame.index,operation:cell.pointer,arguments:cell.arguments};
     const value=cell.arguments[2]&&cell.arguments[2].value;
     if(/^\d+$/.test(value||'')&&Number(value)>0&&Number(value)<=0x7fffffff){
      ref.buff=Number(value);pendingBuffs.add(ref.buff);result.references.push(ref);
     }else result.unresolved_addbuff.push(ref);
    }
   }
  };
  const skills=table(world.add(0x190).readPointer(),0x90);
  result.skill_table={manager:skills.manager,buckets:skills.buckets,scanned:skills.scanned};
  const skillFunctions={CostExtraFunc:0xf8,NeedsCostExtraFunc:0x100,NeedsStatusFunc:0x118,
   SelectPositionFunc:0x120,OnLearnFunc:0x180,PreCastFunc:0x188,LogicFunc:0x190,ShowInDynamicFunc:0x198};
  const behaviorIds=new Set(),buffBehaviorIds=new Set();
  for(const id of skillIds){
   const p=skills.found.get(id);
   if(!p||p.isNull()){result.missing.skills.push(id);continue;}
   const row={id,definition:String(p),actual_id:p.readU32(),raw:hex(p,0x1a8),
    behavior:p.add(0x1a0).readU32(),cooperatorType:p.add(0xb0).readS32(),functions:{}};
   result.skills.push(row);
   for(const [name,offset]of Object.entries(skillFunctions))row.functions[name]=expression(p.add(offset).readPointer());
   if(row.behavior)behaviorIds.add(row.behavior);
   addBuffReferences({kind:'skill',id},row.functions);
  }
  const manager=world.add(0x410).readPointer();
  if(manager.isNull())throw Error('null QSPuppetConfig manager');
  result.puppet_table={manager:String(manager),table_vector_offset:0x78,row_stride:0x90,buff_vector_offset:0x48};
  for(const p of vec(manager.add(0x78),0x90,10000)){
   const id=p.readU32();if(!configIds.includes(id))continue;
   const row={id,definition:String(p),raw:hex(p,0x90),career:p.add(8).readS32(),gender:p.add(12).readS32(),
    index:p.add(0x14).readS32(),npc:p.add(0x38).readU32(),avatarType:p.add(0x3c).readS32(),
    equipRelative:p.add(0x40).readS32(),buff_vector_raw:hex(p.add(0x48),0x18),
    buff_ids:vec(p.add(0x48),4,128).map(q=>q.readU32())};
   result.puppet_configs.push(row);for(const buff of row.buff_ids)if(buff)pendingBuffs.add(buff);
  }
  result.missing.puppet_configs=configIds.filter(id=>!result.puppet_configs.some(row=>row.id===id));
  const buffs=table(world.add(0x2f0).readPointer(),0x90);
  result.buff_table={manager:buffs.manager,buckets:buffs.buckets,scanned:buffs.scanned};
  result.named_buff_matches=[];
  for(const [id,p]of buffs.found){
   if(id>=180000&&id<182000&&p.add(0x20).readU32())pendingBuffs.add(id);
   const name=text(p.add(8).readPointer(),4096);
   if(name&&/动愈守中|归玄|离渊/.test(name)){
    result.named_buff_matches.push({id,name});pendingBuffs.add(id);
   }
  }
  const buffFunctions={PersistFunc:0x28,SkillOutFunc:0x30,BuffOutFunc:0x38,BuffInFunc:0x40,
   ShowBehaviorFunc:0x48,ShowIconFunc:0x50,CanUseItemFunc:0x58,SetDisapperableFunc:0x60,BreakSkillBehaviorFunc:0x68};
  const visited=new Set();
  while([...pendingBuffs].some(id=>!visited.has(id))){
   if(pendingBuffs.size>192)throw Error('AddBuff closure exceeds 192 resources');
   const id=[...pendingBuffs].find(id=>!visited.has(id));visited.add(id);
   const p=buffs.found.get(id);
   if(!p||p.isNull()){result.missing.buffs.push(id);continue;}
   const row={id,definition:String(p),actual_id:p.readU32(),raw:hex(p,0xc0),behavior:p.add(0x20).readU32(),
    group:p.add(0x70).readS32(),level:p.add(0x74).readS32(),maxStack:p.add(0x78).readS32(),
    categories:Array.from({length:4},(_,i)=>p.add(0x7c+i*4).readS32()),functions:{}};
   result.buffs.push(row);
   for(const [name,offset]of [['name',8],['description',16],['picture',24]]){
    try{row[name]=text(p.add(offset).readPointer(),4096);}catch(error){row[name+'_error']=String(error);}
   }
   row.flags={show:p.add(0xb0).readU8(),showSource:p.add(0xb1).readU8(),debuff:p.add(0xb2).readU8(),
    removable:p.add(0xb3).readU8(),highlight:p.add(0xb8).readU8()};
   for(const [name,offset]of Object.entries(buffFunctions))row.functions[name]=expression(p.add(offset).readPointer());
   if(row.behavior)buffBehaviorIds.add(row.behavior);
   addBuffReferences({kind:'buff',id},row.functions);
  }
  const behaviors=table(world.add(0x1a0).readPointer(),0x98);
  result.behavior_table={manager:behaviors.manager,buckets:behaviors.buckets,scanned:behaviors.scanned};
  for(const id of behaviorIds){
   const p=behaviors.found.get(id);
   if(!p||p.isNull()){result.missing.behaviors.push(id);continue;}
   const row={id,definition:String(p),header:hex(p,0x60),events:[]};result.behaviors.push(row);
   try {
    for(const element of vec(p.add(0x60),0x68,64)){
     for(const [group,offset]of [['attacker',8],['defender',0x20],['puppet',0x38],['affected',0x50]]){
      for(const strike of vec(element.add(offset),0x60,64))for(const cs of vec(strike.add(0x48),0x58,32)){
       const atom=cs.add(8),pointers=vec(atom.add(8),8,1024),types=vec(atom.add(0x20),4,128);let index=0;
       for(const entry of types){
        const type=entry.readU8(),count=entry.add(2).readU16();
        if(index+count>pointers.length)throw Error('compact event count bounds');
        for(let n=0;n<count;n++){
         if(row.events.length>=4096||++eventCount>50000)throw Error('event budget');
         const event=pointers[index++].readPointer();
         const out={pointer:String(event),group,usage:element.readU32(),strikeTime:strike.readFloat(),
          strikeType:strike.add(4).readU32(),caseType:cs.readU32(),type,signature:event.add(8).readU16(),
          enabled:event.add(10).readU8(),leftTime:event.add(12).readFloat(),duration:event.add(16).readFloat(),header:hex(event,0x14)};
         row.events.push(out);
         try{Object.assign(out,rtti(event));}catch(error){out.rtti_error=String(error);}
         // These samples preserve offset evidence, not a claimed native object size.
         try{out.untyped_sample64=hex(event,0x40);}catch(error){out.sample_error=String(error);}
         if([0,1,13,23].includes(type)){
          out.pointer_string_candidates=[];
          for(let offset=0x18;offset<=0x78;offset+=8){
           const candidate={offset,unproven_member_boundary:true};out.pointer_string_candidates.push(candidate);
           try{
            const q=event.add(offset).readPointer();candidate.pointer=String(q);
            candidate.value=text(q,1024);
           }catch(error){candidate.error=String(error);}
          }
         }
        }
       }
       if(index!==pointers.length)throw Error('compact event pointers left unconsumed');
      }
     }
    }
   }catch(error){row.error=String(error);result.errors.push({owner:{kind:'behavior',id},error:row.error});}
  }
  // BuffBehavior has a separate world+398 domain, not SkillBehavior world+1a0.
  // Proven layout: static/movement/read_buff_behavior11028.py and its guards.
  const buffBehaviorManager=world.add(0x398).readPointer();
  if(buffBehaviorManager.isNull())throw Error('null BuffBehavior manager');
  const buffBehaviorDefinitions=vec(buffBehaviorManager.add(0x78),0x78,100000),foundBuffBehaviors=new Set();
  result.buff_behavior_table={manager:String(buffBehaviorManager),world_offset:0x398,
   table_vector_offset:0x78,row_stride:0x78,id_offset:0x20,case_vector_offset:0x58,
   case_stride:0xb0,definition_count:buffBehaviorDefinitions.length};
  for(const p of buffBehaviorDefinitions){
   const id=p.add(0x20).readU32();if(!buffBehaviorIds.has(id))continue;
   foundBuffBehaviors.add(id);
   const row={id,definition:String(p),domain:'BuffBehavior_world398',raw:hex(p,0x78),cases:[]};
   result.buff_behaviors.push(row);
   try{
    Object.assign(row,rtti(p));
    for(const [caseIndex,cs]of vec(p.add(0x58),0xb0,32).entries()){
     const caseRow={index:caseIndex,pointer:String(cs),raw:hex(cs,0xb0),sex:cs.readS32(),
      size_flags:Array.from({length:3},(_,i)=>cs.add(4+i).readU8()),phases:[]};
     row.cases.push(caseRow);
     for(const [phaseName,phaseOffset]of [['first',8],['second',0x40],['third',0x78]]){
      const atom=cs.add(phaseOffset),pointers=vec(atom.add(8),8,1024),types=vec(atom.add(0x20),4,145);
      const phase={name:phaseName,offset:phaseOffset,header:hex(atom,0x38),type_counts:[],events:[]};
      caseRow.phases.push(phase);let index=0;
      for(const entry of types){
       const type=entry.readU8(),count=entry.add(2).readU16();
       phase.type_counts.push({type,count,start:index});
       if(index+count>pointers.length)throw Error('BuffBehavior compact event count bounds');
       for(let n=0;n<count;n++){
        if(++eventCount>50000)throw Error('event budget');
        const event=pointers[index++].readPointer();
        const out={pointer:String(event),type,signature:event.add(8).readU16(),enabled:event.add(10).readU8(),
         leftTime:event.add(12).readFloat(),header:hex(event,0x10)};
        phase.events.push(out);
        try{Object.assign(out,rtti(event));}catch(error){out.rtti_error=String(error);}
        // The bytes after the common16B header are diagnostic samples, not
        // typed duration/member claims for every compact event kind.
        try{out.untyped_sample128=hex(event,0x80);}catch(error){out.sample_error=String(error);}
        out.pointer_string_candidates=[];
        for(let offset=0x18;offset<=0x78;offset+=8){
         const candidate={offset,unproven_member_boundary:true};out.pointer_string_candidates.push(candidate);
         try{
          const q=event.add(offset).readPointer();candidate.pointer=String(q);candidate.value=text(q,1024);
         }catch(error){candidate.error=String(error);}
        }
       }
      }
      if(index!==pointers.length)throw Error('BuffBehavior compact pointer/count mismatch');
     }
    }
   }catch(error){row.error=String(error);result.errors.push({owner:{kind:'buff_behavior',id},error:row.error});}
  }
  result.missing.buff_behaviors=[...buffBehaviorIds].filter(id=>!foundBuffBehaviors.has(id));
  result.requested_buff_ids=[...pendingBuffs].sort((a,b)=>a-b);
  result.requested_behavior_ids=[...behaviorIds].sort((a,b)=>a-b);
  result.requested_buff_behavior_ids=[...buffBehaviorIds].sort((a,b)=>a-b);
 }catch(error){result.error=String(error);}
 result.remaining_byte_budget=budget;result.event_count=eventCount;
 result.scope='Original Skill callbacks/AddBuff closure, Buff definitions, SkillBehavior world1a0 four groups, BuffBehavior world398 case/three-phase events, config10..14 +48 vectors. No expression evaluation or inferred server lifetimes.';
 send(result);
 send({kind:'zhenwu_visual_resources_done',skills:result.skills.length,buffs:result.buffs.length,
  behaviors:result.behaviors.length,buff_behaviors:result.buff_behaviors.length,configs:result.puppet_configs.length,events:eventCount,
  missing:result.missing,errors:result.errors,error:result.error||null});
})();
