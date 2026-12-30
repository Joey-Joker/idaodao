"""真武执象、道生诀要进入实际伤害报价；只使用隔离存档。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_career_driver_parent as fixture
from static.skill_semantics import test_zhenwu_attack_contract as attack_fixture
import native_career_phase_bridge as phase
import native_career_incoming as incoming


class ZhenwuPassiveContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass()
        cls.profile=fixture.DriverParentTests.profile

    ready=fixture.DriverParentTests.ready
    settle=attack_fixture.ZhenwuAttackContractTests.settle

    def hit(self,f,r,e,root,flow):
        quoted=[]
        original=phase.quote_player
        def observe(*args,**kwargs):
            result=original(*args,**kwargs)
            quoted.append(result)
            return result
        with patch.object(phase,'quote_player',side_effect=observe):
            f.route(root,flow)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            self.settle(f,r,e)
        self.assertEqual(len(quoted),1)
        return quoted[0]

    def test_zhixiang_wuqu_adds_eight_percent_internal_attack_before_damage(self):
        rows=[]
        for group,yang in ((None,1),(18102100,0),(18102100,1),(18102100,3)):
            f,r,e=self.ready(group);r.rng.seed(3)
            f.effect.powers[10]=(yang,3)
            quote=self.hit(f,r,e,18108001,101)
            rows.append(quote['hits'][0])
            self.doCleanups()
        factor=rows[0]['original_fields']['m_fLifeDamageFactor']
        inner=sum(self.profile['fight'][2:4])/2
        self.assertEqual(rows[0]['raw_damage'],rows[1]['raw_damage'])
        self.assertAlmostEqual(rows[2]['raw_damage']-rows[0]['raw_damage'],factor*inner*.08)
        self.assertGreater(rows[2]['damage'],rows[0]['damage'])
        self.assertEqual(rows[2]['damage'],rows[3]['damage'])

    def test_other_zhixiang_forms_do_not_grant_wuqu_internal_attack(self):
        raw=[]
        for group in (None,18102200,18102300):
            f,r,e=self.ready(group);r.rng.seed(3)
            raw.append(self.hit(f,r,e,18108001,101)['hits'][0]['raw_damage'])
            self.doCleanups()
        self.assertEqual(raw,[raw[0]]*3)

    def test_zhixiang_qisha_adds_eight_percentage_points_from_one_yang(self):
        chances=[]
        for group,yang in ((None,1),(18102200,0),(18102200,1),(18102200,3)):
            f,r,e=self.ready(group);r.rng.seed(3)
            f.effect.powers[10]=(yang,3)
            chances.append(self.hit(f,r,e,18108001,101)['hits'][0]['crit_chance'])
            self.doCleanups()
        self.assertEqual(chances[0],chances[1])
        self.assertAlmostEqual(chances[2]-chances[0],.08)
        self.assertEqual(chances[2],chances[3])

    def test_each_yang_layer_adds_five_percent_external_defense_before_npc_damage(self):
        for layers in range(4):
            with self.subTest(layers=layers):
                f,r,e=self.ready();r.rng.seed(1);f.effect.powers[10]=(layers,3)
                before,after=self.incoming_stats(f,r)
                self.assertEqual(after.external_defense,before.external_defense*(1+.05*layers))
                self.assertEqual(after.internal_defense,before.internal_defense)
                self.doCleanups()

    def test_zhixiang_pojun_adds_three_percent_internal_defense_before_npc_damage(self):
        for yang,bonus in ((0,1.),(1,1.03),(3,1.03)):
            with self.subTest(yang=yang):
                f,r,e=self.ready(18102300);r.rng.seed(1);f.effect.powers[10]=(yang,3)
                before,after=self.incoming_stats(f,r)
                self.assertEqual(after.internal_defense,before.internal_defense*bonus)
                self.assertEqual(after.external_defense,before.external_defense*(1+.05*yang))
                self.doCleanups()

    def test_zhixiang_yang_and_pojun_defense_are_used_in_player_damage_quote(self):
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        x=PlayerCombatSessionTests();x.setUp();self.addCleanup(x.doCleanups)
        select_knack(x,44304,18102300,owner=x.b)
        x.duel()
        x.b.call(lambda:x.b.effect.powers.update({10:(3,3)}))
        hp=x.b.state()['hp'][0]
        observed=[];original=incoming.Controller.pre_quote_stats
        def observe(controller,combatant):
            result=original(controller,combatant)
            if combatant.actor_id==x.b.e.actor:observed.append((combatant.stats,result.stats))
            return result
        with patch.object(incoming.Controller,'pre_quote_stats',observe):
            x.cast();x.flush(4)
        before,after=observed[0]
        self.assertEqual(after.external_defense,before.external_defense*1.15)
        self.assertEqual(after.internal_defense,before.internal_defense*1.03)
        job,=x.service.transfers.jobs.values()
        self.assertTrue(job.target_committed,job.ack)
        damage=job.ack.value['plan']['damage']
        self.assertGreater(damage,0)
        self.assertEqual(x.b.state()['hp'][0],hp-damage)

    def incoming_stats(self,f,r):
        observed=[];original=incoming.Controller.pre_quote_stats
        def observe(controller,combatant):
            result=original(controller,combatant)
            observed.append((combatant.stats,result.stats))
            return result
        with patch.object(incoming.Controller,'pre_quote_stats',observe):
            packets=r._attack(tuple(f.f.terrain.point))
        self.assertTrue(packets);self.assertEqual(len(observed),1)
        return observed[0]

    def test_daosheng_wuqu_prevents_target_block_for_three_seconds(self):
        f,r,e=self.ready(18105100);r.rng.seed(3)
        initial=self.hit(f,r,e,18105001,101)
        self.assertAlmostEqual(r.boss['cannot_block_until']-initial['quoted_at'],3)
        f.clock.advance(max(0.,r.casts[(18105001,101)]['created']+1.2-f.clock()))
        follow=self.hit(f,r,e,18108001,102)
        self.assertEqual(follow['hits'][0]['block_chance'],0)
        self.assertFalse(follow['hits'][0]['blocked'])

    def test_daosheng_wuqu_does_not_prevent_block_after_expiry(self):
        f,r,e=self.ready(18105100);r.rng.seed(3)
        self.hit(f,r,e,18105001,101)
        f.clock.advance(3.01)
        follow=self.hit(f,r,e,18108001,102)
        self.assertGreater(follow['hits'][0]['block_chance'],0)

    def test_ordinary_daosheng_does_not_grant_wuqu_block_prevention(self):
        f,r,e=self.ready();r.rng.seed(3)
        self.hit(f,r,e,18105001,101)
        f.clock.advance(max(0.,r.casts[(18105001,101)]['created']+1.2-f.clock()))
        follow=self.hit(f,r,e,18108001,102)
        self.assertGreater(follow['hits'][0]['block_chance'],0)


if __name__=='__main__':unittest.main()
