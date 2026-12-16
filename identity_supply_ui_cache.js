// Pure bounded read helper. No Frida import, hook, allocation or native call.
// rd.p(addressBigInt)->BigInt; rd.u32(addressBigInt)->Number;
// rd.hex(addressBigInt,byteCount)->lowercase hex. Live wrappers belong to root.
(() => {'use strict';
 const FIXED=Object.freeze({image:0x400000,world:0x6ee5058,manager:0x67f0db8,shop:3023,
  shopTable:0x550,itemTable:0x558,itemVector:0x78,itemStride:0x2a0,
  currentShop:0x127a8,ordinalVector:0x12928,buckets:0x10,bucketCount:0x18,nodeCount:0x1c,
  nodeNext:0x50,nodeData:8,members:0x20,entryStride:0x20,memberSource:0x10,
  maxOrdinals:4096,maxBuckets:8192,maxNodes:4096,maxMembers:1800,maxBytes:1048576});
 const h=p=>'0x'+p.toString(16),addr=p=>typeof p==='bigint'&&p>=0x10000n&&p<0x800000000000n;
 function readCache(rd,moduleBase,{allowedShadows=[],requireCurrentShop=true}={}){
  if(!rd||!['p','u32','hex'].every(k=>typeof rd[k]==='function')||!addr(moduleBase))throw Error('typed cache reader required');
  if(!Array.isArray(allowedShadows)||allowedShadows.length>4||allowedShadows.some(s=>!s||![2225,3623,3654,4022].includes(s.shelf_id)||!addr(s.pointer)))throw Error('fixed shadow allowance');
  let bytes=0;const stable=[];
  const charge=n=>{bytes+=n;if(bytes>FIXED.maxBytes)throw Error('cache read budget');};
  const p=a=>{charge(8);const v=rd.p(a);if(typeof v!=='bigint'||v<0n||v>=2n**64n)throw Error('pointer shape');return v;};
  const u=a=>{charge(4);const v=rd.u32(a);if(!Number.isInteger(v)||v<0||v>0xffffffff)throw Error('u32 shape');return v;};
  const raw=(a,n)=>{charge(n);const v=rd.hex(a,n);if(typeof v!=='string'||v.length!==n*2||!/^[0-9a-f]*$/.test(v))throw Error('raw shape');return v;};
  const sp=a=>{const v=p(a);stable.push(()=>{if(p(a)!==v)throw Error('pointer changed');});return v;};
  const su=a=>{const v=u(a);stable.push(()=>{if(u(a)!==v)throw Error('scalar changed');});return v;};
  const sr=(a,n)=>{const v=raw(a,n);stable.push(()=>{if(raw(a,n)!==v)throw Error('record changed');});return v;};
  const at=va=>moduleBase+BigInt(va-FIXED.image);
  const world=sp(at(FIXED.world)),manager=sp(at(FIXED.manager));if(!addr(world)||!addr(manager))throw Error('world/manager unavailable');
  const shopTable=sp(world+0x550n),itemTable=sp(world+0x558n);if(!addr(shopTable)||!addr(itemTable))throw Error('source tables unavailable');
  if(typeof requireCurrentShop!=='boolean')throw Error('current-shop policy');
  const currentShop=su(manager+0x127a8n);if(requireCurrentShop&&currentShop!==3023)throw Error('current shop mismatch');
  const vector=(a,stride,max)=>{const begin=sp(a),end=sp(a+8n),cap=sp(a+16n);
   if(!addr(begin)||end<begin||cap<end||(end-begin)%BigInt(stride)!==0n||(cap-begin)%BigInt(stride)!==0n||cap-begin>BigInt(max*stride))throw Error('vector bounds');
   return {begin,end,cap,count:Number((end-begin)/BigInt(stride))};};
  const table=vector(itemTable+0x78n,0x2a0,20000);if(table.count!==14343)throw Error('original shelf table count');
  const ordinals=vector(manager+0x12928n,8,FIXED.maxOrdinals);if(!ordinals.count)throw Error('ordinal table empty');
  let ordinal=-1;const seenShopIDs=new Set();
  for(let i=0;i<ordinals.count;i++){const r=ordinals.begin+BigInt(i*8);sr(r,8);const id=u(r+4n);
   if(!id||seenShopIDs.has(id))throw Error('ordinal IDs');seenShopIDs.add(id);if(id===3023)ordinal=i;}
  if(ordinal<0)throw Error('original shop ordinal absent');
  const buckets=sp(manager+0x10n),bucketCount=su(manager+0x18n),nodeCount=su(manager+0x1cn);
  if(!addr(buckets)||!bucketCount||bucketCount>FIXED.maxBuckets||!nodeCount||nodeCount>FIXED.maxNodes)throw Error('hash metadata bounds');
  const sentinel=sp(buckets+BigInt(bucketCount*8));let node=sp(buckets+BigInt((ordinal%bucketCount)*8));const seenNodes=new Set();
  while(node&&node!==sentinel){if(!addr(node)||seenNodes.has(h(node))||seenNodes.size>=nodeCount)throw Error('hash chain bounds');
   seenNodes.add(h(node));if(su(node)===3023)break;node=sp(node+0x50n);}
  if(!node||node===sentinel||su(node)!==3023)throw Error('shop cache absent');
  const members=vector(node+0x20n,32,FIXED.maxMembers),rows=[];
  for(let i=0;i<members.count;i++){const entry=members.begin+BigInt(i*32),bytes32=sr(entry,32),source=sp(entry+0x10n);
   if(!addr(source))throw Error('null member source');
   const shelf=su(source),template=su(source+4n),shop=su(entry+0x1cn);
   const original=source>=table.begin&&source<table.end&&(source-table.begin)%0x2a0n===0n;
   if(!original&&!allowedShadows.some(s=>s.pointer===source&&s.shelf_id===shelf))throw Error('foreign member source');
   if(!shelf||!template||shop!==3023)throw Error('member identity');
   rows.push({shelf_id:shelf,template_id:template,source_id:h(source),shop_id:shop,uid:u(entry+0x18n),entry:h(entry),raw:bytes32});}
  for(const check of stable)check();
  const cohort=[world,shopTable,itemTable,table.begin,table.end,table.cap,manager,buckets,node,ordinals.begin,ordinals.end,ordinals.cap].map(h).join(':');
  return {cohort,world:h(world),manager:h(manager),node:h(node),shop_data:h(node+8n),current_shop:currentShop,
   source_table:h(itemTable),source_vector:{begin:h(table.begin),end:h(table.end),cap:h(table.cap)},
   member_header:h(node+0x20n),member_vector:{begin:h(members.begin),end:h(members.end),cap:h(members.cap)},
   members:rows,ordinal,bucket_index:ordinal%bucketCount,bucket_count:bucketCount,ordinal_vector:{begin:h(ordinals.begin),end:h(ordinals.end),cap:h(ordinals.cap)},bytes_read:bytes};
 }
 const api={FIXED,readCache};if(typeof module!=='undefined'&&module.exports)module.exports=api;else globalThis.__offlineSupplyUiCache=api;
})();
