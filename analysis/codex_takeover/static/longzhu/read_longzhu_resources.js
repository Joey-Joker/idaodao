// Passive resource snapshot. No hooks, NativeFunction, calls or game writes.
// Load only in the existing owned-session and EXE-hash-verified observer.
(() => {
 const module=Process.getModuleByName('WuXia_Client_dx12.exe'),at=va=>module.base.add(va-0x400000);
 const hex=b=>Array.from(new Uint8Array(b)).map(x=>x.toString(16).padStart(2,'0')).join('');
 const guards=[[0x1c1c1c6,'4981c4d0000000'],[0x7e213b,'b978000000'],[0x89fbdd,'486bc078'],[0x1cbc485,'4881c180090000']];
 function vec(p,max=512){const b=p.readPointer(),e=p.add(8).readPointer(),bytes=Number(e.sub(b).toString()),count=bytes/4;
  if(!Number.isInteger(count)||count<0||count>max||count&&!b.isNull()&&e.compare(b)<0||count&&b.isNull())throw Error('invalid int-vector '+count);
  return Array.from({length:count},(_,i)=>b.add(i*4).readS32());}
 function text(p){const q=p.readPointer();if(q.isNull())return '';const range=Process.findRangeByAddress(q);
  if(!range||range.protection[0]!=='r')throw Error('unreadable string');
  const available=Math.min(8192,Number(range.base.add(range.size).sub(q).toString()));
  const raw=new Uint8Array(q.readByteArray(available)),n=raw.indexOf(0);
  if(n<0)throw Error('string too long');return n?q.readUtf8String(n):'';}
 const ints=(p,fields)=>Object.fromEntries(Object.entries(fields).map(([name,o])=>[name,p.add(o).readS32()]));
 const tables=[
  {name:'EquipPosTeJiLevelTable',world:0x978,vector:0x20,stride:0x18,
   row:p=>ints(p,{iId:0,nPosition:4,iAlloc_Level:8,iAlloc_Judge_Level:12,eCareer:16,iInitialTeJiID:20})},
  {name:'TeJiItemTable',world:0x988,vector:0x20,stride:0x10,
   row:p=>ints(p,{iId:0,iItem_id:4,nTeji1ID:8,nTeji2ID:12})},
  {name:'EquipTeJiTable',world:0x980,vector:0x20,stride:0xd0,
   row:p=>({...ints(p,{iId:0,iType:0x18,iGroup_id:0x1c,iLevel:0x20,iJiangxin_level:0x24,iExp:0x70,iCost_money:0x74,
    iUse_level:0x78,iJudge_level:0x7c,iFeedExp:0x80,iFeedLevel:0x84,iFeedLevelMin:0x88,nInheritItemID:0x8c,
    nInheritItemNum:0x90,nEquipPos:0xb0,nCareer:0xb4,iUnlockActorLevel:0xb8,decorateSkillGroupId:0xbc,
    decorateSkillGroupId2:0xc0,videoId:0xc4,videoId2:0xc8}),
    szName:text(p.add(8)),szTips:text(p.add(0x10)),iAttrIDArray:vec(p.add(0x28)),iDecoIDArray:vec(p.add(0x40)),
    iBehaviorDecoIDArray:vec(p.add(0x58)),iFilterGroupIDArray:vec(p.add(0x98)),bNewTeJi:p.add(0xcc).readU8()})},
  {name:'EquipTeJiBehaviorDecoTable',world:0x998,vector:0x78,stride:0x78,
   row:p=>({...ints(p,{mID:0,mSkillID:4,mPriority:8}),mName:text(p.add(0x10)),mBehaviorsArray:vec(p.add(0x18)),
    mBehaviorDecoratorsArray:vec(p.add(0x30)),mBuffsArray:vec(p.add(0x48)),mBuffDecoBehaviorsArray:vec(p.add(0x60))})}
 ];
 try{
  for(const[va,expected]of guards)if(hex(at(va).readByteArray(expected.length/2))!==expected)throw Error('Longzhu resource code guard mismatch '+va.toString(16));
  const world=at(0x6ee5058).readPointer();if(world.isNull())throw Error('world absent');
  let totalErrors=0;
  for(const spec of tables){
   const table=world.add(spec.world).readPointer();if(table.isNull())throw Error(spec.name+' absent');
   const begin=table.add(spec.vector).readPointer(),end=table.add(spec.vector+8).readPointer(),bytes=Number(end.sub(begin).toString()),count=bytes/spec.stride;
   if(!Number.isInteger(count)||count<0||count>50000||count&&begin.isNull())throw Error(spec.name+' invalid count '+count);
   let batch=[],errors=0;
   send({kind:'longzhu_table_begin',table:spec.name,world_offset:spec.world,vector_offset:spec.vector,stride:spec.stride,
    manager:String(table),begin:String(begin),end:String(end),count});
   for(let i=0;i<count;i++){
    const p=begin.add(i*spec.stride);
    try{batch.push({index:i,address:String(p),...spec.row(p)});}
    catch(error){errors++;if(errors<=10)send({kind:'longzhu_table_row_error',table:spec.name,index:i,error:String(error)});}
    if(batch.length>=100){send({kind:'longzhu_table_batch',table:spec.name,rows:batch});batch=[];}
   }
   if(batch.length)send({kind:'longzhu_table_batch',table:spec.name,rows:batch});
   totalErrors+=errors;send({kind:'longzhu_table_done',table:spec.name,count,errors});
  }
  send({kind:'longzhu_resource_done',tables:tables.length,errors:totalErrors,read_only:true});
 }catch(error){send({kind:'longzhu_resource_error',error:String(error)});}
})();
