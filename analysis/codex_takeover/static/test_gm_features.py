"""GM概览只读取已有进度，材料预设遵守原配置与发放政策。"""
import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gm_features import PRESETS,category,item_catalog,supplement
from native_mall_catalog import MallCatalog
from native_purchase_store import State


class GMFeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog()

    def view(self,state):
        mall=SimpleNamespace(catalog=self.catalog,store=SimpleNamespace(state=state))
        return supplement(mall,dict(level=150,career=5),dict(primary=[1,2,3,4,5]))

    def test_empty_save_is_read_only_and_does_not_initialize_systems(self):
        state=State([],{},{},{},{})
        before=copy.deepcopy(state)
        view=self.view(state)
        details={r['name']:r['detail']for r in view['progression']}
        self.assertEqual(state,before)
        self.assertEqual(details['神兵'],'已激活 0 件 · 注解 0 项')
        self.assertEqual(details['返场活动'],'尚无本角色活动记录')
        self.assertEqual(details['琉璃宝盒'],'心力 0 · 奇珍 0 种 · 已领套系 0 套')
        self.assertEqual(details['书画图鉴'],'已收藏 0 幅 · 已创作 0 幅')
        self.assertEqual(details['须弥山室'],'礼包解锁 0 种 · 已摆放 0 件 · 道具解锁天气 0 款')
        self.assertEqual(details['角色阅历'],'尚无已保存阅历记录')
        self.assertEqual(details['每日必玩'],'尚未初始化本角色周期')
        self.assertEqual(details['盟会'],'尚未加入 · 尚未测卦')
        self.assertEqual(details['帮派'],'尚未加入')
        self.assertEqual(details['帮派申请'],'暂无已保存申请')
        self.assertEqual(details['角色活跃'],'尚未初始化本角色周期')
        self.assertEqual(details['势力任务分配'],'尚未初始化本角色周期')
        self.assertEqual(details['势力日轮'],'尚未初始化本角色周期')
        self.assertEqual(details['成就'],'已完成 0 项 · 条件进度 0 条 · 积分 0 · 评分 0')
        self.assertEqual(details['师妹培养'],'已收养 0 名 · 技能库 0 项 · 收藏卡片 0 张')
        self.assertEqual(details['伙伴培养'],'已解锁 0/11 名 · 阵容 0/7 位 · 装备 0 件 · 派遣 0 项')
        self.assertEqual(details['东陵羽林宫'],'尚无已保存的羽林宫记录')

    def test_new_repair_summaries_use_saved_progress_without_mutating_it(self):
        from achievement_state import initial as initial_achievements
        from achievement_catalog import catalog as achievement_catalog
        from achievement_progress import totals as achievement_totals
        import partner_state
        import yulingong_state

        state=State([],{},{},{},{})
        achievement_id=str(next(iter(achievement_catalog()['definitions'])))
        requirement_id=str(next(iter(achievement_catalog()['requirements'])))
        state.achievements=initial_achievements()
        state.achievements['completed'][achievement_id]=1
        state.achievements['counters'][requirement_id]=3
        state.children['children'].append({})
        state.children['skills']['entries'].append([])
        state.children['cards']['entries'].append({})
        state.partners['owned']['1']=partner_state.new_partner()
        state.partners['battle_array'][0]=1
        state.partners['infight']=1
        state.partners['equipment'].append({})
        state.partners['dispatches']['1']={}
        state.travel['yulingong']=yulingong_state.initial(10)
        state.travel['yulingong'].update(stamina=87,cleared_nodes=[101,102])
        before=copy.deepcopy(state)

        details={r['name']:r['detail']for r in self.view(state)['progression']}
        points,score=achievement_totals(state)

        self.assertEqual(state,before)
        self.assertEqual(details['成就'],f'已完成 1 项 · 条件进度 1 条 · 积分 {points} · 评分 {score}')
        self.assertEqual(details['师妹培养'],'已收养 1 名 · 技能库 1 项 · 收藏卡片 1 张')
        self.assertEqual(details['伙伴培养'],'已解锁 1/11 名 · 阵容 1/7 位 · 装备 1 件 · 派遣 1 项')
        self.assertEqual(details['东陵羽林宫'],'已通关 2 节点 · 存档体力 87/800')

    def test_overview_uses_actual_saved_counters_and_shared_equipment_slots(self):
        state=State([],{},{},{},{})
        state.shenbing['rows']={1:dict(level=2,zhiliao={7:dict(level=1,timestamp=0)},zhuhun=0),
                               2:dict(level=0,zhiliao={},zhuhun=0)}
        from native_longzhu import normalize
        from native_langwen import state as langwen_state
        progress=normalize({},5)
        progress['slots'][0].update(jinggong_level=12,zhuomo_level=4,langwen=[[0,432130101],[1,0]])
        progress.update(fumo_learned=[[0,2,1]],langwen=langwen_state(progress))
        state.cultivation['longzhu']=progress
        state.cultivation['equipment']=dict(active_container=8)
        state.cultivation['affix']=dict(slots={'0:0':123},luck={'1:1':4})
        state.skill_books=dict(literal=dict(items=[100,200]))
        state.fashion_owned={1:0,2:0};state.fashion_sets={1:'saved'}
        state.fashion_dyes={1:dict(saved=[None,'saved',None])}
        state.fitting_lottery['pools']={'1':dict(count=9),'2':dict(count=3)}
        state.fashion_encore.update(phase=33,total=15,garments={'11':dict(completed=1),'12':dict(completed=0)})
        state.weekly_calendar.update(week=1,claimed=[1,2],rewards=[1])
        state.daily_calendar.update(level=150,exp_pool=[1,2,3,0,0,0],xiuwei_pool=[4,0,0,0,0,0])
        state.actor_experience=dict(level=150,current=123,extra=45,extra_ratio=0)
        state.actor_activity.update(day=1,level=150,active=233,daily=89,updated_at=1)
        state.force_calendar.update(day=1,level=150,tasks={'1':dict(period=1,expires=2)})
        state.force_completion.update(day=1,level=150,rounds=2,finished={'2':dict()})
        state.force_ordinary['accepted']={'1':{}};state.force_ordinary['finished']={'2':{}}
        before=copy.deepcopy(state)
        details={r['name']:r['detail']for r in self.view(state)['progression']}
        self.assertEqual(state,before)
        self.assertEqual(details['神兵'],'已激活 2 件 · 注解 1 项')
        self.assertEqual(details['装备页'],'当前生效 PVP')
        self.assertEqual(details['精工'],'已培养 1 部位 · 最高 12 级')
        self.assertEqual(details['琅纹'],'已镶嵌 1 颗 · 保存 1 套方案')
        self.assertEqual(details['词缀'],'已装配 1 槽 · 保存幸运值 1 项')
        self.assertEqual(details['衣柜'],'收藏记录 2 件 · 搭配 1 套')
        self.assertEqual(details['染色'],'已有记录 1 件 · 永久色 1 槽')
        self.assertEqual(details['神池问影'],'已抽取 12 次 · 奖池记录 2 个')
        self.assertEqual(details['返场活动'],'第 33 期 · 累计 15 次 · 完成拼图 1 项')
        self.assertEqual(details['每日必玩'],'剩余阅历池 6 · 修为池 4')
        self.assertEqual(details['角色阅历'],'当前 123 · 跨级余量 45')
        from actor_activity_state import limits
        active_limit,daily_limit=limits(150)
        self.assertEqual(details['角色活跃'],f'已保存 233/{active_limit} · 当日累计 89/{daily_limit}')
        self.assertEqual(details['势力任务分配'],'已保存分配 1 项 · Lv.150')
        self.assertEqual(details['势力日轮'],'已保存 2/3 轮 · 保留完成任务 1 项')

    def test_social_overview_distinguishes_divination_membership_and_pending_application(self):
        state=State([],{},{},{},{})
        state.social.update(divination=5,applications=[dict(family_id=123,reason='',created_at=1)])
        before=copy.deepcopy(state)
        details={r['name']:r['detail'] for r in self.view(state)['progression']}
        self.assertEqual(state,before)
        self.assertEqual(details['盟会'],'尚未加入 · 卦象 天峰盟')
        self.assertEqual(details['帮派'],'尚未加入')
        self.assertEqual(details['帮派申请'],'已保存 1 份申请 · 等待审核')
        state.social.update(alliance_id=6,divination=6,family_id=2**63-1,joined_at=1,applications=[])
        details={r['name']:r['detail'] for r in self.view(state)['progression']}
        self.assertEqual(details['盟会'],'已加入 青龙会 · 卦象 青龙会')
        self.assertEqual(details['帮派'],f'已加入 · 编号 {2**63-1}')
        state.social['owned_family']=dict(name='本地帮派',level=1,money=250,jade=3)
        details={r['name']:r['detail'] for r in self.view(state)['progression']}
        self.assertEqual(details['帮派'],'本地帮派 · Lv.1 · 帮主 · 资金 250 · 玉石 3')

    def test_material_presets_are_supported_and_match_original_consumer_categories(self):
        catalog=item_catalog(self.catalog)
        for key,(_,rows)in PRESETS.items():
            for template,count,bound in rows:
                with self.subTest(key=key,template=template):
                    self.assertIn(bound,self.catalog.policies[template].allowed_flags)
                    self.assertGreater(count,0)
                    self.assertEqual(category(catalog[str(template)]),key)
        for template,key in ((180931,'equipment_growth'),(150242,'affix'),(530000001,'affix'),
                             (2490091,'dye'),(3000728,'fitting'),(3000779,'encore')):
            self.assertEqual(category(catalog[str(template)]),key)


if __name__=='__main__':unittest.main()
