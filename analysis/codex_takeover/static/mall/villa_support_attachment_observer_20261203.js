// 仅观察QA子家具在原7211/7213/7212回包处理后的真实实体父节点及世界位置。
(() => {
'use strict';
const module=Process.getModuleByName('WuXia_Client_dx12.exe'),at=va=>module.base.add(va-0x400000);
let child=null,last='';
globalThis.observeVillaMergedEntities=(mid,known)=>{
 const manager=new NativeFunction(at(0x1ab6a10),'pointer',[])();
 const lookup=new NativeFunction(at(0x36d5360),'pointer',['pointer','uint64']);
 const entities=manager.add(0x18).readPointer();
 for(const rid of known){const p=lookup(entities,uint64(rid));if(!p.isNull()&&p.add(8).readS32()===3021){
  if(child!==null&&child!==rid)throw Error('unexpected second attachment child');child=rid;}}
 if(child===null)return;
 const p=lookup(entities,uint64(child));
 const row={kind:'villa_support_attachment_observed',mid,child,found:!p.isNull()};
 if(row.found){row.template=p.add(8).readS32();row.parent=p.add(0x20).readU64().toString();
  row.position=[0x2c,0x30,0x34].map(x=>p.add(x).readFloat());row.quaternion=[0x3c,0x40,0x44,0x48].map(x=>p.add(x).readFloat());}
 const state=JSON.stringify(row);if(state!==last){last=state;send(row);}
};
})();
