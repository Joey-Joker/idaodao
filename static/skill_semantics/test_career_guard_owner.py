"""Real Skills and Dungeon NPC attack; actual formulas and temporary Store."""
import copy,random,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
import native_career_incoming as incoming


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def ready(self,career):
        p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
        f=audit.RouteCase(p);self.addCleanup(f.close);f.r.rng=random.Random(1)
        return f,f.skills.entry_skills
    def attack(self,f):
        observed=[];original=incoming.Controller.quote_damage
        def quote(controller,*args,**kwargs):
            out=original(controller,*args,**kwargs);observed.append((controller.attack_quote,out));return out
        with patch.object(incoming.Controller,'quote_damage',quote):out=f.r._attack(tuple(f.f.terrain.point))
        self.assertTrue(out);self.assertEqual(len(observed),1);return observed[0]
    def test_huajian_actual_paid_posture_prevents_once_and_controls_actual_attacker(self):
        f,e=self.ready(9);f.route(20012001,811);self.assertTrue(e.last_result['accepted'])
        hp=f.store.state.powers[0];original,after=self.attack(f)
        self.assertGreater(after.original_damage,0);self.assertEqual(after.damage_remaining,0);self.assertEqual(f.store.state.powers[0],hp)
        self.assertNotIn('huajian',e.state['career_semantics']['9']['statuses'])
        self.assertTrue(e.controlled(f.r.boss['actor']))
    def test_huajian_expiry_does_not_prevent_later_actual_attack(self):
        f,e=self.ready(9);f.route(20012001,812);f.clock.advance(.81)
        hp=f.store.state.powers[0][0];original,after=self.attack(f)
        self.assertGreater(after.damage_remaining,0);self.assertLess(f.store.state.powers[0][0],hp)
    def test_xueyi_actual_original_block_opens_one_recast_without_double_absorption(self):
        f,e=self.ready(11);f.route(11141032,813);self.assertTrue(e.last_result['accepted'])
        original,after=self.attack(f)
        self.assertTrue(any(h['blocked']for h in original['hits']if h['hit']))
        self.assertEqual(after.damage_remaining,after.original_damage)
        self.assertIn('guard_follow',e.state['career_semantics']['11']['statuses'])
        f.route(11141032,814);self.assertTrue(e.last_result['accepted'])
        self.assertNotIn('guard_follow',e.state['career_semantics']['11']['statuses'])
