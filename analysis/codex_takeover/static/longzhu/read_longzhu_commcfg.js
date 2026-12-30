// Pure read, no hooks/calls/writes. Execute only in parent unified observer.
(() => {
 const m=Process.getModuleByName('WuXia_Client_dx12.exe'),at=v=>m.base.add(v-0x400000);
 const hex=b=>Array.from(new Uint8Array(b)).map(v=>v.toString(16).padStart(2,'0')).join('');
 try{
  for(const[v,b]of [[0x1c112d0,'4883c148'],[0x4a7cd95,'4883c16c'],[0x4a7ce59,'4883c170']])if(hex(at(v).readByteArray(b.length/2))!==b)throw Error('code guard '+v.toString(16));
  const mgr=at(0x67ef988).readPointer();if(mgr.isNull())throw Error('Longzhu mgr absent');
  const wrapper=mgr.add(0x48).readPointer();if(wrapper.isNull())throw Error('CommCfg wrapper absent');
  const t=wrapper.readPointer();if(t.isNull())throw Error('CommCfg table absent');
  const begin=t.add(0x20).readPointer(),end=t.add(0x28).readPointer();if(begin.isNull()||end.compare(begin)<=0)throw Error('CommCfg empty');
  const fields={iTejiLowFeedLevelMax:0x58,iTejiLowFeedItemId:0x5c,iTejiLowFeedItemExp:0x60,iTejiHighFeedItemId:0x64,iTejiHighFeedItemExp:0x68,iTejiMaterialItemId:0x6c,iTejiMaterialItemTeji1ID:0x70,iTejiMaterialItemTeji2ID:0x74};
  send({kind:'longzhu_commcfg',read_only:true,manager:String(mgr),wrapper:String(wrapper),table:String(t),begin:String(begin),end:String(end),byte_length:Number(end.sub(begin).toString()),first_row:Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,begin.add(v).readS32()]))});
 }catch(e){send({kind:'longzhu_commcfg_error',error:String(e)});}
})();
