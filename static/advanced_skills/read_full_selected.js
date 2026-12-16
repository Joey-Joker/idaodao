// Parent-coordinated pure snapshot only.
try {send({kind:'advanced_skill_full',read_only:true,snapshot:readAdvancedSkillResources(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(error){send({kind:'advanced_skill_full_error',error:String(error)});}
