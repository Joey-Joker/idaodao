// 验证QA在原编辑入口未就绪时等待；不模拟原笔刷、网络或GPU。
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'villa_native_water_20261203.js'),'utf8');
function exercise(script,invalidGate){
 let entryReady=false,initialized=0,lifecycleCalls=0,heap=0x200000000n;
 let busy=1,hasContext=true,driverSymbols=null,gateText='-1',gateTick=null,gateCleared=false;
 const events=[],nativeCalls=[],hooks=new Map(),memory=new Map();
 const manager=0x100000000n,voxel=0x100001000n,cache=0x100002000n,grid=0x100003000n;
 class Pointer{
  constructor(address){this.address=BigInt(address);}
  add(n){return new Pointer(this.address+BigInt(n));}
  equals(p){return this.address===p.address;}
  writePointer(p){memory.set(this.address,p);}
  writeS32(n){memory.set(this.address,n);}
  writeU64(n){memory.set(this.address,n);}
  writeU8(n){memory.set(this.address,n);}
  writeByteArray(bytes){}
  readU64(){if(memory.has(this.address))return memory.get(this.address);throw Error('unexpected readU64 '+this);}
  isNull(){return this.address===0n;}
  toString(){return '0x'+this.address.toString(16);}
  readS32(){
   if(this.address===0x71e3240n)return initialized;
   if(this.address===voxel+0xf8n||this.address===voxel+0xfcn)return 47;
   if(this.address===manager+0x204n)return busy;
   if(this.address===manager+0x200n)return 1;
   if(memory.has(this.address))return memory.get(this.address);
   throw Error('unexpected readS32 '+this);
  }
  readU32(){
   if([voxel+0x140n,cache+0x30n,cache+0x58n].includes(this.address))return 0;
   throw Error('unexpected readU32 '+this);
  }
  readPointer(){
   if(this.address===voxel+0x68n)return new Pointer(grid);
   if(this.address===voxel+0x130n)return new Pointer(0);
   if(this.address===manager+0x18n)return new Pointer(manager+0x100n);
   if(this.address===manager+0x48n)return new Pointer(manager+0x200n);
   if(this.address===manager+0x28n)return new Pointer(hasContext?manager+0x300n:0n);
   throw Error('unexpected readPointer '+this);
  }
  readU8(){
   if(this.address>=grid&&this.address<grid+2209n)return 0;
   throw Error('unexpected readU8 '+this);
  }
  readFloat(){
   const i=[voxel+0xc0n,voxel+0xc4n,voxel+0xc8n].indexOf(this.address);
   if(i!==-1)return [77000,307400,50117.375][i];
   if(this.address===manager+0x210n)return 0;
   throw Error('unexpected readFloat '+this);
  }
 }
 function NativeFunction(address){
  const va=Number(address.address);
  return (...args)=>{
   nativeCalls.push(va);
   if(va===0x1ab6a10)return new Pointer(manager);
   if(va===0x2e26a80)return new Pointer(0x100004000n);
   if(va===0x2e252f0)return new Pointer(voxel);
   if(va===0x2e26b30)return new Pointer(cache);
   if(va===0x36d7e10)return 0;
   if(va===0x2e2cce0)return args[0];
   throw Error('unexpected native call '+va.toString(16));
  };
 }
 const context=vm.createContext({
  Process:{getModuleByName:()=>({base:new Pointer(0x400000),getExportByName:()=>new Pointer(0x70000000)}),getCurrentThreadId:()=>1},
  VILLA_NATIVE_WATER_CONFIG:{guards:[],land:'8286623314361712641',step_hold_ms:0,
   visual_gate_file:invalidGate===undefined?null:'qa/visual_step.txt'},
  File:{readAllText:file=>{assert.equal(file,'qa/visual_step.txt');return gateText;}},
  setInterval:(fn,ms)=>{assert.equal(ms,250);gateTick=fn;return 1;},
  clearInterval:id=>{assert.equal(id,1);gateCleared=true;},
  Memory:{alloc:n=>{const p=new Pointer(heap);heap+=BigInt(n);return p;}},
  NativeFunction,NativeCallback:function(fn){return fn;},
  CModule:function(code,symbols){
   assert.ok(code.indexOf('original_update[0])(system,dt)')<code.indexOf('prepare_advance(system)'));
   assert.ok(code.indexOf('original_paint(brush_slot[0],brush_xy)')<code.indexOf('if(collect_actions())'));
   driverSymbols=symbols;return {update_wrapper:new Pointer(0x70000100)};
  },
  Interceptor:{attach:(address,callbacks)=>hooks.set(address.toString(),callbacks),
   replaceFast:()=>new Pointer(0x70000200),flush:()=>{}},
  uint64:value=>BigInt(value),send:event=>events.push(event),
  runVillaNativeEditorLifecycle:()=>{lifecycleCalls++;if(entryReady)initialized=1;}
 });
 vm.runInContext(script,context);
 context.runVillaNativeMergeBatch([]);
 assert.equal(lifecycleCalls,0,'empty entity notification must wait');
 context.runVillaNativeMergeBatch(['9079256848779968513']);
 assert.equal(events.filter(e=>e.kind==='villa_native_water_failure').length,0,
  'pending original editor entry must not latch a water failure');
 assert.equal(nativeCalls.length,0,'pending entry must not call the water functions');
 entryReady=true;
 context.runVillaNativeMergeBatch(['9079256848779968513']);
 assert.equal(events.filter(e=>e.kind==='villa_native_water_failure').length,0);
 assert.equal(events.filter(e=>e.kind==='villa_native_water_armed').length,1);
 assert.equal(hooks.size,7);
 const count=nativeCalls.length;
 context.runVillaNativeMergeBatch(['9079256848779968513']);
 assert.equal(nativeCalls.length,count,'armed observer must not initialize twice');
 assert.equal(lifecycleCalls,2);
 const version=hooks.get('0x2e2b020'),message=new Pointer(0x600000000n),invocation={};
 memory.set(message.address+4n,1);memory.set(message.address+8n,8286623314361712641n);
 memory.set(message.address+16n,2);
 version.onEnter.call(invocation,[message]);
 version.onLeave.call(invocation);
 assert.equal(nativeCalls.length,count,'version callback must only schedule the next native frame');
 if(invalidGate!==undefined){
  assert.equal(typeof gateTick,'function');gateTick();
  assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),0,'closed visual gate must wait');
  assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),0,'closed visual gate must stay closed');
  assert.equal(nativeCalls.length,count,'closed visual gate must not call native water functions');
  gateText='0';gateTick();
 }
 assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),0,'first frame must settle');
 assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),0,'busy controller must wait');
 assert.ok(!nativeCalls.includes(0x2e2cce0),'busy controller must not construct a brush');
 busy=0;hasContext=false;
 assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),0,'missing original context must wait');
 hasContext=true;
 assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),1,'idle original context prepares one brush');
 assert.equal(nativeCalls.filter(v=>v===0x2e2cce0).length,1);
 assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),0,'prepared brush must await its reply');
 assert.equal(events.filter(e=>e.kind==='villa_native_water_failure').length,0);
 if(invalidGate!==undefined){
  gateText=invalidGate;gateTick();
  const failures=events.filter(e=>e.kind==='villa_native_water_failure');
  assert.equal(failures.length,1,'invalid or decreasing visual gate must fail once');
  assert.equal(failures[0].stage,'visual_gate');
  assert.equal(gateCleared,true,'failed gate must stop polling');
  assert.equal(driverSymbols.prepare_advance(new Pointer(manager)),0,'failed gate must prevent further actions');
 }
 return {pending_entry_waits:true,ready_entry_arms_once:true,version_callback_only_schedules:true,
  busy_waits:true,missing_context_waits:true,idle_prepares_once:true};
}
const result=exercise(source);
const legacy=source.replace('if(at(0x71e3240).readS32()!==1)return;',
 "if(at(0x71e3240).readS32()!==1)throw Error('original editor cache not initialized');");
assert.notEqual(legacy,source);
assert.throws(()=>exercise(legacy),/pending original editor entry must not latch/);
const invalidGates=['-1','-2','5','00','','1.5','NaN'];
for(const value of invalidGates)exercise(source,value);
process.stdout.write(JSON.stringify({...result,legacy_premature_failure_rejected:true,
 visual_gate_waits_and_opens:true,invalid_gate_cases:invalidGates.length,passed:true})+'\n');
