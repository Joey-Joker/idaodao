// Bounded passive reads only: actual channel display vector and original Lua config.
(() => {
 const b=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>b.add(va-0x400000);
 function sso(p){const t=p.add(15).readU8();return t&128?p.readPointer().readUtf8String(p.add(8).readU32()):p.readUtf8String(15-t);}
 const ac=at(0x6ef0dc0),v=ac.add(0x1e420).readPointer(),ve=ac.add(0x1e428).readPointer(),count=ve.sub(v).toInt32()/8;
 if(!Number.isInteger(count)||count<0||count>256)throw Error('display vector bound');
 const pairs=[];for(let i=0;i<count;i++)pairs.push({group:v.add(i*8).readS32(),channel:v.add(i*8+4).readS32()});
 const model=at(0x67f0c28).readPointer(),ms=model.add(8).readPointer(),me=model.add(16).readPointer(),namesCount=me.sub(ms).toInt32()/24,names=[];
 if(!Number.isInteger(namesCount)||namesCount<0||namesCount>256)throw Error('names bound');
 for(let i=0;i<namesCount;i++)names.push({group:ms.add(i*24).readS32(),name:sso(ms.add(i*24+8))});
 send({kind:'jingmai_ui_display_vector',pairs,names,max_group:ac.add(0x1e500).readS32(),current_group:ac.add(0x1e53c).readS32()});
 function str(p){const n=p.add(16).readU64().toNumber();if(n<0||n>4096)throw Error('lua string bound');return p.add(24).readUtf8String(n);}
 function val(p){const tag=p.add(8).readS32();if(tag===0)return {tag};if(tag===1)return {tag,value:p.readS32()!==0};if(tag===3)return {tag,value:p.readDouble()};if(tag===4)return {tag,value:str(p.readPointer())};return {tag,pointer:String(p.readPointer())};}
 function entries(t){if(t.add(8).readU8()!==5)throw Error('lua table tag');const log=t.add(11).readU8(),na=t.add(56).readS32();if(log>16||na<0||na>4096)throw Error('lua table bound');const node=t.add(32).readPointer(),array=t.add(24).readPointer(),out=[];
  for(let i=0;i<na;i++){const x=val(array.add(i*16));if(x.tag)out.push({key:i+1,value:x});}
  for(let i=0;i<2**log;i++){const p=node.add(i*40),k=p.add(16),kt=k.add(8).readS32();if(p.add(8).readS32()&&(kt===3||kt===4))out.push({key:kt===4?str(k.readPointer()):k.readDouble(),value:val(p)});}return out;
 }
 const owner=at(0x67f04e0).readPointer(),L=owner.add(24).readPointer();let table=L.add(0x78).readPointer();
 for(const key of ['QSConfig','AcupointCfg']){const e=entries(table).find(e=>e.key===key);if(!e||e.value.tag!==5)throw Error('config '+key);table=ptr(e.value.pointer);}
 function flatten(e,depth){if(e.value.tag!==5||depth<=0)return e;const children=entries(ptr(e.value.pointer));if(children.length>128)throw Error('config child bound');return {...e,children:children.map(x=>flatten(x,depth-1))};}
 const selected=['AcupointChannelGroup','AcuGroupCfg_Show','AcuUIShowCfg','AcupointGroupCfg','AcupointFirstUp'];
 send({kind:'jingmai_original_display_config',entries:entries(table).filter(e=>selected.includes(e.key)).map(e=>flatten(e,3))});
})();
