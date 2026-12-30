'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto');
const api=require('./youyu_follow_mode_reader.js'),{sample,GUARDS,POLICY}=api;
const planRaw=fs.readFileSync(__dirname+'/../mall/fashion_resources/youyu_follow_mode_minimum_read_plan_20261112.json');
assert.equal(crypto.createHash('sha256').update(planRaw).digest('hex'),'fc55df0d7cf048115c4d854a64946ea693ed7e14e6c653d42b534a2f7e9e9659');
assert.deepEqual(GUARDS,JSON.parse(planRaw).exact_native_code_guards.map(g=>[Number(g.va),g.hex]));
function fixture(values=[[0,0,0]],base=0x400000n,cache=0){
 const mem=new Map(),reads=[],acl=0x200000n,begin=0x300000n;
 const w=(p,b)=>{for(let i=0;i<b.length;i++)mem.set(p+BigInt(i),b[i]);};
 const u=(p,v)=>{const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(v));w(p,b);};
 const row=(index,values)=>{const b=Buffer.alloc(12);values.forEach((v,i)=>b.writeInt32LE(v,4*i));w(begin+BigInt(index)*41n,b);};
 const at=va=>base+BigInt(va-0x400000);
 for(const[a,h]of GUARDS)w(at(a),Buffer.from(h,'hex'));
 u(at(0x6ee5078),acl);w(at(0x71e2b98),[cache]);u(acl,at(0x560c368));
 function header(b=begin,e=begin+BigInt(values.length)*41n,c=e){u(acl+0x10n,b);u(acl+0x18n,e);u(acl+0x20n,c);}
 header();values.forEach((v,i)=>row(i,v));
 const io={now:()=>0,readable:(p,n)=>{for(let j=0;j<n;j++)if(!mem.has(p+BigInt(j)))return false;return true;},
  read:(p,n)=>{reads.push([p,n]);return Array.from({length:n},(_,j)=>mem.get(p+BigInt(j)));}};
 return{io,w,u,row,header,mem,reads,acl,begin,base,at,run:()=>sample(io,base)};
}
const passed=[];
function test(name,body){body();passed.push(name);}
function unknown(result,pattern){assert.equal(result.known,false);assert.equal(result.mode,null);assert.equal(result.match_row,null);assert.match(result.reason,pattern);JSON.stringify(result);}
test('CommonJS and sandbox global APIs expose the same fixed reader',()=>{
 assert.equal(globalThis.__offlineYouyuFollowModeReader,api);const box={};
 vm.runInNewContext(fs.readFileSync(__dirname+'/youyu_follow_mode_reader.js','utf8'),box);
 assert.equal(box.__offlineYouyuFollowModeReader.POLICY,POLICY);
 assert.deepEqual(JSON.parse(JSON.stringify(box.__offlineYouyuFollowModeReader.GUARDS)),GUARDS);
 const f=fixture([[1,187,17]]);assert.equal(box.__offlineYouyuFollowModeReader.sample(f.io,f.base).mode,'new');
});
test('null ACL follows the raw cache zero versus nonzero rule',()=>{
 for(const cache of[0,1,2,255]){const f=fixture([],0x400000n,cache);f.u(f.at(0x6ee5078),0);
  const r=f.run();assert.equal(r.known,true);assert.equal(r.mode,cache===0?'old':'new');
  assert.equal(r.raw_cache,cache);assert.equal(r.acl,'0x0');assert.equal(r.rows,0);assert.equal(r.bytes,400);
  assert(!f.reads.some(([p])=>p===f.acl));JSON.stringify(r);}
});
test('nonnull rules override a stale cache in both directions',()=>{
 let f=fixture([[0,0,0]],0x400000n,1);assert.equal(f.run().mode,'old');
 f=fixture([[1,187,17]],0x400000n,0);const r=f.run();assert.equal(r.mode,'new');assert.equal(r.match_row,0);
});
test('matching final row is scanned and only12-byte prefixes are read',()=>{
 const f=fixture([[1,187,16],[1,186,17],[1,187,17]]),r=f.run();
 assert.equal(r.known,true);assert.equal(r.mode,'new');assert.equal(r.match_row,2);assert.equal(r.rows,3);
 const payload=f.reads.filter(([p])=>p>=f.begin&&p<f.begin+123n);
 assert.equal(payload.length,6);assert(payload.every(([,n])=>n===12));assert.equal(r.bytes,536);
});
test('complete scan continues after an early match',()=>{
 const f=fixture([[1,187,17],[0,0,0]]);f.mem.delete(f.begin+41n);
 unknown(f.run(),/unreadable/);
});
test('nonnull null empty vector is old regardless of stale cache',()=>{
 const f=fixture([],0x400000n,1);f.header(0n,0n,0n);const r=f.run();
 assert.equal(r.known,true);assert.equal(r.mode,'old');assert.equal(r.rows,0);assert.equal(r.begin,'0x0');assert.equal(r.bytes,464);
});
test('allocated empty vector permits reserved capacity without payload reads',()=>{
 const f=fixture([],0x400000n,1);f.header(f.begin,f.begin,f.begin+41n*8n);const r=f.run();
 assert.equal(r.known,true);assert.equal(r.mode,'old');assert.equal(r.rows,0);
 assert(!f.reads.some(([p])=>p===f.begin));
});
test('relocated module base preserves original VA to RVA conversion',()=>{
 const f=fixture([[1,187,17]],0x140000000n);assert.equal(f.run().mode,'new');
 assert(f.reads.some(([p])=>p===0x146ae5078n));
});
test('wrong ACL vtable fails without scanning the vector',()=>{
 const f=fixture();f.u(f.acl,0x560c360n);unknown(f.run(),/ACL vtable/);
 assert(!f.reads.some(([p])=>p===f.begin));
});
test('all ordered vector and stride boundaries are enforced',()=>{
 for(const [b,e,c]of[[0x300000n,0x2fffffn,0x300000n],[0x300000n,0x300029n,0x300028n],
  [0x300000n,0x300001n,0x300029n],[0x300000n,0x300029n,0x30002an],[0n,0n,41n],
  [0x10n,0x39n,0x39n],[0x7fffffffffffn,0x800000000028n,0x800000000028n]]){
  const f=fixture();f.header(b,e,c);unknown(f.run(),/vector/);assert(!f.reads.some(([p])=>p===f.begin));
 }
});
test('4097 rows reject before a partial positive or negative scan',()=>{
 const f=fixture([[1,187,17]]);f.header(f.begin,f.begin+4097n*41n);unknown(f.run(),/row budget/);
 assert(!f.reads.some(([p])=>p===f.begin));
});
test('maximum4096 rows fit the100000-byte budget with full validation',()=>{
 const values=Array.from({length:4096},()=>[0,0,0]);values[4095]=[1,187,17];const f=fixture(values),r=f.run();
 assert.equal(r.known,true);assert.equal(r.mode,'new');assert.equal(r.rows,4096);assert.equal(r.match_row,4095);
 assert.equal(r.bytes,98768);assert.equal(f.reads.reduce((n,[,size])=>n+size,0),r.bytes);assert(r.bytes<=100000);
});
test('source pointers and every sampled region are revalidated',()=>{
 for(const what of['global','cache','vtable','header','first_row','last_row','guard']){
  const f=fixture([[0,0,0],[1,187,17]]),original=f.io.read;let changed=false;
  f.io.read=(p,n)=>{const b=original(p,n);if(p===f.begin+41n&&!changed){changed=true;
   if(what==='global')f.u(f.at(0x6ee5078),0n);
   if(what==='cache')f.w(f.at(0x71e2b98),[1]);
   if(what==='vtable')f.u(f.acl,0n);
   if(what==='header')f.header(f.begin,f.begin+41n);
   if(what==='first_row')f.row(0,[1,187,17]);
   if(what==='last_row')f.row(1,[0,0,0]);
   if(what==='guard')f.w(f.at(GUARDS[0][0]),[0]);
  }return b;};unknown(f.run(),/sample changed/);
 }
});
test('both initial native code guards must match',()=>{
 for(const[va]of GUARDS){const f=fixture();f.w(f.at(va),[0]);unknown(f.run(),/code guard/);}
});
test('unreadable and short reads never classify old',()=>{
 for(const region of['guard','global','cache','vtable','header','row']){
  const f=fixture(),addresses={guard:f.at(GUARDS[0][0]),global:f.at(0x6ee5078),cache:f.at(0x71e2b98),
   vtable:f.acl,header:f.acl+0x10n,row:f.begin};f.mem.delete(addresses[region]);unknown(f.run(),/unreadable/);
 }
 const f=fixture(),original=f.io.read;f.io.read=(p,n)=>p===f.begin?original(p,n).slice(1):original(p,n);unknown(f.run(),/short read/);
});
test('IO failure yields a bounded unknown result',()=>{
 const f=fixture();f.io.read=()=>{throw Error('fixture read failure');};unknown(f.run(),/fixture read failure/);
 f.io.read=()=>{throw Error('X'.repeat(161));};const r=f.run();unknown(r,/^X+$/);assert.equal(r.reason.length,160);
});
test('time budget is checked before and after every read',()=>{
 let f=fixture();let clock=0;f.io.now=()=>clock++;unknown(f.run(),/time budget/);
 f=fixture();{const original=f.io.read;let now=0;f.io.now=()=>now;f.io.read=(p,n)=>{const b=original(p,n);if(p===f.begin)now=21;return b;};unknown(f.run(),/time budget/);}
 f=fixture();{const original=f.io.read;let now=0;f.io.now=()=>now;f.io.read=(p,n)=>{const b=original(p,n);if(p===f.begin)now=20;return b;};assert.equal(f.run().known,true);}
});
test('invalid module and ACL pointers are rejected',()=>{
 const f=fixture();unknown(sample(f.io,f.base+1n),/module base/);f.u(f.at(0x6ee5078),0x200001n);unknown(f.run(),/ACL pointer/);
});
console.log(JSON.stringify({reader:'youyu_follow_mode_reader',cases:passed.length,passed}));
