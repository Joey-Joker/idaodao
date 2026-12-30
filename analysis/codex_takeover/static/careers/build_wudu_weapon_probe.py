from pathlib import Path
p=Path('analysis/codex_takeover/static')
s=(p/'items/read_weapon_child_resources.js').read_text(encoding='utf-8-sig')
s=s.replace('// Pure read for current 2739 session, guarded by proven actor vtable; no calls/hooks/writes.','// Pure read of current world unit and its actual render actor; no calls/hooks/writes.')
s=s.replace("const actor=ptr('0xcdcd0000');", "const unit=at(0x6ee5058).readPointer().add(0x130).readPointer(),actor=unit.add(0x578).readPointer();")
s=s.replace("kind:'weapon_child_resource_snapshot',actor:","kind:'wudu_weapon_children',unit:String(unit),battleState:unit.add(0xeb0).readS32(),weaponState:unit.add(0x32c0).readS32(),actor:")
s=s.replace("kind:'weapon_child_resource_snapshot_error'","kind:'wudu_weapon_children_error'")
t=(p/'careers/read_career_rush.template.js').read_text(encoding='utf-8-sig')
t=t.replace('__TARGETS__','[{career:5,skill:17105001,behavior:171051}]')
t=t.replace("kind:'career_rush_behavior'","kind:'wudu_weapon_behavior'").replace("kind:'career_rush_scan_done'","kind:'wudu_weapon_probe_done'")
t=t.replace('if(![3,5,6,80].includes(type))continue;', 'if(![1,2,0x17,0x18,0x19,0x5f].includes(type))continue;')
t=t.replace("if(type===80)x.adjustLength=ev.add(20).readFloat();", """const str=off=>{const q=ev.add(off).readPointer();return q.isNull()?null:q.readCString();};
     x.vtableVA=String(ev.readPointer().sub(base).add(0x400000));
     if(type===1)x.words=Array.from({length:16},(_,i)=>ev.add(i*4).readU32());
     if(type===2||type===0x5f)x.state=ev.add(20).readU32();
     if(type===0x17)Object.assign(x,{state:ev.add(20).readU32(),weapon:str(24),entity:ev.add(32).readU32(),visible:ev.add(36).readU8(),revert:ev.add(37).readU8(),listenInterrupt:ev.add(38).readU8()});
     if(type===0x18||type===0x19)Object.assign(x,{newEntity:str(24),weapon:str(32),newMount:str(40)});""")
(p/'careers/read_wudu_weapon_state.js').write_text(s+'\n'+t,encoding='utf-8')
