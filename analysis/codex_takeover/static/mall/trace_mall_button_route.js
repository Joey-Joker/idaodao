// Three read-only hooks on original menu dispatch -> delayed callback -> actor action.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
function sso(p){const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t;return n>=0&&n<=1024?(n?(t&128?p.readPointer():p).readUtf8String(n):''):null;}
function arg1(v){const b=v.readPointer(),e=v.add(8).readPointer(),n=e.sub(b).toInt32()/24;if(!Number.isInteger(n)||n<1||n>32)return {count:n};let f=b.add(16).readPointer();if(f.isNull())f=b.readPointer();if(f.isNull())return {count:n,value:null};const flags=f.add(24).readU32(),p=f.add(32).readPointer();return {count:n,flags,value:(flags&64?p.readPointer():p).readUtf8String(128).split('\0')[0]};}
let menu=0,cb=0,action=0;
Interceptor.attach(at(0x2489ab0),{onEnter(a){if(++menu<=30)send({kind:'mall_menu_route',panel:String(a[0]),head:safe(()=>a[1].readUtf8String()),expectedHead:safe(()=>sso(a[0].add(0x28))),arg:safe(()=>arg1(a[2])),caller:String(this.returnAddress)});}});
Interceptor.attach(at(0x24e8950),{onEnter(){this.yes=++cb<=20;if(this.yes)send({kind:'mall_delayed_callback',caller:String(this.returnAddress)});}});
Interceptor.attach(at(0x3678a80),{onEnter(a){this.yes=this.returnAddress.equals(at(0x24e8a36))&&++action<=20;if(this.yes){this.actor=a[0];send({kind:'mall_actor_action_submit',actor:String(a[0]),type:a[2].toInt32(),payload:String(a[1]),payloadWords:safe(()=>Array.from({length:16},(_,i)=>a[1].add(i*4).readU32()))});}},onLeave(r){if(this.yes)send({kind:'mall_actor_action_return',result:String(r)});}});
send({kind:'mall_button_route_trace_ready'});
})();
