"""公共/私有 Entry 与 FashionSummons 的轻量冷却协议回归。"""
from pathlib import Path
from types import SimpleNamespace
import copy
import math
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]

import test_fashion_next5_summons_gcd as fixture
import native_entry_runtime as private_entry
import native_entry_world as public_entry
from cooldown_protocol import CooldownRow
from native_skill_cooldowns import binding

LANYUE, YULUN, SHEYUE = 20162407, 20182846, 20162610


class CooldownSyncTests(unittest.TestCase):
    start = fixture.RemainingSummonGcdTests.start
    sample = fixture.RemainingSummonGcdTests.sample
    request = fixture.RemainingSummonGcdTests.request
    begin = fixture.RemainingSummonGcdTests.begin
    settle = fixture.RemainingSummonGcdTests.settle
    rows = fixture.RemainingSummonGcdTests.rows

    def start_entry(self, kind):
        self.start(LANYUE)
        self.coordinator.profile['_literal_book_skills'] += [YULUN, SHEYUE]
        self.coordinator.profile['resources'] = dict(rows=[])
        self.coordinator.fashion_summons = self.manager
        self.store.state.powers = {0: (100, 100), 1: (100, 100)}
        private = kind == 'private'
        self.scope = (*self.scope[:3], 17 if private else 0)
        self.store.state.travel['instance'] = dict(casts=[]) if private else None
        self.context = dict(scope=self.scope, powers=copy.deepcopy(self.store.state.powers),
                            target=None, private=private)
        effect = SimpleNamespace(powers=copy.deepcopy(self.store.state.powers))
        self.coordinator.active[1] = SimpleNamespace(bag=SimpleNamespace(effect_handler=effect))
        self.runtime = SimpleNamespace(
            c=self.coordinator, mall=SimpleNamespace(actor=self.actor), store=self.store,
            terrain=self.terrain, clock=lambda: self.now, map_id=self.scope[1],
            scene=self.scope[2], instance=self.scope[3], context=dict(casts=[]),
            state=dict(mobs={}), cooldowns={}, active_cd_bindings={}, effect=effect,
            casts={(LANYUE, 1): dict(charged=False, accepted=False, generation=1, serial=1)},
            _cd_key=lambda spell: binding(spell)['cd_id'], _commit=self.store._commit,
            _cancel_followups=lambda *args, **kwargs: None, emit=lambda *args, **kwargs: None)
        self.module = private_entry if private else public_entry
        self.proposal = dict(spell=LANYUE, flow=1, generation=1, scope=self.scope,
                             direction=0., costs={}, expected_powers=self.context['powers'])
        # 保留真实 authority、冷却账本和编码；只替代场景快照及无关神兵被动准备。
        snapshot = '_snapshot' if private else 'snapshot'
        self.snapshot = self.enterContext(patch.object(self.module, snapshot, return_value=self.context))
        self.enterContext(patch('native_shenbing_passive_entry.prepare', return_value=None))

    def shared(self, packets):
        return [row for row in self.rows(packets) if row.type == 0]

    def expected(self, group, deadline, total):
        return CooldownRow(0, group, min(total, math.ceil((deadline - self.now) * 1000)), total)

    def ledgers(self):
        return copy.deepcopy((self.manager.cooldowns, self.manager.performance_gcd,
                              self.manager.shared_group_records, self.runtime.cooldowns,
                              self.runtime.active_cd_bindings))

    def test_original_lanyue_and_yulun_groups_stay_600_and_700_ms(self):
        for spell in (LANYUE, YULUN):
            with self.subTest(spell=spell):
                self.assertEqual([(g['id'], int(g['duration_ms'])) for g in binding(spell)['groups']],
                                 [(0, 600), (9, 700)])

    def test_public_and_private_entry_emit_each_group_once(self):
        for kind in ('public', 'private'):
            with self.subTest(kind=kind):
                self.start_entry(kind)
                _, packets = self.module.authority(self.runtime, 'commit', self.proposal)
                self.assertEqual(self.shared(packets),
                                 [CooldownRow(0, 0, 600, 600), CooldownRow(0, 9, 700, 700)])
                total = int(self.entry.row(LANYUE)['cdLength'])
                self.assertEqual([row for row in self.rows(packets) if row.type == 1],
                                 [CooldownRow(1, binding(LANYUE)['cd_id'], total, total)])
                self.assertEqual(self.manager.performance_gcd, (self.actor, 100.6, 600))
                self.assertEqual(self.manager.shared_group_records, {(self.actor, 9): (100.7, 700)})

    def test_public_and_private_sync_is_unique_read_only_and_expires_on_deadline(self):
        for kind in ('public', 'private'):
            with self.subTest(kind=kind):
                self.start_entry(kind)
                self.module.authority(self.runtime, 'commit', self.proposal)
                before = self.ledgers()
                for now in (100.125, 100.6, 100.625, 100.7):
                    with self.subTest(now=now):
                        self.now = now
                        expected = [self.expected(group, deadline, total)
                                    for group, deadline, total in ((0, 100.6, 600), (9, 100.7, 700))
                                    if now < deadline]
                        first = self.manager.sync_cooldown()
                        self.assertEqual(self.shared(first), expected)
                        self.assertEqual(self.manager.sync_cooldown(), first)
                        self.assertEqual(self.ledgers(), before)

    def test_longer_live_group0_rejects_entry_without_shortening_or_retiming(self):
        for kind in ('public', 'private'):
            for total in (1000, 1500):
                with self.subTest(kind=kind, total=total):
                    self.start_entry(kind)
                    deadline = 100. + total / 1000
                    self.manager.cooldowns[self.actor, 0] = deadline
                    self.manager.performance_gcd = (self.actor, deadline, total)
                    self.now = 100.125
                    before = self.ledgers()
                    for action in ('snapshot', 'commit'):
                        with self.assertRaisesRegex(ValueError, '冷却'):
                            self.module.authority(self.runtime, action, self.proposal)
                        self.assertEqual(self.ledgers(), before)
                    self.snapshot.assert_not_called()
                    self.assertEqual(self.shared(self.manager.sync_cooldown()),
                                     [self.expected(0, deadline, total)])
                    self.assertEqual(self.ledgers(), before)

    def test_live_group9_survives_group0_expiry_without_duplicate_sync(self):
        for kind in ('public', 'private'):
            with self.subTest(kind=kind):
                self.start_entry(kind)
                self.manager.cooldowns.update({(self.actor, 0): 100.6, (self.actor, 9): 100.7})
                self.manager.performance_gcd = (self.actor, 100.6, 600)
                self.manager.shared_group_records[self.actor, 9] = (100.7, 700)
                self.now = 100.625
                before = self.ledgers()
                with self.assertRaisesRegex(ValueError, '冷却'):
                    self.module.authority(self.runtime, 'commit', self.proposal)
                self.assertEqual(self.shared(self.manager.sync_cooldown()),
                                 [self.expected(9, 100.7, 700)])
                self.assertEqual(self.ledgers(), before)

    def test_entry_accepts_exact_shared_deadline_with_original_new_totals(self):
        for kind in ('public', 'private'):
            with self.subTest(kind=kind):
                self.start_entry(kind)
                self.manager.cooldowns.update({(self.actor, 0): 100.6, (self.actor, 9): 100.7})
                self.manager.performance_gcd = (self.actor, 100.6, 600)
                self.manager.shared_group_records[self.actor, 9] = (100.7, 700)
                self.now = 100.7
                _, packets = self.module.authority(self.runtime, 'commit', self.proposal)
                self.assertEqual(self.shared(packets),
                                 [CooldownRow(0, 0, 600, 600), CooldownRow(0, 9, 700, 700)])
                self.assertEqual(self.manager.performance_gcd, (self.actor, self.now + .6, 600))
                self.assertEqual(self.manager.shared_group_records[self.actor, 9], (self.now + .7, 700))

    def test_expired_long_group0_does_not_override_new_entry_duration(self):
        for kind in ('public', 'private'):
            with self.subTest(kind=kind):
                self.start_entry(kind)
                self.manager.cooldowns[self.actor, 0] = 101.5
                self.manager.performance_gcd = (self.actor, 101.5, 1500)
                self.now = 101.5
                self.module.authority(self.runtime, 'commit', self.proposal)
                self.now += .125
                self.assertEqual(self.shared(self.manager.sync_cooldown()),
                                 [self.expected(0, 102.1, 600), self.expected(9, 102.2, 700)])

    def test_other_actor_records_are_not_synced_or_used_as_entry_gate(self):
        for kind in ('public', 'private'):
            with self.subTest(kind=kind):
                self.start_entry(kind)
                other = self.actor + 1
                self.manager.cooldowns.update({(other, 0): 110., (other, 9): 110.})
                self.manager.performance_gcd = (other, 110., 1500)
                self.manager.shared_group_records[other, 9] = (110., 1000)
                self.assertEqual(self.shared(self.manager.sync_cooldown()), [])
                self.module.authority(self.runtime, 'commit', self.proposal)
                self.now += .125
                self.assertEqual(self.shared(self.manager.sync_cooldown()),
                                 [self.expected(0, 100.6, 600), self.expected(9, 100.7, 700)])
                self.assertEqual(self.manager.cooldowns[other, 0], 110.)
                self.assertEqual(self.manager.shared_group_records[other, 9], (110., 1000))

    def test_yulun_lightweight_commit_and_resync_keep_original_totals(self):
        self.start(YULUN)
        self.coordinator.profile['_literal_book_skills'] += [LANYUE, SHEYUE]
        self.begin()
        packets = self.settle()
        self.assertEqual(self.shared(packets),
                         [CooldownRow(0, 0, 600, 600), CooldownRow(0, 9, 700, 700)])
        before = copy.deepcopy((self.manager.cooldowns, self.manager.performance_gcd,
                                self.manager.shared_group_records))
        self.now += .125
        expected = [self.expected(0, 100.6, 600), self.expected(9, 100.7, 700)]
        self.assertEqual(self.shared(self.manager.sync_cooldown()), expected)
        self.manager.clear_group(YULUN)
        self.assertEqual(self.shared(self.manager.sync_cooldown()), expected)
        self.assertEqual((self.manager.cooldowns, self.manager.performance_gcd,
                          self.manager.shared_group_records), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
