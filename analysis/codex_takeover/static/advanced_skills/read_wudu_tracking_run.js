try {send({kind:'wudu_tracking_resources',read_only:true,snapshot:readWuduTrackingResources(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
catch(error){send({kind:'wudu_tracking_resources_error',error:String(error)});}
