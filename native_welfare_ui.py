"""在现有共享编译器处替换完整原福利 Lua 配置，展示已授权的离线规则。"""
from pathlib import Path
import hashlib,json
from monthly_welfare_protocol import FIRST_POINTS,MONTHLY_POINTS
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/welfare/Common_65172470.bin'
SHA='2e2c219edaa4dd103f75491debc55da14dfd3894f4a0894f564460d0bf69956c'
def configuration():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('原福利Lua配置已改变')
    suffix='''
-- 本地福利规则，由本地服务保存领取事务。
local offline_member_multiples={2,3,4,5,10}
for level,row in ipairs(TianYaMembershipRewards) do
 local multiple=offline_member_multiples[level]
 local identity_tips="镖师、捕快和游侠可选最高"..multiple.."倍消耗和奖励；本地暗杀按接单时会员等级自动使用"..multiple.."倍。任务中途升级不改变已接任务的消耗和奖励。"
 row.rewards[1].desc="身份玩法最高"..multiple.."倍消耗和奖励"
 row.rewards[1].tips="UI_BACKFLOWPANEL_MEMBERSHIP_BENEFIT_DETAIL_TIPS"
 local quota=row.rewards[2]
 quota.desc="本地收益与赠与不设每日额度"
 quota.cond1=nil
 quota.cond2=nil
 quota.condText=nil
 quota.condTips=nil
 quota.tips="OFFLINE_MEMBERSHIP_QUOTA_TIPS"
 row.rewards[5].desc="普通镖车10%概率自动升级为现金镖车"
 row.rewards[5].tips="OFFLINE_MEMBERSHIP_CASH_TIPS"
 row.tips=identity_tips.."<br>会员等级礼每级限领一次；每日礼最多累计3天。<br>收益和赠与不设每日额度。现金镖自动升级概率为10%。"
end
function get_bind_info()
 return {reward_first={type=qs.CONT_SLOT_ITEM,id=2491383,count=FIRST_POINTS,name="绑定点券"},
         reward_monthly={type=qs.CONT_SLOT_ITEM,id=2491379,count=MONTHLY_POINTS,name="绑定点券"}}
end
function ShowNewMembershipTips()
 qs.SetCommonTipsWidth(350,7)
 qs.AddCommonTipsText("本地天涯会员","#ffffff",20,"$NormalTitleFont",true)
 qs.AddCommonTipsText("经验按本地商城实际点券消费累计。绑定点券消费不计入。","#ffffff",16,"$NormalFont",true,0)
 qs.AddCommonTipsText("五级门槛：5万、20万、45万、80万、200万。等级奖励和每日礼沿用原表。","#ffffff",16,"$NormalFont",true,0)
 qs.AddCommonTipsText("每日礼最多累积3天，等级礼每级限领一次。","#61f09d",14,"$NormalFont",true)
 qs.AddCommonTipsText("经验累计不衰减。身份倍率沿用原表：2、3、4、5、10倍；收益与赠与不设每日额度。","#ffffff",14,"$NormalFont",true,0)
 qs.AddCommonTipsText("会员普通镖车有10%概率自动升级为现金镖，完成可获10个本地现金镖券，再按接单倍率计算。","#ffffff",14,"$NormalFont",true,0)
 qs.CompleteCommonTips()
end
function ShowOfflineWelfareInfo()
 qs.SetCommonTipsWidth(520,7)
 qs.AddCommonTipsText("本地福利说明","#ffffff",20,"$NormalTitleFont",true)
 qs.AddCommonTipsText("每日签到按原表发奖，签到礼按六档等级奖池开箱；需要6个空背包格。补签未开放。","#ffffff",16,"$NormalFont",true,0)
 qs.AddCommonTipsText("会员经验按本地商城实际点券消费累计，五级门槛为5万、20万、45万、80万、200万。每日礼包最多积累3天。","#ffffff",16,"$NormalFont",true,0)
 qs.AddCommonTipsText("每月福利无需绑定手机号：首次礼1000绑定点券，每月礼300绑定点券，按角色保存。","#61f09d",16,"$NormalFont",true,0)
 qs.AddCommonTipsText("会员身份倍率沿用原表，接单时固定。普通镖车自动升级现金镖概率10%，完成奖励本地现金镖券。收益和赠与不设每日额度。","#ffffff",16,"$NormalFont",true,0)
 qs.AddCommonTipsText("会员及签到礼保留原奖励和概率；已确认的官方额外稀有掉落限额暂不启用，签到限时活力药永久保存。","#ffffff",16,"$NormalFont",true,0)
 qs.AddCommonTipsText("节日福利遵循原活动日期，过期活动不发奖。","#ffffff",16,"$NormalFont",true,0)
 qs.CompleteCommonTips()
end
'''.replace('FIRST_POINTS',str(FIRST_POINTS)).replace('MONTHLY_POINTS',str(MONTHLY_POINTS))
    new=raw+suffix.encode('utf8')
    return dict(id='offline-welfare-rules-v1',policy='human-approved-local-membership-and-monthly-welfare',
        calls=[dict(return_va=0x21082b6,call_va=0x21082b1,expected='e8ea966801'),dict(return_va=0x2246b86,call_va=0x2246b81,expected='e81aae5401')],
        original=list(raw),replacement=list(new),source_sha256=SHA,replacement_sha256=hashlib.sha256(new).hexdigest())
def processor_source():
    return ';{const r=globalThis.__offlineLuaSourceProcessors.register('+json.dumps(configuration(),separators=(',',':'))+');if(!r.ok)throw Error("福利配置源注册失败:"+JSON.stringify(r));}\n'+(HERE/'native_member_benefits_ui.js').read_text('utf8')
