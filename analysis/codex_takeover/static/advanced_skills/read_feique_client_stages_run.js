try {send({kind:'feique_client_stages',read_only:true,snapshot:readFeiqueClientStages(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(error){send({kind:'feique_client_stages_error',error:String(error)});}
