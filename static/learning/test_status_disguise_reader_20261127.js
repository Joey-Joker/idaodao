'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {sample,GUARDS}=require('./status_disguise_reader.js');
let cases=0;
const groups={};
function test(group,name,fn){
 try{fn();}catch(e){e.message=group+': '+name+': '+e.message;throw e;}
 cases++;groups[group]=(groups[group]||0)+1;
}
function fixture({encoded=0xdb,base=0x400000n,rid=0x100000001n,count=7,cacheEmpty=false}={}){
 const mem=new Map(),reads=[];
 const f={base,rid,count,cacheEmpty,root:0x100000n,world:0x200000n,tables:0x300000n,table:0x310000n,
  buckets:0x320000n,sentinel:0x330000n,cache:0x500000n,mem,reads};
 f.at=va=>base+BigInt(va-0x400000);
 f.w=(p,b)=>{for(let i=0;i<b.length;i++)mem.set(p+BigInt(i),b[i]);};
 f.u=(p,v)=>{const b=Buffer.alloc(8);b.writeBigUInt64LE(BigInt(v));f.w(p,b);};
 f.i=(p,v)=>{const b=Buffer.alloc(4);b.writeUInt32LE(v);f.w(p,b);};
 f.node=i=>0x400000n+BigInt(i)*0x100n;
 f.head=f.buckets+(rid%BigInt(count))*8n;
 f.end=f.buckets+BigInt(count)*8n;
 f.chain=keys=>{
  f.u(f.head,keys.length?f.node(0):f.sentinel);
  keys.forEach((key,i)=>{
   f.u(f.node(i),key);f.u(f.node(i)+8n,f.cache);
   f.u(f.node(i)+16n,i+1<keys.length?f.node(i+1):f.sentinel);
  });
 };
 for(const[va,h]of GUARDS)f.w(f.at(va),Buffer.from(h,'hex'));
 f.u(f.at(0x6ee5058),f.world);f.u(f.world+0x130n,f.root);
 f.u(f.root,f.at(0x54aee18));f.w(f.root+0xe91n,[0]);f.u(f.root+0x508n,rid);
 f.u(f.at(0x67efa30),cacheEmpty?0n:f.cache);f.u(f.at(0x64396a0)+8n,f.tables);f.u(f.tables+8n,f.table);
 f.u(f.table+0x10n,f.buckets);f.i(f.table+0x18n,count);f.u(f.end,f.sentinel);
 f.chain([rid]);f.w(f.cache+0x1c4n,[encoded]);
 f.io={now:()=>0,readable:(p,n)=>{
  for(let i=0;i<n;i++)if(!mem.has(p+BigInt(i)))return false;return true;
 },read:(p,n)=>{reads.push([p,n]);return Array.from({length:n},(_,i)=>mem.get(p+BigInt(i)));}};
 f.run=(reader=sample)=>reader(f.io,base,f.root,rid.toString());
 return f;
}
function shape(r){
 assert.deepEqual(Object.keys(r).sort(),['bytes','encoded_byte','known','reason','value']);
 assert.equal(typeof r.reason,'string');assert(Number.isInteger(r.bytes)&&r.bytes>=0&&r.bytes<=4096);
}
function unknown(f,reason,run=()=>f.run()){
 const r=run();shape(r);assert.equal(r.known,false);assert.equal(r.value,null);
 assert.equal(r.encoded_byte,null);assert.equal(r.reason,reason);return r;
}
function known(f,encoded=0xdb,reader=sample){
 const r=f.run(reader);shape(r);assert.equal(r.known,true,r.reason);
 assert.equal(r.value,encoded!==0xdb);assert.equal(r.encoded_byte,encoded);
 assert.equal(r.reason,f.cacheEmpty?'stable original disguise guard via registry':'stable original disguise guard');
 assert.equal(r.bytes,f.reads.reduce((n,[,size])=>n+size,0));return r;
}
for(let encoded=0;encoded<256;encoded++)test('encoding',String(encoded),()=>{
 const f=fixture({encoded});assert.equal(known(f,encoded).bytes,1084);
});
for(const encoded of[0xdb,0])test('registry','empty cache reads owned value, encoding '+encoded,()=>{
 const f=fixture({cacheEmpty:true,encoded}),before=[...f.mem];
 assert.equal(known(f,encoded).bytes,1084);assert.deepEqual([...f.mem],before);
 assert.equal(f.reads.filter(([p])=>p===f.at(0x67efa30)).length,2);
});
test('registry','empty cache uses full64 key through collision',()=>{
 const f=fixture({cacheEmpty:true});f.chain([f.rid+7n*(1n<<32n),f.rid]);known(f);
});
const emptyCacheFailures=[
 ['registry uninitialized',f=>f.u(f.at(0x64396a0)+8n,0),'registry uninitialized'],
 ['category1 missing',f=>f.u(f.tables+8n,0),'category 1 unavailable'],
 ['no bucket count',f=>f.i(f.table+0x18n,0),'dictionary uninitialized'],
 ['null head',f=>f.u(f.head,0),'actor RID not found'],
 ['sentinel head',f=>f.u(f.head,f.sentinel),'actor RID not found'],
 ['full64 miss',f=>f.chain([f.rid+7n*(1n<<32n)]),'actor RID not found'],
 ['null value',f=>f.u(f.node(0)+8n,0),'actor entry empty'],
 ['misaligned value',f=>f.u(f.node(0)+8n,f.cache+1n),'actor entry unavailable'],
 ['unreadable value',f=>f.u(f.node(0)+8n,f.cache+0x100n),'unreadable range'],
 ['unreadable cache slot',f=>f.mem.delete(f.at(0x67efa30)),'unreadable range'],
];
for(const[name,change,reason]of emptyCacheFailures)test('registry',name,()=>{
 const f=fixture({cacheEmpty:true});change(f);unknown(f,reason);
 assert(!f.reads.some(([p])=>p===f.cache+0x1c4n));
});
test('scope','ASLR',()=>known(fixture({base:0x140000000n})));
for(const rid of[1n,9007199254740993n,0xffffffffffffffffn])test('scope','RID '+rid,()=>known(fixture({rid})));
test('dictionary','low32 collision hits exact uint64 key',()=>{
 const f=fixture(),wrong=f.rid+7n*(1n<<32n);
 assert.equal(wrong&0xffffffffn,f.rid&0xffffffffn);assert.equal(wrong%7n,f.rid%7n);
 f.chain([wrong,f.rid]);assert.equal(known(f).bytes,1132);
});
test('dictionary','low32 match alone is not ownership',()=>{
 const f=fixture();f.chain([f.rid+7n*(1n<<32n)]);unknown(f,'actor RID not found');
 assert(!f.reads.some(([p])=>p===f.cache+0x1c4n));
});
test('dictionary','several bucket collisions',()=>{
 const f=fixture();f.chain([f.rid+7n,f.rid+14n,f.rid+21n,f.rid]);known(f);
});
test('dictionary','null chain end',()=>{
 const f=fixture();f.chain([f.rid+7n]);f.u(f.node(0)+16n,0);unknown(f,'actor RID not found');
});
test('dictionary','sentinel is not dereferenced or matched',()=>{
 const f=fixture();f.u(f.head,f.sentinel);
 f.u(f.sentinel,f.rid);f.u(f.sentinel+8n,f.cache);f.u(f.sentinel+16n,0);
 unknown(f,'actor RID not found');assert(!f.reads.some(([p])=>p===f.sentinel));
});
const failures=[
 ['world null',f=>f.u(f.at(0x6ee5058),0),'world unavailable'],
 ['world misaligned',f=>f.u(f.at(0x6ee5058),f.world+1n),'world unavailable'],
 ['root mismatch',f=>f.u(f.world+0x130n,f.root+8n),'actor root changed'],
 ['root type',f=>f.u(f.root,f.at(0x54aee18)+8n),'MainPlayer root vtable'],
 ['unavailable',f=>f.w(f.root+0xe91n,[1]),'actor unavailable'],
 ['RID mismatch',f=>f.u(f.root+0x508n,f.rid+1n),'actor RID changed'],
 ['cache misaligned',f=>f.u(f.at(0x67efa30),f.cache+1n),'disguise cache unavailable'],
 ['registry uninitialized',f=>f.u(f.at(0x64396a0)+8n,0),'registry uninitialized'],
 ['category1 missing',f=>f.u(f.tables+8n,0),'category 1 unavailable'],
 ['category1 misaligned',f=>f.u(f.tables+8n,f.table+1n),'category 1 unavailable'],
 ['no buckets',f=>f.u(f.table+0x10n,0),'dictionary buckets unavailable'],
 ['no bucket count',f=>f.i(f.table+0x18n,0),'dictionary uninitialized'],
 ['empty head',f=>f.u(f.head,0),'actor RID not found'],
 ['sentinel head',f=>f.u(f.head,f.sentinel),'actor RID not found'],
 ['invalid node',f=>f.u(f.head,0x12345n),'dictionary node unavailable'],
 ['empty entry',f=>f.u(f.node(0)+8n,0),'actor entry empty'],
 ['wrong cache owner',f=>f.u(f.node(0)+8n,f.cache+8n),'disguise cache actor mismatch'],
 ['unreadable byte',f=>f.mem.delete(f.cache+0x1c4n),'unreadable range'],
 ['unreadable node',f=>f.mem.delete(f.node(0)+23n),'unreadable range'],
 ['pointer upper bound',f=>f.u(f.table+0x10n,0x7ffffffffff8n),'unreadable range'],
];
for(const[name,change,reason]of failures)test('rejection',name,()=>{const f=fixture();change(f);unknown(f,reason);});
for(const expected of['0','-1','1.0',' 1','01','18446744073709551616','abc',undefined])
 test('scope','invalid actor '+expected,()=>{const f=fixture();unknown(f,'actor scope',()=>sample(f.io,f.base,f.root,expected));});
