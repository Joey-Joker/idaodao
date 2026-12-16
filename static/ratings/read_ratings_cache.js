// Pure cache reads only; run only through the parent's owned observer.
// No native calls/hooks/writes. The panel must already have cached self data.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const at=va=>base.add(va-0x400000);
 const record=(p,i)=>{const q=p.add(i*13);return {type:q.readU8(),basic:q.add(1).readS32(),merged:q.add(5).readS32(),transformable:q.add(9).readS32()};};
 try{
  const p=at(0x67efa30).readPointer(),show=at(0x67f0730).readPointer();
  if(p.isNull())throw Error('self base data not cached by native panel yet');
  const hi=(p.add(0x10).readU32()^0xa59cf5b6)>>>0,lo=(p.add(0x14).readU32()^0xa59cf5b6)>>>0;
  send({kind:'native_rating_cache',address:String(p),actor_hex:'0x'+hi.toString(16).padStart(8,'0')+lo.toString(16).padStart(8,'0'),
   revision:p.add(8).readU32(),primary_6:record(p.add(0x8e0),6),primary_7:record(p.add(0x8e0),7),
   fight_66_legacy_unresolved:record(p.add(0x948),66),gongli_91:record(p.add(0x948),91),pve_99:record(p.add(0x948),99),
   fight_wire160_unresolved:record(p.add(0x948),160),
   show:show.isNull()?null:{address:String(show),value:show.add(8).readS32(),self_attr_type:show.add(0xc).readS32(),other_attr_type:show.add(0x10).readS32()}});
  send({kind:'native_rating_cache_done'});
 }catch(error){send({kind:'native_rating_cache_error',error:String(error)});send({kind:'native_rating_cache_done',failed:true});}
})();
