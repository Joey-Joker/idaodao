// Three scoped read-only hooks for the existing UI open path.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return String(e);}};
let opened=0,lookups=0;
for(const [name,va] of [['OpenShoppingMall',0x2884fa0],['QuickOpenMall',0x256d6a0]])Interceptor.attach(at(va),{onEnter(a){if(++opened<=20)send({kind:'mall_ui_open_enter',name,manager:safe(()=>String(at(0x67f0dd8).readPointer())),typeInfo:String(at(0x690a0a0)),caller:String(this.returnAddress)});}});
Interceptor.attach(at(0x331ace0),{onEnter(a){this.yes=a[1].equals(at(0x690a0a0))&&++lookups<=30;this.manager=a[0];},onLeave(r){if(this.yes)send({kind:'mall_ui_lookup_return',manager:String(this.manager),movie:String(r),vtable:r.isNull()?null:safe(()=>String(r.readPointer())),showFn:r.isNull()?null:safe(()=>String(r.readPointer().add(0x168).readPointer()))});}});
send({kind:'mall_ui_trace_ready'});
})();
