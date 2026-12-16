// Pure shipped FashionTable read: world+790, vector78/80, row130.
// Exact native reflection4AB0FEC..4AB304A; stride BC5507/BC553D.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
function sso(p){const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t;if(n<0||n>4096)return null;return n?(t&128?p.readPointer():p).readUtf8String(n):'';}
function vec(p){const b=p.readPointer(),e=p.add(8).readPointer(),n=e.sub(b).toInt32()/4;if(!Number.isInteger(n)||n<0||n>100)return null;return Array.from({length:n},(_,i)=>b.add(i*4).readS32());}
try {
const world=at(0x6ee5058).readPointer(),table=world.add(0x790).readPointer();if(table.isNull())throw Error('FashionTable null');
const b=table.add(0x78).readPointer(),e=table.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x130;
if(!Number.isInteger(n)||n<0||n>100000)throw Error('FashionTable bounds '+n);
const eq=world.add(0x298).readPointer(),eb=eq.add(0x78).readPointer(),ee=eq.add(0x80).readPointer(),en=ee.sub(eb).toInt32()/0x6e8,equipment=new Map();
if(!Number.isInteger(en)||en<0||en>100000)throw Error('EquipmentTable bounds '+en);
for(let i=0;i<en;i++){const p=eb.add(i*0x6e8);equipment.set(p.readU32(),p);}
send({kind:'fashion_catalog_table',world:String(world),table:String(table),count:n,stride:0x130});let rows=[];
for(let i=0;i<n;i++){
const p=b.add(i*0x130),r={fashion_id:p.readS32(),item_id:p.add(4).readS32(),money:p.add(8).readS32(),shop_fashion:p.add(0xc).readS32(),spell_id:p.add(0x10).readS32(),equip_cmd:p.add(0x14).readS32(),unequip_cmd:p.add(0x18).readS32(),persist_behavior:p.add(0x1c).readS32(),type_string:safe(()=>sso(p.add(0x48))),show:p.add(0x44).readU8(),sort_order:p.add(0x58).readS32(),related_fashion_id:p.add(0x5c).readS32(),not_need_collect:p.add(0x60).readU8(),for_child:p.add(0x61).readU8(),can_split_tiara:p.add(0xb8).readU8(),set_quality:p.add(0x118).readS32()};
const ep=equipment.get(r.item_id);r.equipment_resource_found=!!ep;
if(ep){r.equipment_positions=safe(()=>vec(ep.add(0x2a8)));r.allowed_set_slots=Array.isArray(r.equipment_positions)?r.equipment_positions.filter(x=>x>=16&&x<=50).map(x=>x-16):null;r.min_level=ep.add(0x18).readS32();r.max_level=ep.add(0x1c).readS32();r.martial_art_demand=safe(()=>vec(ep.add(0x20)));r.sex_demand=safe(()=>vec(ep.add(0x50)));}
else{r.equipment_positions=null;r.allowed_set_slots=null;}
if(r.item_id>=8109958&&r.item_id<=8109962){r.raw_words=Array.from({length:76},(_,j)=>p.add(j*4).readU32());r.icons={b:safe(()=>sso(p.add(0xc0))),c:safe(()=>sso(p.add(0xd0))),d:safe(()=>sso(p.add(0xe0))),z:safe(()=>sso(p.add(0xf0)))};}
rows.push(r);if(rows.length===250){send({kind:'fashion_catalog_batch',rows});rows=[];}
}if(rows.length)send({kind:'fashion_catalog_batch',rows});send({kind:'fashion_catalog_done',count:n});
}catch(e){send({kind:'fashion_catalog_failed',error:String(e)});}
})();
