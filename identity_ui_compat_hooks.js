// Optional fixed-ABI UI hooks. No attach/native-function calls or auto-install.
(() => {
 const samePairs=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((p,i)=>Array.isArray(p)&&p.length===2&&p[0]===b[i][0]&&p[1]===b[i][1]);
 function medicineMatch(config,returnVA,source){if(returnVA!==0x21080cd||typeof source!=='string')return [];return Object.entries(config.medicines).filter(([,text])=>text===source).map(([id])=>Number(id));}
 function validPetPredicate(value,current,now){try{
  if(!value||!current||Object.keys(value).sort().join(',')!=='actor,cage_guids,can_add_pet,capacity,expires_at_ms,issued_at_ms,map_id,owned_count,revision,scene')return false;
  if(!['actor','scene','map_id'].every(k=>value[k]===current[k])||typeof value.can_add_pet!=='boolean'||!Number.isInteger(value.capacity)||value.capacity<0||value.capacity>200||!Number.isInteger(value.owned_count)||value.owned_count<0||value.owned_count>200||value.can_add_pet!==(value.owned_count<value.capacity))return false;
  if(!Number.isInteger(value.issued_at_ms)||!Number.isInteger(value.expires_at_ms)||value.expires_at_ms!==value.issued_at_ms+2000||now<value.issued_at_ms-250||now>=value.expires_at_ms||typeof value.revision!=='string'||!/^[a-f0-9]{64}$/.test(value.revision))return false;
  return Array.isArray(value.cage_guids)&&value.cage_guids.length<=464&&new Set(value.cage_guids).size===value.cage_guids.length&&value.cage_guids.every(v=>typeof v==='string'&&/^[1-9][0-9]{0,19}$/.test(v)&&BigInt(v)<2n**64n);
 }catch(_){return false;}}
 function allowAtlasLeaf(frame,condition,definition,returnVA,current){return !!(frame&&frame.active&&returnVA===0x1e167da&&current&&current.scene===frame.owner.scene&&current.actor===frame.owner.actor&&current.map_id===frame.owner.map_id&&definition&&definition.id===condition.id&&frame.pairs.some(p=>p[0]===condition.id&&p[1]===condition.param)&&[14,54,56].includes(definition.condition_type)&&(definition.condition_type===14||definition.parameters[0]===current.map_id));}
 if(typeof module!=='undefined'&&module.exports){module.exports={samePairs,medicineMatch,allowAtlasLeaf,validPetPredicate};return;}
 const config=__OFFLINE_UI_COMPAT_CONFIG__,base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),frames=new Map(),logs=new Map();let handles=null,petPredicate=null,petReceiver=false,compilerSources=null;
 const bytes=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),v=>v.toString(16).padStart(2,'0')).join('');
 const va=p=>p.sub(base).toInt32()+0x400000;
 function log(kind,key,extra){const now=Date.now();if(now-(logs.get(key)||0)<60000)return;logs.set(key,now);while(logs.size>256)logs.delete(logs.keys().next().value);send({kind,...extra});}
 function owner(){const c=typeof globalThis.__offlineIdentityContextScope==='function'?globalThis.__offlineIdentityContextScope():null;if(!c)return null;const world=at(0x6ee5058).readPointer();if(world.isNull()||at(0x67ef9e4).readU32()!==c.map_id)return null;const p=world.add(0x130).readPointer();if(p.isNull()||!p.readPointer().equals(at(0x54aee18))||p.add(0xe91).readU8()!==0||p.add(0x508).readU64().toString()!==c.actor)return null;return {...c,world};}
 function definition(world,id){const t=world.add(0x7b8).readPointer();if(t.isNull())return null;const sentinel=t.add(0xb8);let p=sentinel.add(0x10).readPointer(),seen=new Set(),low=-2147483649,high=2147483648;while(!p.isNull()){if(p.equals(sentinel)||seen.has(String(p))||seen.size>=128)return null;seen.add(String(p));const key=p.add(0x20).readS32();if(!(low<key&&key<high))return null;if(key===id){const r=p.add(0x28).readPointer();if(r.isNull()||r.readS32()!==id)return null;return {id,condition_type:r.add(0xc).readS32(),parameters:[r.add(0x10).readS32(),r.add(0x14).readS32(),r.add(0x18).readS32()]};}if(key<id){low=key;p=p.readPointer();}else{high=key;p=p.add(8).readPointer();}}return null;}
 globalThis.__offlineInstallIdentityUiCompatibility=options=>{
  if(!options||Object.keys(options).some(k=>!['medicine_observe','atlas_leaves','medicine_arity','pet_capacity'].includes(k))||typeof options.medicine_observe!=='boolean'||typeof options.atlas_leaves!=='boolean'||['medicine_arity','pet_capacity'].some(k=>options[k]!==undefined&&typeof options[k]!=='boolean'))return {ok:false,reason:'explicit_ui_switches_required'};
  if(handles)return {ok:true,already_installed:true};
  if(!options.medicine_observe&&!options.atlas_leaves&&!options.medicine_arity&&!options.pet_capacity&&!(globalThis.__offlineLuaSourceProcessors?.count()))return {ok:true,installed:false};
  // Guard every used native entry/callsite;unused identity features do not
  // prevent the independent exact-source text processor from loading.
  const medicine=options.medicine_observe||options.medicine_arity||options.pet_capacity,sourceCount=globalThis.__offlineLuaSourceProcessors?.count()||0;
  const required=new Set();
  if(medicine||sourceCount)required.add('lua_loadbuffer');
  if(medicine){required.add('execute_string');required.add('execute_string_compile_callsite');}
  if(options.atlas_leaves)for(const name of ['atlas_requirements_string_builder','general_condition_evaluator','atlas_leaf_callsite','atlas_ui_requirement_callsite'])required.add(name);
  for(const name of required){const g=config.guards.find(v=>v.name===name);if(!g||bytes(at(Number(g.va)),g.bytes)!==g.expected){send({kind:'identity_ui_compat_unavailable',reason:'original_byte_guard',site:name});return {ok:false,reason:'original_byte_guard',site:name};}}
  const added=[];
  try{
   compilerSources=sourceCount?globalThis.__offlineLuaSourceProcessors.bind('identity-ui-compat-v1'):null;
   if(compilerSources&&!compilerSources.ok)send({kind:'career_lua_source_processor_unavailable',reason:compilerSources.reason});
   if(options.pet_capacity&&!petReceiver){petReceiver=true;const arm=()=>recv('identity_ui_predicates',message=>{try{petPredicate=validPetPredicate(message.payload,owner(),Date.now())?message.payload:null;}catch(_){petPredicate=null;}arm();});arm();}
   if(options.medicine_observe||options.medicine_arity||options.pet_capacity||compilerSources?.enabled_count)added.push(Interceptor.attach(at(0x37919a0),{onEnter(args){this.identityReplacement=null;this.identitySourceReplacement=null;try{
    const ret=va(this.returnAddress);
    const replacement=compilerSources?.ok?compilerSources.rewrite(ret,args[1],args[2]):null;
    if(replacement){this.identitySourceReplacement=replacement.buffer;args[1]=replacement.buffer;args[2]=ptr(replacement.byte_length);}
    const n=args[2].toUInt32();if(ret!==0x21080cd||n<1||n>128)return;
    const raw=new Uint8Array(args[1].readByteArray(n));if(Array.from(raw).some(v=>v<32||v>126))return;
    const source=String.fromCharCode(...raw),ids=medicineMatch(config,ret,source);
    const pet=options.pet_capacity&&source==='return ActorCanAddPet()'&&validPetPredicate(petPredicate,owner(),Date.now())&&petPredicate.can_add_pet&&petPredicate.cage_guids.length>0;
    if(!ids.length&&!pet)return;
    let modified=false;
    // The original217F910 wrapper accepts zero arguments. Preserve its real
    // capacity check instead of replacing the result with an unconditional
    // success. Server item validation still supplies the original recovery N.
    if(pet||(options.medicine_arity&&owner()&&/^return ActorCanAddVitality\(\d+\)\s*$/.test(source))){
     const next=pet?'return true':source.replace(/\(\d+\)/,'()'),buffer=Memory.allocUtf8String(next),length=ptr(next.length);
     this.identityReplacement=buffer;args[1]=buffer;args[2]=length;modified=true;
    }
    log(pet?'identity_pet_capacity_repaired':modified?'identity_medicine_arity_repaired':'identity_medicine_compile_observed',source,{candidate_item_ids:ids,source,source_bytes:n,compiler_return:ret,modified,reason:pet?'fresh_owned_server_pet_capacity':modified?'original_zero_argument_capacity_predicate':'observe_only'});
   }catch(_){}},onLeave(){this.identityReplacement=null;this.identitySourceReplacement=null;}}));
   if(options.atlas_leaves){
    added.push(Interceptor.attach(at(0x1e16050),{onEnter(args){const thread=this.threadId;let stack=frames.get(thread);if(!stack){stack=[];frames.set(thread,stack);}const frame={active:false,started:Date.now()};this.identityFrame=frame;this.identityThread=thread;stack.push(frame);if(stack.length>16){frames.delete(thread);return;}try{if(va(this.returnAddress)!==0x2f08488)return;const current=owner();if(!current)return;const r=args[1],id=r.readS32(),original=config.atlas[String(id)];if(!original||original.map_id!==current.map_id||r.add(0x18).readS32()!==current.map_id)return;const pairs=[0x68,0x90,0xb8,0xe0].map(o=>[r.add(o).readS32(),r.add(o+4).readS32()]);if(!samePairs(pairs,original.pairs))return;Object.assign(frame,{active:true,atlas_id:id,pairs,owner:{scene:current.scene,actor:current.actor,map_id:current.map_id}});}catch(_){frame.active=false;}},onLeave(){const stack=frames.get(this.identityThread);if(!stack||stack.at(-1)!==this.identityFrame){frames.delete(this.identityThread);return;}stack.pop();if(!stack.length)frames.delete(this.identityThread);}}));
    added.push(Interceptor.attach(at(0x1f0bd50),{onEnter(args){this.override=null;try{const stack=frames.get(this.threadId),frame=stack?.at(-1);if(!frame||!frame.active||Date.now()<frame.started||Date.now()-frame.started>1000)return;const current=owner();if(!current)return;const condition={id:args[1].toInt32(),param:args[2].toInt32()},original=definition(current.world,condition.id);if(allowAtlasLeaf(frame,condition,original,va(this.returnAddress),current))this.override={frame,condition,original};}catch(_){}},onLeave(result){const data=this.override;if(!data)return;try{const now=Date.now(),current=owner(),stack=frames.get(this.threadId);if(stack?.at(-1)!==data.frame||now<data.frame.started||now-data.frame.started>1000||!allowAtlasLeaf(data.frame,data.condition,data.original,0x1e167da,current))return;if((result.toUInt32()&255)===0){result.replace(1);log('identity_atlas_leaf_compat_applied',data.frame.atlas_id+':'+data.condition.id,{atlas_id:data.frame.atlas_id,condition_id:data.condition.id,condition_type:data.original.condition_type,map_id:current.map_id,scope:'offline_weather_travel_only'});}}catch(_){}}}));
   }
   handles=added;send({kind:'identity_ui_compat_ready',medicine_observe:options.medicine_observe,medicine_patch:options.medicine_arity===true,atlas_leaves:options.atlas_leaves});return {ok:true,installed:true};
  }catch(e){for(const h of added){try{h.detach();}catch(_){}}compilerSources?.release?.();compilerSources=null;frames.clear();return {ok:false,reason:String(e)};}
 };
 globalThis.__offlineRemoveIdentityUiCompatibility=()=>{for(const h of handles||[]){try{h.detach();}catch(_){}}handles=null;compilerSources?.release?.();compilerSources=null;petPredicate=null;frames.clear();logs.clear();};
})();
