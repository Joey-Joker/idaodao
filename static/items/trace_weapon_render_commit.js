// At most two bounded read-only hooks; resolves actual render submission target.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const safe=f=>{try{return f();}catch(e){return String(e);}}, emit=x=>send(Object.assign({timeMs:Date.now()},x));
function sso(p){return safe(()=>{const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t,q=t&128?p.readPointer():p;return n>=0&&n<=2048?q.readUtf8String(n):'invalid '+n;});}
function descs(a,o){return safe(()=>{const b=a.add(o).readPointer(),e=a.add(o+8).readPointer(),n=e.sub(b).toInt32()/0xf8;return n>=0&&n<=100&&Number.isInteger(n)?Array.from({length:n},(_,i)=>{const p=b.add(i*0xf8);return {pointer:String(p),part:safe(()=>p.readPointer().readCString()),skel:sso(p.add(8)),mesh:sso(p.add(0x18)),bind:safe(()=>p.add(0x98).readPointer().readCString()),entity:safe(()=>p.add(0xe8).readU32())};}):{count:n};});}
function actor(p){return {pointer:String(p),vtable:String(p.readPointer()),fn470:String(p.readPointer().add(0x470).readPointer()),flag1ac8:safe(()=>p.add(0x1ac8).readU8()),flag17d9:safe(()=>p.add(0x17d9).readU8()),staged:descs(p,0x410),active:descs(p,0x960)};}
let commits=0,submits=0,hooked=false;
Interceptor.attach(at(0x188a670),{onEnter(a){this.yes=++commits<=4;this.actor=a[0];if(this.yes)emit({kind:'weapon_render_commit_enter',actor:actor(a[0]),force:a[1].toUInt32(),caller:String(this.returnAddress)});if(!hooked&&!a[0].isNull()){const target=a[0].readPointer().add(0x470).readPointer();if(Process.findModuleByAddress(target)){hooked=true;Interceptor.attach(target,{onEnter(b){this.yes=++submits<=8;this.actor=b[0];if(this.yes)emit({kind:'weapon_render_virtual470_enter',actor:actor(b[0]),target:String(target),arg1:String(b[1]),arg2:b[2].toUInt32(),caller:String(this.returnAddress)});},onLeave(r){if(this.yes)emit({kind:'weapon_render_virtual470_return',result:String(r)});}});}}},onLeave(r){if(this.yes)emit({kind:'weapon_render_commit_return',result:r.toUInt32()&255,actor:actor(this.actor)});}});
emit({kind:'weapon_render_commit_ready'});
})();
