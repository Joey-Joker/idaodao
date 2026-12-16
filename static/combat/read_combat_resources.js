// Pure helper only. Parent provides existing readAllCareerSkillSnapshot and
// readSkillStatementResources in its coordinated owned observation; no autorun,
// native calls, hooks, process writes, UI actions, or attachment here.
function readCombatResourceSnapshot(base) {
  const ids=[17106501,26262,17100001,17100101,17100201,17100301,17105001,17106001,17107001,
    62105,26261,62805,62600,62400,62350,62340,
    61001,61535,61555,61565,61545,66618,70020,
    66601,66576,66602,66610,66515];
  if(typeof readAllCareerSkillSnapshot!=='function'||typeof readSkillStatementResources!=='function')
    throw Error('Load original pure skill/statement read helpers first');
  // Read declared subSkills AND exact dynamic CastSkill child references to a
  // bounded closure. Dependency discovery is not expression execution: inspect
  // both conditional/unconditional frames without pretending conditions pass.
  const skillRows=new Map(),statementRows=new Map(),queried=new Set(),missing=new Set(),passes=[];
  let pending=ids.slice(),limited=false;
  for(let depth=0;pending.length&&depth<8;depth++){
    if(queried.size+pending.length>256){limited=true;break;}
    pending.forEach(id=>queried.add(id));
    const skills=readAllCareerSkillSnapshot(base,pending);
    if(skills.truncated)throw Error('Original combat skill dependency read truncated');
    for(const row of skills.rows){skillRows.set(row.id,row);queried.add(row.id);missing.delete(row.id);}
    for(const id of skills.missing||[])missing.add(id);
    if(skillRows.size>256)throw Error('Combat dependency row bound exceeded');
    const wanted=Array.from(skillRows.keys()).filter(id=>!statementRows.has(id));
    const statements=readSkillStatementResources(base,wanted);
    for(const row of statements.rows)statementRows.set(row.id,row);
    const discovered=new Set();
    for(const row of statements.rows)for(const fn of Object.values(row.functions||{}))for(const frame of fn.frames||[])
      for(const kind of ['conditions','operations'])for(const cell of frame[kind]||[]){
        if(cell.operation_name!=='CastSkill')continue;
        const operand=(cell.operand_strings||[]).find(a=>a.offset===0x28);
        if(!operand||typeof operand.value!=='string'||!/^\d+$/.test(operand.value))continue;
        const id=Number(operand.value);
        if(Number.isInteger(id)&&id>0&&id<=0x7fffffff&&!queried.has(id))discovered.add(id);
      }
    pending=Array.from(discovered);
    passes.push({depth,requested:skills.requested,skills:skills.rows.length,statements:statements.rows.length,dynamic_children:pending.slice()});
  }
  if(pending.length)limited=true;
  return {requested:ids,skills:{rows:Array.from(skillRows.values()),missing:Array.from(missing),truncated:limited},
    statements:{rows:Array.from(statementRows.values()),missing:Array.from(missing)},passes,unresolved_dynamic_children:pending,
    scope:'Pure bounded subSkills plus numeric CastSkill dependency closure; no AI/conditions/expression execution or damage simulation'};
}
