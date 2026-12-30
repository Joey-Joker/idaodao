const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(__dirname+'/read_combat_resources.js','utf8');
function check(chainLimit=false){
  const context={};
  context.readAllCareerSkillSnapshot=(base,ids)=>({requested:ids.length,rows:[...new Set([...ids,...(ids.includes(17105001)?[99991]:[])])].map(id=>({id})),missing:[],truncated:false});
  context.readSkillStatementResources=(base,ids)=>({rows:ids.map(id=>{
    let child;
    if(chainLimit&&id>=17106501&&id<17106530)child=id+1;
    else if(id===17106501)child=17106502;
    else if(id===17106502)child=17106001;
    return {id,functions:{LogicFunc:{frames:child?[{conditions:[],operations:[{operation_name:'CastSkill',operand_strings:[{offset:40,value:String(child)}]}]}]:[]}}};
  }),missing:[]});
  vm.createContext(context);vm.runInContext(source,context);
  return context.readCombatResourceSnapshot(null);
}
let result=check();
assert.equal(result.skills.truncated,false);
assert(result.skills.rows.some(r=>r.id===99991));
assert(result.statements.rows.some(r=>r.id===99991));
assert(result.skills.rows.some(r=>r.id===17106502));
assert.equal(result.passes.length,2);
assert.equal(result.unresolved_dynamic_children.length,0);
result=check(true);
assert.equal(result.skills.truncated,true);
assert.equal(result.passes.length,8);
assert(result.unresolved_dynamic_children.length>0);
console.log('Pure reader dependency closure/cycle/depth tests passed; no client accessed.');
