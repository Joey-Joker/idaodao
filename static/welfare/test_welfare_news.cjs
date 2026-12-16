// 合成内存验证，禁止真实进程、原生调用及界面操作。
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const cfg=JSON.parse(fs.readFileSync(0,'utf8'));
const regions=[];let next=0x10000000;
class P{
 constructor(n){this.n=n instanceof P?n.n:Number(n);}add(n){return new P(this.n+n);}equals(p){return this.n===new P(p).n;}
 segment(n){const r=regions.find(r=>this.n>=r.at&&this.n+n<=r.at+r.bytes.length);if(!r)throw Error('合成内存越界');return r.bytes.subarray(this.n-r.at,this.n-r.at+n);}
 readByteArray(n){return Uint8Array.from(this.segment(n)).buffer;}writeByteArray(v){const b=Buffer.from(v);b.copy(this.segment(b.length));}
 readU8(){return this.segment(1).readUInt8();}writeU8(n){this.segment(1).writeUInt8(n);}
 readU32(){return this.segment(4).readUInt32LE();}writeU32(n){this.segment(4).writeUInt32LE(n);}
 readS32(){return this.segment(4).readInt32LE();}writeS32(n){this.segment(4).writeInt32LE(n);}
 readPointer(){return new P(this.segment(8).readBigUInt64LE());}writePointer(p){this.segment(8).writeBigUInt64LE(BigInt(p.n));}
 readUtf8String(n){return this.segment(n).toString('utf8');}
}
function alloc(n){const p=new P(next);regions.push({at:next,bytes:Buffer.alloc(n)});next+=n+32;return p;}
function string(p,text){const b=Buffer.from(text);p.writeByteArray(Buffer.alloc(16));if(b.length<=15){p.writeByteArray([...b,0]);p.add(15).writeU8(15-b.length);}else{const q=alloc(b.length+1);q.writeByteArray([...b,0]);p.writePointer(q);p.add(8).writeU32(b.length);p.add(12).writeU32((0x80000000|b.length)>>>0);}}
function readString(p){const n=p.add(15).readU8();return(n&128?p.readPointer():p).readUtf8String(n&128?p.add(8).readU32():15-n);}
regions.push({at:0xb768e0,bytes:Buffer.from('488954241048894c24084883ec3848c7442420feffffff','hex')});
regions.push({at:0x1c88c11,bytes:Buffer.from('e8cadceefe','hex')});
let hook=null,attached=0;const events=[],timers=[];
const env={Process:{getModuleByName:()=>({base:new P(0x400000)})},Memory:{alloc},Interceptor:{attach(p,callbacks){assert(p.equals(new P(0xb768e0)));hook=callbacks;attached++;}},send:x=>events.push(x),setTimeout:f=>timers.push(f),Uint8Array};
const source=fs.readFileSync(__dirname+'/../../native_welfare_news.js','utf8').replace('__WELFARE_NEWS_CONFIG__',JSON.stringify(cfg));
vm.runInNewContext(source,env);assert.equal(attached,1);assert.equal(events[0].kind,'welfare_news_ready');
const original=alloc(0xc0);original.writeS32(1012);string(original.add(8),cfg.title);string(original.add(0x68),cfg.url);original.add(0x50).writeS32(2);original.add(0x88).writeS32(1);
const channels=alloc(4);channels.writeS32(1);original.add(0x18).writePointer(channels);original.add(0x20).writePointer(channels.add(4));original.add(0x28).writePointer(channels.add(4));
const before=Buffer.from(original.readByteArray(0xc0));const args=[alloc(0xc0),original];const frame={returnAddress:new P(0x1c88c16)};
hook.onEnter.call(frame,args);assert(!args[1].equals(original));assert(frame.keep.length>1);assert.deepEqual(Buffer.from(original.readByteArray(0xc0)),before);
assert.equal(args[1].add(0x50).readS32(),1);assert.equal(args[1].add(0x88).readS32(),0);
assert.deepEqual(Buffer.from(args[1].add(0x18).readByteArray(24)),Buffer.alloc(24));assert.equal(channels.readS32(),1);
assert.equal(readString(args[1].add(8)),'UI_BACKFLOWPANEL_TITLE');assert.equal(readString(args[1].add(0x58)),'QSConfig.BackFlowCfg.ShowOfflineWelfareInfo()');assert.equal(readString(args[1].add(0x68)),'');assert(readString(args[1].add(0x78)).includes('领取规则'));
assert.equal(readString(args[1].add(0x30)),Buffer.from(cfg.strings.find(s=>s.offset===0x30).bytes).toString('utf8'));
assert(readString(args[1].add(0x30)).endsWith('2022_6_11_XinFuYuYue_Mainbanner.png'));assert(readString(args[1].add(0x40)).endsWith('/news_small.png'));
hook.onLeave.call(frame);assert.equal(frame.keep,null);
const wrongCaller=[args[0],original];hook.onEnter.call({returnAddress:new P(0xb768e1)},wrongCaller);assert(wrongCaller[1].equals(original));
original.writeS32(1013);const wrongId=[args[0],original];hook.onEnter.call({returnAddress:new P(0x1c88c16)},wrongId);assert(wrongId[1].equals(original));
original.writeS32(1012);string(original.add(0x68),'https://example.invalid/changed');const wrongSource=[args[0],original];hook.onEnter.call({returnAddress:new P(0x1c88c16)},wrongSource);assert(wrongSource[1].equals(original));assert.equal(events.at(-1).kind,'welfare_news_source_changed');
regions.find(r=>r.at===0xb768e0).bytes[0]^=1;hook=null;vm.runInNewContext(source,env);assert.equal(attached,1);for(let i=0;i<180&&timers.length;i++)timers.shift()();assert.equal(attached,1);assert.equal(events.at(-1).kind,'welfare_news_unavailable');
console.log('资讯渲染副本：字符串、生命周期、原对象不变、调用者/源/字节守卫通过');
