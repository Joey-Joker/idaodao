// Bounded passive observation of the three reported skills in the owned client.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=v=>base.add(v-0x400000),skills=new Set([18101001,18102001,18101501,18106001,18107001,18109501,18112101,18112201,18112301]);
 const serials=new Map();let records=0,active=null;
 const emit=(kind,values)=>{if(records++<400)send({kind,timeMs:Date.now(),...values});};
 const vector=(p,stride,max)=>{const b=p.readPointer(),n=p.add(8).readPointer().sub(b).toInt32();if(n<0||n%stride||n>max*stride)throw Error('vector bounds');return Array.from({length:n/stride},(_,i)=>b.add(i*stride));};
 const atoms=p=>{const out=[];const ps=vector(p.add(8),8,1024);let i=0;for(const t of vector(p.add(0x20),4,128)){const type=t.readU8(),count=t.add(2).readU16();if(i+count>ps.length)throw Error('atom bounds');for(let j=0;j<count;j++){const a=ps[i++].readPointer();out.push({type,enabled:a.add(10).readU8(),start:a.add(12).readFloat(),duration:a.add(16).readFloat(),animation:type===0?a.add(0x30).readU32():null});}}return out;};
 const guards=[[0x3718c10,'488954241048894c2408'],[0x29fdd10,'488974241841564883ec']];
 for(const [va,hex]of guards){const bytes=Array.from(new Uint8Array(at(va).readByteArray(hex.length/2))).map(x=>x.toString(16).padStart(2,'0')).join('');if(bytes!==hex)throw Error('native signature mismatch '+va.toString(16));}
 Interceptor.attach(at(0x3718c10),{
  onEnter(a){this.previous=active;this.watch=false;try{const d=a[1],skill=d.add(0x88).readU32();if(!skills.has(skill))return;this.watch=true;active={skill,flow:d.add(0x90).readU16(),serial:d.add(0xb0).readU64().toString(),actor:d.add(0x18).readU64().toString()};serials.set(active.serial,active);emit('phase',{...active,behavior:d.add(0x94).readU32(),routine:a[0].add(0x217).readU16(),cooperator:d.add(0x20).readU64().toString(),flags:d.add(0x78).readU32()});}catch(e){emit('error',{where:'phase',error:String(e)});}},
  onLeave(){active=this.previous;}
 });
 Interceptor.attach(at(0x3710f80),{onEnter(a){try{
  const key=a[1].toString(10),scope=serials.get(key);if(!scope)return;
  const m=a[0],b=m.add(0x28).readPointer(),count=m.add(0x30).readU32();if(count<1||count>100000)throw Error('manager bounds');
  let node=b.add(Number(BigInt(key)%BigInt(count))*8).readPointer(),p=null;
  for(let i=0;i<64&&!node.isNull();i++,node=node.add(16).readPointer())if(node.readU64().toString()===key){p=node.add(8).readPointer();break;}
  if(p===null||p.isNull())return;
  emit('activation',{...scope,index:p.add(0x138).readU32(),flags:p.add(0x140).readU32(),role:p.add(0x7c).readU32(),elements:vector(p.add(0xe0),24,64).map(e=>({usage:e.readU32(),start:e.add(4).readFloat(),duration:e.add(8).readFloat(),atoms:e.add(16).readPointer().isNull()?[]:atoms(e.add(16).readPointer())}))});
 }catch(e){emit('error',{where:'activation',error:String(e)});}}});
 Interceptor.attach(at(0x29fb280),{
  onEnter(a){this.scope=active;this.p=a[0];this.resource=a[3];},
  onLeave(){if(this.scope)try{emit('animation_construct',{...this.scope,animation:this.resource.add(0x30).readU32(),actor:this.p.add(8).readU64().toString(),serial:this.p.add(16).readU64().toString()});}catch(e){emit('error',{where:'construct',error:String(e)});}}
 });
 Interceptor.attach(at(0x29fc1b0),{
  onEnter(a){this.p=a[0];this.scope=serials.get(this.p.add(16).readU64().toString());},
  onLeave(){if(this.scope)try{const p=this.p;emit('animation_start',{...this.scope,actor:p.add(8).readU64().toString(),baseAnimation:p.add(0xd8).readU32(),extraAnimation:p.add(0xdc).readU32(),handle:p.add(0x100).readPointer().toString(),mode:p.add(0x108).readU32(),duration:p.add(0x20).readFloat()});}catch(e){emit('error',{where:'start',error:String(e)});}}
 });
 Interceptor.attach(at(0x1a7d9b0),{
  onEnter(a){this.scope=null;try{const p=a[1],skill=p.add(8).readU32();if(skills.has(skill))this.scope={skill,flow:p.add(4).readU16(),flags:p.add(0x14).readU32()};}catch(e){emit('error',{where:'preplay',error:String(e)});}},
  onLeave(value){if(this.scope)emit('preplay_gate',{...this.scope,skipped:(value.toInt32()&255)!==0});}
 });
 emit('ready',{skills:[...skills],readOnly:true});
})();
