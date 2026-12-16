// Pure lookup of live message callback maps, matching 38E4140's hash layout.
// No hooks, native calls, UI actions, or writes.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
function lookup(manager,id){
const n=manager.add(0x68).readU32(),b=manager.add(0x60).readPointer();
if(n<1||n>100000)return {id,error:'invalid_bucket_count',count:n};
const sentinel=b.add(n*8).readPointer();let p=b.add((id%n)*8).readPointer();const seen=new Set();
while(!p.isNull()&&!p.equals(sentinel)&&!seen.has(String(p))&&seen.size<1000){seen.add(String(p));if(p.readS32()===id){const callback=p.add(8).readPointer();return {id,entry:String(p),callback:String(callback),original_va:String(callback.sub(base).add(0x400000)),count:n};}p=p.add(0x10).readPointer();}
return {id,callback:null,count:n};
}
try{const host=at(0x67efa28).readPointer(),rows=[];for(const offset of [0x50,0x168]){const manager=host.add(offset);rows.push({offset,manager:String(manager),handlers:[0x48b,0x48c,0x48d,0xd47].map(id=>safe(()=>lookup(manager,id)))});}send({kind:'fashion_handler_maps',host:String(host),maps:rows});}
catch(e){send({kind:'fashion_handler_maps_failed',error:String(e)});}
})();
