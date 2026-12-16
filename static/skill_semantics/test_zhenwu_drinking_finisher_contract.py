"""道生精英终结独立于饮血血量门槛；真实 Entry 与临时 Store 回归。"""
from pathlib import Path
import copy,random,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from static.skill_semantics import test_career_driver_parent as driver_fixture
from static.skill_semantics import test_zhenwu_attack_contract as attack_fixture
from static.skill_semantics import test_zhenwu_wuji_contract as wuji_fixture
import native_career_phase_bridge as bridge
import native_career_drinking_owner as drinking


class ZhenwuDrinkingFinisherContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver_fixture.DriverParentTests.setUpClass()
        cls.profile=driver_fixture.DriverParentTests.profile

    def ready(self,hp=(1,1),elite=True,wuji=False,group=None):
        if wuji:f,r,e=wuji_fixture.WujiContractTests.ready(self,18114300,1)
        else:f,r,e=driver_fixture.DriverParentTests.ready(self,group)
        r.rng.seed(3)
        r.boss['row']=copy.deepcopy(r.boss['row'])
        r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE'if elite else'ET_NORMAL'
        r.boss['hp']=hp
        draft=copy.deepcopy(f.store.state);maximum=draft.powers[0][1]
        draft.powers[0]=(maximum//2,maximum);draft.powers[4]=(0,draft.powers[4][1])
        draft.travel['instance']['hp'][str(r.boss['actor'])]=list(hp)
        r._commit(draft);f.effect.powers.update(draft.powers)
        return f,r,e

    def settle(self,f,r,e):
        attack_fixture.ZhenwuAttackContractTests.settle(self,f,r,e)

    def hit(self,f,r,e,root=18105001):
        quotes=[];original=bridge.quote_player
        def observed(*args,**kwargs):
            result=original(*args,**kwargs);quotes.append(result);return result
        f.route(root,123);self.assertTrue(e.last_result['accepted'],e.last_result)
        with patch.object(bridge,'quote_player',side_effect=observed):self.settle(f,r,e)
        self.assertEqual(len(quotes),1)
        return quotes[0]

    def assert_reward(self,f,e):
        maximum=f.store.state.powers[0][1]
        self.assertEqual(f.store.state.powers[0],(maximum//2+maximum//10,maximum))
        self.assertEqual(f.store.state.powers[4][0],50)
        self.assertEqual(len(e.state[drinking.NS]['receipts']),1)

    def test_full_hp_elite_finisher_restores_hp_xp_and_cooldown_without_drinking_bonus(self):
        f,r,e=self.ready();plan=self.hit(f,r,e)
        self.assertTrue(plan['killed']);self.assertFalse(plan['career_drinking']['current_force_critical'])
        self.assertFalse(plan['career_drinking']['base_threshold_selected'])
        self.assertEqual(plan['career_drinking']['selected_original_operations'],())
        self.assert_reward(f,e);self.assertLessEqual(r.cooldowns[18105001],f.clock())

    def test_ordinary_target_finisher_does_not_grant_elite_rewards(self):
        f,r,e=self.ready(elite=False);before=copy.deepcopy(f.store.state.powers)
        plan=self.hit(f,r,e);self.assertTrue(plan['killed'])
        self.assertEqual(f.store.state.powers[0],before[0]);self.assertEqual(f.store.state.powers[4],before[4])
        self.assertNotIn(drinking.NS,e.state);self.assertGreater(r.cooldowns[18105001],f.clock())

    def test_nonlethal_elite_hit_does_not_grant_finisher_rewards(self):
        f,r,e=self.ready((100000,100000));before=copy.deepcopy(f.store.state.powers)
        plan=self.hit(f,r,e);self.assertGreater(plan['damage'],0);self.assertFalse(plan['killed'])
        self.assertEqual(f.store.state.powers[0],before[0]);self.assertEqual(f.store.state.powers[4],before[4])
        self.assertNotIn(drinking.NS,e.state);self.assertGreater(r.cooldowns[18105001],f.clock())

    def test_below_threshold_elite_finisher_keeps_bonus_and_single_reward(self):
        f,r,e=self.ready((1,100000));plan=self.hit(f,r,e)
        self.assertTrue(plan['killed']);self.assertTrue(plan['career_drinking']['current_force_critical'])
        self.assertTrue(plan['career_drinking']['base_threshold_selected'])
        self.assertTrue(all(h['critical']for h in plan['hits']))
        self.assert_reward(f,e);self.assertLessEqual(r.cooldowns[18105001],f.clock())

    def test_pojun_drinking_clears_actual_npc_break_without_granting_dingli(self):
        from native_career_self_conditions import KEY
        f,r,e=self.ready((1,100000),group=18105300)
        r.rng=random.Random(2)
        maximum=f.effect.powers[3][1]
        f.effect.powers[3]=(1,maximum)
        r.boss['aggro']=True
        r._attack(f.f.terrain.point)
        self.assertEqual(f.effect.powers[3],(0,maximum))
        broken=e.state['status'][KEY]
        self.assertEqual(broken['source_actor'],r.boss['actor'])
        self.assertFalse(broken['cleared'])

        plan=self.hit(f,r,e)
        self.assertTrue(plan['killed'] and plan['career_drinking']['current_force_critical'])
        self.assertEqual(f.effect.powers[3],(0,maximum))
        cleared=e.state['status'][KEY]
        self.assertEqual(cleared['cap'],broken['cap'])
        self.assertTrue(cleared['cleared'])
        self.assertEqual(cleared['cleared_by']['flow'],123)
        self.assertEqual(e.state['career_semantics']['0']['statuses']['daosheng_pojun_block']['until'],f.clock()+20)

    def test_failed_joint_store_retries_death_rewards_and_cooldown_once(self):
        f,r,e=self.ready();f.route(18105001,123)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        raw=f.skills.poll_replies()
        before=copy.deepcopy((f.store.state,e.state,f.effect.powers,r.boss['hp'],r.cooldowns,r.rng.getstate()))
        disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('isolated finisher Store failure')):
            self.assertEqual(r.accepted(raw),[])
        self.assertEqual((f.store.state,e.state,f.effect.powers,r.boss['hp'],r.cooldowns,r.rng.getstate()),before)
        self.assertEqual(f.store.path.read_bytes(),disk)
        f.clock.advance(.31);self.settle(f,r,e)
        self.assertEqual(r.boss['hp'],(0,1));self.assert_reward(f,e)
        self.assertLessEqual(r.cooldowns[18105001],f.clock())
        committed=copy.deepcopy((f.store.state,e.state,f.effect.powers,r.cooldowns,r.rng.getstate()))
        disk=f.store.path.read_bytes()
        self.assertEqual(r.accepted(raw),[]);f.route(18105001,123);self.settle(f,r,e)
        self.assertEqual((f.store.state,e.state,f.effect.powers,r.cooldowns,r.rng.getstate()),committed)
        self.assertEqual(f.store.path.read_bytes(),disk)

    def test_wuji_pojun_full_hp_elite_kill_commits_finisher_without_low_hp_bonus(self):
        f,r,e=self.ready(wuji=True)
        plan=self.hit(f,r,e,18114001)
        self.assertTrue(plan['killed']);self.assertFalse(plan['career_drinking']['current_force_critical'])
        self.assertEqual(plan['career_drinking']['description_operations'],())
        self.assert_reward(f,e);self.assertGreater(r.cooldowns[18114001],f.clock())
        before=(f.store.path.read_bytes(),copy.deepcopy(e.state))
        f.route(18114001,123);self.settle(f,r,e)
        self.assertEqual((f.store.path.read_bytes(),e.state),before)

    def test_wuji_pojun_ordinary_kill_gives_neither_low_hp_bonus_nor_elite_rewards(self):
        f,r,e=self.ready((1,100000),elite=False,wuji=True);before=copy.deepcopy(f.store.state.powers)
        plan=self.hit(f,r,e,18114001)
        self.assertTrue(plan['killed']);self.assertFalse(plan['career_drinking']['current_force_critical'])
        self.assertEqual(f.store.state.powers[0],before[0]);self.assertEqual(f.store.state.powers[4],before[4])
        self.assertNotIn(drinking.NS,e.state)


if __name__=='__main__':unittest.main()
