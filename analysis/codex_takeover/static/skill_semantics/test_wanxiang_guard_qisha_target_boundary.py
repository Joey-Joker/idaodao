"""墨演四象七杀原文与非玩家目标选取边界。"""
import copy
import unittest

from native_career_knack_text import contract
from native_knack_effects import expand_groups
import native_wanxiang_mechanics as mechanics
import native_wanxiang_original_core_knacks as core
from static.skill_semantics import test_wanxiang_mechanics as pure


class WanxiangQishaTargetSelectionTests(unittest.TestCase):
    def test_canonical_nonplayer_only_form_selects_npc_from_mixed_roster(self):
        pure.WanxiangTests.setUpClass()
        fixture = pure.WanxiangTests()
        fixture.setUp()
        fixture.profile['_description_semantics_enabled'] = True
        fixture.select(11414100)
        fixture.powers[10] = (4, 4)
        self.assertIn('仅会命中非玩家目标', contract(63403, 13)['text'])
        npc, player = pure.T, pure.A + 9
        targets = [dict(actor=actor, generation=1, scope=pure.SCOPE, alive=True,
                        enemy=True, target_is_player=is_player, position=(1100, 1000, 1000, 0))
                   for actor, is_player in ((npc, False), (player, True))]
        context = fixture.context(core.GUARD, hostile_roster_verified=True, hostiles=targets)
        before = copy.deepcopy((fixture.profile, fixture.state, fixture.powers, context))
        base = mechanics.evaluate('cast', fixture.profile, fixture.state, context)
        plan = core.apply('cast', fixture.profile, fixture.state, context, base)
        plan.validate(fixture.profile, fixture.state, context)
        self.assertEqual((fixture.profile, fixture.state, fixture.powers, context), before)
        damage = [action for action in plan.actions if action.get('feature') == 'original_guard_qisha_direct']
        self.assertEqual([action['target'] for action in damage], [npc])
        self.assertEqual(damage[0]['maximum_range_cm'], 800)
        self.assertEqual(plan.power_changes()[10], (0, 4))
if __name__ == '__main__':
    unittest.main(verbosity=2)
