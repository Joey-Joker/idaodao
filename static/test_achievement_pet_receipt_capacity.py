"""繁殖回执容量契约：预约必须留下结算名额，其它身份操作不得占用该名额。

只使用临时角色档及真实繁殖、改名、出售、修理事务；不裁剪历史或扩大回执上限。
已满且仍有 pending 票的旧档暂无无损恢复机制，不纳入本次修复承诺。
"""
import hashlib
from copy import deepcopy
from pathlib import Path
import sys
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from identity_state import MAX_HISTORY
from identity_hunting_pet_catalog import row
import identity_pet_management_protocol as management_wire
import identity_pet_propagation as breeding
from native_identity_pet_propagation import SYS_BUSY
from native_identity_pets import adoption_record
from native_items import EquipmentItem, NormalItem
from native_purchase_store import PurchaseStore
from static.identity import test_native_identity_pet_propagation as fixture


class PetReceiptCapacityTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.Production()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.store = self.case.f.store

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        history = draft.identity['history']
        for index in range(count - len(history)):
            token = 'id_' + hashlib.sha256(f'pet-capacity-{index}'.encode()).hexdigest()
            self.assertNotIn(token, history)
            history[token] = dict(operation='pet_follow_tick',
                                  command=dict(action='fixture', index=index), response=[])
        self.assertEqual(len(history), count)
        self.store._commit(draft)
        return deepcopy(self.store.state.identity['history'])

    def reload(self):
        cold = PurchaseStore(self.case.f.path, fixture.ACTOR, self.case.f.policies,
                             wall_clock=self.case.f.clock)
        self.assertEqual(cold.state, self.store.state)
        self.store.state = cold.state
        self.store.persisted_sha256 = cold.persisted_sha256

    def twins_request(self):
        for flow in range(23000, 24000):
            raw = self.case.raw(flow)
            quote = breeding.quote_breed(
                self.case.rt.state['owned'], self.case.male['rid'], self.case.female['rid'],
                now=int(self.case.f.clock()), self_propagation=True, free_bag_slots=2,
                silver_balance=5000, token=self.case.f.host.tx.token('pet_propagate', raw),
                actor=fixture.ACTOR)
            if len(quote['outputs']) == 2:
                return raw, quote
        self.fail('未找到可验证的双胞胎请求')

    def assert_counts(self, propagated, twins):
        conditions = Conditions(self.store.state, self.case.f.host.role)
        self.assertEqual([conditions.value(catalog()['requirements'][str(rid)])
                          for rid in (780, 781, 786)], [propagated, twins, 0])

    def assert_preserved_history(self, previous):
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in previous}, previous)

    def assert_settled(self, raw, expected, previous):
        packets = self.case.send(raw)
        self.assertEqual(fixture.error(packets), 0)
        self.assertEqual(len(fixture.output_packets(packets)), 1)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)
        self.assert_preserved_history(previous)
        ticket, = self.case.state()['tickets'].values()
        self.assertEqual(ticket['status'], 'complete')
        self.assertEqual(ticket['outputs'], expected['outputs'])
        self.assertEqual(ticket['completion_receipt'],
                         self.case.f.host.tx.token('pet_propagate', raw))
        self.assertEqual(len(self.case.cages()), 2)
        self.assertEqual(self.store.state.wallets['silver'], 4000)
        self.assertTrue(all(self.case.rt.state['owned'][str(parent['rid'])]['propagate_count'] == 1
                            for parent in (self.case.male, self.case.female)))
        self.assert_counts(1, 1)
        saved = self.case.f.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_replay=cold):
                if cold:
                    self.reload()
                packets = self.case.send(raw)
                self.assertEqual(fixture.error(packets), 0)
                self.assertEqual(fixture.output_packets(packets), [])
                self.assertEqual(self.case.f.path.read_bytes(), saved)
                self.assert_counts(1, 1)
                self.assert_preserved_history(previous)

    def test_4095_receipts_reject_reservation_atomically_before_draw(self):
        previous = self.seed_history(MAX_HISTORY - 1)
        before = deepcopy(self.store.state)
        saved = self.case.f.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_retry=cold):
                if cold:
                    self.reload()
                with patch.object(breeding, 'quote_breed',
                                  side_effect=AssertionError('容量不足时不应抽取后代')):
                    packets = self.case.send(self.case.raw())
                self.assertNotEqual(fixture.error(packets), 0)
                self.assertEqual(fixture.output_packets(packets), [])
                self.assertEqual(self.store.state, before,
                                 '不能接受没有后续结算容量的预约')
                self.assertEqual(self.case.f.path.read_bytes(), saved)
                self.assert_preserved_history(previous)
                self.assert_counts(0, 0)

    def test_4094_receipts_settle_twins_once_and_replay_after_cold_load(self):
        previous = self.seed_history(MAX_HISTORY - 2)
        raw, expected = self.twins_request()
        self.assert_settled(raw, expected, previous)
        added = self.store.state.identity['history'].keys() - previous.keys()
        self.assertEqual(sorted(self.store.state.identity['history'][key]['operation']
                                for key in added), ['pet_propagate', 'pet_propagate_ticket'])

    def reserve_pending(self, raw, previous):
        commit = self.store._commit
        calls = []

        def fail_settlement(draft):
            calls.append(draft)
            if len(calls) == 2:
                raise OSError('繁殖结算写盘失败')
            return commit(draft)

        with patch.object(self.store, '_commit', side_effect=fail_settlement):
            packets = self.case.send(raw)
        self.assertEqual(fixture.error(packets), SYS_BUSY)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 1)
        self.assert_preserved_history(previous)
        ticket, = self.case.state()['tickets'].values()
        self.assertEqual(ticket['status'], 'pending')
        self.assertEqual(ticket['token'], self.case.f.host.tx.token('pet_propagate', raw))
        self.assertEqual(self.case.cages(), [])
        self.assertEqual(self.store.state.wallets['silver'], 5000)
        self.assert_counts(0, 0)
        return ticket

    def test_pending_settlement_capacity_cannot_be_taken_by_pet_rename(self):
        previous = self.seed_history(MAX_HISTORY - 2)
        raw, expected = self.twins_request()
        ticket = self.reserve_pending(raw, previous)
        self.reload()
        pending = deepcopy(self.store.state)
        saved = self.case.f.path.read_bytes()
        rename = fixture.request(
            0x48db, management_wire.rename_body(self.case.male['rid'], '保留结算名额'), 24001)
        packets = self.case.rt.handle_request(0x48db, rename)
        self.assertNotEqual(fixture.error(packets), 0,
                            '其它身份操作不能占用 pending 票需要的结算名额')
        self.assertEqual(self.store.state, pending)
        self.assertEqual(self.case.f.path.read_bytes(), saved)
        self.reload()
        self.assert_settled(self.case.raw(24002), expected, pending.identity['history'])
        complete, = self.case.state()['tickets'].values()
        self.assertEqual(complete['token'], ticket['token'])

    def open_shop_with_item(self, item):
        host = self.case.f.host
        host.c.calendar = SimpleNamespace(weekly=SimpleNamespace(packets=lambda _: []))
        draft = deepcopy(self.store.state)
        pet = adoption_record(row(30101251), 3, 'receipt-capacity-shop', int(self.case.f.clock()))
        pets = draft.identity['activities']['pets']
        key = str(pet['rid'])
        pets['owned'][key] = pet
        pets['origins'][key] = dict(fixture=True)
        draft.items.append(item)
        draft.next_guid += 1
        self.store._commit(draft)
        host.pets.handle_request(0x48db, fixture.request(
            0x48db, struct.pack('>BQiB', 9, pet['rid'], 1, 1), 25000))
        host.pet_shop.handle_request(0x37de, fixture.request(
            0x37de, struct.pack('>BQI', 1, 0, 10), 25001))
        self.assertTrue(host.pet_shop.sale_attribute())
        self.assertIsNotNone(host.pet_shop.opened)

    def test_pending_settlement_capacity_cannot_be_taken_by_shop_sale(self):
        self.open_shop_with_item(NormalItem(9554002, self.store.state.next_guid, 1, 0))
        previous = self.seed_history(MAX_HISTORY - 2)
        raw, expected = self.twins_request()
        self.reserve_pending(raw, previous)
        self.reload()
        pending = deepcopy(self.store.state)
        saved = self.case.f.path.read_bytes()
        sell = fixture.request(0x37de, struct.pack('>BQIIB', 3, 0, 2, 0, 0), 25002)
        packets = self.case.f.host.pet_shop.handle_request(0x37de, sell)
        reply = next(packet for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == 0x37dd and packet[12] == 3)
        self.assertNotEqual(struct.unpack_from('>i', reply, 29)[0], 0,
                            '随身商店直接写回执也不能占用 pending 票的结算名额')
        self.assertEqual(self.store.state, pending)
        self.assertEqual(self.case.f.path.read_bytes(), saved)
        self.reload()
        self.assert_settled(self.case.raw(25003), expected, pending.identity['history'])

    def test_pending_settlement_capacity_cannot_be_taken_by_shop_repair(self):
        self.open_shop_with_item(EquipmentItem(6001119, self.store.state.next_guid, 0, 1000, flags=1))
        previous = self.seed_history(MAX_HISTORY - 2)
        raw, expected = self.twins_request()
        self.reserve_pending(raw, previous)
        self.reload()
        pending = deepcopy(self.store.state)
        saved = self.case.f.path.read_bytes()
        repair = fixture.request(0x37de, struct.pack('>BQIII', 5, 0, 10, 2, 0), 26002)
        packets = self.case.f.host.pet_shop.handle_request(0x37de, repair)
        reply = next(packet for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == 0x37dd and packet[12] == 5)
        self.assertNotEqual(struct.unpack_from('>i', reply, 21)[0], 0,
                            '随身商店修理也不能占用 pending 票的结算名额')
        self.assertEqual(self.store.state, pending)
        self.assertEqual(self.case.f.path.read_bytes(), saved)
        self.reload()
        self.assert_settled(self.case.raw(26003), expected, pending.identity['history'])


if __name__ == '__main__':
    unittest.main()
