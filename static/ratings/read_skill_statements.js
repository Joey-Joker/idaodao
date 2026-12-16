// Eight member offsets proved by native reflection49EDC79..49EEC6D.
// This function does not auto-run; parent passes IDs in its coordinated read.
// Pure bounded reads of SkillData and the Add compiled-expression data used by
// original Shenbing property aggregator2C92560 ->2C908C0. No native calls, hooks,
// UI operations, evaluation, writes or process attachment in this source.
function readSkillStatementResources(base, wantedIds) {
  wantedIds=wantedIds||(typeof globalThis.SKILL_STATEMENT_IDS!=='undefined'?globalThis.SKILL_STATEMENT_IDS:[122501709,77010101]);
  if(!Array.isArray(wantedIds)||wantedIds.length>8192||wantedIds.some(x=>!Number.isInteger(x)||x<=0||x>0x7fffffff))throw Error('effect IDs');
  const wanted=new Set(wantedIds),world=base.add(0x6ae5058).readPointer();
  if(world.isNull())throw Error('world unavailable');
  const manager=world.add(0x190).readPointer();if(manager.isNull())throw Error('SkillData manager unavailable');
  const hash=manager.add(0x90),buckets=hash.add(8).readPointer(),count=hash.add(16).readU32();
  if(buckets.isNull()||count<1||count>1000000)throw Error('SkillData hash bounds');
  let byteBudget=32*1024*1024;
  const hex=(p,n)=>{
    if(n<0||n>65536||n>byteBudget)throw Error('effect byte budget');byteBudget-=n;
    return Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
  };
  const boundedCString=(p,limit)=>{
    if(p.isNull())return null;
    // Most original atoms are4..32B. Probe16B chunks until NUL rather than
    // reading/charging256B per tiny numeric string in a3013-skill snapshot.
    let length=0;
    while(length<limit){
      const size=Math.min(16,limit-length);
      if(size>byteBudget)throw Error('effect byte budget');byteBudget-=size;
      const b=new Uint8Array(p.add(length).readByteArray(size)),end=b.indexOf(0);
      if(end>=0){length+=end;break;}length+=size;
    }
    if(length>=limit)throw Error('effect source string exceeds bound');
    if(length>byteBudget)throw Error('effect byte budget');byteBudget-=length;
    return p.readUtf8String(length);
  };
  const vec=(p,stride,maxCount)=>{
    const begin=p.readPointer(),end=p.add(8).readPointer();
    if(begin.isNull()&&end.isNull())return {begin,end,count:0};
    const size=end.sub(begin).toInt32();
    if(begin.isNull()||size<0||size>stride*maxCount||size%stride!==0)throw Error('expression vector bounds');
    return {begin,end,count:size/stride};
  };
  const rtti=(p)=>{
    const vt=p.readPointer(),col=vt.sub(8).readPointer();
    return {vtable:String(vt),rtti:boundedCString(base.add(col.add(12).readU32()).add(16),192)};
  };
  const expression=(p)=>{
    const result={pointer:String(p)};if(p.isNull())return result;
    try{Object.assign(result,rtti(p));}catch(e){result.rtti_error=String(e);}
    try{result.header=hex(p,0x90);}catch(e){result.header_error=String(e);return result;}
    // QSCompiledExpression+50 is a vector of48B frames, each with two40B-cell
    // vectors. 2C90A22..A5A reads operations from frame+18 (first is conditions).
    try{
      const frames=vec(p.add(0x50),0x30,256);result.frame_count=frames.count;result.frames=[];
      for(let i=0;i<frames.count;i++){
        const at=frames.begin.add(i*0x30),frame={index:i,pointer:String(at),raw:hex(at,0x30)};
        for(const [vectorName,vectorOffset] of [['conditions',0],['operations',0x18]])try{
          const cells=vec(at.add(vectorOffset),0x28,4096);frame[vectorName+'_count']=cells.count;frame[vectorName]=[];
          for(let j=0;j<cells.count;j++){
            const cell=cells.begin.add(j*0x28),item={index:j,pointer:String(cell),raw:hex(cell,0x28)};
            try{item.operation_name=boundedCString(cell.readPointer(),128);}catch(e){item.operation_name_error=String(e);}
            try{
              const payload=cell.add(0x10).readPointer();item.payload=String(payload);
              if(!payload.isNull()){
                item.payload_raw=hex(payload,0x40);item.operand_strings=[];
                // Original2C90AC4..ADC uses payload+8/+18/+28 as property,
                // operation and numeric value string. Report raw source text;
                // no numeric interpretation or benefit is invented here.
                for(const offset of [8,0x18,0x28])try{item.operand_strings.push({offset,value:boundedCString(payload.add(offset).readPointer(),256)});}
                catch(e){item.operand_strings.push({offset,error:String(e)});}
              }
            }catch(e){item.payload_error=String(e);}
            frame[vectorName].push(item);
          }
        }catch(e){frame[vectorName+'_error']=String(e);}
        result.frames.push(frame);
      }
    }catch(e){result.frame_error=String(e);}
    return result;
  };
  const found=new Map(),seen=new Set();let scanned=0;
  outer:for(let i=0;i<count;i++){
    let node=buckets.add(i*8).readPointer();
    for(let j=0;!node.isNull();j++){
      if(j>=10000||scanned>=500000)throw Error('SkillData scan bounds');
      const address=String(node);if(seen.has(address))break;seen.add(address);scanned++;
      const id=node.readU32();if(wanted.has(id))found.set(id,node.add(8).readPointer());
      node=node.add(16).readPointer();if(found.size===wanted.size)break outer;
    }
  }
  const rows=[];
  for(const [id,p] of found){
    const row={id,definition:String(p)};
    if(p.isNull()){row.error='null SkillData definition';rows.push(row);continue;}
    try{
      row.raw=hex(p,0x1c0);row.id_at0=p.readU32();row.group_at8=p.add(8).readU32();
      row.behavior_id=p.add(0x1a0).readU32();row.functions={};
      for(const [name,offset] of [['CostExtraFunc',0xf8],['NeedsCostExtraFunc',0x100],['NeedsStatusFunc',0x118],['SelectPositionFunc',0x120],['OnLearnFunc',0x180],['PreCastFunc',0x188],['LogicFunc',0x190],['ShowInDynamicFunc',0x198]]){
        try{row.functions[name]=expression(p.add(offset).readPointer());}catch(e){row.functions[name]={error:String(e)};}
      }
    }catch(e){row.error=String(e);}
    rows.push(row);
  }
  return {world:String(world),manager:String(manager),bucket_count:count,scanned,rows,
    missing:wantedIds.filter(x=>!found.has(x)),remaining_byte_budget:byteBudget,
    scope:'All eight original SkillData statement members; no dedicated scoring member or evaluated score claims'};
}
