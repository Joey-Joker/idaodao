// Fixed-byte source processors. No compiler detour, eval or native call.
(() => {
 const COMPILER=0x37919a0, PROLOGUE='4c8bdc49895b0849897310574881ec90000000488bd94989';
 const same=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 function create(env) {
  const specs=new Map();let active=null;
  function register(input) {
   if(active)return {ok:false,reason:'register_before_original_compiler_bind_required'};
   const x=JSON.parse(JSON.stringify(input));
   if(!x||!/^[-a-z0-9_.]{1,100}$/.test(x.id)||!Array.isArray(x.calls)||!x.calls.length||x.calls.length>8
    ||!Array.isArray(x.original)||x.original.length<1||x.original.length>1048576
    ||!Array.isArray(x.replacement)||x.replacement.length<1||x.replacement.length>2097152
    ||[...x.original,...x.replacement].some(v=>!Number.isInteger(v)||v<0||v>255)
    ||!['source_sha256','replacement_sha256'].every(k=>/^[a-f0-9]{64}$/.test(x[k])))return {ok:false,reason:'invalid_fixed_source_processor'};
   for(const c of x.calls)if(!Number.isInteger(c.return_va)||!Number.isInteger(c.call_va)||c.call_va+5!==c.return_va||!/^e8[a-f0-9]{8}$/.test(c.expected))return {ok:false,reason:'invalid_original_compiler_callsite'};
   const prior=specs.get(x.id);
   if(prior)return {ok:JSON.stringify(prior)===JSON.stringify(x),already_registered:true};
   for(const s of specs.values())if(s.calls.some(a=>x.calls.some(b=>a.return_va===b.return_va))&&same(s.original,x.original))return {ok:false,reason:'ambiguous_same_source_processor'};
   if(specs.size>=8)return {ok:false,reason:'bounded_source_processor_registry'};
   specs.set(x.id,x);return {ok:true,registered:true,compiler_attached:false};
  }
  function bind(owner) {
   if(owner!=='identity-ui-compat-v1')return {ok:false,reason:'original_shared_compiler_owner_required'};
   if(active)return {ok:false,reason:'original_shared_compiler_already_bound'};
   // Must run BEFORE the ONE original owner's attach. Never bless a detour.
   if(hex(env.readCode(COMPILER,PROLOGUE.length/2))!==PROLOGUE)return {ok:false,reason:'compiler_original_byte_guard'};
   const valid=[];
   for(const s of specs.values()){
    if(s.calls.every(c=>hex(env.readCode(c.call_va,5))===c.expected))valid.push(s);
    else env.notify({kind:'career_lua_source_processor_unavailable',processor:s.id,reason:'original_callsite_byte_guard'});
   }
   let lease=null;
   lease=Object.freeze({ok:true,enabled_count:valid.length,
    rewrite(returnVA,source,size){
     if(active!==lease)return null;
     for(const s of valid){
      if(!s.calls.some(c=>c.return_va===returnVA)||!env.lengthEquals(size,s.original.length))continue;
      // Caller E8 guards are still checked per replacement;the compiler
      // prologue belongs to this already-proved ONE owner after attach.
      if(!s.calls.every(c=>hex(env.readCode(c.call_va,5))===c.expected))return null;
      const raw=Array.from(env.readSource(source,s.original.length));if(!same(raw,s.original))continue;
      const buffer=env.allocate([...s.replacement,0]);
      env.notify({kind:'career_original_knack_text_compile_source_prepared',processor:s.id,policy:s.policy,
       source_sha256:s.source_sha256,replacement_sha256:s.replacement_sha256,compiler_return:returnVA,
       original_bytes:s.original.length,replacement_bytes:s.replacement.length,render_verified:false});
      return {buffer,byte_length:s.replacement.length,processor:s.id};
     }
     return null;
    },release(){if(active===lease)active=null;}
   });
   active=lease;return lease;
  }
  return Object.freeze({register,bind,count:()=>specs.size});
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={create};return;}
 if(globalThis.__offlineLuaSourceProcessors)return;
 const base=()=>Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base().add(v-0x400000);
 globalThis.__offlineLuaSourceProcessors=create({
  readCode:(va,n)=>new Uint8Array(at(va).readByteArray(n)),readSource:(p,n)=>new Uint8Array(p.readByteArray(n)),
  lengthEquals:(p,n)=>p.equals(ptr(n)),allocate:bytes=>{const p=Memory.alloc(bytes.length);p.writeByteArray(bytes);return p;},
  notify:value=>send(value)
 });
})();
