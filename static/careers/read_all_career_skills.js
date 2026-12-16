// Pure bounded resource snapshot: no hooks, NativeFunction calls or writes.
// Parent supplies exact IDs from career_skill_ids.json; no numeric ID inference.
function readAllCareerSkillSnapshot(base, skillIds) {
  const world=base.add(0x6ae5058).readPointer();
  const manager=world.add(0x190).readPointer(),hash=manager.add(0x90);
  const buckets=hash.add(8).readPointer(),count=hash.add(0x10).readU32();
  if(count<1||count>1000000)throw new Error('skill bucket bound '+count);
  const definitions=new Map(),seen=new Set();let scanned=0,truncated=false;
  outer:for(let i=0;i<count;i++) {
    let n=buckets.add(i*8).readPointer();
    for(let j=0;!n.isNull();j++) {
      if(j>=10000||scanned>=500000){truncated=true;break outer;}
      if(seen.has(String(n)))break;seen.add(String(n));scanned++;
      definitions.set(n.readU32(),n.add(8).readPointer());n=n.add(16).readPointer();
    }
  }
  const vec=(p,float)=>{const b=p.readPointer(),e=p.add(8).readPointer(),len=e.sub(b).toInt32();
    if(len<0||len>4096||len%4) return {error:'bounds'};
    const values=[];for(let i=0;i<len;i+=4)values.push(float?b.add(i).readFloat():b.add(i).readS32());return {values};};
  const rows=[],missing=[],done=new Set(),todo=skillIds.map(id=>[id,0]);
  while(todo.length&&done.size<6000) {
    const [id,depth]=todo.shift();if(done.has(id))continue;done.add(id);
    const d=definitions.get(id);if(!d||d.isNull()){missing.push(id);continue;}
    try {
      const words=[];for(let o=0;o<0x80;o+=4)words.push(d.add(o).readU32());
      const subs=vec(d.add(0x80),false);
      rows.push({id,definition:String(d),words,group_at8:d.add(8).readU32(),byte_at28:d.add(0x28).readU8(),
        subSkills:subs,behaviorID:d.add(0x1a0).readU32(),costMP:d.add(0xf4).readS32(),
        logicFunction:String(d.add(0x190).readPointer()),preCastFunction:String(d.add(0x188).readPointer()),
        selection:{cooperatorType:d.add(0xb0).readS32(),refPoint:d.add(0xb4).readS32(),method:d.add(0xb8).readS32(),connectivity:d.add(0xbc).readS32(),modelType:d.add(0xc0).readS32(),range:d.add(0xd0).readFloat(),identity:d.add(0xec).readS32(),distanceMin:d.add(0x108).readS32(),distanceMax:d.add(0x10c).readS32()},
        cdCheckType:d.add(0x128).readS32(),cdLength:d.add(0x12c).readFloat(),noCDCount:d.add(0x130).readS32(),
        gcdGroups:vec(d.add(0x138),false),gcdLengths:vec(d.add(0x150),true),gcdFactors:vec(d.add(0x168),true)});
      if(depth<8)for(const sub of subs.values||[])todo.push([sub,depth+1]);
    } catch(e){rows.push({id,error:String(e)});}
  }
  const wanted=new Set(skillIds),ui=[];
  try {
    const table=world.add(0x1a8).readPointer(),b=table.add(0x78).readPointer(),e=table.add(0x80).readPointer(),len=e.sub(b).toInt32();
    if(len<0||len>25600000||len%256)throw new Error('UI table bounds');
    for(let o=0;o<len;o+=256){const p=b.add(o),id=p.readU32();if(!wanted.has(id))continue;
      const words=[],strings=[];for(let j=0;j<256;j+=4)words.push(p.add(j).readU32());
      // String pointer candidates retain offsets and bytes; offline decoder must
      // establish field meanings. Never label an arbitrary candidate as a name.
      for(let j=8;j<256;j+=8)try{
        const q=p.add(j).readPointer();if(q.isNull())continue;
        const bytes=[];for(let k=0;k<192;k++){const v=q.add(k).readU8();if(!v)break;bytes.push(v);}
        if(bytes.length>=2&&bytes.every(v=>v>=32||v===9||v===10||v===13))strings.push({offset:j,bytes});
      }catch(_){}
      ui.push({id,words,string_candidates:strings});
    }
  } catch(e){ui.push({error:String(e)});}
  return {schema_version:1,scanned,truncated:truncated||todo.length>0,requested:skillIds.length,missing,rows,ui};
}
