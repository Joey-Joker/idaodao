'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {createRequire}=require('node:module');
const crypto=require('node:crypto');
const fixturePath=path.resolve(__dirname,'../learning/test_status_vip_observer_20261127.js');
const fixtureText=fs.readFileSync(fixturePath,'utf8');
const cut=fixtureText.indexOf("\ntest('interface','not installed'");
assert(cut>0,'phase9 synthetic fixture prefix must be present');
const sourcePath=process.argv[2]?path.resolve(process.argv[2]):
 path.resolve(__dirname,'../learning/status_vip_observer_20261127.js');
const fixtureRequire=createRequire(fixturePath);
const {fixture,resources}=new Function('require',fixtureText.slice(0,cut)+
 '\nreturn {fixture,resources};')(name=>name==='./status_vip_observer_20261127.js'?require(sourcePath):fixtureRequire(name));
const rows=[];
function test(name,run){
 try{run();rows.push({name,passed:true});}
 catch(error){rows.push({name,passed:false,error:String(error.message)});}
 finally{while(resources.length)resources.pop().stop();}
}
function known(f,value=true){
 const result=f.run();assert.equal(result.known,true,JSON.stringify(result));
 assert.equal(result.value,value);return result;
}
function unknown(f){
 const result=f.run();assert.equal(result.known,false,JSON.stringify(result));
 assert.equal(result.value,null);return result;
}
for(const kind of ['vip','clock'])for(const gap of ['disconnect','endpoint_null','read_failure'])
 test(kind+' callback gap revokes both proofs: '+gap,()=>{
  const f=fixture();f.prime();known(f);
  const endpoint=f.endpoint,readable=f.io.readable;
  if(gap==='disconnect')f.u(f.s+0x40n,0);
  if(gap==='endpoint_null')f.endpoint=null;
  if(gap==='read_failure')f.io.readable=()=>false;
  f[kind]();assert(f.ctrl.stats().dropped>0);
  f.u(f.s+0x40n,1);f.endpoint=endpoint;f.io.readable=readable;
  unknown(f);f.vip();unknown(f);f.clock();known(f);
 });
for(const gap of ['actor_switch','copy_changed','component_changed'])
 test('VIP callback ownership/copy failure revokes both proofs: '+gap,()=>{
  const f=fixture();f.prime();known(f);
  if(gap==='actor_switch')f.q(f.root+0x508n,f.rid+(1n<<32n));
  if(gap==='copy_changed')f.w(f.source+40n,[1]);
  if(gap==='component_changed')f.q(f.node(0)+8n,f.owner+8n);
  f.vip();assert(f.ctrl.stats().dropped>0);
  f.q(f.root+0x508n,f.rid);f.w(f.source+40n,[0]);f.q(f.node(0)+8n,f.owner);
  unknown(f);f.clock();unknown(f);f.vip();known(f);
 });
for(const opcode of [0x1f55,0x1f5f])
 test('failed later calibration revokes both proofs: '+opcode,()=>{
  const f=fixture();f.prime();known(f);
  f.clock({opcode,time:{rax:0n}});assert(f.ctrl.stats().dropped>0);
  unknown(f);f.clock({opcode});unknown(f);f.vip();known(f);
 });
for(const position of ['afterSelector','afterTime'])
 test('explicit invalidation retires pending clock candidate: '+position,()=>{
  const f=fixture();f.prime();known(f);
  f.clock({[position]:()=>f.ctrl.invalidate()});
  unknown(f);f.vip();unknown(f);f.clock();known(f);
 });
test('explicit invalidation retires pending VIP candidate',()=>{
 const f=fixture();f.prime();known(f);f.vip({afterHandler:()=>f.ctrl.invalidate()});
 unknown(f);f.clock();unknown(f);f.vip();known(f);
});
test('nested failed primary callback retires outer clock candidate',()=>{
 const f=fixture();f.prime();known(f);
 f.clock({afterSelector:()=>{f.endpoint=null;f.vip();f.endpoint={pid:1234,sequence:9,
  socket:'0x123',host:'127.0.0.1',port:39001,server_port:16789};}});
 unknown(f);f.vip();unknown(f);f.clock();known(f);
});
for(const opcode of [0x1f55,0x1f5f])
 test('nonprimary calibration cannot revoke current primary proofs: '+opcode,()=>{
  const f=fixture();f.prime();known(f);
  f.clock({opcode,entry:{rcx:f.s+0x1000n},selector:{r15:f.s+0x1000n}});known(f);
 });
test('nonprimary VIP dispatch cannot revoke current primary proofs',()=>{
 const f=fixture();f.prime();known(f);
 f.vip({entry:{rcx:f.s+0x1000n},candidate:{rbp:f.s+0x1000n}});known(f);
});
test('other actor DA3 on the primary connection preserves current actor proofs',()=>{
 const f=fixture();f.prime();known(f);f.q(f.packet+4n,f.rid+7n);f.vip();
 f.q(f.packet+4n,f.rid);known(f);
});
for(const opcode of [0x1f55,0x1f5f])
 test('unrelated primary tick opcode preserves proofs: '+opcode,()=>{
  const f=fixture();f.prime();known(f);
  f.clock({opcode,afterSelector:()=>{},skipTime:true,skipDone:true,skipWrite:true,
   selector:{r13:f.packet}});known(f);
 });
test('active card expires without inventing a new observation',()=>{
 const f=fixture({cards:[{type:0,start:1699999999,charged:2}]});f.prime();known(f);
 f.wall=1700000001000;known(f,false);assert.equal(f.events.length,2);
});
for(const order of ['vip_first','clock_first'])
 test('same-handle reconnect needs both new observations: '+order,()=>{
  const f=fixture();f.prime();known(f);f.endpoint.sequence++;unknown(f);
  if(order==='vip_first'){f.vip();unknown(f);f.clock();}
  else{f.clock();unknown(f);f.vip();}
  known(f);
 });
test('switching back after sampled actor mismatch needs fresh proofs',()=>{
 const f=fixture();f.prime();known(f);f.q(f.root+0x508n,f.rid+(1n<<32n));unknown(f);
 f.q(f.root+0x508n,f.rid);unknown(f);f.clock();unknown(f);f.vip();known(f);
});
const report={suite:'phase10_vip_observer',scope:'synthetic memory and callback contexts; no game process or native execution',
 source_sha256:crypto.createHash('sha256').update(fs.readFileSync(sourcePath)).digest('hex'),
 fixture_prefix_sha256:crypto.createHash('sha256').update(fixtureText.slice(0,cut)).digest('hex'),
 cases:rows.length,passed:rows.filter(r=>r.passed).length,failed:rows.filter(r=>!r.passed).length,rows};
process.stdout.write(JSON.stringify(report,null,2)+'\n');
process.exitCode=report.failed?1:0;
