// Actual shared-hook callback isolation;no client/Frida/native execution.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const shared=fs.readFileSync(input.shared,'utf8').replace('__OFFLINE_UI_COMPAT_CONFIG__',JSON.stringify(input.identity));
const processor=fs.readFileSync('native_lua_source_processors.js','utf8');
function fixture(detour=false,options=null,badSites=[]){
 const code=new Map(),callbacks=new Map(),events=[];let next=0xa00000,attaches=0;
 for(const g of input.identity.guards)code.set(Number(g.va),Buffer.from(g.expected,'hex'));
 for(const c of input.processor.calls)code.set(c.call_va,Buffer.from(c.expected,'hex'));
 if(detour)code.get(0x37919a0)[0]=0xe9;
 for(const site of badSites)code.get(site)[0]=0xe9;
 class P {
  constructor(a,b=null){this.a=Number(a);this.bytes=b;}
  add(n){return new P(this.a+Number(n));}sub(p){return new P(this.a-p.a);}
  toInt32(){return this.a|0;}toUInt32(){return this.a>>>0;}equals(p){return this.a===p.a;}
  readByteArray(n){const b=this.bytes||code.get(this.a);if(!b||b.length<n)throw Error('Unmapped bounded read');return Uint8Array.from(b.subarray(0,n)).buffer;}
  writeByteArray(b){this.bytes.set(b);}
  readPointer(){if(this.a===0x6ee5058)return new P(0x900000);if(this.a===0x900130)return new P(0x910000);if(this.a===0x910000)return new P(0x54aee18);throw Error('Unknown pointer read');}
  readU32(){if(this.a===0x67ef9e4)return 10000;throw Error('Unknown u32 read');}
  readU8(){if(this.a===0x910e91)return 0;throw Error('Unknown u8 read');}
  readU64(){if(this.a===0x910508)return 100n;throw Error('Unknown u64 read');}
  isNull(){return !this.a;}toString(){return '0x'+this.a.toString(16);}
 }
 const alloc=b=>{const p=new P(next,Buffer.from(b));next+=b.length+100;return p;};
 const context={console,Uint8Array,Date,Map,Set,Object,Array,JSON,Number,Math,BigInt,
  ptr:n=>n instanceof P?n:new P(Number(n)),Process:{getModuleByName:()=>({base:new P(0x400000)})},
  Memory:{alloc:n=>alloc(Buffer.alloc(n)),allocUtf8String:s=>alloc(Buffer.from(s+'\0'))},
  send:v=>events.push(v),recv:()=>{},
  Interceptor:{attach:(p,cb)=>{assert.equal(p.a,0x37919a0);attaches++;callbacks.set(p.a,cb);const old=Buffer.from(code.get(p.a));code.get(p.a)[0]=0xe9;return{detach(){code.set(p.a,old);}};}},
  __offlineIdentityContextScope:()=>({actor:'100',scene:'a'.repeat(32),map_id:10000})};
 vm.createContext(context);vm.runInContext(processor,context);
 const reg=context.__offlineLuaSourceProcessors;assert.equal(reg.register(input.processor).ok,true);
 vm.runInContext(shared,context);
 const result=context.__offlineInstallIdentityUiCompatibility(options||{medicine_observe:true,medicine_arity:true,atlas_leaves:false,pet_capacity:false});
 return {context,reg,result,events,code,P,alloc,callbacks,get attaches(){return attaches;}};
}
{
 const f=fixture();assert.equal(f.result.ok,true);assert.equal(f.attaches,1);
 const cb=f.callbacks.get(0x37919a0),src=f.alloc(input.processor.original),l=new f.P(1),name=new f.P(2);
 const args=[l,src,new f.P(input.processor.original.length),name],frame={returnAddress:new f.P(input.processor.calls[0].return_va)};
 cb.onEnter.call(frame,args);assert.notEqual(args[1],src);assert.equal(args[0],l);assert.equal(args[3],name);
 assert.deepEqual([...args[1].bytes.subarray(0,args[2].a)],input.processor.replacement);assert.deepEqual([...src.bytes],input.processor.original);
 assert.equal(frame.identitySourceReplacement,args[1]);assert.equal(f.reg.register(input.processor).ok,false);
 cb.onLeave.call(frame,new f.P(0));assert.equal(frame.identitySourceReplacement,null);
 const medicine=Object.values(input.identity.medicines).find(s=>/^return ActorCanAddVitality\(\d+\)\s*$/.test(s));assert.ok(medicine);
 const original=f.alloc(Buffer.from(medicine)),medArgs=[l,original,new f.P(Buffer.byteLength(medicine)),name],medFrame={returnAddress:new f.P(0x21080cd)};
 cb.onEnter.call(medFrame,medArgs);assert.equal(medArgs[1].bytes.subarray(0,medArgs[2].a).toString(),medicine.replace(/\(\d+\)/,'()'));
 assert.equal(medFrame.identityReplacement,medArgs[1]);assert.equal(medFrame.identitySourceReplacement,null);cb.onLeave.call(medFrame,new f.P(0));assert.equal(medFrame.identityReplacement,null);
 assert.equal(f.attaches,1);assert.ok(f.events.some(v=>v.kind==='identity_medicine_arity_repaired'));
 const bad=f.alloc(input.processor.original.map((v,i)=>i? v:v^1)),badArgs=[l,bad,new f.P(input.processor.original.length),name];
 cb.onEnter.call({returnAddress:new f.P(input.processor.calls[0].return_va)},badArgs);assert.equal(badArgs[1],bad);
 const wrongArgs=[l,src,new f.P(input.processor.original.length),name];cb.onEnter.call({returnAddress:new f.P(0x21080cd)},wrongArgs);assert.equal(wrongArgs[1],src);
 f.code.get(input.processor.calls[0].call_va)[0]=0xe9;
 const guardArgs=[l,src,new f.P(input.processor.original.length),name];cb.onEnter.call({returnAddress:new f.P(input.processor.calls[0].return_va)},guardArgs);assert.equal(guardArgs[1],src);
 f.context.__offlineRemoveIdentityUiCompatibility();
}
{
 const f=fixture(true);assert.equal(f.result.ok,false);assert.equal(f.result.reason,'original_byte_guard');assert.equal(f.attaches,0);
 const lease=f.reg.bind('identity-ui-compat-v1');assert.equal(lease.ok,false);assert.equal(lease.reason,'compiler_original_byte_guard');
}
{
 const textOnly={medicine_observe:false,medicine_arity:false,atlas_leaves:false,pet_capacity:false};
 const f=fixture(false,textOnly,[0x1e16050]);assert.equal(f.result.ok,true);assert.equal(f.attaches,1);
 const usedCompiler=fixture(true,textOnly);assert.equal(usedCompiler.result.ok,false);assert.equal(usedCompiler.attaches,0);
 const usedCall=fixture(false,textOnly,[input.processor.calls[0].call_va]);assert.equal(usedCall.attaches,0);
 assert.ok(usedCall.events.some(v=>v.reason==='original_callsite_byte_guard'));
 const full={medicine_observe:true,medicine_arity:true,atlas_leaves:true,pet_capacity:true};
 for(const g of input.identity.guards){const bad=fixture(false,full,[Number(g.va)]);assert.equal(bad.result.ok,false);assert.equal(bad.result.site,g.name);assert.equal(bad.attaches,0);}
}
console.log('shared compiler: one attach;exact21 source+medicine;buffer lifetime;unknown/caller/detour guards OK');
