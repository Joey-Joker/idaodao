// Bounded animation construction diagnostics. No native calls or memory writes.
// Parent owns observer lifetime; at most12 Wudu phase builds and32 starts.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=v=>base.add(v-0x400000);let phases=0,animations=0,until=0,defaults=0,finishing=false;
const recent=[];
const constructions=[];
Interceptor.attach(at(0x3718c10),{
 onEnter(a){this.active=false;try{
  const packet=a[0],desc=a[1];if(desc.add(0x88).readU32()!==17105001||phases>=12)return;
  this.active=true;this.desc=desc;until=Date.now()+3000;phases++;
  this.isDefault=(packet.add(0x217).readU16()&0x100)!==0;
  let avatarNetwork=null;
  try{const unit=at(0x6ee5058).readPointer().add(0x130).readPointer();avatarNetwork=readNativeAvatarNetwork(unit.add(0x578).readPointer());}catch(e){avatarNetwork={error:String(e)};}
  send({kind:'wudu_animation_phase_enter',timeMs:Date.now(),flow:desc.add(0x90).readU16(),
   avatarNetwork,preplayAnimations:recent.filter(r=>Date.now()-r.timeMs<=1000),
   preplayConstructions:constructions.filter(r=>Date.now()-r.timeMs<=1000),
   routine:packet.add(0x217).readU16(),flags:desc.add(0x78).readU32(),
   behavior:desc.add(0x94).readU32(),caster:String(desc.add(0x18).readU64()),serial:String(desc.add(0xb0).readU64()),duration:desc.add(0xa4).readFloat()});
 }catch(e){send({kind:'wudu_animation_probe_error',where:'phase',error:String(e)});}},
 onLeave(){if(this.active){send({kind:'wudu_animation_phase_leave',timeMs:Date.now()});
  if(this.isDefault&&++defaults>=2&&!finishing){finishing=true;setTimeout(()=>send({kind:'wudu_animation_probe_done',phases,animations}),3000);}
 }}
});
Interceptor.attach(at(0x29fb280),{
 onEnter(a){this.active=false;try{
  const animation=a[3].add(0x30).readU32();if(animation!==7164)return;
  this.active=true;this.p=a[0];this.entry={timeMs:Date.now(),animation,resource:String(a[3])};
  constructions.push(this.entry);if(constructions.length>32)constructions.shift();
 }catch(e){send({kind:'wudu_animation_probe_error',where:'constructor',error:String(e)});}},
 onLeave(){if(this.active)try{this.entry.object=String(this.p);this.entry.actor=String(this.p.add(8).readU64());this.entry.serial=String(this.p.add(0x10).readU64());send({kind:'wudu_animation_construct',...this.entry});}catch(e){}}
});
let activations=0;
Interceptor.attach(at(0x3710f80),{
 onEnter(a){try{
  if(Date.now()>until||activations>=24)return;
  const manager=a[0],key=a[1],buckets=manager.add(0x28).readPointer(),count=manager.add(0x30).readU32();
  if(count<1||count>100000)return;
  let node=buckets.add(Number(BigInt(key.toString())%BigInt(count))*8).readPointer(),p=null;
  for(let i=0;i<64&&!node.isNull();i++,node=node.add(0x10).readPointer())if(node.readU64().toString()===key.toString(10)){p=node.add(8).readPointer();break;}
  if(p===null||p.isNull())return;
  const begin=p.add(0xe0).readPointer(),end=p.add(0xe8).readPointer(),size=end.sub(begin).toInt32();
  if(size<0||size>24*64||size%24)return;
  const index=p.add(0x138).readU32(),elements=[];
  for(let i=0;i<size/24;i++){const el=begin.add(i*24),atom=el.add(0x10).readPointer(),anims=[];
   if(!atom.isNull()){
    const pb=atom.add(8).readPointer(),pe=atom.add(16).readPointer(),tb=atom.add(0x20).readPointer(),te=atom.add(0x28).readPointer();
    const pn=pe.sub(pb).toInt32()/8,tn=te.sub(tb).toInt32()/4;
    if(pn>=0&&pn<=1024&&tn>=0&&tn<=128){let ix=0;for(let t=0;t<tn;t++){const row=tb.add(t*4),type=row.readU8(),n=row.add(2).readU16();if(ix+n>pn)break;for(let j=0;j<n;j++,ix++)if(type===0){const resource=pb.add(ix*8).readPointer();anims.push(resource.add(0x30).readU32());}}}
   }
   elements.push({usage:el.readU32(),start:el.add(4).readFloat(),duration:el.add(8).readFloat(),compactAtom:String(atom),animations:anims});}
  activations++;send({kind:'wudu_animation_activation',timeMs:Date.now(),serial:key.toString(10),manager:String(manager),behavior:String(p),manager90:manager.add(0x90).readU8(),flags:p.add(0x140).readU32(),index,elements});
 }catch(e){send({kind:'wudu_animation_probe_error',where:'activation',error:String(e)});}}
});
const state=p=>({object:String(p),actor:String(p.add(8).readU64()),serial:String(p.add(0x10).readU64()),
 elapsed:p.add(0x1c).readFloat(),duration:p.add(0x20).readFloat(),remaining:p.add(0x28).readFloat(),
 baseAnimation:p.add(0xd8).readU32(),extraAnimation:p.add(0xdc).readU32(),
 animationHandle:String(p.add(0x100).readPointer()),mode:p.add(0x108).readU32()});
Interceptor.attach(at(0x29fc1b0),{
 onEnter(a){this.active=false;this.capture=false;
  try{this.p=a[0];this.capture=true;this.entry={timeMs:Date.now(),before:state(this.p)};
   recent.push(this.entry);if(recent.length>64)recent.shift();
   this.active=Date.now()<=until&&animations<32;
   if(this.active){animations++;send({kind:'wudu_animation_start_enter',timeMs:Date.now(),...this.entry.before});}}
  catch(e){send({kind:'wudu_animation_probe_error',where:'animationEnter',error:String(e)});}},
 onLeave(){if(!this.capture)return;try{this.entry.after=state(this.p);if(this.active)send({kind:'wudu_animation_start_leave',timeMs:Date.now(),...this.entry.after});}
  catch(e){send({kind:'wudu_animation_probe_error',where:'animationLeave',error:String(e)});}}
});
send({kind:'wudu_animation_probe_ready',hooks:[0x3718c10,0x29fb280,0x3710f80,0x29fc1b0],phaseCap:12,animationCap:32});
})();
