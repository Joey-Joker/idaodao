// Passive, bounded observation of native Buff161 and BuffBehavior activation.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 let count=0,active=null;
 const managers=new Map(),ticks=new Map(),eventCounts=new Map();
 const emit=(kind,fields)=>{const key=kind+':'+fields.behavior,n=(eventCounts.get(key)||0)+1;eventCounts.set(key,n);if(n<=5&&count++<250)send({kind,timeMs:Date.now(),...fields});};
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
 const watched=new Set([180001,181070]);
 for(const [va,bytes]of [[0x2f8f340,'48896c2420564156'],[0x19fecf0,'44884c2420555657'],[0x29fe3a0,'488bc455535657'],[0x1a03d80,'48895c2408574883ec30']]){
  if(hex(at(va),bytes.length/2)!==bytes)throw Error('native guard '+va.toString(16));
 }
 Interceptor.attach(at(0x2f8f340),{
  onEnter(a){this.old=active;const buff=a[1].readU32();if(!watched.has(buff))return;active={buff,instance:a[1].add(12).readU32()};emit('buff_apply',{...active,record:hex(a[1],0xb0),component:String(a[0])});},
  onLeave(){active=this.old;}
 });
 Interceptor.attach(at(0x2f8f485),{onEnter(){if(active)try{const p=this.context.rcx;emit('actor_virtual',{...active,actor:String(p),vtable:String(p.readPointer()),callback:String(p.readPointer().add(0x408).readPointer()),manager:String(p.add(0x1470).readPointer())});}catch(e){emit('error',{error:String(e)});}}});
 Interceptor.attach(at(0x19fecf0),{
  onEnter(a){this.watch=active;this.old=active;const buff=a[1].add(4).readU32();if(this.watch||watched.has(buff)||a[2].toUInt32()===180001){this.watch=active||{buff};active=this.watch;managers.set(String(a[0]),this.watch);emit('behavior_add',{...this.watch,manager:String(a[0]),descriptor:hex(a[1],12),override:a[2].toUInt32(),restore:a[3].toUInt32()&255});}},
  onLeave(){active=this.old;}
 });
 Interceptor.attach(at(0x48c59c0),{
  onEnter(a){this.watch=active;this.sex=a[1].toInt32();this.size=a[2].toInt32();},
  onLeave(v){if(this.watch)emit('case_lookup',{...this.watch,sex:this.sex,size:this.size,result:String(v)});}
 });
 Interceptor.attach(at(0x29fe3a0),{onEnter(a){try{const p=a[0],name=p.add(0x80).readPointer().readUtf8String(96).split('\u0000')[0];if(name.toLowerCase().startsWith('zw'))emit('effect_start',{actor:p.add(8).readU64().toString(),serial:p.add(16).readU64().toString(),name});}catch(e){emit('error',{where:'effect',error:String(e)});}}});
 for(const [va,kind]of [[0x1a03d80,'membrane_start'],[0x1a03e10,'membrane_end'],[0x19f7750,'disappear_start'],[0x19f7790,'disappear_tick']])
  Interceptor.attach(at(va),{onEnter(a){const p=a[0],m=p.add(0x10).readPointer();emit(kind,{behavior:String(p),manager:String(m),actor:String(m.readPointer()),bytes:hex(p,0x50)});}});
 Interceptor.attach(at(0x1a03da2),{onEnter(){emit('membrane_render',{render:String(this.context.rax),behavior:String(this.context.rdi)});}});
 Interceptor.attach(at(0x2782e90),{onEnter(a){this.output=a[0];this.actor=a[1].toString();this.watch=a[1].shr(48).toUInt32()===0x1f;},onLeave(){if(this.watch){const b=this.output.readPointer(),e=this.output.add(8).readPointer();emit('material_targets',{actor:this.actor,objects:e.sub(b).toInt32()/8});}}});
 Interceptor.attach(at(0x15ffab0),{onEnter(a){emit('material_apply',{object:String(a[0]),parameters:hex(a[1],0x20)});}});
 Interceptor.attach(at(0x19fe710),{onEnter(a){const m=String(a[0]);if(managers.has(m)){const n=(ticks.get(m)||0)+1;ticks.set(m,n);if(n<5)emit('manager_tick',{manager:m,n,...managers.get(m),bytes:hex(a[0],0x60)});}}});
 setTimeout(()=>emit('tick_totals',{ticks:Object.fromEntries(ticks)}),7000);
 emit('ready',{readOnly:true});
})();
