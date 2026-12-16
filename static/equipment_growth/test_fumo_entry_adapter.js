'use strict';
// Executes the actual Frida adapter against CPU-owned fake memory and functions.
// No Frida, process handle, game file mutation, or game execution is used.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {V,GUARDS}=require('../../native_fumo_entry_bridge.js');
const base=0x140000000n,segments=[],objects=new Map(),hooks=new Map(),calls=[],logs=[];
let next=0x200000000n,oid=1,throwString=false;
class P{
 constructor(v){this.v=BigInt(v);}
 add(n){return new P(this.v+BigInt(n));}sub(n){return new P(this.v-(n instanceof P?n.v:BigInt(n)));}
 equals(p){return this.v===p.v;}isNull(){return this.v===0n;}toString(){return '0x'+this.v.toString(16);}toUInt32(){return Number(this.v&0xffffffffn);}
 mem(n){const s=segments.find(s=>this.v>=s.p.v&&this.v+BigInt(n)<=s.p.v+BigInt(s.b.length));if(!s)throw Error('fake_unmapped:'+this);return [s.b,Number(this.v-s.p.v)];}
 readByteArray(n){const [b,o]=this.mem(n);return Uint8Array.from(b.subarray(o,o+n)).buffer;}
 writeByteArray(a){const b=Buffer.from(a);const [m,o]=this.mem(b.length);b.copy(m,o);}
 readPointer(){const [b,o]=this.mem(8);return new P(b.readBigUInt64LE(o));}writePointer(p){const [b,o]=this.mem(8);b.writeBigUInt64LE(p.v,o);}
 readU32(){const [b,o]=this.mem(4);return b.readUInt32LE(o);}readS32(){const [b,o]=this.mem(4);return b.readInt32LE(o);}
 readU8(){const [b,o]=this.mem(1);return b[o];}writeU32(v){const [b,o]=this.mem(4);b.writeUInt32LE(v,o);}writeS32(v){const [b,o]=this.mem(4);b.writeInt32LE(v,o);}
 readU64(){const [b,o]=this.mem(8);return b.readBigUInt64LE(o);}writeS64(v){const [b,o]=this.mem(8);b.writeBigInt64LE(BigInt(v),o);}
 readUtf8String(n){const [b,o]=this.mem(n===undefined?1:n);return b.subarray(o,n===undefined?b.indexOf(0,o):o+n).toString('utf8');}
}
const ptr=v=>new P(v),zero=ptr(0),at=va=>new P(base+BigInt(va-0x400000));
function alloc(n){const p=new P(next);next+=BigInt(n+0x20);segments.push({p,b:Buffer.alloc(n)});return p;}
function fixed(p,n){segments.push({p,b:Buffer.alloc(n)});return p;}
function utf(s){const b=Buffer.from(s+'\0');const p=alloc(b.length);p.writeByteArray(b);return p;}
function raw(w){const p=w.add(16).readPointer();return p.isNull()?w.readPointer():p;}
const iface=alloc(8);
function setValue(p,value){
 p.add(16).writePointer(typeof value==='number'?zero:iface);
 p.add(24).writeU32(typeof value==='number'?3:value.kind==='array'?0x49:value.kind==='string'?0x46:0x48);
 if(typeof value==='number')p.add(32).writeS32(value);
 else{const id=oid++;objects.set(id,value);p.add(32).writeS64(id);}
}
function getValue(p){return (p.add(24).readU32()&0x8f)===3?p.add(32).readS32():objects.get(Number(p.add(32).readU64()));}
function wrapper(value){const r=alloc(48),w=alloc(24);w.writePointer(r);setValue(r,value);return w;}
function assertFresh(p){assert.equal(p.readU64(),0xffffffffffffffffn);assert.equal(p.add(8).readU64(),0xffffffffffffffffn);assert.equal(p.add(24).readU32(),0);}
for(const [va,code]of GUARDS)fixed(at(va),code.length/2).writeByteArray(Buffer.from(code,'hex'));
const world=alloc(0x200),player=alloc(0xf00),panel=alloc(0x200),movie=alloc(0x30),proxy=alloc(0x30),actualMovie=alloc(8);
fixed(at(V.world),8).writePointer(world);world.add(0x130).writePointer(player);player.writePointer(at(V.playerVtable));player.add(0x508).writeS64(281474976711315n);
fixed(at(V.map),4).writeU32(10001);panel.add(0x90).writePointer(movie);movie.add(0x10).writePointer(proxy);proxy.add(0x18).writePointer(actualMovie);
const signatures={
 arraySize:['uint',['pointer']],getElement:['uint8',['pointer','uint','pointer']],getMember:['uint8',['pointer','pointer','pointer']],
 setMember:['uint8',['pointer','pointer','pointer']],setElement:['uint8',['pointer','uint','pointer']],resetValue:['void',['pointer','int']],
 createObject:['void',['pointer','pointer','pointer','pointer','uint']],createString:['void',['pointer','pointer','pointer']],localize:['pointer',['pointer']]
};
function NativeFunction(address,ret,args,abi){
 const name=Object.keys(signatures).find(n=>at(V[n]).equals(address));assert(name);assert.equal(abi,'win64');assert.deepEqual([ret,Array.from(args)],signatures[name]);
 return (...a)=>{
  calls.push(name);
  if(name==='arraySize')return getValue(raw(a[0])).items.length;
  if(name==='getElement'){const v=getValue(raw(a[0])).items[a[1]];if(!v)return 0;setValue(raw(a[2]),v);return 1;}
  if(name==='getMember'){const v=getValue(raw(a[0])).properties[a[1].readUtf8String()];if(v===undefined)return 0;setValue(raw(a[2]),v);return 1;}
  if(name==='setMember'){getValue(a[0]).properties[a[1].readUtf8String()]=getValue(a[2]);return 1;}
  if(name==='setElement'){getValue(raw(a[0])).items[a[1]]=getValue(raw(a[2]));return 1;}
  if(name==='resetValue'){assert.equal(a[1],0);a[0].add(16).writePointer(zero);a[0].add(24).writeU32(0);return;}
  if(name==='localize'){assert.equal(a[0].readUtf8String(),'ENHANCE_PANEL_TITLE5');return utf('天心铸');}
  if(name==='createObject'){assert(a[0].equals(proxy));assertFresh(a[1]);assert(a[2].isNull());assert(a[3].isNull());assert.equal(a[4],0);setValue(a[1],{kind:'object',properties:{}});return;}
  if(name==='createString'){assert(a[0].equals(proxy));assertFresh(a[1]);if(throwString)throw Error('simulated_CreateString_failure');setValue(a[1],{kind:'string',text:a[2].readUtf8String()});return;}
 };
}
const context={Process:{getModuleByName:()=>({base:new P(base)}),getCurrentThreadId:()=>11},ptr,Memory:{alloc,allocUtf8String:utf},NativeFunction,
 Interceptor:{flush(){},attach(p,cb){hooks.set(p.toString(),cb);return {detach(){hooks.delete(p.toString());}};}},
 send:v=>logs.push(v),setTimeout(){throw Error('unexpected_timer');},
 __offlineIdentityContextScope:()=>({actor:'281474976711315',scene:'owned:scene',map_id:10001})};
