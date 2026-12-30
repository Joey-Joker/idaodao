// Verify scoped call sites and deferred installation before loading a client.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../../charm_image_bridge.js'),'utf8').replaceAll('__CHARM_IMAGE_PORT__','32123');
const originals=new Map([
 [0x1cffd90,'40534883ec208b8158270000488bda83'],
 [0x6a9f20,'48895c240848896c2410488974241857'],
 [0x299cc94,'e8f73036ff'],[0x299d8cb,'e8c02436ff']
]);
function run(ready){
 const base=0x140000000n, hooks=[],assigns=[],messages=[],pending=[];
 class Pointer{
  constructor(value){this.value=BigInt(value);}
  add(n){return new Pointer(this.value+BigInt(n));}
  toString(){return '0x'+this.value.toString(16);}
  readByteArray(n){
   const original=originals.get(Number(this.value-base+0x400000n));
   const raw=Buffer.from(ready()?original:'00'.repeat(n),'hex');
   return Uint8Array.from(raw).buffer;
  }
 }
 vm.runInNewContext(source,{
  Process:{getModuleByName(name){assert.equal(name,'WuXia_Client_dx12.exe');return {base:new Pointer(base)};}},
  Memory:{allocUtf8String(text){assert.equal(text,'http://127.0.0.1:32123');return new Pointer(0x100000);}},
  NativeFunction:function(address,ret,args,abi){
   assert.equal(address.value,base+0x6a9f20n-0x400000n);
   assert.equal(ret,'pointer');assert.equal(abi,'win64');assert.equal(args.length,3);
   return (...values)=>assigns.push(values);
  },
  Interceptor:{attach(address,callback){assert.equal(address.value,base+0x1cffd90n-0x400000n);hooks.push(callback);},flush(){}},
  send:value=>messages.push(value),setTimeout:fn=>pending.push(fn)
 });
 return {hooks,assigns,messages,pending,Pointer,base};
}
const live=run(()=>true);
assert.equal(live.hooks.length,1);
assert.equal(live.messages[0].kind,'charm_image_bridge_installed');
for(const caller of [0x299cc99,0x299d8d0,0x1111111]){
 const output=new live.Pointer(0x200000),invocation={returnAddress:new live.Pointer(live.base+BigInt(caller)-0x400000n)};
 live.hooks[0].onEnter.call(invocation,[null,output]);
 live.hooks[0].onLeave.call(invocation);
}
assert.equal(live.assigns.length,2);
for(const values of live.assigns){assert.equal(values[0].value,0x200000n);assert.equal(values[2].value-values[1].value,22n);}
let decrypted=false;
const deferred=run(()=>decrypted);
assert.equal(deferred.hooks.length,0);assert.equal(deferred.pending.length,1);
decrypted=true;deferred.pending.shift()();assert.equal(deferred.hooks.length,1);
const denied=run(()=>false);
while(denied.pending.length)denied.pending.shift()();
assert.equal(denied.hooks.length,0);assert.equal(denied.messages[0].reason,'original_byte_guard');
console.log('PASS: collector-only URL assignment; decrypted-byte guards; bounded deferred install');
