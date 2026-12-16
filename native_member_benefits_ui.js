// 已确认的离线会员显示：原函数入口、精确字节、指定文案键。
(() => {'use strict';
 const base=Process.getModuleByName('WuXia_Client_dx12.exe').base,at=v=>base.add(v-0x400000);
 const guards=[[0x280eef0,'40574883ec20488b157b616d04488bf9488b42104c8b4218'],
               [0x1f91510,'40565741564883ec4048c7442420feffffff48895c246048']];
 const labels={
  UI_BACKFLOWPANEL_MEMBERSHIP_LV_DOWN_TIPS:'本地会员经验累计不衰减，等级不会因时间降低。',
  STR_CASH_DART_BENEFIT_PERIOD:'离线常开；会员普通镖车自动升级概率10%。',
  UI_BACKFLOWPANEL_MEMBERSHIP_BENEFIT_DETAIL_TIPS:'会员身份倍率按等级为2、3、4、5、10倍。镖师、捕快和游侠选择倍率；本地暗杀按接单时等级自动使用倍率。材料、活力和奖励按该玩法原有项目同倍率计算，任务中途升级不改变已接任务。',
  OFFLINE_MEMBERSHIP_QUOTA_TIPS:'本地收益和赠与不设每日额度。',
  OFFLINE_MEMBERSHIP_CASH_TIPS:'会员普通镖车10%概率自动升级为现金镖车，接镖时固定结果；完成现金镖奖励10个本地现金镖券，再按本次倍率计算。'
 };
 let attempts=0,installed=false;
 function install(){
  if(installed)return;
  const matches=guards.every(([va,want])=>Array.from(new Uint8Array(at(va).readByteArray(want.length/2)),v=>v.toString(16).padStart(2,'0')).join('')===want);
  if(!matches){if(++attempts<180)setTimeout(install,500);else send({kind:'member_offline_ui_unavailable',reason:'original_entry_byte_guard'});return;}
  const text=Object.fromEntries(Object.entries(labels).map(([key,value])=>[key,Memory.allocUtf8String(value)]));
  const seen=new Set();
  // 原函数仅返回现金镖活动是否开启。离线服务采用用户确认的常开10%规则。
  Interceptor.attach(at(0x280eef0),{onLeave(result){result.replace(1);}});
  // 原1F91510返回只读UTF-8 const char*；由本脚本持有替换文案的生命周期。
  Interceptor.attach(at(0x1f91510),{
   onEnter(args){this.localText=null;if(!args[1].isNull()){const key=args[1].readUtf8String();if(Object.prototype.hasOwnProperty.call(text,key)){this.localText=text[key];if(!seen.has(key)){seen.add(key);send({kind:'member_offline_text_projected',key});}}}},
   onLeave(result){if(this.localText!==null)result.replace(this.localText);}
  });
  installed=true;send({kind:'member_offline_ui_ready',cash_probability_percent:10,experience_decay:false});
 }
 install();
})();
