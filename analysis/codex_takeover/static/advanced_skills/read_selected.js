// Only parent-coordinated bounded resource reads; no hooks or client calls.
(() => {
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base;
 const ids=[17104001,17111001,17131101];
 try {
  send({kind:'advanced_skill_statements',read_only:true,snapshot:readSkillStatementResources(base,ids)});
  send({kind:'advanced_skill_definitions',read_only:true,snapshot:readAllCareerSkillSnapshot(base,ids)});
 }catch(error){send({kind:'advanced_skill_read_error',error:String(error)});}
 send({kind:'advanced_skill_read_done'});
})();
