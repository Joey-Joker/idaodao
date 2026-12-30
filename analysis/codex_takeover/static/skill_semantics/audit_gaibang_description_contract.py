"""丐帮当前原文逐项对照、临时存档实际入口及来源指纹。"""
from pathlib import Path
import hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import audit_description_forms as forms
from native_gaibang_mechanics import LOCAL_RULES
from native_gaibang_zuiyin import LOCAL_RULES as ZUIYIN_LOCAL_RULES

ROOTS={
13101001:'真实三次输入；每式命中25力；压制/末掌击退；满力扣100一次和1.5倍。LOCAL首次命中与地形/Store同事务，沿双方连线拉到100cm内，原200cm施放范围不变。',
13103001:'初段击飞与10力；不可击飞目标同事务地形后撤；15秒二按且保留CD；满力1.5倍/非玩家再2倍。LOCAL后撤300cm、各诀要二段蓄劲均为本地800ms、七杀对非玩家为4倍。',
13108001:'七个原阶段中起手无伤害，其余六击每次命中+10技。所有诀要的霸体和20%减伤按前三个伤害阶段截止，当前为3.2秒。',
13102101:'原抓取目标300cm内才结算；LOCAL目标圆300×1.18=354cm、同层高度300cm；每次命中共+50技，满技每目标额外半击。霸体触发金刚碎。武曲施展期间自身获得霸体。饮血阈值20%、必会心与精英终结消费者保留。',
13112001:'喝酒恢复20%定力、各2层醉意酒劲、30秒；同源每层外攻/格挡2%。原前摇1000ms、武曲500ms。二按LOCAL前方500cm所选目标扣50定力、不扣HP。七杀/破军80秒内可直接喷酒，普通调息后可再喷；命中非玩家各获4层醉意、酒劲。',
13106001:'真实解控/定力全满、内息120；后撤走原地形发包。LOCAL0.8秒90%减伤及免控；实际7秒速度倍率2.25、+25力；到期复原且失败Store回滚。',
13115001:'普通一击、满技或七杀两击；当前100%额外伤害将第二段生命伤害类型/常数/系数投影为本体，保留原追加动作与定力字段；完整命中+50技一次，满技压制/追加击飞，武曲单目标只加倍满技追加段。',
13117001:'真实原1500cm地形移动包与原来源伤害、命中击倒/50力；低空和客户端物理到达仍单列未验。',
13110001:'各6层醉意酒劲、30秒；15秒满力满技且不耗费。真实NPC与双连接切磋/联赛敌方真人受击格反闪躲/范围控制，成功控制计数减CD；二按前方范围伤害、解压制/击飞。LOCAL半径500cm、每多一名实际命中+10%伤害。',
13123001:'力9/技10上限100；满资源仅下一次对应技能消费100，醉饮15秒免扣；旧统一每击双资源收益及重复原CostExtra均由声明消费者抑制。',
13400001:'复用已授权GaibangXP原多段范围伤害及一次500杀意结算；专项原入口/存档/重复请求验证。',
13118001:'原三次输入分组；第三式真实正伤害阶段+50技、重置虎尾。LOCAL烂醉时每式拆成两次各50%原系数、间隔0.18秒，总系数不变；到期恢复。',
13121001:'普通叶原FIST7/.26，命中25力、珑铸+14%会心；真实倒地/浮空及门派疾奔时双倍并击飞。通用疾奔读取原1105013/11028的同场景有效来源；鹰扬读取原Common1114001对自身添加且Entry尚未过期的11004。两者保留动作、选敌和定力，按原文使普通生命伤害×2并击飞；真实来源停止/过期即恢复普通叶。',
}
KNACKS={
13112100:'两次施放都从原1000ms缩为500ms，喷酒仍造成定力伤害。',
13112200:'醉饮初段同时发动江湖醉。80秒内自身对怪+12%、队友+6%；队伍按本地同层30米、同名取最高。喷酒实中非玩家获得4层醉意、酒劲。',
13112300:'80秒御伤等级×1.45（实际防御者100→145，到期恢复100）、对怪仇恨×5（本地大量仇恨值）。喷中非玩家获得4层醉意、酒劲；本地前方5米范围内按实际喷中目标每人减醉饮1秒、上限5秒。',
13103010:'武曲命中可击飞目标时，沿用本地0.8秒击飞，并独立压制至1.2秒（原文未给延长值）。二段命中附加原文3秒真气紊乱。',
13103020:'非玩家目标实际伤害倍率4，二段沿用普通后续；玩家与未知身份无此加成。',
13103030:'非控制初放减调息15秒一次，二段沿用首段调息；低气血目标没有额外饮血和必会心。',
13108100:'原七段一次受理。最后一击定力伤害增加50%，气血伤害与普通一致。',
13108200:'六个实际伤害阶段对非玩家的气血倍率均为2，前三击获得20%减伤与霸体。',
13108300:'每一击按实际命中数结算。首个目标按原倍率，每多命中一个目标伤害加10%（本地取值）。',
13115100:'武曲满技追加段实际只命中一个目标时伤害翻倍，多目标时按本体倍率。',
13115200:'非满技须首击命中非玩家才追打并刷新怒扫。两击间隔50ms、末段收招550ms，原组参数按本地毫秒解释；满技会心率增加50个百分点。',
13115300:'满技追加段击飞，伤害按命中玩家数递增，每多一名玩家加10%（本地取值）。多人玩家入口待验。',
13102110:'施展全程霸体；对普通和倒地目标沿用抓取三阶段和10秒调息。',
13102120:'满技触发金刚碎且命中霸体目标时，重击在基础2倍上再乘1.8。',
13102130:'实际饮血命中补满力技/所有门派CD减10秒一次；沿本体真实范围，不额外重复整个范围HP。',
13110001:'实际格反成功控制后离弦距离+700cm/LOCAL15秒。',
13110101:'醉饮状态15秒内，本门技能对非玩家伤害增加50%；移除旧格反降低首领格挡。单目标重置醉拳尚缺独立调息来源，奔雷原调息为0。',
13110201:'主动选区，一段伤害和控制，调息90秒；不产生醉意、醉饮、格反、二段。按实际玩家接触回执递增伤害；成功提交1/2/≥3名玩家后分别给5秒疾奔纵酒、5秒疾奔纵酒霸体、15秒三状态，多人仅减23秒一次。LOCAL选点10米、半径5米、高差3米，沿原虎尾普通系数，每多一名玩家+10%、击飞0.8秒、疾奔2倍；多玩家纵酒沿本地使神龙曳尾破军范围和伤害各1.5倍。',
}
MODULES=[
'static.skill_semantics.test_gaibang_description_contract',
'static.skill_semantics.test_gaibang_mechanics',
'static.skill_semantics.test_gaibang_zuiyin_pojun',
'static.skill_semantics.test_gaibang_fusion_contract',
'static.skill_semantics.test_career_target_conditions',
'static.skill_semantics.test_gaibang_drunk_source_boundary',
'static.skill_semantics.test_gaibang_drunk_history',
'static.skill_semantics.test_gaibang_drunk_world',
'static.skill_semantics.test_gaibang_player_counter',
'static.skill_semantics.test_gaibang_player_counter_area',
'static.skill_semantics.test_gaibang_player_counter_boundaries',
'static.skill_semantics.test_career_sequence',
'static.skill_semantics.test_career_sequence_immunity',
'static.skill_semantics.test_career_support_damage_source',
'static.skill_semantics.test_career_neixi_production',
'static.skill_semantics.test_original_manual_groups',
'static.skill_semantics.test_career_target_motion_bridge',
'static.combat.test_gaibang_xp_dungeon',
'static.combat.test_gaibang_xp_power',
]

