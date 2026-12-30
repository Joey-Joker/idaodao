"""醉饮真人格反使用真实双 Coordinator 和各自 socket owner。"""
import math,unittest
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request as skill_request

ROOT=13110001


class GaibangPlayerCounterTests(unittest.TestCase):
    flush=session.PlayerCombatSessionTests.flush
    advance=session.PlayerCombatSessionTests.advance
    duel=session.PlayerCombatSessionTests.duel
    cast=session.PlayerCombatSessionTests.cast

    def setUp(self):
        session.PlayerCombatSessionTests.setUp(self,careers=(0,3))
        self.duel()

    def drink(self):
        self.b.dispatch(skill_request(ROOT,9121,0,actor=self.b.role['actor_id'],direction=math.pi))
        self.flush(2)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-12:])
        self.assertIn('drinking_parry',self.b.state()['entry']['career_semantics']['3']['statuses'])

    def test_real_hit_evades_and_launches_attacker_without_counter_damage(self):
        self.drink()
        before_a=self.a.state();before_b=self.b.state()
        cd=self.b.call(lambda:self.b.c.world_mobs.cooldowns[ROOT])
        raw,_=self.cast(9122);self.flush(5)
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']),self.a.events[-12:])
        self.assertEqual(self.b.state()['hp'],before_b['hp'])
        self.assertEqual(self.a.state()['hp'],before_a['hp'])
        self.assertEqual(self.a.state()['entry']['status']['player_control_layers']['knockup']['source'],ROOT)
        self.assertEqual(self.b.call(lambda:self.b.c.world_mobs.cooldowns[ROOT]),cd-8)
        self.a.dispatch(raw);self.flush(2)
        self.assertEqual(self.b.call(lambda:self.b.c.world_mobs.cooldowns[ROOT]),cd-8)


if __name__=='__main__':unittest.main()
