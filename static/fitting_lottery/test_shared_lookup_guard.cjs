'use strict';
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const test=require('node:test'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../..');
const fumoSource=fs.readFileSync(path.join(root,'native_fumo_entry_bridge.js'),'utf8');
const exitSource=fs.readFileSync(path.join(root,'static/dungeons/repair_instance_exit_ui.js'),'utf8');
const fittingRaw=fs.readFileSync(path.join(root,'native_fitting_seasons.js'),'utf8');
const fittingSource=fittingRaw.replace('__FITTING_SEASONS_CONFIG__',JSON.stringify({
 exe_sha256:'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
 seasons:Array.from({length:7},(_,index)=>({season:index+1,pair:[index,index+1]}))}));
const {GUARDS}=require('../../native_fumo_entry_bridge.js');
const BASE='0x140000000',LOOKUP=0x331ace0,ADDRESS='0x142f1ace0';
const ORIGINAL='4889542410574883ec20488d05ef5e58';
const changed=bytes=>'e900000000'+bytes.slice(10);
function authority(){const module={exports:{}};vm.runInNewContext(exitSource,{module});return module.exports.nativeAuthority;}

test('lookup attachment proof binds exact issued identity and recorded bytes',()=>{
 const owner=authority(),host={};owner.publish(host,BASE,ADDRESS,ORIGINAL);
 assert.equal(owner.acceptsAttached(host,BASE,ADDRESS,ORIGINAL,changed(ORIGINAL)),false);
 owner.recordAttached(host,BASE,ADDRESS,changed(ORIGINAL));
 assert.equal(owner.acceptsAttached(host,BASE,ADDRESS,ORIGINAL,changed(ORIGINAL)),true);
 for(const [base,address,expected,observed]of [
  ['0x150000000',ADDRESS,ORIGINAL,changed(ORIGINAL)],
  [BASE,'0x142f1ace1',ORIGINAL,changed(ORIGINAL)],
  [BASE,ADDRESS,'00'.repeat(16),changed(ORIGINAL)],
  [BASE,ADDRESS,ORIGINAL,'90'.repeat(16)]])
  assert.equal(owner.acceptsAttached(host,base,address,expected,observed),false);
 const foreign={};Object.defineProperty(foreign,'__offlineVerifiedNativeEntrypoints',{
  value:host.__offlineVerifiedNativeEntrypoints});
 assert.equal(owner.acceptsAttached(foreign,BASE,ADDRESS,ORIGINAL,changed(ORIGINAL)),false);
 assert.throws(()=>owner.recordAttached(host,BASE,ADDRESS,changed(ORIGINAL)));
});

// Match active_hook ordering: fitting declares its tick before fumo and exit
// install. Fake attachments change entry bytes; native functions never run.
function activeHook({withExit=true,unknownLookup=false,changedAfter=false,forgedGlobal=false,badOther=false}={}){
 const code=new Map(GUARDS),events=[],attaches=[];
 for(const [,va,bytes]of fittingRaw.matchAll(/\[(0x[0-9a-f]+),'([0-9a-f]+)'\]/g))code.set(Number(va),bytes);
 code.set(0x1e38a30,'40534883ec20488b05f36f9b04bbffff');
 if(unknownLookup||forgedGlobal)code.set(LOOKUP,changed(ORIGINAL));
 if(badOther)code.set(0x331a820,'90'.repeat(16));
 let nativeCalls=0,flushes=0,previousCalls=0;
 class P{
  constructor(value){this.value=BigInt(value);}
  add(value){return new P(this.value+BigInt(value));}
  toString(){return '0x'+this.value.toString(16);}
  readByteArray(n){
   const va=Number(this.value-BigInt(BASE)+0x400000n),bytes=code.get(va);
   assert.ok(bytes,'unexpected fake read '+va.toString(16));
   return Uint8Array.from(Buffer.from(bytes,'hex').subarray(0,n)).buffer;
  }
 }
 const host={Process:{getModuleByName:()=>({base:new P(BASE)})},
  Memory:{allocUtf8String:()=>new P(1)},ptr:value=>new P(value),
  NativeFunction:function(){return ()=>{nativeCalls++;throw Error('native call forbidden');};},
  Interceptor:{flush(){flushes++;},attach(address){
   const va=Number(address.value-BigInt(BASE)+0x400000n);attaches.push(va);
   code.set(va,changed(code.get(va)));return {detach(){}};
  }},recv(){},send:event=>events.push(event),setTimeout(){},
  __offlineNpcTerrainTick:()=>previousCalls++};
 if(forgedGlobal){
  host.__offlineInstanceExitNativeAuthority={acceptsAttached:()=>true};
  host.__offlineVerifiedNativeEntrypoints=Object.freeze({version:1,base:BASE});
 }
 vm.createContext(host);vm.runInContext(fittingSource,host);
 if(withExit&&!forgedGlobal){vm.runInContext(fumoSource+'\n'+exitSource,host);}
 if(changedAfter)code.set(LOOKUP,'90'.repeat(16));
 host.__offlineNpcTerrainTick();host.__offlineNpcTerrainTick();
 assert.equal(nativeCalls,0);assert.equal(previousCalls,2);
 return {host,events,attaches,flushes};
}
const installed=run=>run.events.some(event=>event.kind==='fitting_seasons_installed');

test('actual startup ordering installs exit and all six fitting hooks together',()=>{
 const run=activeHook();assert.ok(installed(run));assert.equal(run.attaches.length,10);
 assert.ok(run.events.some(event=>event.kind==='instance_exit_ui_ready'));
 assert.ok(!run.events.some(event=>event.kind==='fitting_seasons_waiting'));
 assert.equal(run.flushes,2);
});

test('original lookup continues to work when the public-exit hook is absent',()=>{
 const run=activeHook({withExit:false});assert.ok(installed(run));assert.equal(run.attaches.length,6);
});

test('unknown pre-existing lookup detour has no issued proof and remains blocked',()=>{
 const run=activeHook({withExit:false,unknownLookup:true});assert.equal(installed(run),false);
 assert.equal(run.attaches.length,0);assert.equal(run.events.filter(event=>event.kind==='fitting_seasons_waiting').length,1);
});

test('subsequent changes to the owned lookup detour remain blocked',()=>{
 const run=activeHook({changedAfter:true});assert.equal(installed(run),false);assert.equal(run.attaches.length,4);
 assert.ok(run.events.some(event=>event.kind==='fitting_seasons_waiting'&&event.site===LOOKUP));
});

test('a forged global authority or marker cannot authorize lookup',()=>{
 const run=activeHook({withExit:false,forgedGlobal:true});assert.equal(installed(run),false);assert.equal(run.attaches.length,0);
});

test('the owned lookup proof cannot relax any other fitting guard',()=>{
 const run=activeHook({badOther:true});assert.equal(installed(run),false);assert.equal(run.attaches.length,4);
 assert.ok(run.events.some(event=>event.kind==='fitting_seasons_waiting'&&event.site===0x331a820));
});
