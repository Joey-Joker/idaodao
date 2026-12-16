// Bounded read-only cast pipeline diagnostics; no process calls or writes.
{
const cb=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const ca=v=>cb.add(v-0x400000);let castDepth=0,castCount=0;
Interceptor.attach(ca(0x3717d40),{onEnter(a){this.active=castCount++<12;if(!this.active)return;castDepth++;
 try{const p=a[0];send({kind:'cast_broadcast_native',skill:p.readU32(),caster:String(p.add(4).readU64()),targets:p.add(20).readU8(),flow:p.add(0x215).readU16(),routine:p.add(0x217).readU16(),events:p.add(0x219).readU8()});}catch(e){send({kind:'cast_observer_error',error:String(e)});}
},onLeave(){if(this.active)castDepth--;}});
Interceptor.attach(ca(0x3718c10),{onEnter(a){if(!castDepth)return;try{const p=a[1];send({kind:'cast_behavior_descriptor',caster:String(p.add(0x18).readU64()),other:String(p.add(0x20).readU64()),flags:p.add(0x78).readU32(),skill:p.add(0x88).readU32(),flow:p.add(0x90).readU16(),behaviorId:p.add(0x94).readU32(),behaviorExtra:p.add(0x98).readU32()});}catch(e){}}});
for(const [v,name] of [[0x49f14d0,'behavior_resource_lookup'],[0x3716a50,'actor_behavior_lookup'],[0x370fae0,'existing_behavior_lookup'],[0x370fa00,'create_behavior_lookup']]){
 Interceptor.attach(ca(v),{onEnter(a){this.active=castDepth>0;if(this.active){this.arg=String(a[0]);this.id=a[1].toUInt32();}},onLeave(r){if(this.active)send({kind:'cast_pipeline_result',name,actorOrManager:this.arg,id:this.id,result:String(r)});}});
}
Interceptor.attach(ca(0x370c430),{onEnter(a){if(castDepth)send({kind:'cast_behavior_element_flags',flags:a[1].toUInt32()});}});
let prelogs=0;
Interceptor.attach(ca(0x708910),{onEnter(a){try{
 const rv=this.returnAddress.sub(cb).add(0x400000).toUInt32();
 if(prelogs>=100||rv<0x1a70000||rv>=0x1aa0000)return;
 const format=a[3].readCString().slice(0,180);if(!/request|skill|cast|target/i.test(format))return;
 const values=[];for(let i=4;i<9;i++)values.push(String(a[i]));
 prelogs++;send({kind:'skill_precast_log',returnVA:'0x'+rv.toString(16),format,values});
 }catch(e){}}});
send({kind:'skill_cast_observers_ready'});
}
