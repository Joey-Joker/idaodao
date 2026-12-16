// Two bounded read-only hooks: actual commit gates and descriptor comparison.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return String(e);}},emit=x=>send(Object.assign({timeMs:Date.now()},x));
function sso(p){return safe(()=>{const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t,q=t&128?p.readPointer():p;return n>=0&&n<=2048?q.readUtf8String(n):'invalid '+n;});}
function vec(p){return safe(()=>{const b=p.readPointer(),e=p.add(8).readPointer(),n=e.sub(b).toInt32()/0xf8;return n>=0&&n<=32&&Number.isInteger(n)?Array.from({length:n},(_,i)=>{const q=b.add(i*0xf8);return {skel:sso(q.add(8)),mesh:sso(q.add(0x18)),bind:safe(()=>q.add(0x98).readPointer().readCString())};}):{count:n};});}
function rawvec(p,stride){return safe(()=>{const b=p.readPointer(),e=p.add(8).readPointer(),n=e.sub(b).toInt32()/stride;return {begin:String(b),end:String(e),count:n,items:n>=0&&n<=64&&Number.isInteger(n)?Array.from({length:n},(_,i)=>safe(()=>{const q=b.add(i*stride).readPointer();return {pointer:String(q),vtable:String(q.readPointer()),binding:safe(()=>q.add(0x210).readPointer().readCString())};})):[]};});}
function state(p){return {pointer:String(p),flag1ac8:safe(()=>p.add(0x1ac8).readU8()),flag17d9:safe(()=>p.add(0x17d9).readU8()),flag9c0:safe(()=>p.add(0x9c0).readU8()),staged:vec(p.add(0x410)),active:vec(p.add(0x960)),childrenD0:rawvec(p.add(0xd0),16),children19f0:rawvec(p.add(0x19f0),8),map1d88:safe(()=>Array.from({length:5},(_,i)=>String(p.add(0x1d88+i*8).readPointer())))};}
let commits=0,compares=0;
Interceptor.attach(at(0x188a670),{onEnter(a){this.yes=++commits<=12;this.p=a[0];if(this.yes)emit({kind:'weapon_commit_gate_enter',actor:state(this.p),force:a[1].toUInt32(),caller:String(this.returnAddress)});},onLeave(r){if(this.yes)emit({kind:'weapon_commit_gate_return',result:r.toUInt32()&255,actor:state(this.p)});}});
Interceptor.attach(at(0x183b950),{onEnter(a){this.yes=this.returnAddress.equals(at(0x188a736))&&++compares<=12;if(this.yes)emit({kind:'weapon_compare_enter',oldEffects:vec(a[0].add(0x18)),newEffects:vec(a[1].add(0x18)),flags:safe(()=>[a[0].add(0x79).readU8(),a[1].add(0x79).readU8()])});},onLeave(r){if(this.yes)emit({kind:'weapon_compare_return',equal:r.toUInt32()&255});}});
emit({kind:'weapon_commit_gate_ready'});
})();
