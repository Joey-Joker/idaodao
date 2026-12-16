from pathlib import Path
import copy
import math
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning'), str(CORE / 'static/combat')]

import test_fashion_next5_summons_gcd as boundary
import test_fashion_panda_summons as session
from cooldown_protocol import CooldownRow
from native_skill_cooldowns import binding


GROUPS = {20182846: (9, 700), 20200716: (67, 1000)}


class SummonSharedGroupTests(unittest.TestCase):
    start = boundary.RemainingSummonGcdTests.start
    sample = boundary.RemainingSummonGcdTests.sample
    request = boundary.RemainingSummonGcdTests.request
    begin = boundary.RemainingSummonGcdTests.begin
    settle = boundary.RemainingSummonGcdTests.settle
    rows = boundary.RemainingSummonGcdTests.rows
    assert_uncommitted = boundary.RemainingSummonGcdTests.assert_uncommitted

    def test_original_nonzero_group_bindings_are_distinct_from_group0(self):
        for spell, (group, milliseconds) in GROUPS.items():
            with self.subTest(spell=spell):
                groups = binding(spell)['groups']
                self.assertEqual([(r['id'], int(r['duration_ms']), r['factor']) for r in groups],
                                 [(0, 600 if group == 9 else 1000, 1.), (group, milliseconds, 1.)])

    def test_active_shared_group_rejects_before_query(self):
        for spell, (group, _) in GROUPS.items():
            with self.subTest(spell=spell):
                self.start(spell)
                self.manager.cooldowns[(self.actor, group)] = 101.
                before = copy.deepcopy(self.manager.cooldowns)
                out = self.manager.handle(0x172, self.request())
                self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in out])
                self.assertEqual(self.sent, [])
                self.assertEqual(self.manager.cooldowns, before)
                self.assert_uncommitted()

    def test_queued_job_rechecks_shared_group_and_releases_its_space(self):
        for spell, (group, _) in GROUPS.items():
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                ticket = self.manager.pending['space']
                self.manager.cooldowns[(self.actor, group)] = 101.
                out = self.manager.poll()
                self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in out])
                self.assertNotIn(ticket, self.manager.placement.waiting)
                self.assertNotIn(ticket, self.manager.placement.results)
                self.assertEqual(self.manager.cooldowns, {(self.actor, group): 101.})
                self.assert_uncommitted()

    def test_ready_result_rechecks_shared_group_immediately_before_commit(self):
        for spell, (group, _) in GROUPS.items():
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                take = self.manager.placement.take

                def concurrent_group(request_id):
                    answer = take(request_id)
                    self.manager.cooldowns[(self.actor, group)] = 101.
                    return answer

                with patch.object(self.manager.placement, 'take', side_effect=concurrent_group):
                    out = self.settle()
                self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in out])
                self.assertEqual(self.manager.cooldowns, {(self.actor, group): 101.})
                self.assert_uncommitted()

    def test_success_installs_own_group0_and_original_nonzero_group(self):
        for spell, (group, milliseconds) in GROUPS.items():
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                out = self.settle()
                own = int(binding(spell)['native_cd_ms'])
                gcd = 600 if group == 9 else 1000
                self.assertEqual(self.rows(out), [CooldownRow(1, binding(spell)['cd_id'], own, own),
                    CooldownRow(0, 0, gcd, gcd), CooldownRow(0, group, milliseconds, milliseconds)])
                self.assertEqual(self.manager.cooldowns, {(self.actor, spell): 100. + own / 1000,
                    (self.actor, 0): 100. + gcd / 1000, (self.actor, group): 100. + milliseconds / 1000})
                self.assertEqual(len(self.commits), 1)
                self.assertIsNone(self.manager.pending)

    def test_exact_shared_deadline_allows_cast(self):
        for spell, (group, milliseconds) in GROUPS.items():
            with self.subTest(spell=spell):
                self.start(spell)
                self.manager.cooldowns[(self.actor, group)] = 100.
                self.begin()
                out = self.settle()
                self.assertIn(CooldownRow(0, group, milliseconds, milliseconds), self.rows(out))
                self.assertEqual(len(self.commits), 1)

    def test_other_group_and_other_actor_do_not_block_or_get_overwritten(self):
        for spell, (group, milliseconds) in GROUPS.items():
            for mode in ('other_group', 'other_actor'):
                with self.subTest(spell=spell, mode=mode):
                    self.start(spell)
                    unrelated = (self.actor, 67 if group == 9 else 9) if mode == 'other_group' else (self.actor + 1, group)
                    self.manager.cooldowns[unrelated] = 110.
                    self.begin()
                    self.assertIn(CooldownRow(0, group, milliseconds, milliseconds), self.rows(self.settle()))
                    self.assertEqual(self.manager.cooldowns[unrelated], 110.)
                    self.assertEqual(len(self.commits), 1)

    def test_store_failure_or_unknown_space_does_not_install_shared_group(self):
        for spell in GROUPS:
            for mode in ('store_failure', 'unknown_space'):
                with self.subTest(spell=spell, mode=mode):
                    self.start(spell)
                    self.begin()
                    if mode == 'store_failure':
                        with patch.object(self.store, '_commit', side_effect=OSError('next6 refused')) as writer:
                            out = self.settle()
                        writer.assert_called_once()
                    else:
                        out = self.settle(known=False)
                    self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in out])
                    self.assertEqual(self.rows(out), [])
                    self.assertEqual(self.manager.cooldowns, {})
                    self.assertEqual(self.rows(self.manager.sync_cooldown()), [])
                    self.assert_uncommitted()

    def test_sync_duplicate_and_clear_preserve_committed_nonzero_group(self):
        for spell, (group, milliseconds) in GROUPS.items():
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                self.settle()
                before = copy.deepcopy(self.manager.cooldowns)
                sent = len(self.sent)
                self.assertEqual(self.manager.handle(0x172, self.request()), [])
                self.assertEqual(self.manager.cooldowns, before)
                self.assertEqual(len(self.sent), sent)
                self.assertEqual(len(self.commits), 1)
                self.now += .125
                remaining = min(milliseconds, math.ceil((before[(self.actor, group)] - self.now) * 1000))
                self.assertEqual([r for r in self.rows(self.manager.sync_cooldown()) if (r.type, r.id) == (0, group)],
                                 [CooldownRow(0, group, remaining, milliseconds)])
                self.manager.clear()
                self.assertEqual(self.manager.cooldowns, before)
                self.assertEqual([r for r in self.rows(self.manager.sync_cooldown()) if (r.type, r.id) == (0, group)],
                                 [CooldownRow(0, group, remaining, milliseconds)])
                self.now = before[(self.actor, group)]
                self.assertEqual([r for r in self.rows(self.manager.sync_cooldown()) if (r.type, r.id) == (0, group)], [])

    def test_yulun_group9_outlives_group0_and_cannot_be_bypassed(self):
        self.start(20182846)
        self.begin()
        self.settle()
        self.now = self.manager.cooldowns[(self.actor, 9)] - .0625
        rows = [r for r in self.rows(self.manager.sync_cooldown()) if r.type == 0]
        self.assertEqual(rows, [CooldownRow(0, 9, 63, 700)])
        # 去掉自身CD，单独观察group9在group0到期后的门禁。
        self.manager.cooldowns.pop((self.actor, self.spell))
        fresh = dict(self.terrain.latest_player[1], placement_sequence=2)
        self.assertTrue(self.terrain.receive(fresh))
        out = self.manager.handle(0x172, self.request(flow=2))
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in out])
        self.assertIn('共享冷却', self.events[-1][1]['reason'])
        self.assertEqual(len(self.commits), 1)

    def test_sync_does_not_reuse_stale_total_after_another_writer_changes_deadline(self):
        for spell, (group, _) in GROUPS.items():
            with self.subTest(spell=spell):
                self.start(spell)
                self.begin()
                self.settle()
                self.manager.cooldowns[(self.actor, group)] = 101.5
                self.assertEqual([r for r in self.rows(self.manager.sync_cooldown()) if (r.type, r.id) == (0, group)], [])
                self.assertEqual(self.manager.cooldowns[(self.actor, group)], 101.5)


