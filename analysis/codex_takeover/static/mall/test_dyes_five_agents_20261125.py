"""染色专项：仅在临时角色上验证扣料、重放、旧会话和写盘失败。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import patch
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fashion_dye_protocol import EMPTY_TIE_DYE, TIE_UNIT, decode_dye
from fashion_protocol import build_set_wire, decode_set_wire
from native_fashion import Fashion
from native_items import NormalItem, build_update
from native_purchase_store import ItemPolicy, PurchaseStore
from role_fashion_projection import project_role_fashion

ACTOR = 0x10000034fa033
BASIC_MATERIAL = 2490091
TIE_MATERIAL = 3000414


def request(action, body, callback):
    payload = bytes([action]) + body + struct.pack('>i', callback)
    return struct.pack('>IIIIQI', len(payload) + 28, 0x48a, 0, callback, ACTOR, 0x48a) + payload


def basic_request(callback=123, *, save=0, hue=0.3):
    dye = struct.pack('>BB4fQi', 1, 1, hue, 666, 666, 666, 0, 0)
    return request(5, struct.pack('>iiiBB', 1, 8272, 0, 0, save) + dye, callback)


def tie_request(callback=123, *, save=0, restore=0):
    wire = (EMPTY_TIE_DYE if restore else
            TIE_UNIT.pack(1, 1001, 0, 1, 50, 60, 10, 80, 80, 50, 100, 0) + bytes(TIE_UNIT.size))
    return request(11, struct.pack('>iiiBB', 1, 5188, 799, restore, save) + wire, callback)


class DyeTransactionsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='dyes_five_agents_20261125_')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'temporary_role.json'
        self.policies = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                         for tid in (BASIC_MATERIAL, TIE_MATERIAL)}
        self.store = PurchaseStore(self.path, ACTOR, self.policies, initial_wallets={'points': 1000})
        self.store.state.items = [NormalItem(BASIC_MATERIAL, 1, 100, 0, flags=1),
                                  NormalItem(TIE_MATERIAL, 2, 25, 1)]
        self.store.state.fashion_owned = {8272: 0, 5188: 0}
        ids = [0] * 35
        ids[2] = 8272
        self.store.state.fashion_sets = {1: build_set_wire(ids).hex()}
        self.store.state.fashion_active = 1
        self.store._commit(self.store.state)
        self.events = []
        self.connect()

    def connect(self):
        effect = SimpleNamespace(powers=deepcopy(self.store.state.powers), ready_at={})
        bag = SimpleNamespace(items={}, effect_handler=effect)
        items = SimpleNamespace(bag=bag, actor=ACTOR, equipment=list(self.store.state.equipped))

        def restore():
            bag.items = {(item.container, item.position): item for item in self.store.state.items}

        restore()
        mall = SimpleNamespace(store=self.store, items=items, _restore=restore,
                               snapshot_packets=lambda: [build_update(self.store.state.items)])
        self.fashion = Fashion(mall, {'actor_id': ACTOR, 'model': bytes(4).hex()},
                               lambda event, **data: self.events.append((event, data)))

    def reload(self):
        self.store = PurchaseStore(self.path, ACTOR, self.policies)
        self.connect()

    def apply(self, packet):
        replies = self.fashion.handle_request(0x48a, packet)
        ack = next(reply for reply in replies if int.from_bytes(reply[4:8], 'big') == 0x48b)
        return struct.unpack_from('>i', ack, 12)[0]

    def stock(self, template):
        return sum(item.count for item in self.store.state.items if item.template_id == template)

    def select_tie_outfit(self):
        proposed = deepcopy(self.store.state)
        ids = [0] * 35
        ids[2] = 5188
        proposed.fashion_sets[1] = build_set_wire(ids).hex()
        self.store._commit(proposed)
        self.fashion.mall._restore()

    def assert_unchanged(self, raw, before, bag):
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.fashion.items.bag.items, bag)

    def test_material_shortage_keeps_both_dye_paths_unchanged(self):
        for make_request, material in ((basic_request, BASIC_MATERIAL), (tie_request, TIE_MATERIAL)):
            with self.subTest(material=material):
                proposed = deepcopy(self.store.state)
                proposed.items = [item for item in proposed.items if item.template_id != material]
                self.store._commit(proposed)
                self.fashion.mall._restore()
                raw, before, bag = self.path.read_bytes(), deepcopy(self.store.state), dict(self.fashion.items.bag.items)
                self.assertEqual(self.apply(make_request()), -120008)
                self.assert_unchanged(raw, before, bag)

    def test_basic_write_failure_retry_and_relogin_keep_color_and_stock_together(self):
        raw, before, bag = self.path.read_bytes(), deepcopy(self.store.state), dict(self.fashion.items.bag.items)
        packet = basic_request()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('dyes isolated disk full')):
            self.assertEqual(self.apply(packet), -120008)
        self.assert_unchanged(raw, before, bag)
        self.assertEqual(self.apply(packet), 0)
        self.reload()
        self.assertEqual(self.stock(BASIC_MATERIAL), 70)
        color = decode_dye(bytes.fromhex(self.store.state.fashion_dyes[8272]['current']))
        self.assertAlmostEqual(color['values'][0], 0.3)
        raw = self.path.read_bytes()
        self.assertEqual(self.apply(packet), 0)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_tie_write_failure_retry_and_relogin_keep_pattern_and_stock_together(self):
        self.select_tie_outfit()
        raw, before, bag = self.path.read_bytes(), deepcopy(self.store.state), dict(self.fashion.items.bag.items)
        packet = tie_request(save=1)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('dyes isolated disk full')):
            self.assertEqual(self.apply(packet), -120008)
        self.assert_unchanged(raw, before, bag)
        self.assertEqual(self.apply(packet), 0)
        self.reload()
        self.assertEqual(self.stock(TIE_MATERIAL), 20)
        record = self.store.state.fashion_tie_dyes[5188]
        self.assertEqual(record['saved'][0], record['current'])
        self.assertEqual(project_role_fashion(self.store.state)['equip_tie_dyes'],
                         [(18, 1, bytes.fromhex(record['current']))])
        self.assertEqual(decode_set_wire(bytes.fromhex(self.store.state.fashion_sets[1]))['tie_dye'][2], 1)
        raw = self.path.read_bytes()
        self.assertEqual(self.apply(packet), 0)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_saved_colors_remain_free_with_new_callback_after_relogin(self):
        for make_request, material in ((basic_request, BASIC_MATERIAL), (tie_request, TIE_MATERIAL)):
            with self.subTest(material=material):
                self.assertEqual(self.apply(make_request(save=1)), 0)
                self.reload()
                before = self.stock(material)
                self.assertEqual(self.apply(make_request(callback=124, save=1)), 0)
                self.assertEqual(self.stock(material), before)
                self.reload()
                self.assertEqual(self.stock(material), before)

    def stale_session(self, make_request, *, replay):
        packet = make_request()
        if replay:
            self.assertEqual(self.apply(packet), 0)
        external = PurchaseStore(self.path, ACTOR, self.policies)
        proposed = deepcopy(external.state)
        proposed.wallets['points'] -= 100
        external._commit(proposed)
        raw, before, bag = self.path.read_bytes(), deepcopy(self.store.state), dict(self.fashion.items.bag.items)
        self.assertEqual(self.apply(packet), -120008)
        self.assert_unchanged(raw, before, bag)
        self.assertEqual(PurchaseStore(self.path, ACTOR, self.policies).state.wallets['points'], 900)

    def test_basic_stale_new_request_cannot_overwrite_newer_save(self):
        self.stale_session(basic_request, replay=False)

    def test_basic_stale_replay_cannot_acknowledge_old_snapshot(self):
        self.stale_session(basic_request, replay=True)

    def test_tie_stale_new_request_cannot_overwrite_newer_save(self):
        self.stale_session(tie_request, replay=False)

    def test_tie_stale_replay_cannot_acknowledge_old_snapshot(self):
        self.stale_session(tie_request, replay=True)

    def test_concurrent_basic_requests_keep_both_charges_and_receipts(self):
        first_at_commit, release_first, second_started, second_done = Event(), Event(), Event(), Event()
        sequence_lock = Lock()
        commit = self.fashion.commit
        commits = 0

        def gated_commit(**changes):
            nonlocal commits
            with sequence_lock:
                commits += 1
                first = commits == 1
            if first:
                first_at_commit.set()
                if not release_first.wait(5):
                    raise TimeoutError('染色专项未释放首个提交')
            return commit(**changes)

        def second_apply():
            second_started.set()
            try:
                return self.apply(basic_request(callback=124, hue=0.4))
            finally:
                second_done.set()

        with patch.object(self.fashion, 'commit', side_effect=gated_commit), ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.apply, basic_request())
            try:
                self.assertTrue(first_at_commit.wait(5))
                second = pool.submit(second_apply)
                self.assertTrue(second_started.wait(5))
                second_done.wait(0.5)
            finally:
                release_first.set()
            self.assertEqual(first.result(timeout=5), 0)
            self.assertEqual(second.result(timeout=5), 0)
        self.reload()
        self.assertEqual(self.stock(BASIC_MATERIAL), 40)
        record = self.store.state.fashion_dyes[8272]
        self.assertEqual(len(record['history']), 2)
        self.assertAlmostEqual(decode_dye(bytes.fromhex(record['current']))['values'][0], 0.4)
        raw = self.path.read_bytes()
        self.assertEqual(self.apply(basic_request()), 0)
        self.assertEqual(self.apply(basic_request(callback=124, hue=0.4)), 0)
        self.assertEqual(self.path.read_bytes(), raw)


if __name__ == '__main__':
    unittest.main()
