"""Create a local reviewable coverage/rule report, without touching saves."""
from pathlib import Path
import hashlib,json
from native_all_dungeon_content import playable_maps,content,kuilei_arena
from native_all_instance_admission import AllInstanceAdmission
from native_all_dungeon_attacks import recommendation
from native_all_dungeon_rewards import reward_policy_summary

HERE=Path(__file__).resolve().parent

def main():
    # 固定在北京时间周五中午，清单只描述开放时段内的准入条件。
    admission=AllInstanceAdmission(wall_clock=lambda:1796961600);maps=[];fallbacks=[]
    for mid in sorted(playable_maps()):
        c=content(mid);entry=admission.resolve_map(mid)
        quote=admission.quote_entry(dict(actor_id=1,level=200),entry['plane_id'])
        if mid==10127:
            entry['reference_minimum_level']=kuilei_arena()['entry']['reference_minimum_level']
            entry['opening_hours']='北京时间每周五至周日每日12:00至24:00'
        bosses=[]
        for b in c['bosses']:
            scripted=mid==10127 or (mid==10899 and b['boss_id'] in (1,2))
            fallback=not scripted and not recommendation(mid,b['boss_id'])['safe_direct_attacks']
            if fallback:fallbacks.append(dict(map_id=mid,boss_id=b['boss_id'],name=b['name']))
            bosses.append(dict(id=b['boss_id'],name=b['name'],template=b['template_id'],max_hp=b['max_hp'],
                original_attributes=b['original_definition']['attributes'],
                original_position=b['position'],
                placement=b.get('placement'),differences=b.get('differences',[]),
                offline_fallback_attack=fallback))
        maps.append(dict(map_id=mid,name=c['name'],entry=entry,allowed_at_level_200=quote['allowed'],
            overrides=quote['policy_overrides'],bosses=bosses,rewards=reward_policy_summary(mid)))
        if mid==10127:
            maps[-1]['differences']=c['differences']
    report=dict(schema='offline-all-dungeon-integration-review',version=1,maps=maps,
        total_maps=len(maps),total_encounters=sum(len(m['bosses']) for m in maps),
        original_attribute_policy='original_hp_attack_defense_no_scaling_no_damage_compensation',
        offline_fallback_attacks=fallbacks,
        verification='Read offline_regression_latest.json and live validation records separately. This report is source coverage, not a manual playtest claim.')
    path=HERE/'static/dungeons/all_dungeon_integration_review.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    lines=['全部话本离线规则及覆盖清单（2026-12-12）','',
        f"共{len(maps)}张话本地图及难度变体，{report['total_encounters']}个首领条目，含九华周常傀儡杀场。",
        '多数首领沿用原模板属性。资料另列的血量和单人补充规则见导航内的各图说明。',
        '离线允许一个角色独自进入组队、团队话本。傀儡杀场按资料限80级及以上，北京时间周五至周日每日12:00至24:00开放。',
        '傀儡杀场首关十三号满血250万，90%起靠近餐桌用导航投食。每周首次通关从兑换券和四至六级灵玉中抽一件绑定物品，周一零点重置。',
        '旧版/隐藏、缺NPC入口的地图可用根目录“打开离线话本导航.cmd”。本机网页只控制当前角色。',
        '次数：离线不消耗原版周次数。11624、11625缺失剧情进度时，仅替代原任务10391的两处门槛。',
        '', '与原版不能核实的差异（不能将本版称为完整原服务端）：',
        '1. 首领按客户端名单依次生成；双姝分别依次战斗，最后一名结算一次该组奖励。',
        '2. 已对应资料的首领按各自规则转阶段。未单独配置的战斗沿用60%、30%的通用阶段设置。',
        '   编译脚本中的复杂机关、随机刷怪、召唤、多人配合、特殊增益/控制尚未完整还原。',
        '3. 可解析的原直接伤害技能沿用原参数。'+str(len(fallbacks))+'个战斗条目暂用有标记的原谢晋普攻作为替代，仍使用该首领原攻防。',
        '   伤害公式本身为基于原参数重建的离线公式，不能声称与官方逐点相同。',
        '4. 优先使用原奖励组、包、权重、次数及物品模板；具体随机执行算法为离线规则。',
        '   10899按原脚本奖励关联在最终首领结算；11517使用已恢复的原NPC奖励符号6541/6542/6543。',
        '   10220、10221未找到原奖池，各图最后一名固定1个绑定砭石残片150263，属于明确替代奖励。',
        '   其他缺少原UI奖池的条目，从有来源的原脚本实物候选中等概率给1件绑定物品，并在JSON中逐项记录。',
        '   尚未恢复原装备随机词缀和共享分配资格；原type2货币未映射为虚构物品或钱包收入。',
        '5. 心剑10190—10193已接入原混沌保留图的离线流程：每场两波心魔（3/5只）、三场随机首领和原生随机天气；32心魔、38首领，106—194级原属性合成。',
        '   新挑战保存抽取计划，死亡重开本场，原固定三首领存档沿用旧流程。波数、抽取、合成为离线规则；天气伤害、条件AI、燕南飞交互及其他心剑层未恢复。',
        '6. 原空原型地图11606、11607、11611使用对应同难度话本原模板重建竞技场，地点取各图自身原位置。',
        '   11611未找到原事件逻辑号，仅显示退出控件，不伪造原剧情事件。',
        '7. 挑战苍梧城修正为该难度原201600xx模板；此前与普通版共享模板属于历史重建差异。',
        '', '存档：击杀、通关和已抽取掉落原子保存；满包奖励进入待领取队列，腾出空间后自动发放。',
        '完整原始属性、每图入口条件、位置选择差异、替代普攻名单及奖励政策：',str(path),'',
        '本清单统计离线配置。客户端实机验收进展见机制台账。','',
        '地图清单（地图号 | 名称 | 最低等级 | 首领条目数 | 离线血量范围）']
    for m in maps:
        gates=[int(c['params']['Param1']) for c in m['entry']['conditions'] if c['type']=='E_ICT_LEVEL']
        if m['map_id']==10127:gates.append(m['entry']['reference_minimum_level'])
        hp=[b['max_hp'] for b in m['bosses']]
        if m['map_id']in(10190,10191,10192,10193):
            lines.append(f"{m['map_id']} | {m['name']} | {max(gates,default=1)} | 3场随机首领 | 106—194级原等级属性合成")
            lines.append('  场地地图坐标：'+'；'.join(f"第{i+1}场（{round(b['original_position']['x']/100)}，{round(b['original_position']['y']/100)}）"for i,b in enumerate(m['bosses'])))
            continue
        lines.append(f"{m['map_id']} | {m['name']} | {max(gates,default=1)} | {len(hp)} | {min(hp)}—{max(hp)}")
        lines.append('  首领地图坐标：'+'；'.join(
            b['name']+f"（{round(b['original_position']['x']/100)}，{round(b['original_position']['y']/100)}）"
            for b in m['bosses']))
    (HERE/'ALL_DUNGEONS_OFFLINE_RULES_CURRENT.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(json.dumps(dict(maps=len(maps),encounters=report['total_encounters'],fallback_attacks=len(fallbacks),report_sha256=hashlib.sha256(path.read_bytes()).hexdigest())))

if __name__=='__main__':main()
