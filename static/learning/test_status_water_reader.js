'use strict';
const assert=require('assert'),{sample,GUARDS}=require('./status_water_reader.js');
function fixture(){
 const mem=new Map(),base=0x400000n,root=0x100000n,world=0x200000n,tree=0x300000n;
 let time=0;const w=(p,b)=>{for(let i=0;i<b.length;i++)mem.set(p+BigInt(i),b[i]);};
 const u=(p,v)=>{const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(v));w(p,b);};
 for(const [a,h]of GUARDS)w(BigInt(a),Buffer.from(h,'hex'));
 u(0x6ee5058n,world);u(world+0x130n,root);u(root,0x54aee18n);w(root+0xe91n,[0]);u(root+0x508n,123);
 u(root+0x15a8n,tree);u(tree+0x18n,0);
 const io={now:()=>time,readable:(p,n)=>{for(let i=0;i<n;i++)if(!mem.has(p+BigInt(i)))return false;return true;},read:(p,n)=>Array.from({length:n},(_,i)=>mem.get(p+BigInt(i)))};
 function node(p,key,count,c0=0,c8=0){const b=Buffer.alloc(0x28);b.writeBigUInt64LE(BigInt(c0));b.writeBigUInt64LE(BigInt(c8),8);b.writeInt32LE(key,0x20);b.writeInt32LE(count,0x24);w(BigInt(p),b);}
 return{io,u,w,node,root,tree,base,run:()=>sample(io,base,root,'123'),setTime:v=>time=v};
}
let f=fixture();assert.strictEqual(f.run().value,false); // valid empty tree
for(const count of[-1,0,1,2]){f=fixture();f.node(0x400000,24,count);f.u(f.tree+0x18n,0x400000);assert.strictEqual(f.run().value,count>0);}
f=fixture();f.node(0x400000,30,0,0,0x500000);f.node(0x500000,10,0,0x600000,0);f.node(0x600000,24,1);f.u(f.tree+0x18n,0x400000);assert.strictEqual(f.run().value,true);
f=fixture();f.u(f.root+0x15a8n,0);assert.strictEqual(f.run().known,true);assert.strictEqual(f.run().value,false);
f=fixture();f.node(0x400000,24,1,0,0x400000);f.u(f.tree+0x18n,0x400000);assert.match(f.run().reason,/cyclic/);
f=fixture();f.node(0x400000,30,0,0,0x500000);f.node(0x500000,40,1);f.u(f.tree+0x18n,0x400000);assert.match(f.run().reason,/ordering/);
f=fixture();f.u(f.root+0x508n,124);assert.strictEqual(f.run().known,false);
f=fixture();f.u(f.tree+0x18n,0x700000);assert.match(f.run().reason,/unreadable/);
f=fixture();f.u(f.tree+0x18n,f.tree+8n);assert.match(f.run().reason,/invalid/);
f=fixture();for(let i=0;i<65;i++)f.node(0x400000+i*0x100,100-i,0,0,i<64?0x400100+i*0x100:0);f.u(f.tree+0x18n,0x400000);assert.match(f.run().reason,/node budget/);
f=fixture();f.w(BigInt(GUARDS[0][0]),[0]);assert.match(f.run().reason,/code guard/);
f=fixture();let orig=f.io.read,calls=0;f.io.read=(p,n)=>{if(++calls===14)f.u(f.tree+0x18n,0x700000);return orig(p,n);};assert.strictEqual(f.run().known,false);
f=fixture();f.io.now=()=>{f.setTime(10);return 10;}; // fixed time is safe, then advancing is not
let t=0;f.io.now=()=>t++;assert.match(f.run().reason,/time budget/);
console.log('status_water_reader: 13 pure cases passed');
