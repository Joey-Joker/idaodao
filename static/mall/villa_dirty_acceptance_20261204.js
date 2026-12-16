// 隔离验收只观察原接收器及其缓存；不替换修边算法或修改回包。
(() => {
'use strict';
const config=VILLA_DIRTY_ACCEPTANCE_CONFIG;
const module=Process.getModuleByName('WuXia_Client_dx12.exe');
const at=va=>module.base.add(va-0x400000);
const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n)),b=>b.toString(16).padStart(2,'0')).join('');
let manager,armed=false,failed=false,sequence=0;
const emit=(kind,fields={})=>send({kind,sequence:++sequence,...fields});
const fn=(va,result,args)=>new NativeFunction(at(va),result,args,{traps:'all'});
let voxelManager,voxelLookup,getBorderInfo,getVersion,getCache;
function snapshot(){
 const lands=[];
 for(const land of config.lands){
  const voxel=voxelLookup(voxelManager,uint64(land));
  if(voxel.isNull())throw Error('missing loaded voxel '+land);
  const width=voxel.add(0xf8).readS32(),height=voxel.add(0xfc).readS32();
  const grid=voxel.add(0x68).readPointer(),cells=[],borders=[],nodes=[voxel.add(0x130).readPointer()],seen=new Set();
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
   const style=grid.add(y*47+x).readU8();if(style)cells.push([x,y,style]);
  }
  const count=voxel.add(0x140).readU32(),info=Memory.alloc(0x18);
  while(nodes.length){
   const node=nodes.pop();if(node.isNull())continue;
   if(seen.has(node.toString())||seen.size>=2209)throw Error('invalid border tree');
   seen.add(node.toString());
   const index=node.add(0x20).readS32();
   getBorderInfo(voxel,info,index);
   borders.push([index,node.add(0x28).readU64().toString(),info.readS32()]);
   nodes.push(node.readPointer(),node.add(8).readPointer());
  }
  if(borders.length!==count)throw Error('border tree count mismatch');
  const bits=voxel.add(0x30).readPointer(),voxels=[];
  for(let z=1;z<15;z++)for(let y=0;y<height;y++)for(let x=0;x<width;x++){
   const bit=(z*47+y)*47+x;
   if((bits.add(bit>>>3).readU8()>>>(bit&7))&1)voxels.push([x,y,z]);
  }
  lands.push({land,version:getVersion(manager.add(0x18).readPointer(),uint64(land)),
   dimensions:[width,height],cells,borders:borders.sort((a,b)=>a[0]-b[0]),voxels});
 }
 const cache=getCache(),control=manager.add(0x48).readPointer();
 return {lands,pending_cells:cache.add(0x30).readU32(),pending_edges:cache.add(0x58).readU32(),busy:control.add(4).readS32()};
}
globalThis.runVillaNativeMergeBatch=known=>{
 if(armed||failed||known.length===0)return;
 try{
  const repair=globalThis.offlineVillaDirtyRepair;
  if(!repair||repair.status==='waiting')return;
  if(repair.status!=='applied')throw Error('scoped dirty repair '+repair.status);
  for(const guard of config.guards)if(hex(at(guard.address),guard.hex.length/2)!==guard.hex)
   throw Error('runtime function differs at '+guard.address.toString(16));
  globalThis.runVillaNativeEditorLifecycle(known);
  if(at(0x71e3240).readS32()!==1)return;
  manager=fn(0x1ab6a10,'pointer',[])();
  voxelManager=fn(0x2e26a80,'pointer',[])();
  voxelLookup=fn(0x2e252f0,'pointer',['pointer','uint64']);
  getBorderInfo=fn(0x2e30790,'pointer',['pointer','pointer','int']);
  getVersion=fn(0x36d7e10,'int',['pointer','uint64']);
  getCache=fn(0x2e26b30,'pointer',[]);
  Interceptor.attach(at(0x2e28130),{
   onEnter(args){this.error=args[0].add(4).readS32();this.count=args[0].add(8).readS32();},
   onLeave(){try{emit('villa_dirty_reply_consumed',{error:this.error,count:this.count,after:snapshot()});}
    catch(error){failed=true;emit('villa_dirty_acceptance_failure',{stage:'reply',reason:String(error)});}}
  });
  Interceptor.attach(at(0x2e2a8b0),{
   onEnter(args){const p=args[0].add(4);this.land=p.readU64().toString();this.dirty=p.add(8).readS32();},
   onLeave(){try{emit('villa_dirty_snapshot_consumed',{land:this.land,dirty:this.dirty,after:snapshot()});}
    catch(error){failed=true;emit('villa_dirty_acceptance_failure',{stage:'snapshot',reason:String(error)});}}
  });
  Interceptor.attach(at(0x2e2b020),{onLeave(){try{emit('villa_dirty_version_consumed',{after:snapshot()});}
   catch(error){failed=true;emit('villa_dirty_acceptance_failure',{stage:'version',reason:String(error)});}}});
  Interceptor.attach(at(0x1d4f150),{onEnter(args){if(args[1].toInt32()!==0x71b9)return;
   const p=args[2];emit('villa_dirty_original_sender',{count:p.readS32(),land:p.add(4).readU64().toString(),
    dirty:p.add(12).readS32(),operation:p.add(16).readS32(),version:p.add(20).readS32(),borders:p.add(0x2af).readS32()});}});
  armed=true;emit('villa_dirty_acceptance_armed',{scoped_repair:repair.status,after:snapshot()});
  const timer=setInterval(()=>{
   if(failed){clearInterval(timer);return;}
   try{if(File.readAllText(config.control).trim()==='complete'){
    clearInterval(timer);emit('villa_native_water_complete',{completed:true,scope:'dirty recovery snapshots',after:snapshot()});
   }}catch(error){failed=true;clearInterval(timer);emit('villa_dirty_acceptance_failure',{stage:'control',reason:String(error)});}
  },500);
 }catch(error){failed=true;emit('villa_dirty_acceptance_failure',{stage:'arm',reason:String(error)});}
};
})();
