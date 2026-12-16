// Pure read of the exact 72d210 GFS hash-table layout; no native calls or changes.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 try {
  const manager=at(0x67ed230).readPointer(),table=manager.add(16).readPointer(),count=manager.add(24).readU32();
  if(!count||count>10000000)throw Error('invalid buckets '+count);
  const sentinel=table.add(count*8).readPointer();
  function lookup(path){let h=0x1712e27f4d2960dbn;for(const c of path.toUpperCase())h=BigInt.asUintN(64,h*67n+BigInt(c.charCodeAt(0)));
   let p=table.add(Number(h%BigInt(count))*8).readPointer(),visited=0;
   while(!p.isNull()&&!p.equals(sentinel)&&++visited<=4096){if(p.readU64().toString()===h.toString())return {path,found:true,node:String(p),data:String(p.add(8).readPointer())};p=p.add(16).readPointer();}
   return {path,found:false,visited};
  }
  let rows=[];
  for(const stem of ['B_SW_Qiang_2H_0001_mesh','B_SW_Qiang_2H_0001_S_Skel','B_SW_Gong_0001_mesh','B_SW_Gong_0001_S_Skel'])
   for(const ext of ['', '.mesh','.skel','.xml'])
    for(const path of ['Data/Avatars/Weapon/'+stem+ext,'Data/Avatars/Weapon/\\'+stem+ext,'Data\\Avatars\\Weapon\\'+stem+ext])rows.push(lookup(path));
  send({kind:'weapon_gfs_index_snapshot',manager:String(manager),count,rows});
 }catch(e){send({kind:'weapon_gfs_index_error',error:String(e)});}
})();
