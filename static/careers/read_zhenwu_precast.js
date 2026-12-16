// Pure bounded reads of four existing skill function objects. No hooks/calls/writes.
(() => {try {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const snapshot=readAllCareerSkillSnapshot(base,[18101001,18102001,18108001,18105001,18101501,18102201,18105101,18108101,18108106]);
 try{const iface=base.add(0x6ae5058).readPointer().add(0x130).readPointer().add(0x20),getter=iface.readPointer().add(0x230).readPointer().sub(base).add(0x400000);snapshot.cooperatorGetter={iface:String(iface),vtable:String(iface.readPointer()),va:String(getter)};
  // Exact1a2a150 getter for types1..5: iface+f30+8*type.
  if(getter.equals(ptr(0x1a2a150)))snapshot.cooperatorGetter.puppetRids=Array.from({length:5},(_,i)=>String(iface.add(0xf38+i*8).readU64()));
  const owner=base.add(0x6ae5058).readPointer().add(0x130).readPointer(),ownerRid=owner.add(0xf58).readU64();
  const buckets=base.add(0x63ff9c0-0x400000).readPointer(),count=base.add(0x63ff9c8-0x400000).readU32();
  const lookup=(b,n,key)=>{if(n<1||n>1000000)throw Error('registry bounds');let node=b.add(Number(BigInt(key)%BigInt(n))*8).readPointer();for(let i=0;i<128&&!node.isNull();i++,node=node.add(16).readPointer())if(String(node.readU64())===String(key))return node.add(8).readPointer();return ptr(0);};
  snapshot.pose=[];
  const dataTables=base.add(0x64396a0-0x400000+8).readPointer(),dataTable=dataTables.add(8).readPointer();
  for(const rid of snapshot.cooperatorGetter.puppetRids||[])if(rid!=='0')try{
   const ai=lookup(buckets,count,rid);if(ai.isNull()){snapshot.pose.push({rid,error:'actor interface not found'});continue;}
   const unit=ai.sub(0x20),r={rid,iface:String(ai),unit:String(unit),flag180:unit.add(0x180).readU8(),flagBC4:unit.add(0xbc4).readU32(),ownerControlStates:Array.from({length:3},(_,i)=>owner.add(0xf88+i*4).readU32())};
   const data=lookup(dataTable.add(0x10).readPointer(),dataTable.add(0x18).readU32(),rid);
   if(!data.isNull()){const bits=(data.add(0x190).readU32()^0xa59cf5b6)>>>0,buf=new ArrayBuffer(4),dv=new DataView(buf);dv.setUint32(0,bits,true);r.dataDegrees=dv.getFloat32(0,true);r.data=String(data);}
   let component=ai.add(0x560).readPointer();if(component.isNull())component=ai.add(0x558).readPointer();
   if(!component.isNull()){const va=component.readPointer().add(0x228).readPointer().sub(base).add(0x400000);r.directionMethod=String(va);if(va.equals(ptr(0x182d5a0))){const phys=component.add(0x100).readPointer();r.current=[phys.add(0xd8).readFloat(),phys.add(0xdc).readFloat()];r.target=[phys.add(0xe0).readFloat(),phys.add(0xe4).readFloat()];r.mode=phys.add(0x104).readU32();}}
   snapshot.pose.push(r);
  }catch(e){snapshot.pose.push({rid,error:String(e)});}
 }catch(e){snapshot.cooperatorGetter={error:String(e)};}
 try{const manager=base.add(0x6ae5058).readPointer().add(0x410).readPointer(),b=manager.add(0x78).readPointer(),e=manager.add(0x80).readPointer(),n=e.sub(b).toInt32();
  if(n<0||n>144*512||n%144)throw Error('puppet table bounds');snapshot.puppetConfigs=[];
  for(let off=0;off<n;off+=144){const r=b.add(off),id=r.readU32();if(id>=1&&id<=24)snapshot.puppetConfigs.push({id,npc:r.add(0x38).readU32(),words:Array.from({length:36},(_,i)=>r.add(i*4).readU32())});}
 }catch(e){snapshot.puppetConfigsError=String(e);}
 for(const row of snapshot.rows) {
  row.functionObjects=[];
  for(const name of ['preCastFunction','logicFunction'])try {
   const p=ptr(row[name]);if(p.isNull())continue;
   const bytes=Array.from(new Uint8Array(p.readByteArray(0x68)));
   const pointers=[];
   for(let off=0;off<0x68;off+=8)try {
    const q=p.add(off).readPointer(),range=Process.findRangeByAddress(q);
    if(range&&range.protection.includes('r'))pointers.push({off,pointer:String(q),protection:range.protection,hex:Array.from(new Uint8Array(q.readByteArray(64))).map(v=>v.toString(16).padStart(2,'0')).join('')});
   }catch(_){}
   // Static destructor209e730 proves object size0x68; no fields beyond it.
   const vectors=[];let budget=128;
   const terms=(b,n,depth)=>{if(depth>6||n%40||n>8192)return [];const out=[];
    for(let off=0;off<n&&budget>0;off+=40){budget--;const q=b.add(off);try{
     const lp=q.readPointer(),lb=new Uint8Array(lp.readByteArray(128));let len=lb.indexOf(0);if(len<0)len=128;
     const label=len?lp.readUtf8String(len):'',cb=q.add(16).readPointer(),ce=q.add(24).readPointer(),sz=ce.sub(cb).toInt32();
     const term={label,word8:q.add(8).readU32(),word12:q.add(12).readU32(),size:sz};
     if(sz>=0&&sz<=8192){term.raw=Array.from(new Uint8Array(cb.readByteArray(sz))).map(x=>x.toString(16).padStart(2,'0')).join('');term.arguments=[];
      if(sz%16===0)for(let j=0;j<sz;j+=16)try{const a=cb.add(j),sp=a.add(8).readPointer(),bb=new Uint8Array(sp.readByteArray(128));let sl=bb.indexOf(0);if(sl<0)sl=128;term.arguments.push({flag:String(a.readU64()),value:sl?sp.readUtf8String(sl):''});}catch(e){term.arguments.push({error:String(e)});}
     }
     out.push(term);
    }catch(e){out.push({error:String(e)});}}
    return out;};
   const begin=p.add(0x50).readPointer(),end=p.add(0x58).readPointer(),size=end.sub(begin).toInt32();
   if(size>=0&&size<=24*64&&size%24===0)for(let off=0;off<size;off+=24)try {
    const v=begin.add(off),b=v.readPointer(),e=v.add(8).readPointer(),n=e.sub(b).toInt32();
    if(n>=0&&n<=8192)vectors.push({index:off/24,pair:Math.floor(off/48),side:off%48===0?'first':'second',pointer:String(b),size:n,hex:Array.from(new Uint8Array(b.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join(''),terms:terms(b,n,0)});
   }catch(_){}
   row.functionObjects.push({name,pointer:String(p),hex:bytes.map(v=>v.toString(16).padStart(2,'0')).join(''),pointers,vectors});
  }catch(e){row.functionObjects.push({name,error:String(e)});}
 }
 send({kind:'zhenwu_precast_snapshot',snapshot});
}catch(e){send({kind:'zhenwu_precast_snapshot',error:String(e)});}})();
