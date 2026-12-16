// Read-only original gender disguise guard: category-1 RID value; verify a populated cache.
// Evidence expansion SHA-256: fe0dd2860b7ce8bbdbe9279dd1ef6df6b8368fdb6bc815e6c6debff0e6e73039
// Evidence owner SHA-256: 391b9315010c057a3724f84d3b795e805e7f43c771a76aa3a3af31bfbb6801a2
// Saved dump SHA-256: f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061
(function(g){
 'use strict';
 const GUARDS=[
  [0x19d58f0,"48895c2408574883ec20488bfa8bd9e86c86320033d2488b40084c8b04d8488bc7418b48184d8b481048f7f18bc2498b04c14885c0740e483b38740d488b40104885c075f2498b04c9493b04c9740f488b4008488b5c24304883c4205fc3488b5c243033c04883c4205fc3"],
  [0x1cfdf70,"4883ec3848c7442420feffffffba3c00000065488b042558000000488b088b040a390575168f057f0c488d0500b773044883c438c3488d0d60168f05e8af043b02833d54168f05ff75dfe8d1cfa60190488d0dd9601903e864023b0290488d0d38168f05e827043b02488d05c0b673044883c438c3"],
  [0x1b94ee1,"488b1d48abc5044885db7544488b05640135054885c0741c488b88300100004885c974104883c120488b01ff90b00000004c8bf0498bd6b901000000e8ce09e4ff488bd848890504abc5044885c07485"],
  [0x1b951b4,"0fb683c401000004257475488d0dca999403e895dcac0033c948894da848894db0c645b70f4c8bc03808740849ffc041380875f8488bd0488d4da8e87c6bb0fe90ba05000000448d4215488d4da8e8a950ad00900fbe45b7c1e8072401741a488b55a84885d27411488b0d8d7fc504488b014533c0ff501890b001e955faffff"]
 ];
 const MAX_MS=20,MAX_BYTES=4096,MAX_NODES=64;
 const MAX_PTR=0x7fffffffffffn;
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=MAX_PTR&&(p&7n)===0n;
 function sample(io,base,actorRoot,expectedActor){
  let bytes=0;const snapshots=[];
  const out=(known,encoded,reason)=>({known,value:known?encoded!==0xdb:null,encoded_byte:known?encoded:null,reason,bytes});
  try{
   const start=io.now();base=BigInt(base);actorRoot=BigInt(actorRoot);
   if(!ptrOK(base)||!ptrOK(actorRoot))throw Error('actor root/base unavailable');
   const actor=String(expectedActor);
   if(!/^[1-9][0-9]{0,19}$/.test(actor)||BigInt(actor)>0xffffffffffffffffn)throw Error('actor scope');
   const rid=BigInt(actor),at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>MAX_MS)throw Error('time budget');
    if(bytes+n>MAX_BYTES)throw Error('byte budget');
    if(!ptrOK(p&~7n)||p+BigInt(n-1)>MAX_PTR||!io.readable(p,n))throw Error('unreadable range');
    const b=Uint8Array.from(io.read(p,n));bytes+=n;
    if(b.length!==n)throw Error('short read');
    if(io.now()-start>MAX_MS)throw Error('time budget');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=p=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   for(const[va,want]of GUARDS)if(hex(read(at(va),want.length/2))!==want)throw Error('code guard');
   const world=u64(at(0x6ee5058));if(!ptrOK(world))throw Error('world unavailable');
   if(u64(world+0x130n)!==actorRoot)throw Error('actor root changed');
   if(u64(actorRoot)!==at(0x54aee18))throw Error('MainPlayer root vtable');
   if(read(actorRoot+0xe91n,1)[0]!==0)throw Error('actor unavailable');
   if(u64(actorRoot+0x508n)!==rid)throw Error('actor RID changed');
   const cache=u64(at(0x67efa30));if(cache!==0n&&!ptrOK(cache))throw Error('disguise cache unavailable');
   const tables=u64(at(0x64396a0)+8n);if(!ptrOK(tables))throw Error('registry uninitialized');
   const table=u64(tables+8n);if(!ptrOK(table))throw Error('category 1 unavailable');
   const data=new DataView(read(table+0x10n,12).buffer);
   const buckets=data.getBigUint64(0,true),count=data.getUint32(8,true);
   if(count===0)throw Error('dictionary uninitialized');
   if(!ptrOK(buckets))throw Error('dictionary buckets unavailable');
   const sentinel=u64(buckets+BigInt(count)*8n);
   let node=u64(buckets+(rid%BigInt(count))*8n),nodes=0;
   while(node!==0n&&node!==sentinel){
    if(++nodes>MAX_NODES)throw Error('node budget');
    if(!ptrOK(node))throw Error('dictionary node unavailable');
    const entry=new DataView(read(node,24).buffer);
    if(entry.getBigUint64(0,true)===rid){
     const value=entry.getBigUint64(8,true);
     if(value===0n)throw Error('actor entry empty');
     if(!ptrOK(value))throw Error('actor entry unavailable');
     if(cache!==0n&&value!==cache)throw Error('disguise cache actor mismatch');
     const encoded=read(value+0x1c4n,1)[0];
     for(const[p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
     return out(true,encoded,cache===0n?'stable original disguise guard via registry':'stable original disguise guard');
    }
    node=entry.getBigUint64(16,true);
   }
   throw Error('actor RID not found');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={GUARDS,sample};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 else g.__offlineStatusDisguiseReader=api;
})(globalThis);
