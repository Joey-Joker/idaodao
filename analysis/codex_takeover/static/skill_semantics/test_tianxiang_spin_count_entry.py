"""实际伞舞旋人数增伤；每额外命中+10%、最多50%是既有LOCAL规则。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_tianxiang_mark_cooldown as fixtures
from static.skill_semantics import test_career_bound_selectors as bound_selectors
import native_career_primary_batch as batch
import native_tianxiang_mechanics as tx


class SpinCountEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.MarkCooldownTests.setUpClass()

    def ready(self, count, roll=0.):
        fixture = fixtures.MarkCooldownTests()
        self.addCleanup(fixture.doCleanups)
        f, entry, cd_key, _, nodes = fixture.ready(count)
        f.r.cooldowns.pop(cd_key)
        f.r.rng = fixtures.FixedRolls(roll)
        f._answered_ground = set()
        return f, entry, nodes

    def settle_first_phase(self, f, entry):
        f.route(tx.SPIN, 1440)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        observed = []
        original = batch.quote

        def capture(*args, **kwargs):
            result = original(*args, **kwargs)
            if result is not None and result.quotes:
                observed.append(result)
            return result

        ground = bound_selectors.BoundSelectorTests()
        with patch.object(batch, 'quote', side_effect=capture):
            for _ in range(40):
                ground.step(f, .05)
                if any(kind == 'career_entry_phase_committed' and data['root'] == tx.SPIN
                       and data['ordinal'] == 1 and data['reason'] is None for kind, data in f.events):
                    break
        self.assertTrue(any(kind == 'career_entry_phase_committed' and data['root'] == tx.SPIN
                            and data['ordinal'] == 1 and data['reason'] is None for kind, data in f.events),
                        '伞舞旋首段没有提交')
        self.assertTrue(observed, '伞舞旋首段真实目标集未完成伤害报价')
        return observed[-1]

    def test_actual_first_phase_scales_with_hits_and_caps_without_dropping_targets(self):
        baseline = None
        for count in (1, 2, 6, 8):
            with self.subTest(count=count):
                f, entry, nodes = self.ready(count)
                result = self.settle_first_phase(f, entry)
                factor = 1 + min(.5, .1 * (count - 1))
                self.assertEqual(result.actual_hit_count, count)
                self.assertEqual(result.phase.facts['target_count'], count)
                self.assertAlmostEqual(result.phase.math.damage_factor, factor)
                damages = {q['target']: q['damage_plan']['damage'] for q in result.quotes}
                self.assertEqual(len(damages), count)
                self.assertTrue(all(damage == next(iter(damages.values())) > 0 for damage in damages.values()))
                if baseline is None:
                    baseline = next(iter(damages.values()))
                self.assertAlmostEqual(next(iter(damages.values())), baseline * factor, delta=1)
                for node in nodes:
                    current = f.r.boss if node['actor'] == f.r.boss['actor'] else f.r.dungeon_units[node['actor']]
                    self.assertEqual(current['hp'][0], current['hp'][1] - damages[node['actor']])
                self.doCleanups()

    def test_missed_and_outside_targets_do_not_raise_actual_hit_multiplier(self):
        f, entry, nodes = self.ready(3, .5)
        nodes[1]['row'] = copy.deepcopy(nodes[1]['row'])
        nodes[1]['row']['original_definition']['attributes']['nLevel'] = 1000
        x, y, z, layer = f.f.terrain.point
        nodes[2].update(physical=(x + 3000, y, z, layer), wire=(x + 3000, y, 10, layer))
        result = self.settle_first_phase(f, entry)
        self.assertEqual({q['target'] for q in result.quotes}, {node['actor'] for node in nodes[:2]})
        self.assertEqual(result.actual_hit_count, 1)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(result.phase.facts['target_count'], 1)
        self.assertEqual(result.phase.math.damage_factor, 1)
        self.assertGreater(result.quotes[0]['damage_plan']['damage'], 0)
        self.assertFalse(any(hit['hit'] for hit in result.quotes[1]['damage_plan']['hits']))
        self.assertEqual([node['hp'][0] for node in nodes[1:]], [10000000, 10000000])


if __name__ == '__main__':
    unittest.main()
