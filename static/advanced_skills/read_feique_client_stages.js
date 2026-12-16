// Pure helper only. Reads omitted native client-stage source, never evaluates it.
// Reflection49EB724..49EBC1A proves SkillData+21C/+220/+230/+238 fields.
function readFeiqueClientStages(base) {
 const wanted=new Set([17104001,17104101,17104201,17104301,17104404,17111001,17111101]);
 const world=base.add(0x6ae5058).readPointer(),manager=world.add(0x190).readPointer();
 const h=manager.add(0x90),b=h.add(8).readPointer(),count=h.add(16).readU32();
 if(b.isNull()||count<1||count>1000000)throw Error('Skill hash bounds');
 const found=new Map(),seen=new Set();let scanned=0,budget=512*1024;
 const raw=(p,n)=>{if(n<0||n>8192||n>budget)throw Error('read budget');budget-=n;return Array.from(new Uint8Array(p.readByteArray(n)));};
 const text=p=>{
  if(p.isNull())return null;let n=0;while(n<8192){if(--budget<0)throw Error('string budget');if(p.add(n).readU8()===0)return p.readUtf8String(n);n++;}
  throw Error('client source exceeds8192B');
 };
 const string16=p=>{
  const bytes=raw(p,16),flags=p.add(12).readU32(),r={raw:bytes,flags};
  // Same sixteen-byte inline/indirect representation used by existing original
  // SkillClient name decoding. Preserve flag/raw and catch any mismatch.
  if(flags&0x80000000){r.indirect_pointer=String(p.readPointer());r.value=text(p.readPointer());}
  else {const end=bytes.indexOf(0),n=end<0?16:end;r.value=p.readUtf8String(n);}
  return r;
 };
 outer:for(let i=0;i<count;i++){let node=b.add(i*8).readPointer();for(let j=0;!node.isNull();j++){
  if(j>=10000||++scanned>500000)throw Error('Skill scan bounds');if(seen.has(String(node)))break;seen.add(String(node));
  const id=node.readU32();if(wanted.has(id))found.set(id,node.add(8).readPointer());
  node=node.add(16).readPointer();if(found.size===wanted.size)break outer;
 }}
 const rows=[];
 for(const [id,p] of found){const r={id,definition:String(p)};rows.push(r);
  try{r.actual_id=p.readU32();r.tail_1c0_to240=raw(p.add(0x1c0),0x80);
   r.original_tooltip_strings={};
   // Reflection49EF203/22B,49EF2CD/2F5,49EF397/3BF: three8-byte
   // source string references, not executable function pointers.
   for(const [name,off] of [['tips_function',0x1a8],['tips_decorative',0x1b0],['skill_name',0x1b8]])try{
    const q=p.add(off).readPointer();r.original_tooltip_strings[name]={pointer:String(q),value:text(q)};
   }catch(e){r.original_tooltip_strings[name]={error:String(e)};}
   r.client_lua_stage=p.add(0x21c).readU32();r.client_lua=string16(p.add(0x220));
   r.skill_category_id=p.add(0x230).readU32();
   try{r.jianghu_desc_pointer=String(p.add(0x238).readPointer());r.jianghu_desc=text(p.add(0x238).readPointer());}catch(e){r.jianghu_desc_error=String(e);}
  }catch(e){r.error=String(e);}
 }
 return {read_only:true,rows,missing:Array.from(wanted).filter(id=>!found.has(id)),scanned,
  scope:'Omitted original SkillData client-stage Lua source and category/description; no client calls or source evaluation'};
}
