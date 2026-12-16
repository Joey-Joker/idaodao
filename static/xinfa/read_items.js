'use strict';
// Passive reads only. Item field offsets are from the retained native reflection.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ee5058-0x400000).readPointer();
 const table=world.add(0x230).readPointer();
 const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer();
 const count=end.sub(begin).toInt32()/0x6e8;
 if(!Number.isInteger(count)||count<1||count>100000)throw Error('invalid item bounds');
 const text=(p,o)=>{const ptr=p.add(o).readPointer();return ptr.isNull()?'':ptr.readUtf8String();};
 const vector=(p,o)=>{
   const b=p.add(o).readPointer(),e=p.add(o+8).readPointer(),n=e.sub(b).toInt32()/4;
   if(!Number.isInteger(n)||n<0||n>512)throw Error('invalid vector '+o+' '+n);
   return Array.from({length:n},(_,i)=>b.add(i*4).readS32());
 };
 let rows=[],errors=0,matched=0,bindings=[];
 for(let i=0;i<count;i++){
  try{
   const p=begin.add(i*0x6e8),rewards=vector(p,0x110),drop=p.add(0x148).readS32(),reward=p.add(0x14c).readS32();
   bindings.push({id:p.readU32(),binding:p.add(0x98).readS32()});
   if(bindings.length>=500){send({kind:'xinfa_item_binding_rows',rows:bindings});bindings=[];}
   if(!/心法|残页/.test(text(p,8))&&!/Xinfa/i.test(text(p,0xc0)+text(p,0xd8)+text(p,0xe0)+text(p,0xe8))&&![6301, 6302, 6303, 6304, 6305, 6306, 6307, 6308, 6309, 6310, 6311, 6312, 6313, 6314, 6315, 6316, 6317, 6318, 6319, 6320, 6321, 6322, 6323, 6324, 6325, 6326, 6327, 6328, 6329, 6330, 6331, 6332, 6333, 6334, 6335, 6336, 6337, 6338, 6339, 6340, 6342, 16301, 16302, 16303, 16304, 16305, 16306, 16307, 16308, 16309, 16310, 16311, 16312, 16313, 16314, 16315, 16316, 16317, 16318, 16319, 16320, 16321, 16322, 16323, 16324, 16325, 16326, 16327, 16328, 16329, 16330, 16331, 16332, 16333, 16334, 16335, 16336, 16337, 16338, 16339, 16340, 16342, 150245, 150260, 150261, 150262, 18031347, 18031348, 2018071902, 2019110802].includes(p.readS32()))continue;
   const row={id:p.readS32(),name:text(p,8),min_level:p.add(0x18).readS32(),max_level:p.add(0x1c).readS32(),binding:p.add(0x98).readS32(),
    sex:vector(p,0x50),careers:vector(p,0x20),active_open:p.add(0xab).readU8(),
    use_num:p.add(0xbc).readS32(),condition:text(p,0xc0),other_effect:text(p,0xd8),
    other_batch_effect:text(p,0xe0),client_effect:text(p,0xe8),preprocess:p.add(0xd0).readS32(),
    skill:p.add(0xf0).readU32(),quest:p.add(0xf4).readU32(),extra_type:p.add(0xf8).readS32(),extra_param:p.add(0xfc).readS32(),
    batch_max:p.add(0x100).readS32(),multi_select:p.add(0x104).readU8(),choose_num:p.add(0x108).readS32(),
    use_rewards:rewards,xinfa_drop_ctrl:drop,reward_id:reward,cost_item:p.add(0x128).readU8(),
    cost_item_id:p.add(0x12c).readS32(),cost_item_counts:vector(p,0x130),
    explain:text(p,0x4d0),cooldown:p.add(0x150).readFloat()};
   rows.push(row);matched++;
   if(rows.length>=100){send({kind:'xinfa_item_rows',rows});rows=[];}
  }catch(e){errors++;if(errors<10)send({kind:'xinfa_item_read_error',index:i,error:String(e)});}
 }
 if(rows.length)send({kind:'xinfa_item_rows',rows});
 if(bindings.length)send({kind:'xinfa_item_binding_rows',rows:bindings});
 send({kind:'xinfa_resource_done',count,matched,errors});
})();

