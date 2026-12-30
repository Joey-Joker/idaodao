// Two read-only hooks to verify native battle state -> graphics posture.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return String(e);}},emit=x=>send(Object.assign({timeMs:Date.now()},x));let bc=0,pc=0;
function worldUnit(){return at(0x6ee5058).readPointer().add(0x130).readPointer();}
function state(u){return {unit:String(u),battle:safe(()=>u.add(0xeb0).readS32()),actor:safe(()=>String(u.add(0x578).readPointer())),posture:safe(()=>u.add(0x578).readPointer().add(0x161c).readU32()),specialFlags:safe(()=>Array.from(new Uint8Array(u.add(0x32b7).readByteArray(4))))};}
Interceptor.attach(at(0x1a65690),{onEnter(a){this.yes=a[0].equals(worldUnit())&&++bc<=12;this.u=a[0];if(this.yes)emit({kind:'weapon_battle_set_enter',state:state(this.u),newBattle:safe(()=>a[1].readS32()),force:a[2].toUInt32(),caller:String(this.returnAddress)});},onLeave(r){if(this.yes)emit({kind:'weapon_battle_set_return',state:state(this.u)});}});
Interceptor.attach(at(0x184c5a0),{onEnter(a){this.yes=safe(()=>a[0].equals(worldUnit().add(0x578).readPointer()))===true&&++pc<=20;this.a=a[0];if(this.yes)emit({kind:'weapon_posture_set_enter',actor:String(a[0]),oldPosture:a[0].add(0x161c).readU32(),newPosture:a[1].toUInt32(),force:a[2].toUInt32(),caller:String(this.returnAddress)});},onLeave(r){if(this.yes)emit({kind:'weapon_posture_set_return',actor:String(this.a),posture:this.a.add(0x161c).readU32()});}});
emit({kind:'weapon_battle_posture_ready',state:safe(()=>state(worldUnit()))});
})();
