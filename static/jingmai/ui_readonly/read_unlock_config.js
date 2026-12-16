// Passive bounded reads only; no native calls, writes, hooks, or UI operations.
(() => {
 const b=Process.getModuleByName('WuXia_Client_dx12.exe').base, at=va=>b.add(va-0x400000), ac=at(0x6ef0dc0);
 function vec(off,stride,max,read){const p=ac.add(off).readPointer(),e=ac.add(off+8).readPointer(),n=e.sub(p).toInt32()/stride;
  if(!Number.isInteger(n)||n<0||n>max)throw Error('vector bound '+off+':'+n);const rows=[];for(let i=0;i<n;i++)rows.push(read(p.add(i*stride)));return rows;}
 const mask=Array.from(new Uint8Array(ac.add(0x40).readByteArray(160)));
 const pending=vec(0x1e718,4,500,p=>p.readS32());
 const eligible=vec(0x1e810,8,500,p=>({channel:p.readS32(),pos:p.add(4).readS32()}));
 const locks=vec(0x1e5d8,160,500,p=>{
  function ints(off){const q=p.add(off).readPointer(),e=p.add(off+8).readPointer(),n=e.sub(q).toInt32()/4;if(!Number.isInteger(n)||n<0||n>128)throw Error('lock array');return Array.from({length:n},(_,i)=>q.add(i*4).readS32());}
  const id=p.readS32();return {id,group:p.add(4).readS32(),channels:ints(8),positions:ints(32),bOpen:p.add(0x3a).readU8(),conditions:[0x3c,0x58,0x70,0x88].map(off=>({id:p.add(off).readS32(),param:p.add(off+4).readS32()})),unlocked:!!(mask[(id-1)>>3]&(1<<((id-1)&7)))};
 });
 const world=at(0x6ee5058).readPointer(),condmgr=world.add(0x7b8).readPointer(),head=condmgr.add(0xb8);let node=head.add(16).readPointer(),condition1=null;const condition_path=[];
 for(let depth=0;depth<64&&!node.isNull()&&!node.equals(head);depth++){
  const key=node.add(32).readS32();condition_path.push({pointer:String(node),key});if(key===1){const row=node.add(40).readPointer();condition1={pointer:String(row),raw:row.readByteArray(48)};condition1.raw=Array.from(new Uint8Array(condition1.raw));break;}
  // 1FA8A40 uses comparator 7EAB40->7F5260(nodeKey,target): node<target follows +0, else +8.
  node=node.add(key<1?0:8).readPointer();
 }
 const basic=at(0x67efa30).readPointer(),basic_level=basic.isNull()?null:{pointer:String(basic),encoded:basic.add(0x100).readU8(),decoded:(basic.add(0x100).readU8()+0x25)&255};
 send({kind:'jingmai_unlock_native_state',pending,eligible,locks:locks.filter(r=>(r.id>=245&&r.id<=280)||r.id>=200&&r.id<=203),mask,condition1,condition_path,basic_level});
})();
