import copy
import struct
import unittest
from types import SimpleNamespace

import test_offline_companion_progression as previous
from test_offline_companion_progression import ACTOR, request, result
import child_protocol as child
from native_children import NativeChildren
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore


class ChildCareFashionRegressionTests(unittest.TestCase):
    setUp = previous.OfflineProgressionTests.setUp
    adopt = previous.OfflineProgressionTests.adopt

    def services(self, items=()):
        store = PurchaseStore(self.path, ACTOR,
            {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1)) for tid in (6200001, 1090146)},
            initial_items=items, wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        mall = SimpleNamespace(store=store, nonce='fashion-regression',
                               _restore=lambda: None, snapshot_packets=lambda: [])
        return store, NativeChildren(mall, self.role, lambda *a, **kw: None)

    def test_replay_requires_original_child_after_abandon_and_replacement(self):
        store, service = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        original_rid = store.state.children['children'][0]['rid']
        requests = [
            (child.FASHION_CONFIG_REQ, request(child.FASHION_CONFIG_REQ,
                struct.pack('>QB35i', original_rid, 1, *([0] * 35)), 10)),
            (child.FASHION_SELECT_REQ, request(child.FASHION_SELECT_REQ,
                struct.pack('>QB', original_rid, 1), 11)),
        ]
        for mid, raw in requests:
            self.assertEqual(result(service.handle_request(mid, raw), mid + 1), 0)
        self.assertEqual(result(service.handle_request(child.ABANDON_REQ,
            request(child.ABANDON_REQ, struct.pack('>i', 1), 12)), child.ABANDON_RSP), 0)
        for replacement in (False, True):
            if replacement:
                self.assertEqual(result(self.adopt(service, '替换师妹', 13), child.ADOPT_RSP), 0)
                self.assertNotEqual(store.state.children['children'][0]['rid'], original_rid)
            store, service = self.services()
            before = copy.deepcopy(store.state)
            saved = self.path.read_bytes()
            for mid, raw in requests:
                with self.subTest(replacement=replacement, mid=hex(mid)):
                    packets = service.handle_request(mid, raw)
                    self.assertEqual(result(packets, mid + 1), -120008)
                    self.assertNotIn(child.FULL_SYNC, [int.from_bytes(p[4:8], 'big') for p in packets])
                    self.assertEqual(store.state, before)
                    self.assertEqual(self.path.read_bytes(), saved)

    def test_replay_returns_current_outfit_and_selection_after_reload(self):
        store, service = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        rid = store.state.children['children'][0]['rid']
        draft = copy.deepcopy(store.state)
        draft.fashion_owned.update({3801: 0, 3802: 0})
        store._commit(draft)
        outfit = [0] * 35
        outfit[2] = 3801
        old_config = request(child.FASHION_CONFIG_REQ, struct.pack('>QB35i', rid, 1, *outfit), 20)
        old_select = request(child.FASHION_SELECT_REQ, struct.pack('>QB', rid, 1), 21)
        self.assertEqual(result(service.handle_request(child.FASHION_CONFIG_REQ, old_config), child.FASHION_CONFIG_RSP), 0)
        self.assertEqual(result(service.handle_request(child.FASHION_SELECT_REQ, old_select), child.FASHION_SELECT_RSP), 0)
        outfit[2] = 3802
        self.assertEqual(result(service.handle_request(child.FASHION_CONFIG_REQ, request(child.FASHION_CONFIG_REQ,
            struct.pack('>QB35i', rid, 1, *outfit), 22)), child.FASHION_CONFIG_RSP), 0)
        self.assertEqual(result(service.handle_request(child.FASHION_SELECT_REQ, request(child.FASHION_SELECT_REQ,
            struct.pack('>QB', rid, 2), 23)), child.FASHION_SELECT_RSP), 0)
        store, service = self.services()
        before = copy.deepcopy(store.state)
        saved = self.path.read_bytes()

        config_packets = service.handle_request(child.FASHION_CONFIG_REQ, old_config)
        select_packets = service.handle_request(child.FASHION_SELECT_REQ, old_select)

        config_reply = next(p for p in config_packets if int.from_bytes(p[4:8], 'big') == child.FASHION_CONFIG_RSP)
        select_reply = next(p for p in select_packets if int.from_bytes(p[4:8], 'big') == child.FASHION_SELECT_RSP)
        self.assertEqual(struct.unpack_from('>iQB35i', config_reply, 12), (0, rid, 1, *outfit))
        self.assertEqual(struct.unpack_from('>iQB', select_reply, 12), (0, rid, 2))
        self.assertIn(service.initial(), config_packets)
        self.assertIn(service.initial(), select_packets)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_config_replay_projects_expired_fashion_without_erasing_saved_outfit(self):
        store, service = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        rid = store.state.children['children'][0]['rid']
        draft = copy.deepcopy(store.state)
        draft.fashion_owned[3801] = self.now + 1
        store._commit(draft)
        outfit = [0] * 35
        outfit[2] = 3801
        raw = request(child.FASHION_CONFIG_REQ, struct.pack('>QB35i', rid, 1, *outfit), 30)
        self.assertEqual(result(service.handle_request(child.FASHION_CONFIG_REQ, raw), child.FASHION_CONFIG_RSP), 0)
        self.now += 1
        store, service = self.services()
        saved = self.path.read_bytes()

        packets = service.handle_request(child.FASHION_CONFIG_REQ, raw)

        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.FASHION_CONFIG_RSP)
        self.assertEqual(struct.unpack_from('>iQB35i', reply, 12), (0, rid, 1, *([0] * 35)))
        self.assertIn(service.initial(), packets)
        self.assertEqual(store.state.children['children'][0]['fashion']['sets'][1], outfit)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_shared_fashion_collection_receipt_survives_abandon(self):
        store, service = self.services([NormalItem(6200001, 1, 2, 0, flags=1)])
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        raw = request(child.FASHION_COLLECT_REQ, struct.pack('>BH', 2, 0), 40)
        self.assertEqual(result(service.handle_request(child.FASHION_COLLECT_REQ, raw), child.FASHION_COLLECT_RSP), 0)
        self.assertEqual(result(service.handle_request(child.ABANDON_REQ,
            request(child.ABANDON_REQ, struct.pack('>i', 1), 41)), child.ABANDON_RSP), 0)
        store, service = self.services()
        before = copy.deepcopy(store.state)
        saved = self.path.read_bytes()

        packets = service.handle_request(child.FASHION_COLLECT_REQ, raw)

        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.FASHION_COLLECT_RSP)
        self.assertEqual(struct.unpack_from('>ii', reply, 12), (0, 3801))
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
