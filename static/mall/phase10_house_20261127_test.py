from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import housing_construction as construction
import housing_legacy_protocol as protocol
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, transaction_lock
from role_appearance_store import store_path
from skill_protocol import response
from vitality_protocol import build_sync
from vitality_state import base_maximum, initialize


class HouseDeadlineTests(unittest.TestCase):
    def test_waiting_for_save_lock_cannot_charge_or_cancel_an_elapsed_phase(self):
        for mid, level in ((protocol.HOUSE_SPEED_REQ, 0), (protocol.HOUSE_CANCEL_REQ, 4)):
            with self.subTest(opcode=hex(mid)), TemporaryDirectory() as temp:
                now = [1795250000]
                store = PurchaseStore(store_path(Path(temp), 123), 123, {},
                                      initial_wallets={'bound_points': 1000}, wall_clock=lambda: now[0])
                project = dict(rid=456, house=1003, level=level, started=now[0], speedup=0)
                deadline = construction.due(project)
                draft = deepcopy(store.state)
                draft.legacy_house['active'] = project
                store._commit(draft)
                now[0] = deadline - 1
                before = store.path.read_bytes()
                events = []
                mall = SimpleNamespace(store=store, emit=lambda *args, **kwargs: events.append((args, kwargs)),
                                       money=lambda: response(0x6CD, b''))
                waiting = Event()

                def requested_lock(target):
                    waiting.set()
                    return transaction_lock(target)

                with patch.object(protocol, 'transaction_lock', requested_lock):
                    with ThreadPoolExecutor(max_workers=1) as worker:
                        with transaction_lock(store):
                            pending = worker.submit(protocol._mutate, mall, mid, None, None, None, rid=456)
                            self.assertTrue(waiting.wait(15), 'house request never reached the save lock')
                            now[0] = deadline
                        packets = pending.result(timeout=15)

                observed = dict(result=struct.unpack_from('>i', packets[0], 12)[0],
                                bound_points=store.state.wallets['bound_points'],
                                active=store.state.legacy_house['active'],
                                save_changed=store.path.read_bytes() != before)
                self.assertEqual(observed, dict(result=protocol.HOUSE_STATUS_INCORRECT, bound_points=1000,
                                                active=project, save_changed=False))
                self.assertEqual(store.path.read_bytes(), before)
                self.assertEqual(store.state.wallets['bound_points'], 1000)
                self.assertEqual(store.state.legacy_house['active'], project)
                self.assertEqual(events, [])
                self.assertTrue(construction.poll(mall))
                loaded = PurchaseStore(store.path, store.actor, {}, wall_clock=lambda: now[0])
                self.assertEqual(loaded.state.legacy_house, store.state.legacy_house)
                if level == 4:
                    self.assertIsNone(loaded.state.legacy_house['active'])
                    self.assertEqual(len(loaded.state.legacy_house['mail']), 1)
                else:
                    self.assertEqual(loaded.state.legacy_house['active']['level'], 1)
                self.assertEqual(construction.poll(mall), [])


class HouseMaterialBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = MallCatalog()
        cls.policies = {tid: catalog.policies[tid] for tid in (550001, 550011, 575003, 575004)}

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.now = 1795250000
        self.store = PurchaseStore(store_path(Path(temporary.name), 123), 123, self.policies,
                                   initial_wallets={'bound_points': 1000}, wall_clock=lambda: self.now)
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(550001, 101, 7, 0), NormalItem(550001, 102, 7, 1, flags=1),
                       NormalItem(550011, 103, 10, 2, flags=1), NormalItem(575003, 104, 3, 3, flags=1),
                       NormalItem(575004, 105, 3, 4),
                       NormalItem(550001, 106, 7, 5, flags=1, expire_time=self.now)]
        maximum = base_maximum(5, 160)
        draft.identity['vitality'] = initialize(5, 160, self.now, current=maximum,
                                                restore_sec=0, restore_count=0)
        draft.legacy_house['active'] = dict(rid=456, house=1003, level=1, started=0, speedup=0)
        self.store._commit(draft)
        self.events = []
        self.mall = SimpleNamespace(store=self.store, actor=self.store.actor, _restore=lambda: None,
                                    emit=lambda *args, **kwargs: self.events.append((args, kwargs)))
        self.mall.snapshot_packets = lambda state: Mall.snapshot_packets(self.mall, state)
        self.identity = SimpleNamespace(role={'level': 160}, schedule=(),
                                        vitality_packet=lambda: build_sync(**self.store.state.identity['vitality']))

    def request(self, mid, body):
        packet = struct.pack('>II', 28 + len(body), mid) + bytes(8) + struct.pack('>QI', self.store.actor, mid) + body
        return protocol.handle(self.mall, mid, packet, world=None, identity=self.identity)

    def test_phase_consumes_live_bound_stacks_and_preserves_remaining_metadata(self):
        before = {item.guid: item for item in self.store.state.items}
        vitality = self.store.state.identity['vitality']['current']
        body = struct.pack('>Q', 456) + bytes(21)
        packets = self.request(protocol.HOUSE_UPGRADE_REQ, body)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assertEqual(self.store.state.items, [before[101], before[104], before[105], before[106]])
        self.assertEqual(self.store.state.identity['vitality']['current'], vitality - 500)
        self.assertEqual(self.store.state.legacy_house['active']['started'], self.now)
        loaded = PurchaseStore(self.store.path, 123, self.policies, wall_clock=lambda: self.now)
        self.assertEqual(loaded.state.items, self.store.state.items)
        self.assertEqual(loaded.state.identity['vitality'], self.store.state.identity['vitality'])
        saved = self.store.path.read_bytes()
        replay = self.request(protocol.HOUSE_UPGRADE_REQ, body)
        self.assertEqual(struct.unpack_from('>i', replay[0], 12)[0], protocol.HOUSE_STATUS_INCORRECT)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_failed_material_or_vitality_debit_never_partially_saves(self):
        baseline = deepcopy(self.store.state)
        for boundary, expected in (('missing_stone', protocol.HOUSE_MATERIAL_NOT_ENOUGH),
                                   ('expired_wood', protocol.HOUSE_MATERIAL_NOT_ENOUGH),
                                   ('insufficient_vitality', protocol.HOUSE_VITALITY_NOT_ENOUGH)):
            with self.subTest(boundary=boundary):
                draft = deepcopy(baseline)
                if boundary == 'missing_stone':
                    draft.items = [item for item in draft.items if item.template_id != 550011]
                elif boundary == 'expired_wood':
                    draft.items = [item for item in draft.items if item.guid not in (101, 102)]
                else:
                    draft.identity['vitality']['current'] = 0
                self.store._commit(draft)
                saved = self.store.path.read_bytes()
                packets = self.request(protocol.HOUSE_UPGRADE_REQ, struct.pack('>Q', 456) + bytes(21))
                self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], expected)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertEqual(self.store.state.items, draft.items)
                self.assertEqual(self.store.state.identity['vitality'], draft.identity['vitality'])

    def test_optional_wire_quality_and_tags_cannot_authorize_material_consumption(self):
        baseline = deepcopy(self.store.state)
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            for tid in (575003, 575004):
                with self.subTest(opcode=hex(mid), item=tid):
                    draft = deepcopy(baseline)
                    if mid == protocol.HOUSE_BUILD_REQ:
                        draft.legacy_house['active'] = None
                    self.store._commit(draft)
                    saved = self.store.path.read_bytes()
                    prefix = struct.pack('>iQ', 1003, 0) if mid == protocol.HOUSE_BUILD_REQ else struct.pack('>Q', 456)
                    choice = struct.pack('>B7i', 1, tid, 3, 2, 10000, 40002, 5, 160)
                    with patch.object(protocol, '_near_city_clerk', return_value=True):
                        packets = self.request(mid, prefix + choice)
                    self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], protocol.HOUSE_STATUS_INCORRECT)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.assertEqual(self.store.state.items, draft.items)

    def test_speedup_and_cancel_still_work_before_deadline(self):
        baseline = deepcopy(self.store.state)
        for mid in (protocol.HOUSE_SPEED_REQ, protocol.HOUSE_CANCEL_REQ):
            with self.subTest(opcode=hex(mid)):
                draft = deepcopy(baseline)
                draft.legacy_house['active']['level'] = 0
                draft.legacy_house['active']['started'] = self.now
                self.store._commit(draft)
                self.mall.money = lambda: response(0x6CD, b'')
                packets = self.request(mid, struct.pack('>Q', 456))
                self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
                self.assertEqual(self.store.state.items, baseline.items)
                if mid == protocol.HOUSE_SPEED_REQ:
                    self.assertEqual(self.store.state.wallets['bound_points'], 500)
                    self.assertEqual(self.store.state.legacy_house['active']['speedup'], 21600)
                else:
                    self.assertEqual(self.store.state.wallets['bound_points'], 1000)
                    self.assertIsNone(self.store.state.legacy_house['active'])
                loaded = PurchaseStore(self.store.path, 123, self.policies, wall_clock=lambda: self.now)
                self.assertEqual(loaded.state.legacy_house, self.store.state.legacy_house)

    def test_original_ui_zero_metadata_materials_remain_unconsumed_while_policy_pending(self):
        baseline = deepcopy(self.store.state)
        for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
            for tid in (575003, 575004):
                for quantity in (1, 3):
                    with self.subTest(opcode=hex(mid), item=tid, quantity=quantity):
                        draft = deepcopy(baseline)
                        if mid == protocol.HOUSE_BUILD_REQ:
                            draft.legacy_house['active'] = None
                        self.store._commit(draft)
                        saved = self.store.path.read_bytes()
                        prefix = struct.pack('>iQ', 1003, 0) if mid == protocol.HOUSE_BUILD_REQ else struct.pack('>Q', 456)
                        choice = struct.pack('>B5i', 1, tid, quantity, 0, 0, 0)
                        with patch.object(protocol, '_near_city_clerk', return_value=True):
                            packets = self.request(mid, prefix + choice)
                        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], protocol.HOUSE_STATUS_INCORRECT)
                        self.assertEqual(self.store.path.read_bytes(), saved)
                        self.assertEqual(self.store.state, draft)
                        loaded = PurchaseStore(self.store.path, 123, self.policies, wall_clock=lambda: self.now)
                        self.assertEqual(loaded.state, draft)

    def test_disabled_optional_material_does_not_change_ordinary_phase_debits(self):
        before = {item.guid: item for item in self.store.state.items}
        vitality = self.store.state.identity['vitality']['current']
        body = struct.pack('>Q', 456) + struct.pack('>B6i', 0, 575004, -3, 1, 40002, 5, 160)
        packets = self.request(protocol.HOUSE_UPGRADE_REQ, body)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.assertEqual(self.store.state.items, [before[101], before[104], before[105], before[106]])
        self.assertEqual(self.store.state.identity['vitality']['current'], vitality - 500)
        self.assertEqual(self.store.state.legacy_house['active']['started'], self.now)
        loaded = PurchaseStore(self.store.path, 123, self.policies, wall_clock=lambda: self.now)
        self.assertEqual(loaded.state.items, self.store.state.items)
        self.assertEqual(loaded.state.identity['vitality'], self.store.state.identity['vitality'])
        self.assertEqual(loaded.state.legacy_house, self.store.state.legacy_house)


if __name__ == '__main__':
    unittest.main()