class SummonSharedGroupSessionTests(unittest.TestCase):
    case = session.PandaSummonTests.case
    error = session.PandaSummonTests.error
    sample = session.PandaSummonTests.sample
    rows = boundary.RemainingSummonGcdTests.rows

    @classmethod
    def setUpClass(cls):
        session.PandaSummonTests.setUpClass()
        cls.catalog = session.PandaSummonTests.catalog
        cls.profiles = session.PandaSummonTests.profiles

    def observe_space(self):
        query = self.sent[-1]['payload']
        self.assertTrue(self.terrain.receive(dict(self.sample(), placement_sequence=1)))
        self.assertTrue(self.terrain.receive(dict(query, kind='fashion_placement_result', known=True,
            cylinder_ok=True, summon_ok=None, sample_sequence=1)))

    def test_real_learning_checks_shared_ledger_then_commits_both_groups(self):
        for spell, book in ((20182846, 1801077), (20200716, 2020004)):
            with self.subTest(spell=spell):
                group, milliseconds = GROUPS[spell]
                session.PandaSummonTests.start(self, 1, book=book)
                self.assertIn(spell, self.c.profile['_literal_book_skills'])
                self.m.cooldowns[(session.ACTOR, group)] = 101.
                request = session.selected_cast(spell, flow=1)
                disk, sent = self.store.path.read_bytes(), len(self.sent)
                rejected = self.c.handle_request(0x172, request)
                self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in rejected])
                self.assertIsNone(self.m.pending)
                self.assertEqual(self.store.path.read_bytes(), disk)
                self.assertEqual(len(self.sent), sent)
                self.now = 101.
                self.sample()
                self.assertEqual(self.c.handle_request(0x172, request), [])
                self.observe_space()
                with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                    out = self.m.poll()
                writer.assert_called_once()
                self.assertIn(CooldownRow(0, group, milliseconds, milliseconds), self.rows(out))
                self.assertEqual(self.m.cooldowns[(session.ACTOR, group)], 101. + milliseconds / 1000)
                self.assertIn(spell, self.m.groups)

    def test_real_lotus_store_failure_preserves_ledger_and_same_flow_can_retry(self):
        session.PandaSummonTests.start(self, 1, book=2020004)
        request = session.selected_cast(20200716, flow=1)
        self.assertEqual(self.c.handle_request(0x172, request), [])
        self.observe_space()
        disk = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('next6 real commit refused')) as writer:
            rejected = self.m.poll()
        writer.assert_called_once()
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in rejected])
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.m.cooldowns, {})
        self.assertEqual(self.c.handle_request(0x172, request), [])
        self.observe_space()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.m.poll()
        writer.assert_called_once()
        self.assertIn(CooldownRow(0, 67, 1000, 1000), self.rows(out))


if __name__ == '__main__':
    unittest.main()
