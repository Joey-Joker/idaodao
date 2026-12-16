// Pure read-only, dynamic managers, bounded. No hooks, writes or native calls.
(() => {
try {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,world=base.add(0x6ae5058).readPointer();
 const lookup=(mgr,off,id)=>{const h=mgr.add(off),b=h.add(8).readPointer(),n=h.add(16).readU32();if(n<1||n>1000000)throw Error('hash bound');const seen=new Set();let total=0;for(let i=0;i<n;i++){let p=b.add(i*8).readPointer();for(let j=0;j<10000&&!p.isNull();j++){if(seen.has(String(p)))break;seen.add(String(p));if(++total>500000)throw Error('node bound');if(p.readU32()===id)return p.add(8).readPointer();p=p.add(16).readPointer();}}return null;};
 const vector=(a,stride,max)=>{const b=a.readPointer(),e=a.add(8).readPointer(),n=e.sub(b).toInt32();if(n<0||n>max*stride||n%stride)throw Error('vector bound '+a+' '+n);return Array.from({length:n/stride},(_,i)=>b.add(i*stride));};
 const d=lookup(world.add(0x190).readPointer(),0x90,16103001);
 if(!d||d.isNull())throw Error('missing skill');
 const id=d.add(0x1a0).readU32(),p=lookup(world.add(0x1a0).readPointer(),0x98,id);
 const out={kind:'taibai_dash_snapshot',skill:16103001,definition:String(d),direction:d.add(0xc8).readU32(),directionOffset:d.add(0xcc).readFloat(),behaviorID:id,behavior:String(p),events:[]};
 if(p&&!p.isNull())for(const el of vector(p.add(0x60),0x68,64)){
  for(const [group,off] of [['attacker',8],['defender',0x20],['puppet',0x38],['affected',0x50]]){
   for(const st of vector(el.add(off),0x60,64))for(const cs of vector(st.add(0x48),0x58,32)){
    const a=cs.add(8),ptrs=vector(a.add(8),8,1024),types=vector(a.add(0x20),4,128);let ix=0;
    for(const t of types){const type=t.readU8(),n=t.add(2).readU16();if(ix+n>ptrs.length)throw Error('compact bounds');for(let z=0;z<n;z++){
     const ev=ptrs[ix++].readPointer();if(out.events.length>=160)continue;
     const vt=ev.readPointer();out.events.push({group,usage:el.readU32(),strikeTime:st.readFloat(),strikeType:st.add(4).readU32(),caseType:cs.readU32(),type,pointer:String(ev),vtableVA:String(vt.sub(base).add(0x400000)),words:Array.from({length:16},(_,i)=>ev.add(i*4).readU32()),floats:Array.from({length:12},(_,i)=>ev.add(16+i*4).readFloat())});
    }}
   }
  }
 }
 send(out);
}catch(e){send({kind:'taibai_dash_snapshot',error:String(e)});}
})();
