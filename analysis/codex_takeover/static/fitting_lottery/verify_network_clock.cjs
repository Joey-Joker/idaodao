// 在隔离 VM 中检查主线程时钟写入范围，不访问游戏进程。
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const source=fs.readFileSync(path.resolve(__dirname,'../../offline_network_clock.js'),'utf8')
 .replace('__OFFLINE_NETWORK_CLOCK_CONFIG__',JSON.stringify({
  exe_sha256:'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',offset_seconds:1700000000}));
let holder=0,guardReady=false,writes=[],reports=[],previousCalls=0;
const memory=new Map([[0x10f8,0n],[0x1100,0n],[0x20f8,123n],[0x2100,456n],[0x30f8,0n],[0x3100,0n]]);
class Pointer{
 constructor(n){this.n=n;}
 add(n){return new Pointer(this.n+n);}
 isNull(){return this.n===0;}
 equals(p){return p.n===this.n;}
 toString(){return '0x'+this.n.toString(16);}
 readPointer(){assert.equal(this.n,0x67efa28);return new Pointer(holder);}
 readS64(){return {toString:()=>memory.get(this.n).toString()};}
 writeS64(n){writes.push([this.n,n]);memory.set(this.n,BigInt(n));}
 readByteArray(n){
  const raw=guardReady?(this.n===0x2daf513?'ff1537111002':'48038300010000'):'00'.repeat(n);
  return Uint8Array.from(raw.match(/../g).map(x=>parseInt(x,16))).buffer;
 }
}
const context={Process:{getModuleByName:()=>({base:new Pointer(0x400000)})},
 send:r=>reports.push(r),Uint8Array,__offlineNpcTerrainTick:()=>previousCalls++};
vm.createContext(context);vm.runInContext(source,context);
context.__offlineNpcTerrainTick();assert.equal(writes.length,0);
holder=0x1000;context.__offlineNpcTerrainTick();assert.equal(writes.length,0);
guardReady=true;context.__offlineNpcTerrainTick();
assert.deepEqual(writes,[[0x1100,1700000000]]);assert.equal(memory.get(0x10f8),0n);
context.__offlineNpcTerrainTick();assert.equal(writes.length,1);
holder=0x2000;context.__offlineNpcTerrainTick();
assert.equal(writes.length,1);assert.equal(memory.get(0x2100),456n);assert.equal(memory.get(0x20f8),123n);
holder=0x3000;context.__offlineNpcTerrainTick();assert.equal(writes.length,2);assert.equal(previousCalls,6);
assert.deepEqual(reports.map(r=>r.kind),['offline_network_clock_waiting','offline_network_clock_initialized',
 'offline_network_clock_preserved','offline_network_clock_initialized']);
console.log('network clock: original guards, one-time initialization, nonzero/wall offsets and new holder passed');
