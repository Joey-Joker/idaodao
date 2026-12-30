try {send({kind:'wudu_regeneration_resources',read_only:true,snapshot:readWuduRegenerationResources(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(error){send({kind:'wudu_regeneration_resources_error',error:String(error)});}
