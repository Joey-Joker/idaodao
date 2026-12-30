// 执行生产加载器及回调；NativeFunction边界提供明确的地块/版本夹具。
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const path=require('node:path'),crypto=require('node:crypto');
const source=path.resolve(__dirname,'../npc/villa_dirty_repair.js'),code=fs.readFileSync(source,'utf8');
const begin=code.indexOf('const guards = ')+15,end=code.indexOf(';',begin);
const guards=JSON.parse(code.slice(begin,end)),cases=[];
function run(name,{damage=-1,base=0x400000,delayed=false,missing=false,version=19,land=0x7300000000000001n}={}){
 const segments=guards.map(g=>({address:base+g.address-0x400000,data:Buffer.from(g.hex,'hex')}));
 const messageAddress=0x2000000000,managerAddress=0x2000100000,cacheAddress=0x2000200000;
 const buffer=Buffer.alloc(0x20c89+16);buffer.fill(0xa5,0x20c89);
 let now=0,tick,callback,replacements=0,nativeReads=0,cleared=false;const events=[];
 class Pointer{
  constructor(value){this.value=value;}
  add(n){return new Pointer(this.value+n);}
  isNull(){return this.value===0;}
  readByteArray(n){const s=segments.find(s=>this.value>=s.address&&this.value+n<=s.address+s.data.length);
   assert.ok(s,'unmapped code read');return Uint8Array.from(s.data.subarray(this.value-s.address,this.value-s.address+n)).buffer;}
  readPointer(){assert.equal(this.value,managerAddress+0x18);return new Pointer(cacheAddress);}
  writeS32(n){buffer.writeInt32LE(n,this.value-messageAddress);}
  writeU64(n){buffer.writeBigUInt64LE(n,this.value-messageAddress);}
 }
 if(damage>=0)segments[damage].data[segments[damage].data.length-1]^=1;
 if(delayed)segments[0].data[0]^=1;
 const context={Process:{getModuleByName:()=>({base:new Pointer(base)})},Date:{now:()=>now},
  setInterval:fn=>{tick=fn;return 1;},clearInterval:()=>{cleared=true;},send:row=>events.push(row),
  NativeFunction:function(pointer){return (...args)=>{
   nativeReads++;const address=pointer.value-base+0x400000;
   if(address===0x2e26a80)return new Pointer(0x2000300000);
   if(address===0x2e252f0){assert.equal(args[1],land);return new Pointer(missing?0:0x2000400000);}
   if(address===0x1ab6a10)return new Pointer(managerAddress);
   assert.equal(address,0x36d7e10);assert.equal(args[0].value,cacheAddress);assert.equal(args[1],land);return version;
  };},
  NativeCallback:function(fn,result,args){assert.equal(result,'uchar');assert.deepEqual(Array.from(args),['pointer','uint64','pointer']);return fn;},
  Interceptor:{replace:(pointer,fn)=>{assert.equal(pointer.value,base+0x2e324f0-0x400000);callback=fn;replacements++;}}};
 vm.runInNewContext(code,context,{filename:source});tick();
 if(delayed){assert.equal(replacements,0);segments[0].data[0]^=1;now=500;tick();}
 if(damage>=0){assert.equal(replacements,0);now=120001;tick();assert.equal(context.offlineVillaDirtyRepair.status,'unsupported');}
 else{
  assert.equal(replacements,1);assert.equal(context.offlineVillaDirtyRepair.status,'applied');
  assert.equal(callback(new Pointer(0),land,new Pointer(messageAddress)),missing||version<0?0:1);
  if(missing||version<0){assert.ok(buffer.subarray(0,0x20c89).every(b=>b===0));}
  else{
   const expected=Buffer.alloc(0x20c89);expected.writeInt32LE(1);expected.writeBigUInt64LE(land,4);
   expected.writeInt32LE(1,12);expected.writeInt32LE(version,20);
   assert.deepEqual(buffer.subarray(0,0x20c89),expected);
  }
  assert.ok(buffer.subarray(0x20c89).every(b=>b===0xa5));
  vm.runInNewContext(code,context,{filename:source});assert.equal(replacements,1);
 }
 assert.ok(cleared);
 cases.push({name,passed:true,status:context.offlineVillaDirtyRepair.status,replacements,native_reads:nativeReads,
  ...(callback&&!missing&&version>=0?{land:land.toString(),version,native_prefix_hex:buffer.subarray(0,24).toString('hex'),native_size:0x20c89,remaining_payload_zero:true}:{})});
}
run('private');run('public_horizontal',{land:0x7300000000000021n});
run('public_vertical',{land:0x7300000000000022n});run('relocated',{base:0x140000000,land:0x7300000000000039n});
run('not_loaded',{missing:true});run('invalid_version',{version:-1});run('delayed_unpack',{delayed:true});
guards.forEach((_,damage)=>run('mismatched_guard_'+damage,{damage}));
const report={schema:'villa-dirty-bridge-fixture-v1',as_of:'2026-12-04',passed:true,
 source:{path:source,sha256:crypto.createHash('sha256').update(fs.readFileSync(source)).digest('hex')},
 producer:{path:__filename,sha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex')},
 cases,scope:'Production JavaScript executed in Node VM; native getters and caller-zeroed memory are fixtures, not a game run.'};
const output=path.join(__dirname,'villa_dirty_repair_bridge_fixture_20261204.json');
fs.writeFileSync(output,JSON.stringify(report,null,2)+String.fromCharCode(10));assert.deepEqual(JSON.parse(fs.readFileSync(output)),report);
console.log(JSON.stringify({path:output,passed:true,cases:cases.length}));
