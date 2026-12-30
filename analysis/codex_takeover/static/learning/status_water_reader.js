// Pure read-only mirror of original StatusWater getter. No native calls/hooks.
// actorRoot is the COMPLETE world+130 MainPlayer, never its +20 interface.
// Caller must attach its existing scene/map scope to this result.
(function (g) {
 'use strict';
 const GUARDS=[
  [0x1a44360,'4883ec38488b81a81500004885c07467'],
  [0x1a44384,'4c8bc94c8bd03951207c06488b4908eb'],
  [0x1b204a4,'ba18000000488bcbe8af3ef2ffeb1583'],
  [0x265da19,'4084ff0f85fffeffff488bbb30010000'],
  [0x265da2e,'488b4720488d4f20ff90b0000000483b'],
  [0x265da41,'4438bf910e0000488bf7490f45f7e9cd']
 ];
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=0x7fffffffffffn&&(p&7n)===0n;
 function sample(io,base,actorRoot,expectedActor){
  let bytes=0,nodes=0;const start=io.now(),seen=new Set(),snapshots=[];
  const out=(known,value,reason)=>({known,value:known?value:null,status_enum:24,reason,nodes,bytes});
  try{
   base=BigInt(base);actorRoot=BigInt(actorRoot);
   if(!/^[1-9][0-9]{0,19}$/.test(String(expectedActor)))throw Error('actor scope');
   const at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>20)throw Error('time budget');
    if(bytes+n>16384)throw Error('byte budget');
    if(!ptrOK(p&~7n)||!io.readable(p,n))throw Error('unreadable range');
    const b=Uint8Array.from(io.read(p,n));bytes+=n;
    if(io.now()-start>20)throw Error('time budget');
    if(b.length!==n)throw Error('short read');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=(p)=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   const i32=(b,o)=>new DataView(b.buffer,b.byteOffset,b.byteLength).getInt32(o,true);
   for(const [va,want]of GUARDS)if(hex(read(at(va),16,false))!==want)throw Error('code guard');
   const world=u64(at(0x6ee5058));if(!ptrOK(world))throw Error('world unavailable');
   if(u64(world+0x130n)!==actorRoot)throw Error('actor root changed');
   if(u64(actorRoot)!==at(0x54aee18))throw Error('MainPlayer root vtable');
   if(read(actorRoot+0xe91n,1)[0]!==0)throw Error('actor unavailable');
   if(String(u64(actorRoot+0x508n))!==String(expectedActor))throw Error('actor RID changed');
   const tree=u64(actorRoot+0x15a8n);
   if(tree===0n){
    for(const [p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
    return out(true,false,'original null status tree returns false');
   }
   if(!ptrOK(tree))throw Error('status tree unavailable');
   const sentinel=tree+8n;let cur=u64(tree+0x18n),candidate=null;
   let low=-2147483649,high=2147483647;
   while(cur!==0n){
    if(++nodes>64)throw Error('node budget');
    if(!ptrOK(cur)||cur===sentinel||seen.has(String(cur)))throw Error('invalid/cyclic node');
    seen.add(String(cur));const b=read(cur,0x28),key=i32(b,0x20);
    if(key<=low||key>high)throw Error('tree ordering');
    const v=new DataView(b.buffer,b.byteOffset,b.byteLength);
    // Native cmp [node+20],edx; jl -> child+0, otherwise child+8.
    if(key>=24){candidate={key,count:i32(b,0x24)};high=key;cur=v.getBigUint64(8,true);}
    else{low=key;cur=v.getBigUint64(0,true);}
   }
   for(const [p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
   return out(true,candidate!==null&&candidate.key===24&&candidate.count>0,'stable native status tree');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={GUARDS,sample};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else g.__offlineStatusWaterReader=api;
})(globalThis);
