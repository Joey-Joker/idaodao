// Bounded observation only: never changes arguments, returns, or game memory.
const fb=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const fp=va=>fb.add(va-0x400000);
const hx=p=>{try{return Array.from(new Uint8Array(p.readByteArray(80))).map(x=>x.toString(16).padStart(2,'0')).join('');}catch(e){return String(e);}};
for(const [va,name] of [[0x1d1c740,'learn_all'],[0x2cba5a0,'learn_skill'],[0x1d42d00,'item_update'],[0x1d40c80,'item_bag_apply'],[0x2476120,'normal_item_ctor']]){
 let n=0;
 Interceptor.attach(fp(va),{onEnter(a){this.log=++n<=20;if(this.log)send({kind:'feature_handler',name,rcx:String(a[0]),rdx:String(a[1]),r8:String(a[2]),head:hx(a[0])});},onLeave(r){if(this.log)send({kind:'feature_return',name,result:String(r)});}});
}
send({kind:'feature_observers_ready'});
