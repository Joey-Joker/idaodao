// Pure resource read only: no hooks, native calls, allocation, or memory writes.
// Retained native reader proves cached MapConfig global78d2c70, vector20/28,
// stride1a0, ID+0 and SSO name/root/sub+8/18/28. Reads all rows, no wanted IDs.
(() => {
  const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
  const at=va=>base.add(va-0x400000);
  const table=at(0x78d2c70).readPointer();
  if(table.isNull())throw Error('Original MapConfig cache not initialized');
  const begin=table.add(0x20).readPointer(),end=table.add(0x28).readPointer();
  const count=end.sub(begin).toInt32()/0x1a0;
  if(!Number.isInteger(count)||count<1||count>100000)throw Error('MapConfig bounds');
  const sso=p=>{const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag,q=tag&128?p.readPointer():p;
    if(n<0||n>4096)throw Error('MapConfig string size');return n?q.readUtf8String(n):'';};
  const hex=p=>Array.from(new Uint8Array(p.readByteArray(0x1a0)),v=>v.toString(16).padStart(2,'0')).join('');
  send({kind:'world_mob_mapconfig_header',table:String(table),count,stride:0x1a0,read_only:true});
  let rows=[];
  for(let i=0;i<count;i++){
    const p=begin.add(i*0x1a0);
    rows.push({map_id:p.readU32(),name:sso(p.add(8)),root_dir:sso(p.add(0x18)),config_subdir:sso(p.add(0x28)),prmt_id:p.add(0x38).readU32(),raw_hex:hex(p)});
    if(rows.length>=100){send({kind:'world_mob_mapconfig_batch',rows});rows=[];}
  }
  if(rows.length)send({kind:'world_mob_mapconfig_batch',rows});
  send({kind:'world_mob_mapconfig_done',count,read_only:true});
})();
