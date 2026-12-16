'use strict';
const assert=require('assert'),{sample,GUARDS}=require('./status_battle_reader.js');
function fixture(state=2,base=0x400000n){
 const mem=new Map(),root=0x100000n,world=0x200000n,reads=[];
 const w=(p,b)=>{for(let i=0;i<b.length;i++)mem.set(p+BigInt(i),b[i]);};
 const u=(p,v)=>{const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(v));w(p,b);};
 const i=(p,v)=>{const b=Buffer.alloc(4);b.writeInt32LE(v);w(p,b);};
 const at=va=>base+BigInt(va-0x400000);
 for(const[a,h]of GUARDS)w(at(a),Buffer.from(h,'hex'));
 u(at(0x6ee5058),world);u(world+0x130n,root);u(root,at(0x54aee18));u(root+0x508n,123);w(root+0xe91n,[0]);i(root+0xeb0n,state);
 const io={now:()=>0,readable:(p,n)=>{for(let j=0;j<n;j++)if(!mem.has(p+BigInt(j)))return false;return true;},
  read:(p,n)=>{reads.push([p,n]);return Array.from({length:n},(_,j)=>mem.get(p+BigInt(j)));}};
 return{io,w,u,i,root,world,base,reads,at,run:()=>sample(io,base,root,'123')};
}
let cases=0;
for(const state of[2,-2147483648,-1,0,1,3,14,2147483647]){
 const f=fixture(state),r=f.run();assert.deepStrictEqual([r.known,r.value,r.actor_state],[true,state===2,state]);assert.strictEqual(r.bytes,298);assert(r.bytes<=2048);
 assert(!f.reads.some(([p])=>p===f.root+0x15a8n));cases++;
}
let f=fixture(2,0x140000000n);assert.strictEqual(f.run().value,true);cases++;
f=fixture();f.w(f.at(GUARDS[3][0]),[0]);assert.match(f.run().reason,/code guard/);cases++;
for(const what of['state','root','rid','source','availability']){
 f=fixture();const original=f.io.read;let changed=false;
 f.io.read=(p,n)=>{const b=original(p,n);if(p===f.root+0xeb0n&&!changed){changed=true;
  if(what==='state')f.i(f.root+0xeb0n,0);
  if(what==='root')f.u(f.world+0x130n,0x300000n);
  if(what==='rid')f.u(f.root+0x508n,124);
  if(what==='source')f.w(f.at(GUARDS[3][0]),[0]);
  if(what==='availability')f.w(f.root+0xe91n,[1]);
 }return b;};
 const r=f.run();assert.strictEqual(r.known,false,what);assert.strictEqual(r.value,null);assert.strictEqual(r.actor_state,null);assert.match(r.reason,/sample changed/);cases++;
}
f=fixture();f.u(f.world+0x130n,f.root+0x20n);assert.match(f.run().reason,/actor root changed/);cases++;
f=fixture();f.u(f.root,0x54b03c0);assert.match(f.run().reason,/MainPlayer root vtable/);cases++;
f=fixture();f.u(f.root+0x508n,124);assert.match(f.run().reason,/actor RID changed/);cases++;
f=fixture();f.w(f.root+0xe91n,[1]);assert.match(f.run().reason,/actor unavailable/);cases++;
f=fixture();f.io.readable=(p,n)=>p!==f.root+0xeb0n;assert.match(f.run().reason,/unreadable/);cases++;
f=fixture();{const original=f.io.read;f.io.read=(p,n)=>p===f.root+0xeb0n?original(p,n).slice(1):original(p,n);}assert.match(f.run().reason,/short read/);cases++;
f=fixture();f.io.read=()=>{throw Error('RPM failure');};assert.match(f.run().reason,/RPM failure/);cases++;
f=fixture();{let time=0;f.io.now=()=>time++;}assert.match(f.run().reason,/time budget/);cases++;
f=fixture();{const original=f.io.read;let time=0;f.io.now=()=>time;f.io.read=(p,n)=>{const b=original(p,n);if(p===f.root+0xeb0n)time=21;return b;};}assert.match(f.run().reason,/time budget/);cases++;
f=fixture();{const original=f.io.read;let time=0;f.io.now=()=>time;f.io.read=(p,n)=>{const b=original(p,n);if(p===f.root+0xeb0n)time=20;return b;};}assert.strictEqual(f.run().known,true);cases++;
f=fixture();assert.match(sample(f.io,f.base,f.root+1n,'123').reason,/root/);cases++;
f=fixture();assert.match(sample(f.io,f.base,f.root,'18446744073709551616').reason,/actor scope/);cases++;
console.log(`status_battle_reader: ${cases} pure cases passed`);
