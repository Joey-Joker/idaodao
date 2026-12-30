"""无迹命中返阴与实际HP伤害分离；原伤害器、临时Store和原范围入口。"""
from dataclasses import replace
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.test_zhenwu_wuji_contract import WujiContractTests
from static.skill_semantics.test_zhenwu_attack_contract import ZhenwuAttackContractTests
from static.skill_semantics.test_career_driver_parent import DriverParentTests
import native_career_phase_bridge as bridge


class NpcWujiHitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        WujiContractTests.setUpClass();cls.profile=WujiContractTests.profile

    ready=WujiContractTests.ready
    public=WujiContractTests.public
    def hit(self,f,r,e):
        records=[];quote=bridge.quote_player
        def observe(*a,**kw):
            plan=quote(*a,**kw);records.append((a[0],plan));return plan
        f.route(18114001,903);self.assertTrue(e.last_result['accepted'],e.last_result)
        with patch.object(bridge,'quote_player',side_effect=observe):
            ZhenwuAttackContractTests.settle(self,f,r,e)
        self.assertTrue(records)
        self.assertTrue(all(p==records[-1][1]for _,p in records))
        return records[-1]

    def test_actual_zero_hp_damage_hit_still_restores_ten_yin_once(self):
        f,r,e=self.ready();f.effect.powers[9]=(20,100)
        original=r._npc
        # 保留原命中/RNG/定力计算，只让实际战斗目标的HP承伤倍率为零。
        with patch.object(r,'_npc',side_effect=lambda *a,**kw:replace(original(*a,**kw),hp_damage_multiplier=0)):
            _,plan=self.hit(f,r,e)
        self.assertTrue(plan['hits'][0]['hit']);self.assertEqual(plan['damage'],0)
        self.assertGreater(plan['dingli_damage'],0)
        self.assertEqual(f.effect.powers[9],(30,100))
        before=f.store.path.read_bytes();f.route(18114001,903)
        self.assertEqual(f.effect.powers[9],(30,100));self.assertEqual(f.store.path.read_bytes(),before)

    def test_actual_miss_does_not_restore_yin(self):
        f,r,e=self.ready();f.effect.powers[9]=(20,100)
        original=r._npc
        def miss(*a,**kw):
            target=original(*a,**kw)
            return replace(target,stats=replace(target.stats,evasion_rate=100))
        r.rng.seed(2)
        with patch.object(r,'_npc',side_effect=miss):_,plan=self.hit(f,r,e)
        self.assertFalse(plan['hits'][0]['hit']);self.assertEqual(plan['damage'],0)
        self.assertEqual(f.effect.powers[9],(20,100))

    def test_qisha_two_actual_zero_damage_hits_restore_only_ten_yin(self):
        from native_knack_effects import expand_groups
        f,w,e=self.public();e.profile['_knack_deco_groups']=[18114200];e.profile['deco_ids']=expand_groups([18114200])
        DriverParentTests.prime(self,f,w,e,18105001)
        f.route(18102001,902);DriverParentTests.drain(self,f,w,e)
        selected=f.f.target();other=next(a for a in w.state['mobs']if a!=selected)
        center=w.state['mobs'][selected]['physical_position']
        w.state['mobs'][other]['physical_position']=(center[0]+100,*center[1:])
        f.effect.powers[9]=(20,100);plans=[];original=e.modify_combatant;quote=bridge.quote_player
        def zero_target(c,**kw):
            c=original(c,**kw)
            return replace(c,hp_damage_multiplier=0)if c.kind=='npc'else c
        def observe(*a,**kw):
            plan=quote(*a,**kw);plans.append(plan);return plan
        f.route(18114001,903);self.assertTrue(e.last_result['accepted'],e.last_result)
        with patch.object(e,'modify_combatant',side_effect=zero_target),patch.object(bridge,'quote_player',side_effect=observe):
            ZhenwuAttackContractTests.settle(self,f,w,e)
        self.assertEqual({p['target']for p in plans},{selected,other})
        self.assertTrue(all(p['hits'][0]['hit']and p['damage']==0 for p in plans))
        self.assertEqual(f.effect.powers[9],(30,100))
        before=copy.deepcopy(w.state);f.route(18114001,903)
        self.assertEqual(w.state,before);self.assertEqual(f.effect.powers[9],(30,100))


if __name__=='__main__':unittest.main()
