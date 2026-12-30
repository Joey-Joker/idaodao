"""暗器淬炼、旧装备合并与飞花摘叶正常请求扣血回归。"""
from pathlib import Path
from types import SimpleNamespace
import copy,struct,sys,unittest

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from career_profiles import load_profiles
from native_equipment_catalog import catalog
from native_equipment_effects import resources
from native_growth_profile import compose_profile
from native_items import EquipmentItem
from native_entry_skills import EntrySkills,fields
from native_common_skills import equipment_snapshot
from native_zhenpai import resources as refinement_resources

ACTOR=0x1000000001234


class HiddenWeaponTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles=load_profiles(150)
        cls.ranks=resources()['hidden_weapon_ranks']
        cls.hidden_ids={251021122,*cls.ranks.values()}

    def item(self,tid=6009212,container=1):
        return EquipmentItem(tid,9000+container,2,catalog().row(tid)['durability'],container)

    def make(self,level=0,*,items=None,active=1,career=0):
        progress={'slots':{'2':dict(group=71202,level=level,cuixing=False)}}if level else{}
        state=SimpleNamespace(equipped=[self.item()]if items is None else items,
            cultivation={'equipment':{'active_container':active},'zhenpai':progress},
            shenbing={'rows':{},'qls_enabled':0,'last_toggle':0})
        return compose_profile(self.profiles[career],state),state

    def test_all_twenty_ranks_apply_one_original_multiplier_behavior_and_wire_snapshot(self):
        from additional_attributes import f32
        from deco_protocol import build_deco_sync,decode_deco_sync
        from native_career_description_wire import ids_for_sync
        plain,_=self.make();original=EntrySkills(ACTOR,plain).row(2101001)
        before=fields(original)
        expected=[3,3.5,4,4.5,5,5.5,6,6.5,7,7.5,7.75,8,8.25,8.5,8.75,9,9.25,9.5,9.75,10]
        passive_ids=set(refinement_resources()['ranks']['122504301'].values())
        for level,multiplier in enumerate(expected,1):
            with self.subTest(level=level):
                profile,state=self.make(level);snapshot=copy.deepcopy(profile)
                entry=EntrySkills(ACTOR,profile,clock=lambda:0.)
                context=dict(target=2345,target_is_player=False,target_is_boss=True,distance=100,native_height=0,
                    equipment=equipment_snapshot(state),powers={0:(100,200),1:(100,100),4:(10,1000)},scope=(ACTOR,10001,'scene',0))
                plan=entry.plan(2101001,42,0.,context);stage=plan['stages'][0];after=fields(stage['row'])
                self.assertEqual(after['flat'],int(f32(before['flat']*multiplier)))
                self.assertEqual(after['factor'],f32(before['factor']*multiplier))
                self.assertEqual(after['param'],f32(before['param']*multiplier))
                self.assertEqual(stage['override'],2101401)
                self.assertEqual(plan['state']['buffs'][str(ACTOR)]['250101']['until'],10.)
                self.assertTrue(plan['state']['buffs'][str(ACTOR)]['250101']['native'])
                self.assertEqual(self.hidden_ids&set(profile['deco_ids']),{251021122,self.ranks[str(level)]})
                sid=refinement_resources()['ranks']['122504301'][str(level)]
                self.assertEqual(passive_ids&set(profile['_equipment_skills']),{sid})
                self.assertFalse(entry.handles(sid))
                actor,ids=decode_deco_sync(build_deco_sync(ACTOR,ids_for_sync(profile)))
                self.assertEqual(actor,ACTOR)
                self.assertEqual(self.hidden_ids&set(ids),{251021122,self.ranks[str(level)]})
                self.assertEqual(profile,snapshot)
                self.assertEqual(fields(entry.row(2101001)),after)

    def test_old_and_refined_sources_take_highest_rank_and_revoke_on_page_change(self):
        items=[self.item(),self.item(6009307,8)]
        states=[(12,items,8,12),(1,items,8,8),(1,items,1,1),(0,items,8,8),
                (0,items,1,0),(20,[],1,20),(0,[],1,0)]
        profile,_=self.make();entry=EntrySkills(ACTOR,profile)
        original=fields(entry.row(2101001))
        for refinement,items,active,rank in states:
            with self.subTest(refinement=refinement,active=active,expected_rank=rank):
                profile,_=self.make(refinement,items=items,active=active)
                entry.update_profile(profile)
                expected={251021122,self.ranks[str(rank)]}if rank else set()
                self.assertEqual(self.hidden_ids&set(profile['deco_ids']),expected)
                self.assertEqual(self.hidden_ids&set(profile['_equipment_decorators']),expected)
                if rank:
                    multiplier=resources()['decorators'][str(self.ranks[str(rank)])]['life_damage_factor']
                    self.assertAlmostEqual(fields(entry.row(2101001))['factor'],original['factor']*multiplier,places=5)
                else:self.assertEqual(fields(entry.row(2101001)),original)

    def test_all_careers_receive_first_and_twentieth_rank(self):
        for career in self.profiles:
            for level in (1,20):
                with self.subTest(career=career,level=level):
                    profile,_=self.make(level,career=career)
                    row=EntrySkills(ACTOR,profile).row(2101001)
                    self.assertIn(self.ranks[str(level)],profile['_equipment_decorators'])
                    self.assertTrue(row['_equipment_precast']['frames'])

    def test_normal_172_route_commits_damage_once_and_emits_original_behavior(self):
        import audit_normal_skill_routes as audit
        from native_purchase_store import ItemPolicy
        audit.fixture.RuntimeTests.setUpClass()
        plain,_=self.make()
        for level,expected in ((0,427),(1,1282),(8,2777),(20,4275)):
            with self.subTest(level=level):
                profile,state=self.make(level)
                # 同一组攻防与随机数隔离暗器修饰，淬炼面板属性另有覆盖。
                profile['fight']=copy.deepcopy(plain['fight']);profile['powers']=copy.deepcopy(plain['powers'])
                case=audit.RouteCase(profile)
                try:
                    case.store.policies=dict(case.store.policies)
                    case.store.policies[6009212]=ItemPolicy('equipment',1,state.equipped[0].durability,allowed_flags=(0,1))
                    saved=copy.deepcopy(case.store.state);saved.equipped=state.equipped;case.store._commit(saved)
                    entry=case.skills.entry_skills;hp=case.r.boss['hp'][0]
                    case.route(2101001,10)
                    self.assertTrue(entry.last_result['accepted'],entry.last_result)
                    case.drain()
                    self.assertEqual(hp-case.r.boss['hp'][0],expected)
                    self.assertEqual(case.r.context['hp'][str(case.r.boss['actor'])],list(case.r.boss['hp']))
                    hits=[event for name,event in case.events if name=='dungeon_player_hit']
                    self.assertEqual(len(hits),1)
                    override=bytes((59,))+struct.pack('>i',2101401)+bytes((58,0))
                    self.assertEqual(any(override in packet for packet in case.outputs),bool(level))
                    disk=case.store.path.read_bytes();case.route(2101001,10);case.drain()
                    self.assertEqual(hp-case.r.boss['hp'][0],expected)
                    self.assertEqual(case.store.path.read_bytes(),disk)
                finally:case.close()

    def test_refinement_retains_original_worn_hidden_weapon_requirement(self):
        profile,state=self.make(20,items=[])
        entry=EntrySkills(ACTOR,profile,clock=lambda:0.)
        context=dict(target=2345,target_is_player=False,target_is_boss=True,distance=100,native_height=0,
            equipment=equipment_snapshot(state),powers={0:(100,200),1:(100,100),4:(10,1000)},scope=(ACTOR,10001,'scene',0))
        with self.assertRaises(ValueError):entry.plan(2101001,42,0.,context)


if __name__=='__main__':unittest.main()
