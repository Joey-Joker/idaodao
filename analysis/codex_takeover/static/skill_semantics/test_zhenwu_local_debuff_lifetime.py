"""真武单人真实命中的受方减益须保留描述中的完整有效期。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_career_driver_parent as fixture
from static.skill_semantics import test_zhenwu_attack_contract as attacks
import native_career_phase_bridge as phase


class LocalZhenwuDebuffLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass()
        cls.profile = fixture.DriverParentTests.profile

    ready = fixture.DriverParentTests.ready
    settle = attacks.ZhenwuAttackContractTests.settle

    def slow_hit(self, root, seconds, delay):
        f, r, e = self.ready(18105100 if root == 18105001 else None)
        r.rng.seed(3)
        actor = str(r.boss['actor'])
        hp = r.boss['hp'][0]
        base = r._npc().stats
        committed = []
        commit = f.store._commit

        def slow(draft):
            damaging = draft.travel['instance']['hp'][actor][0] < hp
            if damaging and not committed:
                f.clock.advance(delay)
                commit(draft)
                committed.append(f.clock())
            else:
                commit(draft)

        with patch.object(f.store, '_commit', side_effect=slow):
            f.route(root, 6601)
            self.assertTrue(e.last_result['accepted'], e.last_result)
            self.settle(f, r, e)
        self.assertEqual(len(committed), 1)
        self.assertLess(r.boss['hp'][0], hp)
        self.assertNotIn('career_zhenwu_debuffs', r.boss)
        if root == 18105001:
            until = r.boss['cannot_block_until']
        else:
            lease = e.state['status']['career_effect_leases'][actor + ':zhenwu.longzhu.external_defense']
            until = lease['until']
            self.assertEqual(r._npc().stats.external_defense, base.external_defense * .91)
        self.assertAlmostEqual(until, committed[0] + seconds)
        return f, r, e, until, base

    def test_slow_daosheng_save_preserves_three_seconds(self):
        self.slow_hit(18105001, 3, .8)

    def test_daosheng_save_longer_than_debuff_still_installs_full_duration(self):
        self.slow_hit(18105001, 3, 3.5)

    def test_slow_daofa_save_preserves_six_seconds(self):
        self.slow_hit(18101001, 6, .8)

    def test_daofa_save_longer_than_debuff_still_installs_full_duration(self):
        self.slow_hit(18101001, 6, 6.5)

    def late_attack(self, root, seconds):
        f, r, e, until, base = self.slow_hit(root, seconds, .8)
        f.clock.advance(until - f.clock() - .7)
        observed = []
        quote = phase.quote_player

        def record(*args, **kwargs):
            result = quote(*args, **kwargs)
            observed.append((args[4].stats, result, f.clock()))
            return result

        with patch.object(phase, 'quote_player', side_effect=record):
            f.route(18108001, 6602)
            self.assertTrue(e.last_result['accepted'], e.last_result)
            self.settle(f, r, e)
        self.assertEqual(len(observed), 1)
        stats, result, at = observed[0]
        self.assertGreater(at, until - .8)
        self.assertLess(at, until)
        if root == 18105001:
            self.assertEqual(result['hits'][0]['block_chance'], 0)
            self.assertEqual(r.boss['cannot_block_until'], until)
        else:
            self.assertEqual(stats.external_defense, base.external_defense * .91)
            self.assertEqual(stats.internal_defense, base.internal_defense)
        f.clock.advance(until - f.clock())
        if root == 18105001:
            self.assertFalse(f.clock() < r._npc().cannot_block_until)
        else:
            self.assertEqual(r._npc().stats.external_defense, base.external_defense)

    def test_daosheng_late_followup_uses_full_duration_then_expires(self):
        self.late_attack(18105001, 3)

    def test_daofa_late_followup_uses_full_duration_then_expires(self):
        self.late_attack(18101001, 6)

    def retry_hit(self, root, seconds):
        f, r, e = self.ready(18105100 if root == 18105001 else None)
        r.rng.seed(3)
        f.route(root, 6610)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        hp = r.boss['hp']
        disk = f.store.path.read_bytes()
        raw = f.skills.poll_replies()
        with patch.object(f.store, '_commit', side_effect=OSError('真武单人减益保存失败')) as write:
            self.assertEqual(r.accepted(raw), [])
            write.assert_called_once()
        self.assertEqual(r.boss['hp'], hp)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertNotIn('cannot_block_until', r.boss)
        self.assertNotIn(str(r.boss['actor']) + ':zhenwu.longzhu.external_defense',
            e.state['status'].get('career_effect_leases', {}))
        f.clock.advance(.8)
        committed = []
        commit = f.store._commit

        def record(draft):
            commit(draft)
            if draft.travel['instance']['hp'][str(r.boss['actor'])][0] < hp[0]:
                committed.append(f.clock())

        with patch.object(f.store, '_commit', side_effect=record):
            self.settle(f, r, e)
        self.assertEqual(len(committed), 1)
        if root == 18105001:
            until = r.boss['cannot_block_until']
        else:
            until = e.state['status']['career_effect_leases'][str(r.boss['actor']) + ':zhenwu.longzhu.external_defense']['until']
        self.assertAlmostEqual(until, committed[0] + seconds)
        before = copy.deepcopy((r.boss, e.state))
        f.clock.advance(.2)
        self.assertEqual(r.accepted(raw), [])
        self.assertEqual((r.boss, e.state), before)

    def test_daosheng_retry_installs_once_and_stage_replay_does_not_refresh(self):
        self.retry_hit(18105001, 3)

    def test_daofa_retry_installs_once_and_stage_replay_does_not_refresh(self):
        self.retry_hit(18101001, 6)

    def test_guixuan_four_actual_waves_refresh_one_debuff_after_slow_first_save(self):
        f, r, e = self.ready()
        r.rng.seed(3)
        actor = str(r.boss['actor'])
        hp = [r.boss['hp'][0]]
        base = r._npc().stats.external_defense
        commit = f.store._commit
        installed = []

        def slow(draft):
            next_hp = draft.travel['instance']['hp'][actor][0]
            hit = next_hp < hp[0]
            if hit and not installed:
                f.clock.advance(.8)
            commit(draft)
            if hit:
                hp[0] = next_hp
                installed.append(f.clock())

        with patch.object(f.store, '_commit', side_effect=slow):
            f.route(18112101, 6620)
            self.assertTrue(e.last_result['accepted'], e.last_result)
            self.settle(f, r, e)
        self.assertEqual(len(installed), 4)
        leases = [v for k, v in e.state['status']['career_effect_leases'].items()
                  if k.endswith(':zhenwu.longzhu.external_defense')]
        self.assertEqual(len(leases), 1)
        self.assertAlmostEqual(leases[0]['until'], installed[-1] + 6)
        self.assertEqual(r._npc().stats.external_defense, base * .91)
        self.assertNotIn('career_zhenwu_debuffs', r.boss)
        f.clock.advance(leases[0]['until'] - f.clock())
        self.assertEqual(r._npc().stats.external_defense, base)

    def test_real_misses_do_not_install_daofa_or_daosheng_debuff(self):
        self.profile = copy.deepcopy(self.profile)
        self.profile['level'] = 73
        self.profile['fight'][37] = 1000
        for root in (18101001, 18105001):
            with self.subTest(root=root):
                f, r, e = self.ready(18105100 if root == 18105001 else None)
                r.rng.seed(2)
                observed = []
                quote = phase.quote_player

                def record(*args, **kwargs):
                    result = quote(*args, **kwargs)
                    observed.append(result)
                    return result

                with patch.object(phase, 'quote_player', side_effect=record):
                    f.route(root, 6650)
                    self.assertTrue(e.last_result['accepted'], e.last_result)
                    self.settle(f, r, e)
                self.assertTrue(observed)
                self.assertTrue(all(not hit['hit'] for row in observed for hit in row['hits']))
                hits = [row for name, row in f.events if name == 'dungeon_player_hit' and row['spell'] == root]
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0]['damage'], 0)
                self.assertNotIn('cannot_block_until', r.boss)
                self.assertNotIn(str(r.boss['actor']) + ':zhenwu.longzhu.external_defense',
                    e.state['status']['career_effect_leases'])
                self.assertNotIn('career_zhenwu_debuffs', r.boss)
                self.doCleanups()

    def test_hp_floor_hit_still_installs_full_duration_after_slow_save(self):
        for root, seconds in ((18101001, 6), (18105001, 3)):
            with self.subTest(root=root):
                f, r, e = self.ready(18105100 if root == 18105001 else None)
                r.rng.seed(3)
                hp = r.boss['hp']
                r.boss['row'] = dict(r.boss['row'], hp_floor=hp[0])
                r.boss['superarmor'] = True
                f.route(root, 6651)
                self.assertTrue(e.last_result['accepted'], e.last_result)
                commit = f.store._commit
                committed = []
                prefix = 'entry:' + r.casts[(root, 6651)]['entry_prefix'] + ':'

                def slow(draft):
                    new_receipts = set(draft.travel['instance']['casts']) - set(f.store.state.travel['instance']['casts'])
                    hit = any(receipt.startswith(prefix) and receipt != prefix + 'cost' for receipt in new_receipts)
                    if hit:
                        f.clock.advance(.8)
                    commit(draft)
                    if hit:
                        committed.append(f.clock())

                with patch.object(f.store, '_commit', side_effect=slow):
                    self.settle(f, r, e)
                self.assertEqual(len(committed), 1)
                self.assertEqual(r.boss['hp'], hp)
                if root == 18105001:
                    until = r.boss['cannot_block_until']
                else:
                    until = e.state['status']['career_effect_leases'][str(r.boss['actor']) + ':zhenwu.longzhu.external_defense']['until']
                self.assertAlmostEqual(until, committed[0] + seconds)
                self.assertNotIn('career_zhenwu_debuffs', r.boss)
                self.doCleanups()


if __name__ == '__main__':
    unittest.main()
