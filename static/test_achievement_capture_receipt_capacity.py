"""捕捉陷阱回执容量：放置预留收尾名额，失败不半提交，冷载重放不重复。

使用临时角色档、当前陷阱工厂和真实身份事务；只固定服务器随机令牌。
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import identity_pet_management_protocol as management_wire
from identity_hunting_pet_catalog import row
from identity_state import MAX_HISTORY, remaining_receipt_capacity
from native_identity_capture import create_native_capture
from native_identity_pets import adoption_record
from native_purchase_store import PurchaseStore
from static.identity import test_native_identity_capture_adapter as fixture
from static.identity.test_native_identity_contracts import request


class CaptureReceiptCapacityTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.CaptureAdapter()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.f = self.case.f
        self.store = self.f.store
        self.rt = create_native_capture(
            self.f.host, self.f.rt, include_original_capture_points=False)
        self.raw = self.case.raw
        definition = self.rt.definitions[30102001]
        self.assertEqual(definition['dwAnimalTrapID'], 3005)
        self.assertEqual(definition['nCaptureRate1'], 70)
        key = f'{self.case.rid}:1'

        def roll(token, label):
            return int.from_bytes(hashlib.sha256(
                f'{token}:{key}:{label}'.encode()).digest(), 'big') % 100

        self.token = next(
            f'capture-capacity-{index}' for index in range(1000)
            if roll(f'capture-capacity-{index}', 'capture') < 70
            and roll(f'capture-capacity-{index}', 'evade') >= 2)
        self.pet = adoption_record(
            row(30101251), 3, 'capture-capacity-pet', int(self.f.clock()))
        draft = deepcopy(self.store.state)
        pets = deepcopy(self.f.host.pets.state)
        pet_key = str(self.pet['rid'])
        pets['owned'][pet_key] = self.pet
        pets['origins'][pet_key] = dict(fixture=True)
        draft.identity['activities']['pets'] = pets
        self.store._commit(draft)

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        history = draft.identity['history']
        for index in range(count - len(history)):
            token = 'id_' + hashlib.sha256(
                f'capture-capacity-history-{index}'.encode()).hexdigest()
            self.assertNotIn(token, history)
            history[token] = dict(operation='capture_place',
                                  command=dict(fixture=index), response=[])
        self.assertEqual(len(history), count)
        self.store._commit(draft)

    def reload(self):
        cold = PurchaseStore(self.f.path, self.f.host.mall.actor, self.f.policies,
                             wall_clock=self.f.clock)
        self.assertEqual(cold.state, self.store.state)
        self.f.store = cold
        self.f.host.mall.store = cold
        self.store = cold
        self.rt = create_native_capture(
            self.f.host, self.f.rt, include_original_capture_points=False)

    def place(self, *, raw=None, token=None):
        with patch('native_identity_capture.uuid.uuid4',
                   return_value=SimpleNamespace(hex=token or self.token)):
            return self.rt.handle_request(0x3e80, self.raw if raw is None else raw)

    def rename(self, name, flow):
        packets = self.f.host.pets.handle_request(
            management_wire.REQUEST_ID, request(
                management_wire.REQUEST_ID,
                management_wire.rename_body(self.pet['rid'], name), flow))
        reply, = [packet for packet in packets
                  if int.from_bytes(packet[4:8], 'big') == management_wire.REPLY_ID]
        return struct.unpack_from('>i', reply, 12)[0]

    def assert_unchanged(self, before, saved):
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def pending(self):
        self.seed_history(MAX_HISTORY - 2)
        self.assertTrue(self.place())
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 1)
        self.assertEqual(len(self.rt.state['traps']), 1)
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 30102001), 2)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.reload()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        self.assertTrue(self.place(), '已提交放置请求应在预留位耗尽时仍可重放')
        self.assert_unchanged(before, saved)
        self.assertNotEqual(self.rename('不可抢占末位', 24001), 0)
        self.assert_unchanged(before, saved)
        return deepcopy(self.store.state.identity['history'])

    def finish(self, action):
        if action == 'cancel':
            return self.rt.close()
        if action == 'expire':
            self.f.clock.now = max(trap['expires']
                                   for trap in self.rt.state['traps'].values())
        else:
            self.f.clock.now += 1
        return self.rt.poll_replies()

    def assert_finished(self, action, previous):
        self.assertEqual(self.rt.state['traps'], {})
        receipt, = self.rt.state['receipts'].values()
        self.assertEqual(receipt['outcome'],
                         dict(capture='captured', expire='expired', cancel='cancelled')[action])
        history = self.store.state.identity['history']
        self.assertEqual(len(history), MAX_HISTORY)
        self.assertEqual({key: history[key] for key in previous}, previous)
        added, = history.keys() - previous.keys()
        self.assertTrue(history[added]['operation'].endswith(
            '_cancel' if action == 'cancel' else '_settle'))
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 30102001), 2)
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 30101001), int(action == 'capture'))
        self.assertEqual(len(self.rt.state['captures']), int(action == 'capture'))
        if action == 'capture':
            self.assertNotIn(self.case.rid, self.f.rt.visible)
            self.assertIn(self.case.rid, self.f.rt.suppressed)
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_replay=cold):
                if cold:
                    self.reload()
                self.assertTrue(self.place())
                self.f.clock.now += 1
                self.assertEqual(self.rt.poll_replies(), [])
                self.assertEqual(self.rt.close(), [])
                self.assert_unchanged(before, saved)

    def test_4095_placement_rejected_without_item_or_receipt_debit(self):
        self.seed_history(MAX_HISTORY - 1)
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_retry=cold):
                if cold:
                    self.reload()
                self.assertEqual(self.place(), [])
                self.assert_unchanged(before, saved)
                self.assertEqual(self.rt.state['traps'], {})
                self.assertTrue(any(event == 'identity_capture_rejected'
                                    and 'Identity receipts full' in fields['reason']
                                    for event, fields in self.f.events))

    def test_4094_capture_uses_reserved_receipt_once(self):
        previous = self.pending()
        self.assertTrue(self.finish('capture'))
        self.assert_finished('capture', previous)

    def test_4094_expiry_uses_reserved_receipt_once(self):
        previous = self.pending()
        self.assertTrue(self.finish('expire'))
        self.assert_finished('expire', previous)

    def test_4094_cancel_uses_reserved_receipt_once(self):
        previous = self.pending()
        self.assertTrue(self.finish('cancel'))
        self.assert_finished('cancel', previous)

    def test_ordinary_rename_has_no_unrelated_rejection(self):
        self.seed_history(MAX_HISTORY - 2)
        self.assertEqual(self.rename('正常改名', 24000), 0)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 1)
        self.assertEqual(self.f.host.pets.state['owned'][str(self.pet['rid'])]['name'],
                         '正常改名')
        self.reload()

    def two_pending(self):
        self.seed_history(MAX_HISTORY - 4)
        self.assertTrue(self.place())
        first, = self.rt.state['traps'].values()
        self.f.clock.now = self.rt.state['cooldowns']['30102001'] / 1000
        self.assertLess(self.f.clock.now, first['expires'])
        second_raw = request(0x3e80, self.raw[28:], 68)
        self.assertTrue(self.place(raw=second_raw, token='capture-capacity-second'))
        self.assertEqual(len(self.rt.state['traps']), 2)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 2)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.reload()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        self.assertNotEqual(self.rename('两只陷阱仍需预留', 24002), 0)
        self.assert_unchanged(before, saved)
        return second_raw, deepcopy(self.store.state.identity['history'])

    def assert_two_traps_replay(self, second_raw, previous):
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in previous}, previous)
        self.assertEqual(self.rt.state['traps'], {})
        self.assertEqual(len(self.rt.state['receipts']), 2)
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 30102001), 1)
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        for cold in (False, True):
            with self.subTest(cold_replay=cold):
                if cold:
                    self.reload()
                self.assertTrue(self.place())
                self.assertTrue(self.place(raw=second_raw))
                self.f.clock.now += 1
                self.assertEqual(self.rt.poll_replies(), [])
                self.assertEqual(self.rt.close(), [])
                self.assert_unchanged(before, saved)

    def test_two_traps_settle_separately_keep_the_other_reservation(self):
        second_raw, previous = self.two_pending()
        self.assertTrue(self.finish('capture'))
        self.assertEqual(len(self.rt.state['traps']), 1)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 1)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        receipt, = self.rt.state['receipts'].values()
        self.assertEqual(receipt['outcome'], 'captured')
        self.reload()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        self.assertNotEqual(self.rename('最后一只仍需预留', 24003), 0)
        self.assert_unchanged(before, saved)
        self.assertTrue(self.finish('expire'))
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.assertEqual(sorted(receipt['outcome']
                                for receipt in self.rt.state['receipts'].values()),
                         ['captured', 'expired'])
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 30101001), 1)
        self.assert_two_traps_replay(second_raw, previous)

    def test_two_traps_batch_settle_releases_both_reservations(self):
        second_raw, previous = self.two_pending()
        self.assertTrue(self.finish('expire'))
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY - 1)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 1)
        self.assertEqual([receipt['outcome']
                          for receipt in self.rt.state['receipts'].values()],
                         ['expired', 'expired'])
        self.assertFalse(any(item.template_id == 30101001
                             for item in self.store.state.items))
        self.reload()
        self.assertEqual(self.rename('批量结算释放名额', 24004), 0)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)
        self.assert_two_traps_replay(second_raw, previous)

    def test_placement_disk_failure_preserves_item_and_can_retry(self):
        self.seed_history(MAX_HISTORY - 2)
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('捕捉放置写盘失败')) as replace:
            with self.assertRaises(OSError):
                self.place()
        replace.assert_called_once()
        self.assert_unchanged(before, saved)
        self.assertIn(self.case.rid, self.f.rt.visible)
        self.reload()
        previous = self.pending()
        self.assertTrue(self.finish('cancel'))
        self.assert_finished('cancel', previous)

    def assert_finish_disk_failure(self, action):
        previous = self.pending()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        suppressed = set(self.f.rt.suppressed)
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('捕捉收尾写盘失败')) as replace:
            with self.assertRaises(OSError):
                self.finish(action)
        replace.assert_called_once()
        self.assert_unchanged(before, saved)
        self.assertIn(self.case.rid, self.f.rt.visible)
        self.assertEqual(self.f.rt.suppressed, suppressed)
        self.reload()
        self.assertTrue(self.finish(action))
        self.assert_finished(action, previous)

    def test_capture_disk_failure_keeps_reserved_receipt_and_animal(self):
        self.assert_finish_disk_failure('capture')

    def test_expiry_disk_failure_keeps_reserved_receipt_and_trap(self):
        self.assert_finish_disk_failure('expire')

    def test_cancel_disk_failure_keeps_reserved_receipt_and_trap(self):
        self.assert_finish_disk_failure('cancel')


if __name__ == '__main__':
    unittest.main()
