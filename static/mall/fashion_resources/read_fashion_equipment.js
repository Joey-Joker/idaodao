// Pure bounded reads of the five purchased original fashion equipment rows.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
function text(p){const q=p.readPointer();if(q.isNull())return '';const b=new Uint8Array(q.readByteArray(1024)),n=b.indexOf(0);if(n<0)return null;const s=n?q.readUtf8String(n):'';return s&&!/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd]/.test(s)?s:null;}
function vec(p){const b=p.readPointer(),e=p.add(8).readPointer(),n=e.sub(b).toInt32()/4;if(!Number.isInteger(n)||n<0||n>100)return null;return Array.from({length:n},(_,i)=>b.add(i*4).readS32());}
try {
 const ids=new Set([8109958,8109959,8109960,8109961,8109962]),world=at(0x6ee5058).readPointer(),table=world.add(0x298).readPointer(),b=table.add(0x78).readPointer(),e=table.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x6e8;
 if(!Number.isInteger(n)||n<0||n>100000)throw Error('table bounds '+n);
 for(let i=0;i<n;i++){
  const p=b.add(i*0x6e8),id=p.readU32();if(!ids.has(id))continue;
  const strings={},vectors={};
  for(let off=8;off<0x6e8;off+=8){const s=safe(()=>text(p.add(off)));if(s)strings['0x'+off.toString(16)]=s;}
  for(const off of [0x20,0x38,0x50,0x290,0x2a8,0x2d0])vectors['0x'+off.toString(16)]=safe(()=>vec(p.add(off)));
  send({kind:'fashion_equipment_resource',id,address:String(p),name:safe(()=>text(p.add(8))),minLevel:p.add(0x18).readS32(),maxLevel:p.add(0x1c).readS32(),martialArtDemand:safe(()=>vec(p.add(0x20))),sexDemand:safe(()=>vec(p.add(0x50))),jobDemand:safe(()=>vec(p.add(0x38))),positions:safe(()=>vec(p.add(0x2a8))),outsideAvatar:p.add(0x2c8).readU8(),durability:p.add(0x2ec).readS32(),strings,vectors,raw_words:Array.from({length:442},(_,j)=>p.add(j*4).readU32())});
 }
 send({kind:'fashion_equipment_resources_done',count:n});
}catch(e){send({kind:'fashion_equipment_resources_failed',error:String(e)});}
})();
