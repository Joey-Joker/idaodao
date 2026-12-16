"""道生完整受方防护、重新报价及最终破定条件的双Coordinator检查。"""
import copy,unittest
from types import SimpleNamespace as NS
from static.skill_semantics.player_daosheng_20261117 import test_main as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_daosheng import RECEIPT
import native_player_combat_control as control


class DaoshengDefenseTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerDaoshengTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def controlled(self):
        x=self.x
        return x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now))

    def test_paid_liyuan_resists_suppression_but_original_drinking_and_hit_reward_survive(self):
        x=self.x;x.target_hp(20000)
        x.a.call(lambda:setattr(x.a,'x',x.b.x-600))
        x.a.call(x.a.sample);x.flush(2);x.duel()
        from native_career_self_conditions import KEY
        x.b.call(lambda:x.b.effect.powers.update({3:(1,110)}))
        x.a.dispatch(request(18108001,960,x.b.e.actor,actor=x.a.e.actor));x.advance(.65);x.flush(4)
        self.assertEqual(x.b.state()['entry']['status'][KEY]['source_flow'],960)
        x.b.dispatch(request(18106001,961,0,actor=x.b.e.actor,direction=0.));x.flush(4)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
        before=x.b.state();source=x.a.state();x.cast(962);job=x.settle(962);plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit']);self.assertEqual(plan['damage'],0)
        self.assertTrue(plan[RECEIPT]['triggered']);self.assertGreater(plan[RECEIPT]['original_damage'],0)
        self.assertTrue(job.ack.value['target_facts']['target_control_immune']);self.assertFalse(self.controlled())
        self.assertEqual(x.b.state()['hp'],before['hp'])
        self.assertEqual(x.a.state()['powers'][9][0],source['powers'][9][0]+10)

    def test_this_hit_breaks_positive_dingli_then_installs_suppression(self):
        x=self.x;x.target_hp(80000);x.b.call(lambda:x.b.effect.powers.update({3:(1,110)}))
        x.duel();x.cast(963);job=x.settle();plan=job.ack.value['plan']
        self.assertEqual(plan['expected_dingli'],(1,110));self.assertEqual(plan['new_dingli'],(0,110))
        self.assertTrue(self.controlled())
        self.assertNotIn('1004',x.b.state()['entry'].get('buffs',{}).get(str(x.b.e.actor),{}))

    def test_zero_capacity_dingli_is_not_broken(self):
        x=self.x;x.b.call(lambda:x.b.effect.powers.update({3:(0,0)}))
        x.duel();x.cast(964);job=x.settle()
        self.assertEqual(job.ack.value['plan']['new_dingli'],(0,0));self.assertFalse(self.controlled())

    def test_target_hp_change_before_receive_uses_current_drinking_gate(self):
        x=self.x;x.target_hp(20001);x.duel();x.cast(965)
        for _ in range(10):
            x.ground();x.a.pump()
            if x.a.call(lambda:x.a.c.player_combat.tx.active is not None):break
        self.assertTrue(x.a.call(lambda:x.a.c.player_combat.tx.active is not None))
        job=next(iter(x.service.transfers.jobs.values()))
        self.assertEqual(job.request.payload['source']['facts']['target_powers'][0],(20001,100000))
        def lower():
            draft=copy.deepcopy(x.b.store.state);draft.powers[0]=(20000,100000)
            x.b.store._commit(draft);x.b.c.active[2]._restore();x.b.c.fashion_youyu.publish_current()
        x.b.call(lower);x.b.pump();x.a.pump();x.flush(2)
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        self.assertEqual(job.ack.value['plan']['expected_hp'],(20000,100000))
        self.assertTrue(job.ack.value['plan'][RECEIPT]['qualified'])


class DaoshengIncomingFactsTests(unittest.TestCase):
    def test_heguang_only_projection_keeps_daosheng_control_identity(self):
        from native_player_combat_heguang import incoming_facts
        actual=incoming_facts(NS(root=18105001,heguang=None,weiming_shadow=None,wanxiang_counter=None))
        self.assertTrue(actual['attack_has_control']);self.assertTrue(actual['incoming_control_ordinary'])
        self.assertFalse(actual['pierces_control_immunity'])


if __name__=='__main__':unittest.main()
