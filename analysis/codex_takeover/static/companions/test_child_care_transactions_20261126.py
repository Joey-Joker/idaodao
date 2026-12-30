import copy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
sys.path.insert(0, str(ROOT / 'static/mall'))

import child_care
import child_protocol as child
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore
import test_companion_care as care_fixture
from test_child_protocol import decode as decode_child
from test_offline_companion_progression import request, result


class ChildCareTransactionTests(unittest.TestCase):
    setUp = care_fixture.CompanionCareTests.setUp
    services = care_fixture.CompanionCareTests.services
    adopt = care_fixture.CompanionCareTests.adopt
    count = care_fixture.CompanionCareTests.count
    feed = care_fixture.CompanionCareTests.feed

    def raise_toy(self, service, seq=2):
        return service.handle_request(
            child.RAISE_REQ, request(child.RAISE_REQ, struct.pack('>3i', 1, 2, 3), seq))

    def test_cross_day_gift_save_failure_rolls_back_then_same_request_commits_once(self):
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        store.policies[1090113] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['powers'][child_care.TRUST][0] = 200
        draft.items.append(NormalItem(1090113, 9001, 1, 3, flags=1))
        store._commit(draft)
        self.now = child_care.daily_boundary(self.now) + 86401
        old_state = copy.deepcopy(store.state)
        old_save = self.path.read_bytes()

        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            failed = self.raise_toy(service)

        self.assertEqual(result(failed, child.RAISE_RSP), -120008)
        self.assertEqual(store.state, old_state)
        self.assertEqual(self.path.read_bytes(), old_save)

        self.now += 5
        committed = self.raise_toy(service)
        self.assertEqual(result(committed, child.RAISE_RSP), 0)
        row = store.state.children['children'][0]
        self.assertEqual(row['powers'][child_care.TRUST][0], 170)
        self.assertEqual(store.state.children['care_updated'][str(row['rid'])],
                         child_care.daily_boundary(self.now))
        self.assertEqual(self.count(store, 1090113), 0)
        self.assertIn(child.build_power_change(1, child_care.TRUST, 160, 170), committed)
        reloaded = PurchaseStore(self.path, care_fixture.ACTOR, {
            tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in (2220001, 3332169, 3332036, 1090146, 1090113)
        }, wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        self.assertEqual(reloaded.state, store.state)

    def test_same_gift_replay_across_day_does_not_repeat_effect_and_care_catches_up(self):
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        store.policies[1090113] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['powers'][child_care.TRUST][0] = 100
        draft.items.append(NormalItem(1090113, 9001, 2, 3, flags=1))
        store._commit(draft)
        original = self.raise_toy(service)
        self.assertEqual(result(original, child.RAISE_RSP), 0)
        first = copy.deepcopy(store.state)
        first_cursor = copy.deepcopy(store.state.children['care_updated'])

        self.now = child_care.daily_boundary(self.now) + 86401
        replay = self.raise_toy(service)
        self.assertEqual(result(replay, child.RAISE_RSP), 0)
        self.assertEqual(store.state.children['children'][0]['powers'][child_care.TRUST][0], 100)
        self.assertEqual(self.count(store, 1090113), 1)
        self.assertEqual(len(store.state.receipts), len(first.receipts))
        boundary = child_care.daily_boundary(self.now)
        row = store.state.children['children'][0]
        self.assertGreater(store.state.children['care_updated'][str(row['rid'])],
                           first_cursor[str(row['rid'])])
        self.assertEqual(store.state.children['care_updated'][str(row['rid'])],
                         boundary)
        self.assertIn(child.build_power_change(1, child_care.TRUST, 110, 100), replay)
        self.assertEqual(service.poll_care(), [])

    def test_cross_day_food_replay_settles_care_without_consuming_food_twice(self):
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['powers'][child_care.TRUST][0] = 100
        store._commit(draft)

        original = self.feed(service, seq=2)
        original_packet = next(packet for packet in original
                               if int.from_bytes(packet[4:8], 'big') == child.FEED_RSP)
        self.assertEqual(decode_child(child.FEED_RSP, original_packet[12:])[1], 0)
        first = copy.deepcopy(store.state)
        first_row = first.children['children'][0]
        first_trust = first_row['powers'][child_care.TRUST][0]
        first_food_count = self.count(store, 2220001)
        self.now = child_care.daily_boundary(self.now) + 86401

        replay = self.feed(service, seq=2)

        expected = copy.deepcopy(first)
        child_care.settle(expected.children, self.now)
        current = store.state.children['children'][0]['powers'][child_care.TRUST][0]
        settled = expected.children['children'][0]['powers'][child_care.TRUST][0]
        replay_packet = next(packet for packet in replay
                             if int.from_bytes(packet[4:8], 'big') == child.FEED_RSP)
        self.assertEqual(decode_child(child.FEED_RSP, replay_packet[12:])[1], 0)
        self.assertEqual(current, settled)
        self.assertEqual(self.count(store, 2220001), first_food_count)
        self.assertEqual(len(store.state.receipts), len(first.receipts))
        self.assertIn(child.build_power_change(1, child_care.TRUST, first_trust, settled), replay)
        self.assertEqual(store.state.children['care_updated'], expected.children['care_updated'])
        self.assertEqual(service.poll_care(), [])

    def test_one_care_poll_settles_every_overdue_child(self):
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        self.assertEqual(result(self.adopt(service, '第二位', 2), child.ADOPT_RSP), 0)
        draft = copy.deepcopy(store.state)
        for row in draft.children['children']:
            row['powers'][child_care.TRUST][0] = 200
        store._commit(draft)
        self.now = child_care.daily_boundary(self.now) + 86401

        packets = service.poll_care()

        self.assertEqual([row['powers'][child_care.TRUST][0]
                          for row in store.state.children['children']], [160, 160])
        self.assertEqual([store.state.children['care_updated'][str(row['rid'])]
                          for row in store.state.children['children']],
                         [child_care.daily_boundary(self.now)] * 2)
        self.assertIn(child.build_power_change(1, child_care.TRUST, 200, 160), packets)
        self.assertIn(child.build_power_change(2, child_care.TRUST, 200, 160), packets)
        reloaded = PurchaseStore(self.path, care_fixture.ACTOR, {
            tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in (2220001, 3332169, 3332036, 1090146, 1090113)
        }, wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        self.assertEqual(reloaded.state.children, store.state.children)


if __name__ == '__main__':
    unittest.main()
