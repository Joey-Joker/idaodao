"""照性丹公共type2 CD注册及真实PurchaseStore保存边界，不调用性别handler。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cooldown_protocol import CooldownRow, decode_cooldown
from native_inventory_store import COOLDOWNS, SaveError
from native_item_cooldowns import ITEM_CD, build_item_cooldown, build_restore_cooldown
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore

DURATIONS = {2490231: 1800000, 2490232: 200}
WALL = 1795700000.0
MONO = 5000.0


class GenderItemCooldownMappingTests(unittest.TestCase):
    def test_registration_matches_verified_contract_and_original_item_rows(self):
        contract = json.loads(Path(__file__).with_name('gender_common_cd_contract_20261127.json').read_bytes())
        raw = Path(__file__).with_name('gender_change_commit_evidence_20261127.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), contract['original_item_evidence']['sha256'])
        original = json.loads(raw)['tables']['item_rows']
        overrides = contract['runtime']['override_table']['payload']['rows']
        for tid, duration in DURATIONS.items():
            with self.subTest(template=tid):
                expected = dict(skill_id=0, individual_ms=duration, groups=())
                self.assertEqual(ITEM_CD[tid], expected)
                proposed = contract['proposed_registration'][str(tid)]
                self.assertEqual(dict(proposed, groups=tuple(proposed['groups'])), expected)
                self.assertEqual(COOLDOWNS[tid], duration / 1000)
                item = original[str(tid)]
                self.assertEqual(hashlib.sha256(bytes.fromhex(item['raw_hex'])).hexdigest(), item['sha256'])
                self.assertEqual(item['fields']['fCDLength'], duration)
                for field in ('nGCDGroupIDArray', 'fGCDLengthArray', 'fGCDFactorArray'):
                    self.assertEqual(item['fields'][field], [])
                self.assertEqual(contract['runtime']['items'][str(tid)]['payload']['skillEffect'], 0)
                self.assertNotIn(tid, {row['itemId'] for row in overrides})

    def test_type2_packet_has_exact_item_duration_and_no_gcd_at_boundaries(self):
        for tid, duration in DURATIONS.items():
            with self.subTest(template=tid):
                self.assertEqual(decode_cooldown(build_item_cooldown(tid)[0]),
                                 (None, [CooldownRow(2, tid, duration, duration)]))
                for remaining in (0, 1, duration - 1, duration):
                    packets = build_item_cooldown(tid, remaining)
                    self.assertEqual(len(packets), 1)
                    self.assertEqual(decode_cooldown(packets[0]),
                                     (None, [CooldownRow(2, tid, remaining, duration)]))
                for remaining in (-1, duration + 1, 0.5):
                    with self.assertRaisesRegex(ValueError, 'remaining cooldown'):
                        build_item_cooldown(tid, remaining)

    def test_restore_callback_keeps_existing_skills_and_rejects_zero_skill(self):
        for tid, skill, duration, group in ((2220250, 332009, 180000, 101),
                                             (2002018, 330065, 180000, 1988),
                                             (9554005, 330051, 300000, 1983),
                                             (9554006, 330052, 300000, 1999)):
            with self.subTest(template=tid):
                self.assertEqual(decode_cooldown(build_restore_cooldown(skill, duration)[0]),
                                 (None, [CooldownRow(2, tid, duration, duration),
                                         CooldownRow(0, group, duration, duration)]))
        for duration in DURATIONS.values():
            with self.assertRaisesRegex(ValueError, 'restore callback'):
                build_restore_cooldown(0, duration)


class GenderItemCooldownStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'gender-cooldowns.mall.json'
        self.actor = 0x1000000001
        self.policies = {tid: ItemPolicy('normal', 9999) for tid in DURATIONS}
        self.clocks = [WALL, MONO]
        self.store = PurchaseStore(self.path, self.actor, self.policies,
                                   initial_items=[NormalItem(tid, 0x700000000000001 + slot, 2, slot)
                                                  for slot, tid in enumerate(DURATIONS)],
                                   wall_clock=lambda: self.clocks[0], mono_clock=lambda: self.clocks[1])
        self.store.commit_inventory(self.store.state.items, self.store.state.powers, {})

    def save_both(self):
        ready = {tid: self.store.mono_clock() + duration / 1000 for tid, duration in DURATIONS.items()}
        self.store.commit_inventory(self.store.state.items, self.store.state.powers, ready)
        return ready

    def cold(self, elapsed):
        return PurchaseStore(self.path, self.actor, self.policies,
                             wall_clock=lambda: WALL + elapsed, mono_clock=lambda: 73.0)

    def test_real_store_persists_both_epoch_deadlines_and_cold_restores_type2(self):
        items, powers = deepcopy(self.store.state.items), deepcopy(self.store.state.powers)
        ready = self.save_both()
        self.assertEqual(self.store.state.ready_at, ready)
        doc = json.loads(self.path.read_bytes())
        self.assertEqual(set(doc['cooldowns']), {'2490231', '2490232'})
        self.assertEqual(doc['saved_at'], WALL)
        before = self.path.read_bytes()
        cold = self.cold(0.05)
        self.assertIsNot(cold.state, self.store.state)
        self.assertEqual(cold.state.items, items)
        self.assertEqual(cold.state.powers, powers)
        for tid, duration in DURATIONS.items():
            with self.subTest(template=tid):
                self.assertAlmostEqual(doc['cooldowns'][str(tid)], WALL + duration / 1000, places=6)
                remaining = cold.state.ready_at[tid] - cold.mono_clock()
                self.assertAlmostEqual(remaining, duration / 1000 - 0.05, places=5)
                self.assertEqual(decode_cooldown(build_item_cooldown(tid, round(remaining * 1000))[0]),
                                 (None, [CooldownRow(2, tid, duration - 50, duration)]))
        self.assertEqual(self.path.read_bytes(), before)

    def test_each_deadline_keeps_one_ms_then_expires_at_exact_boundary(self):
        self.save_both()
        before = self.path.read_bytes()
        for tid, duration in DURATIONS.items():
            with self.subTest(template=tid):
                cold = self.cold(duration / 1000 - 0.001)
                remaining = cold.state.ready_at[tid] - cold.mono_clock()
                self.assertGreater(remaining, 0)
                self.assertEqual(decode_cooldown(build_item_cooldown(tid, round(remaining * 1000))[0]),
                                 (None, [CooldownRow(2, tid, 1, duration)]))
                self.assertNotIn(tid, self.cold(duration / 1000).state.ready_at)
                self.assertNotIn(tid, self.cold(duration / 1000 + 0.001).state.ready_at)
        self.assertIn(2490231, self.cold(0.2).state.ready_at)
        self.assertNotIn(2490232, self.cold(0.2).state.ready_at)
        self.assertEqual(self.path.read_bytes(), before)

    def test_resaving_owner_state_does_not_restart_either_deadline(self):
        ready = self.save_both()
        original = json.loads(self.path.read_bytes())['cooldowns']
        self.clocks[:] = [WALL + 0.05, MONO + 0.05]
        self.store.commit_inventory(self.store.state.items, self.store.state.powers, self.store.state.ready_at)
        self.assertEqual(self.store.state.ready_at, ready)
        saved = json.loads(self.path.read_bytes())['cooldowns']
        for tid in DURATIONS:
            self.assertAlmostEqual(saved[str(tid)], original[str(tid)], places=6)
        cold = self.cold(0.1)
        for tid, duration in DURATIONS.items():
            self.assertAlmostEqual(cold.state.ready_at[tid] - cold.mono_clock(), duration / 1000 - 0.1, places=5)

    def test_overlong_commit_is_rejected_without_mutating_owner_or_save(self):
        self.save_both()
        before, state = self.path.read_bytes(), deepcopy(self.store.state)
        for tid, duration in DURATIONS.items():
            with self.subTest(template=tid):
                ready = dict(state.ready_at)
                # Existing owner permits 1ms floating-point tolerance; exceed it.
                ready[tid] = MONO + duration / 1000 + 0.002
                with self.assertRaisesRegex(PurchaseError, '^Cooldown bound$'):
                    self.store.commit_inventory(state.items, state.powers, ready)
                self.assertEqual(self.store.state, state)
                self.assertEqual(self.path.read_bytes(), before)

    def test_cold_load_rejects_persisted_duration_beyond_existing_tolerance(self):
        self.save_both()
        original = json.loads(self.path.read_bytes())
        for tid, duration in DURATIONS.items():
            with self.subTest(template=tid):
                doc = deepcopy(original)
                doc['cooldowns'][str(tid)] = doc['saved_at'] + duration / 1000 + 0.002
                path = self.path.with_name(f'overlong-{tid}.mall.json')
                path.write_text(json.dumps(doc), encoding='utf-8')
                with self.assertRaisesRegex(SaveError, '^Cooldown outside verified duration$'):
                    PurchaseStore(path, self.actor, self.policies,
                                  wall_clock=lambda: WALL, mono_clock=lambda: 73.0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
