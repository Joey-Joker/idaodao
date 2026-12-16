// Read-only original IsInStatus(StatusBattle): complete Actor+EB0 equals2.
(function(g){
 'use strict';
 const GUARDS=[
  [0x1b1da85,'488d153c659a03e80f72bffe488d5510'],
  [0x1b1da99,'488bcbe87ffcbffec7000e000000e854'],
  [0x1b20454,'83f90e745a83f918744683f92d743080'],
  [0x1b204b3,'83bbb00e000002400f94c7eb0b488bcb'],
  [0x265da19,'4084ff0f85fffeffff488bbb30010000'],
  [0x265da2e,'488b4720488d4f20ff90b0000000483b'],
  [0x265da41,'4438bf910e0000488bf7490f45f7e9cd']
 ];
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=0x7fffffffffffn&&(p&7n)===0n;
 function sample(io,base,actorRoot,expectedActor){
  let bytes=0;const snapshots=[];
  const out=(known,state,reason)=>({known,value:known?state===2:null,actor_state:known?state:null,reason,bytes});
  try{
   const start=io.now();base=BigInt(base);actorRoot=BigInt(actorRoot);
   if(!ptrOK(base)||!ptrOK(actorRoot))throw Error('actor root/base unavailable');
   if(!/^[1-9][0-9]{0,19}$/.test(String(expectedActor))||BigInt(expectedActor)>0xffffffffffffffffn)throw Error('actor scope');
   const at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>20)throw Error('time budget');
    if(bytes+n>2048)throw Error('byte budget');
    if(!ptrOK(p&~7n)||!io.readable(p,n))throw Error('unreadable range');
    const b=Uint8Array.from(io.read(p,n));bytes+=n;
    if(b.length!==n)throw Error('short read');
    if(io.now()-start>20)throw Error('time budget');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=p=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   for(const[va,want]of GUARDS)if(hex(read(at(va),16))!==want)throw Error('code guard');
   const world=u64(at(0x6ee5058));if(!ptrOK(world))throw Error('world unavailable');
   if(u64(world+0x130n)!==actorRoot)throw Error('actor root changed');
   if(u64(actorRoot)!==at(0x54aee18))throw Error('MainPlayer root vtable');
   if(read(actorRoot+0xe91n,1)[0]!==0)throw Error('actor unavailable');
   if(String(u64(actorRoot+0x508n))!==String(expectedActor))throw Error('actor RID changed');
   const state=new DataView(read(actorRoot+0xeb0n,4).buffer).getInt32(0,true);
   for(const[p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
   return out(true,state,'stable original battle state');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={GUARDS,sample};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else g.__offlineStatusBattleReader=api;
})(globalThis);
