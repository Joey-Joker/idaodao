// Pure memory traversal of original NPC units and their inline head label.
// No hooks/native calls/writes. Exact lookup layout:1A52550.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
const rids=globalThis.NPC_HEAD_RIDS||['726611441560162','829136233986616'];
function sso(p){const tag=p.add(15).readU8(),n=tag&128?p.add(8).readU32():15-tag;if(n<0||n>4096)return null;return n?(tag&128?p.readPointer():p).readUtf8String(n):'';}
function lookup(manager,rid){const n=manager.add(0xa0).readU32(),b=manager.add(0x98).readPointer();if(n<1||n>100000)return null;const sentinel=b.add(n*8).readPointer();let p=b.add(Number(BigInt(rid)%BigInt(n))*8).readPointer();const seen=new Set();while(!p.isNull()&&!p.equals(sentinel)&&!seen.has(String(p))&&seen.size<1000){seen.add(String(p));if(p.readU64().toString()===rid)return p.add(8).readPointer();p=p.add(0x10).readPointer();}return null;}
function state(unit){const label=unit.add(0x600),iface=unit.add(0x20).readPointer(),view=unit.add(0x578).readPointer();return {object:String(unit),vtable:String(unit.readPointer()),
 secondaryVtable:String(iface),secondaryV190:safe(()=>String(iface.add(0x190).readPointer())),secondaryV1A0:safe(()=>String(iface.add(0x1a0).readPointer())),secondaryV258:safe(()=>String(iface.add(0x258).readPointer())),
 viewActor578:String(view),viewVtable:safe(()=>String(view.readPointer())),viewV158:safe(()=>String(view.readPointer().add(0x158).readPointer())),viewV4C0:safe(()=>String(view.readPointer().add(0x4c0).readPointer())),viewFlag17D9:safe(()=>view.add(0x17d9).readU8()),
 viewHeadReadyC28:safe(()=>view.add(0xc28).readU8()),viewVisible2C:safe(()=>view.add(0x2c).readU8()),stateE48:String(unit.add(0xe48).readPointer()),
 stateE48Vtable:safe(()=>String(unit.add(0xe48).readPointer().readPointer())),stateE48TypeGetter:safe(()=>String(unit.add(0xe48).readPointer().readPointer().add(0x10).readPointer())),stateE48TypeGetterBytes:safe(()=>Array.from(new Uint8Array(unit.add(0xe48).readPointer().readPointer().add(0x10).readPointer().readByteArray(16)),x=>x.toString(16).padStart(2,'0')).join('')),
 updateFlagC8C:unit.add(0xc8c).readU8(),headTemplate1048:unit.add(0x1048).readS32(),label_setup_8:label.add(8).readU8(),
 name_gate_counter_1:unit.add(0xb88).readS32(),name_gate_counter_2:unit.add(0xb8c).readS32(),name_gate_mode3:unit.add(0xb90).readU8(),name_gate_mode0:unit.add(0xb91).readU8(),
 gate_state_bec:unit.add(0xbec).readS32(),flags_bc4:unit.add(0xbc4).readU32(),
 label_inline:String(label),label_initialized_9:label.add(9).readU8(),label_render_object:String(label.add(0x38).readPointer()),label_flag58:label.add(0x58).readU8(),label_text60:safe(()=>sso(label.add(0x60))),label_requested_visible_ac:label.add(0xac).readU8(),
 label_flag120:label.add(0x120).readU8(),label_flag208:label.add(0x208).readU8(),label_flag20b:label.add(0x20b).readU8(),label_flag220:label.add(0x220).readU8()};}
try{const world=at(0x6ee5058).readPointer(),m=world.add(0x78).readPointer(),rows=[];for(const rid of rids){const u=lookup(m,rid);rows.push({rid,state:u?safe(()=>state(u)):null});}const player=world.add(0x130).readPointer();send({kind:'npc_label_visibility',rows,player:player.isNull()?null:safe(()=>state(player)),fighterCampMode21D8:safe(()=>at(0x67ef938).readPointer().add(0x21d8).readU8()),debugForceName4AC:safe(()=>at(0x67ed3e0).readPointer().add(0x4ac).readU8())});}
catch(e){send({kind:'npc_label_visibility_error',error:String(e)});}
})();
