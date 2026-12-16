// Pure bounded helper; no execution, native calls, hooks, timers or writes.
// Parent supplies already-audited readAllCareerSkillSnapshot and owned process.
function readWorldMobTargetingResources(base) {
 if(typeof readAllCareerSkillSnapshot!=='function')throw Error('Load pure career skill reader first');
 const requested=[17104001,17104101,17104201,17104301,17106001,17106501];
 const snap=readAllCareerSkillSnapshot(base,requested),hex=(p,n)=>Array.from(new Uint8Array(p.readByteArray(n))).map(v=>v.toString(16).padStart(2,'0')).join('');
 return {kind:'world_mob_targeting_snapshot',requested,missing:snap.missing||[],rows:snap.rows.map(r=>{
  const p=ptr(r.definition);if(p.readU32()!==r.id)throw Error('Skill identity changed');
  return {...r,raw_hex:hex(p,0x1a4),raw_size:0x1a4,selection:{...r.selection,
   direction:p.add(0xc8).readS32(),directionParam:p.add(0xcc).readFloat(),
   distanceOffset:p.add(0xd4).readFloat(),directionOffset:p.add(0xd8).readFloat(),
   width:p.add(0xdc).readFloat(),angle:p.add(0xe0).readFloat(),defendRange:p.add(0xe4).readFloat(),
   height:p.add(0xe8).readS32()}};
 })};
}
