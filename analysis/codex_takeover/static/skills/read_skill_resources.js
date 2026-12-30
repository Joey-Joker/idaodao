// Read-only helper for existing authorized observer. No hooks, calls or writes.
// Caller passes relocated module base; results contain only local game skill resources.
function readSkillResourceSnapshot(base) {
  const world=base.add(0x6ae5058).readPointer();
  const vector4=(p,asFloat)=>{
    const begin=p.readPointer(),end=p.add(8).readPointer(),bytes=end.sub(begin).toInt32();
    if(bytes<0||bytes>4096||bytes%4) return {begin:String(begin),end:String(end),error:'invalid vector bounds'};
    const values=[];for(let i=0;i<bytes;i+=4)values.push(asFloat?begin.add(i).readFloat():begin.add(i).readS32());
    return {begin:String(begin),end:String(end),values};
  };
  const manager=world.add(0x190).readPointer();
  const hash=manager.add(0x90), buckets=hash.add(8).readPointer();
  const count=hash.add(0x10).readU32();
  if(count<1||count>1000000)throw new Error('unexpected skill bucket count '+count);
  const rows=[],seen=new Set();let scanned=0,capReached=false,chainLimitReached=false;
  const relevant=x=>x>=15300000&&x<15500000;
  outer:for(let i=0;i<count;i++){
    let node=buckets.add(i*Process.pointerSize).readPointer();
    for(let n=0;!node.isNull();n++){
      if(n>=10000){chainLimitReached=true;break;}
      if(scanned>=500000){capReached=true;break outer;}
      const key=node.toString();if(seen.has(key))break;seen.add(key);
      scanned++;
      const id=node.readU32(),def=node.add(8).readPointer();
      if(!def.isNull()&&(relevant(id)||relevant(def.add(8).readU32()))){
        const words=[];for(let p=0;p<0x80;p+=4)words.push(def.add(p).readU32());
        rows.push({id,definition:def.toString(),words,group_at8:def.add(8).readU32(),byte_at28:def.add(0x28).readU8(),
          subSkills:vector4(def.add(0x80),false),logicFunction:String(def.add(0x190).readPointer()),preCastFunction:String(def.add(0x188).readPointer()),
          selection:{cooperatorType:def.add(0xb0).readS32(),refPoint:def.add(0xb4).readS32(),method:def.add(0xb8).readS32(),connectivity:def.add(0xbc).readS32(),modelType:def.add(0xc0).readS32(),range:def.add(0xd0).readFloat(),identity:def.add(0xec).readS32(),distanceMin:def.add(0x108).readS32(),distanceMax:def.add(0x10c).readS32()},
          costMP:def.add(0xf4).readS32(),behaviorID:def.add(0x1a0).readU32(),cdCheckType:def.add(0x128).readS32(),cdLength:def.add(0x12c).readFloat(),noCDCount:def.add(0x130).readS32(),
          gcdGroups:vector4(def.add(0x138),false),gcdLengths:vector4(def.add(0x150),true),gcdFactors:vector4(def.add(0x168),true)});
      }
      node=node.add(0x10).readPointer();
    }
  }
  const runtimeState={};
  try {
    const config=world.add(0x70).readPointer();
    const bar=(off,wire)=>{const p=config.add(off),n=wire?p.add(1).readS32():30,slots=[];
      for(let i=0;i<Math.min(Math.max(n,0),30);i++){const s=p.add((wire?5:1)+5*i);slots.push({id:s.readS32(),type:s.add(4).readU8()});}
      return {init:p.readU8(),count:n,slots};};
    runtimeState.remoteConfig={pointer:String(config),keyInit:config.add(0x20).readU8(),keyCount:config.add(0x2a).readS32(),
      mainDecoded:bar(0x20+0xfae,true),mainActive:bar(0x15b9,false),verticalActive:bar(0x17ae,false),sisterActive:bar(0x19a3,false)};
    const learned=world.add(0x6e0).readPointer();
    const uiTable=world.add(0x1a8).readPointer(),uiBegin=uiTable.add(0x78).readPointer(),uiEnd=uiTable.add(0x80).readPointer(),uiBytes=uiEnd.sub(uiBegin).toInt32();
    runtimeState.skillClientTable={manager:String(uiTable),bytes:uiBytes,rows:[]};
    if(uiBytes>=0&&uiBytes<=25600000&&uiBytes%256===0){
      for(let i=0;i<uiBytes;i+=256){const p=uiBegin.add(i),id=p.readU32();
        if([15301001,15303001,15304001,15305001,15306001,15307001,15308001,15309001,15310001,15311001,15313001,15314001,15400001].includes(id)){
          const words=[];for(let j=0;j<256;j+=4)words.push(p.add(j).readU32());
          runtimeState.skillClientTable.rows.push({id,address:String(p),words});
        }
      }
    }
    runtimeState.learned={pointer:String(learned),groupCount:learned.add(0xa4).readU32(),initialized:base.add(0x63ed171).readU8()};
    const lvBegin=learned.add(8).readPointer(),lvEnd=learned.add(16).readPointer(),lvBytes=lvEnd.sub(lvBegin).toInt32();
    runtimeState.learned.vectorBounds={begin:String(lvBegin),end:String(lvEnd),bytes:lvBytes};
    if(lvBytes>=0&&lvBytes<=120000&&lvBytes%12===0){
      runtimeState.learned.entries=[];
      for(let i=0;i<lvBytes;i+=12)runtimeState.learned.entries.push({id:lvBegin.add(i).readU32(),word4:lvBegin.add(i+4).readU32(),word8:lvBegin.add(i+8).readU32()});
    }
    const lb=learned.add(0x98).readPointer(),lc=learned.add(0xa0).readU32(),ls=new Set();
    runtimeState.learned.groups=[];
    if(lc>0&&lc<100000){
      for(let i=0;i<lc;i++){let n=lb.add(i*8).readPointer();for(let j=0;j<1000&&!n.isNull();j++){
        if(ls.has(String(n)))break;ls.add(String(n));
        runtimeState.learned.groups.push({id:n.readU32(),word4:n.add(4).readU32(),word8:n.add(8).readU32(),word12:n.add(12).readU32()});
        n=n.add(16).readPointer();
      }}
    }
    const data=base.add(0x63efa30).readPointer();
    runtimeState.localActorData={pointer:String(data),careerEncoded:data.add(0xf4).readU32(),careerXorA59CF5B6:(data.add(0xf4).readU32()^0xa59cf5b6)>>>0};
  } catch(e) {runtimeState.error=String(e);}
  return {world:world.toString(),manager:manager.toString(),bucket_count:count,runtimeState,
    scanned,total:rows.length,capReached,chainLimitReached,
    filter:'15300000 <= id or group < 15500000; includes SW153 plus SW154 supplementary skills',rows};
}
