// Two bounded read-only hooks: resolve AvatarConfig names, then form mesh descriptor.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
const safe=f=>{try{return f();}catch(e){return String(e);}};
const emit=x=>send(Object.assign({timeMs:Date.now()},x));
const str=p=>safe(()=>p.isNull()?'':(p.readCString(256).match(/^[\x20-\x7e]*/)||[''])[0]);
const intern=(p,o)=>safe(()=>({pointer:String(p.add(o).readPointer()),text:str(p.add(o).readPointer())}));
const row=p=>safe(()=>({pointer:String(p),id:p.readU32(),name:intern(p,8),part:intern(p,0x18),kind:intern(p,0x20),fields:Object.fromEntries([0x28,0x30,0x38,0x40].map(o=>[o.toString(16),intern(p,o)]))}));
function sso(p){return safe(()=>{const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag,q=tag&128?p.readPointer():p;return n>=0&&n<=2048?q.readUtf8String(n):'invalid length '+n;});}
let resolved=0,mesh=0;
Interceptor.attach(at(0x188d780),{onEnter(a){this.yes=String(this.returnAddress)===String(at(0x188dcbf))&&++resolved<=4;this.out=a[2];},onLeave(r){if(!this.yes)return;emit({kind:'weapon_resolved_avatar_configs',result:r.toInt32()&255,rows:safe(()=>{const b=this.out.add(8).readPointer(),e=this.out.add(16).readPointer(),n=e.sub(b).toInt32()/8;return n>=0&&n<=100?Array.from({length:n},(_,i)=>row(b.add(i*8).readPointer())):'invalid count '+n;})});}});
Interceptor.attach(at(0x1886910),{onEnter(a){this.config=row(a[1]);const name=this.config&&this.config.name&&this.config.name.text,part=this.config&&this.config.part&&this.config.part.text;const kind=this.config&&this.config.kind&&this.config.kind.text;this.yes=(typeof kind==='string'&&kind.startsWith('Weapon_'))&&++mesh<=12;this.out=a[5];if(this.yes)emit({kind:'weapon_mesh_descriptor_enter',actor:String(a[0]),config:this.config,binding:{id:safe(()=>a[3].readU32()),target:intern(a[3],8),asset:intern(a[3],16)},caller:String(this.returnAddress)});},onLeave(r){if(this.yes)emit({kind:'weapon_mesh_descriptor_return',result:r.toInt32()&255,configId:this.config.id,strings:safe(()=>Object.fromEntries([8,0x18,0x38,0x48].map(o=>[o.toString(16),sso(this.out.add(o))])))});}});
emit({kind:'weapon_mesh_resolve_ready'});
})();

