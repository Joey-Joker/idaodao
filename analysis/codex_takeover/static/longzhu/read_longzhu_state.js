// Pure current native self-cache and manager pointers, never game calls/writes.
(() => {try {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=va=>base.add(va-0x400000);
 const data=at(0x67efa30).readPointer(),mgr=at(0x67ef988).readPointer();
 const out={kind:'longzhu_cached_state',read_only:true,manager:String(mgr),base_data:String(data)};
 if(!data.isNull()){
  const hi=(data.add(0x10).readU32()^0xa59cf5b6)>>>0,lo=(data.add(0x14).readU32()^0xa59cf5b6)>>>0;
  const raw=data.add(0x123d).readU8(),decoded=(raw+0x25)&255;
  Object.assign(out,{actor_hex:'0x'+hi.toString(16).padStart(8,'0')+lo.toString(16).padStart(8,'0'),raw_flag:raw,decoded_flag:decoded,ready:!!(decoded&2),show_closed_getter:decoded>=2&&!(decoded&1)});
 }
 send(out);
}catch(error){send({kind:'longzhu_cached_state_error',error:String(error)});}})();
