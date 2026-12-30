// Fixed original FollowLink dispatcher selector. GUARDS are original VAs (IB400000).
(function(g){
 'use strict';
 const POLICY='original-follow-link-dispatcher-read-only';
 const GUARDS=[
  [0x2e3d879,'488b0df8770a044885c9743b488b4110488b4918483bc17424833801750f817804bb00000075068378081174064883c029ebe1b0018805e4523a04eb1132c08805da523a04eb070fb605d1523a0484c00f84e7010000'],
  [0x2e3db07,'488b0d6a750a04884424640f114424400f114c24504885c97440488b4110488b4918483bc1741f6690833801750f817804bb00000075068378081174134883c029483bc175e332c0880544503a04eb11b00188053a503a04eb070fb60531503a0484c00f849d000000']
 ];
 const hex=b=>Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
 const ptrOK=p=>p>=0x10000n&&p<=0x7fffffffffffn&&(p&7n)===0n;
 const address=p=>'0x'+p.toString(16);
 function sample(io,base){
  let bytes=0,acl=null,begin=null,end=null,cap=null,rows=null,cache=null,matched=null;
  const snapshots=[];
  const out=(known,mode,reason)=>({policy:POLICY,known,mode:known?mode:null,reason:String(reason).slice(0,160),bytes,
   acl:acl===null?null:address(acl),begin:begin===null?null:address(begin),
   end:end===null?null:address(end),cap:cap===null?null:address(cap),rows,
   raw_cache:cache,selector:[1,187,17],match_row:known?matched:null});
  try{
   const start=io.now();base=BigInt(base);
   if(!ptrOK(base))throw Error('module base unavailable');
   const at=va=>base+BigInt(va-0x400000);
   function read(p,n,stable=true){
    if(io.now()-start>20)throw Error('time budget');
    if(bytes+n>100000)throw Error('byte budget');
    if(p<0x10000n||p+BigInt(n)>0x800000000000n||!io.readable(p,n))throw Error('unreadable range');
    bytes+=n;const b=Uint8Array.from(io.read(p,n));
    if(b.length!==n)throw Error('short read');
    if(io.now()-start>20)throw Error('time budget');
    if(stable)snapshots.push([p,b]);return b;
   }
   const u64=p=>new DataView(read(p,8).buffer).getBigUint64(0,true);
   for(const[va,want]of GUARDS)if(hex(read(at(va),want.length/2))!==want)throw Error('code guard');
   acl=u64(at(0x6ee5078));cache=read(at(0x71e2b98),1)[0];
   let mode;
   if(acl===0n){rows=0;mode=cache===0?'old':'new';}
   else{
    if(!ptrOK(acl))throw Error('ACL pointer');
    if(u64(acl)!==at(0x560c368))throw Error('ACL vtable');
    const header=new DataView(read(acl+0x10n,24).buffer);
    begin=header.getBigUint64(0,true);end=header.getBigUint64(8,true);cap=header.getBigUint64(16,true);
    if(end<begin||cap<end||(end-begin)%41n!==0n||(cap-begin)%41n!==0n)throw Error('ACL vector bounds');
    if(begin===0n){
     if(end!==0n||cap!==0n)throw Error('ACL vector bounds');
    }else if(begin<0x10000n||cap>0x7fffffffffffn)throw Error('ACL vector address');
    const count=(end-begin)/41n;
    if(count>4096n)throw Error('ACL row budget');
    rows=Number(count);
    for(let i=0;i<rows;i++){
     const row=new DataView(read(begin+BigInt(i)*41n,12).buffer);
     if(row.getInt32(0,true)===1&&row.getInt32(4,true)===187&&row.getInt32(8,true)===17&&matched===null)matched=i;
    }
    mode=matched===null?'old':'new';
   }
   for(const[p,b]of snapshots)if(hex(read(p,b.length,false))!==hex(b))throw Error('sample changed');
   return out(true,mode,'stable original dispatcher selector');
  }catch(e){return out(false,null,String(e.message||e));}
 }
 const api={POLICY,GUARDS,sample};
 g.__offlineYouyuFollowModeReader=api;
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
