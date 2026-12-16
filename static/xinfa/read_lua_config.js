'use strict';
// Passive bounded Lua5.1 object reads. No Lua/native calls or writes.
// Globals TValue L+78 is proven by377B730 (LUA_GLOBALSINDEX=-10002).
// Stock object layouts are validated by tags, counts, and parent pointers;
// output preserves raw bytes so the offline decoder can audit assumptions.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=va=>base.add(va-0x400000),hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n))).map(b=>b.toString(16).padStart(2,'0')).join('');
 function str(p){const len=p.add(16).readU64().toNumber();if(len<0||len>4096)throw Error('Lua string bounds '+len);return p.add(24).readUtf8String(len);}
 function val(p){
  const tag=p.add(8).readS32();if(tag===0)return {tag};if(tag===1)return {tag,value:p.readS32()!==0};
  if(tag===3)return {tag,value:p.readDouble()};
  if(tag===4)return {tag,value:str(p.readPointer())};
  return {tag,pointer:String(p.readPointer())};
 }
 function entries(t){
  if(t.add(8).readU8()!==5)throw Error('Lua table object tag');
  const log=t.add(11).readU8();if(log>20)throw Error('Lua table hash bounds '+log);
  const count=2**log;if(count>131072)throw Error('Lua table too large');
  const node=t.add(32).readPointer(),out=[];
  const narray=t.add(56).readS32();if(narray<0||narray>65536)throw Error('Lua array bounds '+narray);
  const array=t.add(24).readPointer();
  for(let i=0;i<narray;i++){const v=val(array.add(i*16));if(v.tag!==0)out.push({key:i+1,value:v});}
  for(let i=0;i<count;i++){
   const p=node.add(i*40),key=p.add(16);
   const kt=key.add(8).readS32();
   if(kt===4&&p.add(8).readS32()!==0)out.push({key:str(key.readPointer()),value:val(p)});
   else if(kt===3&&p.add(8).readS32()!==0)out.push({key:key.readDouble(),value:val(p)});
  }
  return out;
 }
 const owner=at(0x67f04e0).readPointer(),L=owner.add(24).readPointer(),globals=L.add(0x78);
 if(globals.add(8).readS32()!==5)throw Error('Lua globals TValue tag');
 let table=globals.readPointer();
 for(const key of ['Logic','GamePlay','XinfaConfig']){
  const found=entries(table).find(e=>e.key===key);if(!found||found.value.tag!==5)throw Error('Lua config path '+key);
  table=ptr(found.value.pointer);
 }
 const config=entries(table);send({kind:'xinfa_lua_config_entries',table:String(table),entries:config});
 for(const entry of config){
  if(entry.value.tag===5){try{send({kind:'xinfa_lua_config_table',name:entry.key,entries:entries(ptr(entry.value.pointer)).slice(0,512)});}catch(e){send({kind:'xinfa_lua_config_error',name:entry.key,error:String(e)});}}
 }
 function proto(p,depth){
  const sizek=p.add(76).readS32(),sizecode=p.add(80).readS32(),sizep=p.add(88).readS32();
  if(sizek<0||sizek>2048||sizecode<0||sizecode>8192||sizep<0||sizep>128)throw Error('Lua proto bounds');
  const k=p.add(16).readPointer(),code=p.add(24).readPointer();
  const result={pointer:String(p),raw:hex(p,120),constants:[],instructions:[]};
  for(let i=0;i<sizek;i++)result.constants.push(val(k.add(i*16)));
  for(let i=0;i<sizecode;i++)result.instructions.push(code.add(i*4).readU32());
  if(depth<1){const children=p.add(32).readPointer();result.children=[];for(let i=0;i<sizep;i++)result.children.push(proto(children.add(i*8).readPointer(),depth+1));}
  return result;
 }
 for(const entry of config){
  if(entry.value.tag!==6)continue;
  try{
   const closure=ptr(entry.value.pointer),isC=closure.add(10).readU8();
   const result={kind:'xinfa_lua_config_function',name:entry.key,is_c:isC,closure_raw:hex(closure,48)};
   if(isC===0){
    result.proto=proto(closure.add(32).readPointer(),0);
    const nup=closure.add(11).readU8();if(nup>64)throw Error('Lua closure upvalue bounds');
    result.upvalues=[];
    for(let i=0;i<nup;i++){
     const up=closure.add(40+i*8).readPointer(),v=val(up.add(16).readPointer());
     const item={index:i,value:v};
     if(v.tag===5){try{item.entries=entries(ptr(v.pointer)).slice(0,512);}catch(e){item.error=String(e);}}
     result.upvalues.push(item);
    }
   }
   send(result);
  }catch(e){send({kind:'xinfa_lua_config_error',name:entry.key,error:String(e)});}
 }
})();
