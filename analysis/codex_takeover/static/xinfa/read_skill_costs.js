'use strict';
// Passive SkillClientTable reads; original302CB4C..CBA0 reads these costs.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const world=base.add(0x6ae5058).readPointer(),table=world.add(0x1a8).readPointer();
 const begin=table.add(0x78).readPointer(),end=table.add(0x80).readPointer();
 const count=end.sub(begin).toInt32()/0x100;
 if(!Number.isInteger(count)||count<1||count>200000)throw Error('SkillClientTable bounds');
 const hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n))).map(x=>x.toString(16).padStart(2,'0')).join('');
 let rows=[],matched=0;
 for(let i=0;i<count;i++){
  const p=begin.add(i*0x100),id=p.readU32();
  if(!String(id).startsWith('190'))continue;
  rows.push({id,raw:hex(p,0x100),cost_xiuwei:p.add(0x44).readS32(),required_actor_level:p.add(0x38).readS32()});matched++;
  if(rows.length===100){send({kind:'xinfa_skill_client_rows',rows});rows=[];}
 }
 if(rows.length)send({kind:'xinfa_skill_client_rows',rows});
 send({kind:'xinfa_skill_client_done',count,matched,scope:'original SkillClientTable190... prefix including all heart skill IDs; raw authoritative'});
})();