TOOLTIPS=ROOT/'tmp/school_original_tooltips_20261202.json'
def snapshot():
    stamps=forms.source_snapshot()
    files=[Path(__file__),TOOLTIPS,ROOT/'static/skill_semantics/school_description_audit_20261107.json',
           *(ROOT/(module.replace('.','/')+'.py') for module in MODULES)]
    for file in files:stamps[file.relative_to(ROOT).as_posix()]=hashlib.sha256(file.read_bytes()).hexdigest()
    return stamps

def main():
    source=json.loads((ROOT/'static/skill_semantics/school_description_audit_20261107.json').read_bytes())
    career=next(c for c in source['careers']if c['career']==3)
    assert {r['skill_id']for r in career['roots']}==set(ROOTS)
    assert {r['group']for r in career['knacks']}==set(KNACKS)
    physical=next(s for s in json.loads(TOOLTIPS.read_bytes())['schools'] if s['career']==3)
    tooltips={r['group']:r for r in physical['knacks']}
    roots={r['skill']:r for r in physical['skills']}
    before=snapshot()
    forms.fixture.fixture.RuntimeTests.setUpClass();profiles=forms.fixture.load_profiles(130)
    observations=[forms.one(profiles,s)for s in forms.cases([3])]
    loader=unittest.TestLoader();cases={}
    def collect(suite):
        for item in suite:
            if isinstance(item,unittest.TestSuite):collect(item)
            else:cases[item.id()]=item
    for name in MODULES:collect(loader.loadTestsFromName(name))
    output=io.StringIO();start=time.monotonic()
    result=unittest.TextTestRunner(stream=output,verbosity=1).run(unittest.TestSuite(cases.values()))
    seconds=time.monotonic()-start;after=snapshot()
    changed={p:dict(before=before.get(p),after=after.get(p))for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)}
    report=dict(schema='gaibang-current-description-contract-v1',date='2026-12-02',career=3,
        roots=[dict(skill_id=i,name=roots[i]['name'],description=roots[i]['detailed'] or roots[i]['short_when_detailed_empty'],actual=actual)
               for i,actual in ROOTS.items()],
        knacks=[dict(knack_id=tooltips[i]['id'],group=i,name=tooltips[i]['name'],description=tooltips[i]['primary_tooltip'],
                     physical_source=tooltips[i]['source'],catalog_text=tooltips[i]['catalog_text'],actual=actual,
                     audit_state='npc_entry_verified' if i in (13108100,13108200,13108300,13112100,13115100,13115200,13102110,13102120,13103010,13103020,13112200,13112300)
                     else 'active_player_area_offline_verified' if i==13110201 else 'drunken_fist_cooldown_pending' if i==13110101 else 'foreign_control_source_pending' if i==13103030 else 'player_entry_pending' if i==13115300 else 'requires_physical_tooltip_review')
                for i,actual in KNACKS.items()],
        local_rules=dict(LOCAL_RULES,zuiyin_pojun=ZUIYIN_LOCAL_RULES),observations=observations,
        validation=dict(tests=result.testsRun,seconds=round(seconds,3),passed=result.wasSuccessful(),
            unique_test_ids=list(cases),output=output.getvalue(),source_stable=not changed,
            cold_entries=len(observations),phase_exceptions=sum(len(r.get('phase_exceptions',()))for r in observations)),
        source_before=before,source_after=after,source_changes=changed,
        remaining=['未做客户端画面/按键或真实物理到达验收；独立醉拳/铁山靠变招动画未恢复。',
            '醉饮格反已验证双连接切磋及联赛敌方真人原受方Store与各连接控制租约；其余技能PvP、原生轻功和客户端控制表现仍未验收。次级击飞沿现有Entry租约安装，不声称独立持久化Store。',
            '敌方醉酒原服务器来源未恢复，当前采用已标明LOCAL的真实喷酒租约；醉饮格反真人专项不代表江湖醉喷酒、其他丐帮主动攻击或全部PvP入口闭合。'],
        real_character_modified=False,release_freeze_updated=False,goal_complete=False)
    path=Path(__file__).with_name('gaibang_description_contract_20261202.json')
    print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
    print(output.getvalue(),flush=True)
    if changed:print('运行期间变化的来源',json.dumps(sorted(changed),ensure_ascii=False),flush=True)
    if not result.wasSuccessful() or changed or report['validation']['phase_exceptions']:raise SystemExit(1)
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':main()
