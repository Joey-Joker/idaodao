// Read-only bounded native -> Scaleform boundary diagnostics. No native calls/writes.
{
const rb=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const ra=v=>rb.add(v-0x400000), counts={};
const gf=p=>{try{let v=p.add(16).readPointer();if(v.isNull())v=p.readPointer();return {wrapper:String(p),value:String(v),type:v.isNull()?null:v.add(0x18).readU32()};}catch(e){return {error:String(e)};}};
Interceptor.attach(ra(0x191d980),{onEnter(a){
 try{const p=a[0],id=p.add(0x70).readU32();if(![15301001,15303001,15304001,15306001].includes(id))return;
 const c=counts[id]||0;if(c>=3)return;counts[id]=c+1;this.p=p;this.id=id;
 const vt=p.readPointer(),targets={};for(const o of [0x138,0x178,0x1b8,0x1d0])targets[o]=String(vt.add(o).readPointer().sub(rb).add(0x400000));
 send({kind:'skill_render_tick',id,slot:String(p),dirty:p.add(0x74).readU8(),init:p.add(0x68).readU8(),gfx:gf(p.add(0x20)),vtable:String(vt),targets});
 }catch(e){send({kind:'skill_render_error',error:String(e)});}
},onLeave(){if(this.p)send({kind:'skill_render_tick_done',id:this.id,dirty:this.p.add(0x74).readU8(),gfx:gf(this.p.add(0x20))});}});
let calls=0;
Interceptor.attach(ra(0x18a29e0),{onEnter(a){try{
 const name=a[1].readCString(100);if(calls>=100||!/(Slot|slot|Bag|bag|Icon|icon|Skill|skill|BarText)/.test(name))return;
 calls++;this.name=name;send({kind:'skill_gfx_invoke',name,gfx:gf(a[0])});
 }catch(e){}},onLeave(r){if(this.name)send({kind:'skill_gfx_invoke_result',name:this.name,resultAL:r.toUInt32()&255});}});
send({kind:'skill_render_observers_ready'});
}
