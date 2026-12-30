// Pure read snapshot of the UI manager's original panel registrations.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return {error:String(e)};}};
function sso(p){const tag=p.add(15).readU8(),heap=!!(tag&128),n=heap?p.add(8).readU32():15-tag;if(n<0||n>4096)return {length:n,error:'invalid length'};return n?(heap?p.readPointer():p).readUtf8String(n):'';}
try {
 const manager=at(0x67f0dd8).readPointer(),type=at(0x690a0a0);
 if(manager.isNull())throw Error('UI manager null');
 const begin=manager.add(0xe8).readPointer(),end=manager.add(0xf0).readPointer(),bytes=end.sub(begin).toInt32(),count=bytes/0x68;
 if(count<0||count>10000||count!==Math.floor(count))throw Error('invalid registry count '+count);
 const rows=[];let target=null;
 for(let i=0;i<count;i++){
  const p=begin.add(i*0x68),t=p.readPointer(),row={index:i,address:String(p),type_info:String(t),name:t.isNull()?null:safe(()=>t.add(0x110).readPointer().readUtf8String()),path:safe(()=>sso(p.add(8))),raw_words:Array.from({length:26},(_,j)=>p.add(j*4).readU32())};
  rows.push(row);if(t.equals(type))target=row;
 }
 send({kind:'mall_ui_registry_snapshot',manager:String(manager),begin:String(begin),end:String(end),count,shop_type:String(type),shop_type_name:safe(()=>type.add(0x110).readPointer().readUtf8String()),shop_factory:safe(()=>String(type.add(0x128).readPointer())),shop_entry:target,rows});
}catch(e){send({kind:'mall_ui_registry_failed',error:String(e)});}
})();
