// Bounded passive observation. No native calls, resource edits or packet injection.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
 const text=p=>{if(p.isNull())return null;for(let n=0;n<256;n++)if(p.add(n).readU8()===0)return p.readUtf8String(n);throw Error('string bound');};
 const counts=new Map(),effects=new Map();let total=0,activeEffect=null;
 const emit=(kind,row)=>{const key=kind+':'+(row.actor||'')+':'+(row.name||''),n=(counts.get(key)||0)+1;counts.set(key,n);if(n<=20&&total++<1200)send({kind,timeMs:Date.now(),...row});};
 const sample=p=>{
  const row={actor:p.add(0x508).readU64().toString(),pointer:String(p),vtableVA:String(p.readPointer().sub(base).add(0x400000)),displayFlags:p.add(0x5d4).readU32(),displayCount:p.add(0x5d8).readS32(),hidden:p.add(0xc8c).readU8()};
  let v=p.add(0x580).readPointer();if(v.isNull())v=p.add(0x578).readPointer();
  row.view=String(v);
  if(!v.isNull()){const physics=v.add(0x100).readPointer();row.physics=String(physics);if(!physics.isNull())row.xyz=[0,4,8].map(n=>physics.add(0x9c+n).readFloat());}
  const owner=at(0x6ee5058).readPointer().add(0x130).readPointer();
  if(!owner.isNull()){let ov=owner.add(0x580).readPointer();if(ov.isNull())ov=owner.add(0x578).readPointer();if(!ov.isNull()){const op=ov.add(0x100).readPointer();if(!op.isNull())row.ownerXYZ=[0,4,8].map(n=>op.add(0x9c+n).readFloat());}}
  return row;
 };
 for(const [va,bytes]of [[0x19f3f30,'488bc45556574154'],[0x2f8f340,'48896c2420564156'],[0x265d780,'48895c240848896c2410488974241857']])if(hex(at(va),bytes.length/2)!==bytes)throw Error('signature '+va.toString(16));
 Interceptor.attach(at(0x265d780),{onEnter(a){this.watch=a[0].shr(48).toUInt32()===0x1f;},onLeave(p){if(this.watch&&!p.isNull())try{emit('puppet_lookup',sample(p));}catch(e){emit('read_error',{where:'puppet_lookup',error:String(e)});}}});
 Interceptor.attach(at(0x2f8f340),{onEnter(a){const buff=a[1].readU32();if(buff>=180000&&buff<182000)emit('buff_apply',{buff,record:hex(a[1],0xb0)});}});
 Interceptor.attach(at(0x19f3f30),{
  onEnter(a){this.p=a[0];try{const resource=this.p.add(0x38).readPointer(),name=text(resource.add(0x38).readPointer());
   if(!name||!(/zw_|bhsl_zw/i.test(name)))return;
   const actor=this.p.add(0x10).readPointer().readPointer();this.row={name,behavior:String(this.p),...sample(actor),passed:false};effects.set(String(this.p),this.row);this.previous=activeEffect;activeEffect=this.row;emit('buff_effect_start',this.row);
  }catch(e){emit('read_error',{where:'buff_effect_start',error:String(e)});}},
  onLeave(){if(!this.row)return;try{const b=this.p.add(0x48).readPointer(),e=this.p.add(0x50).readPointer(),n=e.sub(b).toInt32()/8;if(n<0||n>256)throw Error('effect handle bounds');emit('buff_effect_result',{...this.row,mainHandle:String(this.p.add(0x40).readPointer()),handles:n});}catch(e){emit('read_error',{where:'buff_effect_result',error:String(e)});}effects.delete(String(this.p));activeEffect=this.previous;}
 });
 Interceptor.attach(at(0x19f3f96),{onEnter(){const r=effects.get(String(this.context.rsi));if(r)r.render=String(this.context.rax);}});
 Interceptor.attach(at(0x19f4102),{onEnter(){const r=effects.get(String(this.context.rsi));if(r)r.passed=true;}});
 Interceptor.attach(at(0x19f48a1),{onEnter(){const r=effects.get(String(this.context.rsi));if(r)emit('effect_factory_result',{...r,result:String(this.context.rax)});}});
 Interceptor.attach(at(0x1403b20),{onEnter(a){if(activeEffect)emit('effect_visibility',{...activeEffect,handle:String(a[0]),visible:a[1].toUInt32()&255});}});
 Interceptor.attach(at(0x1a95360),{onEnter(a){this.watch=null;try{const id=a[0].add(0x508).readU64();if(id.shr(48).toNumber()===0x1f)this.watch={...sample(a[0]),ignoreHide:a[1].toUInt32()&255};}catch(e){emit('read_error',{where:'visibility',error:String(e)});}},onLeave(v){if(this.watch)emit('actor_visible',{...this.watch,result:v.toUInt32()&255});}});
 for(const [va,kind]of [[0x1a03d80,'membrane_start'],[0x1a03e10,'membrane_end'],[0x19f7750,'disappear_start']])Interceptor.attach(at(va),{onEnter(a){try{const p=a[0],actor=p.add(0x10).readPointer().readPointer();emit(kind,{behavior:String(p),...sample(actor),bytes:hex(p,0x50)});}catch(e){emit('read_error',{where:kind,error:String(e)});}}});
 emit('effects_ready',{readOnly:true});
})();