vm.runInNewContext(fs.readFileSync(require.resolve('../../native_fumo_entry_bridge.js'),'utf8'),context);
assert.equal(hooks.size,2);assert.equal(calls.length,0);
function trigger(include8=false){
 const original=[1,6,7,...(include8?[8]:[])].map(id=>({kind:'object',properties:{title_id:id,label:{kind:'string',text:'native'+id}}}));
 const array=wrapper({kind:'array',items:original.slice()}),builderContext={};
 const build=hooks.get(at(V.builder).toString());build.onEnter.call(builderContext,[panel]);
 hooks.get(at(V.invoke).toString()).onEnter.call({returnAddress:at(V.callerReturn)},[panel.add(0xa0),at(V.method),zero,array,ptr(1)]);
 build.onLeave.call(builderContext);return {items:getValue(raw(array)).items,original};
}
for(const include8 of [false,true]){
 const {items,original}=trigger(include8);assert.deepEqual(items.map(v=>v.properties.title_id),include8?[1,6,7,8,5]:[1,6,7,5]);
 original.forEach((v,i)=>assert.equal(v,items[i]));assert.equal(items.at(-1).properties.label.text,'天心铸');
 assert.equal(items.at(-1).properties.name,undefined);
}
assert.equal(logs.filter(v=>v.kind==='fumo_entry_bridge_entry_appended').length,2);
assert(calls.indexOf('createObject')<calls.indexOf('createString'));assert(calls.indexOf('setMember')<calls.indexOf('setElement'));
const appended=calls.filter(n=>n==='setElement').length;throwString=true;
const {items}=trigger();assert.equal(items.length,3);assert.equal(calls.filter(n=>n==='setElement').length,appended);
assert.equal(calls.at(-1),'resetValue');assert.equal(logs.at(-1).kind,'fumo_entry_bridge_disabled');
console.log('PASS actual adapter ASLR pointer layout, original native prototypes, ownership, append order, ref cleanup, construction failure');