for(const[base,root]of[[0n,0x100000n],[0x400001n,0x100000n],[0x400000n,0x100001n],[0x800000000000n,0x100000n]])
 test('scope','invalid pointers '+base+'/'+root,()=>{const f=fixture();unknown(f,'actor root/base unavailable',()=>sample(f.io,base,root,String(f.rid)));assert.equal(f.reads.length,0);});
for(const cacheEmpty of[false,true])for(let i=0;i<GUARDS.length;i++)test('code','guard '+i+' drift, empty cache '+cacheEmpty,()=>{
 const f=fixture({cacheEmpty});f.w(f.at(GUARDS[i][0]),[0]);unknown(f,'code guard');
});
test('io','short read',()=>{
 const f=fixture(),read=f.io.read;f.io.read=(p,n)=>p===f.cache+0x1c4n?[]:read(p,n);unknown(f,'short read');
});
test('io','read failure',()=>{const f=fixture();f.io.read=()=>{throw Error('RPM failure');};unknown(f,'RPM failure');});
test('io','readability failure',()=>{const f=fixture();f.io.readable=()=>{throw Error('range failure');};unknown(f,'range failure');});
const changes=[
 ['world slot',f=>f.u(f.at(0x6ee5058),f.world+8n)],
 ['world root',f=>f.u(f.world+0x130n,f.root+8n)],
 ['MainPlayer type',f=>f.u(f.root,f.at(0x54aee18)+8n)],
 ['availability',f=>f.w(f.root+0xe91n,[1])],
 ['actor RID',f=>f.u(f.root+0x508n,f.rid+1n)],
 ['cache slot',f=>f.u(f.at(0x67efa30),f.cache+8n)],
 ['registry array',f=>f.u(f.at(0x64396a0)+8n,f.tables+8n)],
 ['category1 slot',f=>f.u(f.tables+8n,f.table+8n)],
 ['bucket pointer',f=>f.u(f.table+0x10n,f.buckets+8n)],
 ['bucket count',f=>f.i(f.table+0x18n,f.count+1)],
 ['sentinel',f=>f.u(f.end,f.sentinel+8n)],
 ['head',f=>f.u(f.head,f.node(1))],
 ['matching key',f=>f.u(f.node(1),f.rid+1n)],
 ['matching value',f=>f.u(f.node(1)+8n,f.cache+8n)],
 ['matching next',f=>f.u(f.node(1)+16n,0)],
 ['collision key',f=>f.u(f.node(0),f.rid+14n)],
 ['collision value',f=>f.u(f.node(0)+8n,f.cache+8n)],
 ['collision link',f=>f.u(f.node(0)+16n,f.sentinel)],
 ['encoded byte',f=>f.w(f.cache+0x1c4n,[0])],
 ...GUARDS.map(([va],i)=>['guard '+i,f=>f.w(f.at(va),[0])]),
];
for(const cacheEmpty of[false,true])for(const[name,change]of changes)test('stability',name+', empty cache '+cacheEmpty,()=>{
 const f=fixture({cacheEmpty});f.chain([f.rid+7n,f.rid]);const read=f.io.read;let changed=false;
 f.io.read=(p,n)=>{const b=read(p,n);if(p===f.cache+0x1c4n&&!changed){changed=true;change(f);}return b;};
 unknown(f,'sample changed');assert(changed);
});
for(const cacheEmpty of[false,true])test('stability','range becomes unreadable, empty cache '+cacheEmpty,()=>{
 const f=fixture({cacheEmpty}),read=f.io.read;f.io.read=(p,n)=>{const b=read(p,n);if(p===f.cache+0x1c4n)f.mem.delete(f.at(GUARDS[0][0]));return b;};
 unknown(f,'unreadable range');
});
test('stability','empty cache filled with matching value during sample',()=>{
 const f=fixture({cacheEmpty:true}),read=f.io.read;
 f.io.read=(p,n)=>{const b=read(p,n);if(p===f.cache+0x1c4n)f.u(f.at(0x67efa30),f.cache);return b;};
 unknown(f,'sample changed');
});
for(const[time,reason]of[[20,null],[21,'time budget']])test('budget','elapsed '+time+'ms after read',()=>{
 const f=fixture(),read=f.io.read;let clock=0;f.io.now=()=>clock;
 f.io.read=(p,n)=>{const b=read(p,n);if(p===f.cache+0x1c4n)clock=time;return b;};
 if(reason)unknown(f,reason);else known(f);
});
test('budget','elapsed before read',()=>{
 const f=fixture();let clock=0;f.io.now=()=>clock++?21:0;unknown(f,'time budget');assert.equal(f.reads.length,0);
});
test('budget','elapsed during stable reread',()=>{
 const f=fixture(),read=f.io.read;let clock=0,guards=0;f.io.now=()=>clock;
 f.io.read=(p,n)=>{const b=read(p,n);if(p===f.at(GUARDS[0][0])&&++guards===2)clock=21;return b;};unknown(f,'time budget');
});
const budgetObservations={};
test('budget','63-node hit including stable reread',()=>{
 const f=fixture();f.chain([...Array.from({length:62},(_,i)=>f.rid+7n*BigInt(i+1)),f.rid]);
 budgetObservations.hit63=known(f).bytes;assert.equal(budgetObservations.hit63,4060);
});
test('budget','64-node hit cannot skip byte budget on reread',()=>{
 const f=fixture();f.chain([...Array.from({length:63},(_,i)=>f.rid+7n*BigInt(i+1)),f.rid]);
 budgetObservations.hit64=unknown(f,'byte budget').bytes;
 assert.equal(f.reads.filter(([p])=>p===f.cache+0x1c4n).length,1);
});
for(const mode of['self','two-node','65-node'])test('budget',mode+' chain limit',()=>{
 const f=fixture();
 if(mode==='self'){f.chain([f.rid+7n]);f.u(f.node(0)+16n,f.node(0));}
 if(mode==='two-node'){f.chain([f.rid+7n,f.rid+14n]);f.u(f.node(1)+16n,f.node(0));}
 if(mode==='65-node')f.chain([...Array.from({length:64},(_,i)=>f.rid+7n*BigInt(i+1)),f.rid]);
 unknown(f,'node budget');
 assert.equal(f.reads.filter(([p,n])=>n===24&&p>=f.node(0)&&p<=f.node(64)).length,64);
 assert(!f.reads.some(([p])=>p===f.cache+0x1c4n));
});
for(const cacheEmpty of[false,true])test('isolation','no writes or native access, empty cache '+cacheEmpty,()=>{
 const source=fs.readFileSync(path.join(__dirname,'status_disguise_reader.js'),'utf8');
 const sandbox={};let forbidden=0;
 for(const name of['NativeFunction','NativeCallback','Memory','Process','Interceptor','Module','ptr','rpc','require'])
  Object.defineProperty(sandbox,name,{get(){forbidden++;throw Error('forbidden native API '+name);}});
 vm.runInNewContext(source,sandbox,{timeout:1000});
 assert.deepEqual(Object.keys(sandbox.__offlineStatusDisguiseReader).sort(),['GUARDS','sample']);
 const f=fixture({cacheEmpty}),before=[...f.mem];
 f.io=new Proxy(f.io,{get(target,key){
  assert(['read','readable','now'].includes(key),'unexpected IO method '+String(key));return target[key];
 },set(){throw Error('reader writes IO');}});
 known(f,0xdb,sandbox.__offlineStatusDisguiseReader.sample);
 assert.deepEqual([...f.mem],before);assert.equal(forbidden,0);
 assert(!f.reads.some(([p])=>p===f.cache||p===f.cache+0x508n||p===f.at(0x64396a0)));
 assert(!f.mem.has(f.sentinel));
});
console.log(JSON.stringify({suite:'status_disguise_reader',cases,groups,guards:GUARDS,
 budget:{max_ms:20,max_bytes:4096,max_nodes:64,observed_bytes:budgetObservations}}));
