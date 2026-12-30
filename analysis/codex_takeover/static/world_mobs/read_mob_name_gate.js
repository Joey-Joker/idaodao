// Pure memory reads only. No native calls/hooks/writes/observer lifecycle.
// Parent supplies NPC_HEAD_RIDS (decimal strings) and optional TEMPLATE_IDS.
(() => {
const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at=va=>base.add(va-0x400000),safe=f=>{try{return f();}catch(e){return null;}};
const ids=new Set(globalThis.NPC_HEAD_TEMPLATE_IDS||[20105028]);
const rids=globalThis.NPC_HEAD_RIDS||[];
function sso(p){const t=p.add(15).readU8(),n=t&128?p.add(8).readU32():15-t;if(n<0||n>4096)return null;return n?(t&128?p.readPointer():p).readUtf8String(n):'';}
function qs(p){const q=p.readPointer();if(q.isNull())return null;for(let n=0;n<256;n++)if(q.add(n).readU8()===0)return q.readUtf8String(n);return null;}
function unit(m,rid){const n=m.add(0xa0).readU32(),b=m.add(0x98).readPointer();if(n<1||n>100000)return null;const end=b.add(n*8).readPointer();let q=b.add(Number(BigInt(rid)%BigInt(n))*8).readPointer();const seen=new Set();while(!q.isNull()&&!q.equals(end)&&!seen.has(String(q))&&seen.size<1000){seen.add(String(q));if(q.readU64().toString()===rid)return q.add(8).readPointer();q=q.add(0x10).readPointer();}return null;}
try{
 const world=at(0x6ee5058).readPointer(),manager=world.add(0x78).readPointer(),npcTable=world.add(0x2f8).readPointer(),b=npcTable.add(0x78).readPointer(),e=npcTable.add(0x80).readPointer(),n=e.sub(b).toInt32()/0x288;
 if(!Number.isInteger(n)||n<0||n>200000)throw Error('NpcTable bounds');
 const resources=[];
 for(let i=0;i<n;i++){const row=b.add(i*0x288),id=row.readU32();if(ids.has(id))resources.push({id,row:String(row),name:safe(()=>qs(row.add(0x10))),type:row.add(0x30).readS32(),npcShowType:row.add(0x34).readS32(),showNamePanel:row.add(0x1a4).readU8()});}
 const rows=[];
 for(const rid of rids){const u=unit(manager,rid);if(u===null){rows.push({rid,absent:true});continue;}
  const label=u.add(0x600),state=u.add(0xe48).readPointer();
  rows.push({rid,unit:String(u),template3798:safe(()=>u.add(0x3798).readS32()),npcShowType3838:safe(()=>u.add(0x3838).readS32()),
   counter1_B88:u.add(0xb88).readS32(),counter2_B8C:u.add(0xb8c).readS32(),mode3_B90:u.add(0xb90).readU8(),resourceMode0_B91:u.add(0xb91).readU8(),flagsBC4:u.add(0xbc4).readU32(),modeBEC:u.add(0xbec).readS32(),
   stateE48:String(state),stateGetterBytes:safe(()=>Array.from(new Uint8Array(state.readPointer().add(0x10).readPointer().readByteArray(8)),x=>x.toString(16).padStart(2,'0')).join('')),
   labelEnable9:label.add(9).readU8(),labelNameFlag58:label.add(0x58).readU8(),labelText60:safe(()=>sso(label.add(0x60))),labelRequestedAC:label.add(0xac).readU8(),labelHPFlag120:label.add(0x120).readU8(),modelReadyC28:safe(()=>u.add(0x578).readPointer().add(0xc28).readU8()),viewVisible2C:safe(()=>u.add(0x578).readPointer().add(0x2c).readU8())});
 }
 const settings=at(0x67f0fd0).readPointer();
 send({kind:'world_mob_name_gate',resources,rows,globalNameSettings:{object:String(settings),talkableNPC_1A6:safe(()=>settings.add(0x1a6).readU8()),attackNPC_1A7:safe(()=>settings.add(0x1a7).readU8()),specialNPC_1AB:safe(()=>settings.add(0x1ab).readU8()),globalHideName180:safe(()=>at(0x67ed180).readU8()),globalDebugForceName4AC:safe(()=>at(0x67ed3e0).readPointer().add(0x4ac).readU8())}});
}catch(e){send({kind:'world_mob_name_gate_error',error:String(e)});}
})();
