"""隔离总分发回归：捕捉、认养旧请求不得消费原格后来放入的物品。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_identity import Identity
from native_identity_atlas import Atlas
from native_identity_capture import NativeCapture
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore
from static import test_achievement_pet_actions_owner_20261128 as fixture


class OwnerDispatchRegressionTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.PetActionsOwnerTests(methodName='runTest')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.host, self.store, self.path = self.case.host, self.case.store, self.case.path
        for template in (1000049, 30102001, 40102101, 40103101):
            self.store.policies[template] = ItemPolicy('normal', 99, allowed_flags=(0, 1))
        self.host.atlas = Atlas(self.host)
        self.host.pets = self.case.pets
        self.host.capture = NativeCapture(self.host, SimpleNamespace(suppressed=set()))
        # 只替代无关活动；被审查的 atlas/pets/capture 与总分发均为生产方法。
        for name in ('cook_boxes', 'contracts', 'treasure', 'assassination',
                     'hunting', 'city', 'merchant', 'fishing'):
            setattr(self.host, name, SimpleNamespace(
                handle_request=lambda *_: None, pending=None, state={'active': {}}))
        self.host.contracts.state = {'arrest': {'active': {}}, 'escort': {'active': {}}}
        self.host._vitality_item = lambda mid, raw: Identity._vitality_item(self.host, mid, raw)
        self.raw = fixture.request(0x3e80,
            struct.pack('>BBHBIHHHi', 3, 2, 1, 0, 0, 1, 0, 0, 77), 91000)

    def dispatch(self, raw=None):
        return Identity.handle_request(self.host, 0x3e80, self.raw if raw is None else raw)

    def replace_slot(self, template):
        proposed = deepcopy(self.store.state)
        proposed.items = [NormalItem(template, 60002, 1, 1, flags=1)]
        self.store._commit(proposed)

    def commit_capture_receipt(self):
        proposed = deepcopy(self.store.state)
        proposed.items = [NormalItem(30102001, 60001, 1, 1, flags=1)]
        self.store._commit(proposed)
        req = decode_use(self.raw)
        command = dict(req, target=req['target'].hex())
        debit = dict(container=2, slot=1, uid=60001, template_id=30102001,
                     expected_amount=1, expected_flags=1, amount=1)
        self.host._commit('capture_place', command, self.raw,
            self.host._plan(deepcopy(self.host.state), consumes=[debit], response=[
                build_used(30102001, 1, 1), build_result(3, 0, 30102001, 77)]))
        self.assertEqual(self.store.state.items, [])
        # 已耗尽且尚未换物时，总分发能到达捕捉回执，并保持零写入。
        saved = self.path.read_bytes()
        self.assertEqual(self.dispatch(), self.host.capture.handle_request(0x3e80, self.raw))
        self.assertEqual(self.path.read_bytes(), saved)

    def assert_replay_uses_original_receipt(self, template):
        self.commit_capture_receipt()
        self.replace_slot(template)
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        expected = self.host.capture.handle_request(0x3e80, self.raw)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        with patch.object(self.host.capture, 'handle_request',
                          wraps=self.host.capture.handle_request) as capture:
            actual = self.dispatch()
        observed = dict(
            replacement=template,
            capture_calls=capture.call_count,
            wrote=self.path.read_bytes() != saved,
            items=[(item.template_id, item.count) for item in self.store.state.items],
            pet_count=len(self.host.state['activities']['pets']['owned']),
            opcodes=[hex(int.from_bytes(packet[4:8], 'big')) for packet in actual])
        self.assertFalse(observed['wrote'], f'旧陷阱请求被较早的适配器重新提交：{observed}')
        self.assertEqual(actual, expected)
        self.assertEqual(capture.call_count, 1)
        self.assertEqual(self.store.state, before)

    def test_capture_receipt_precedes_adoption_of_replacement_cage(self):
        self.assert_replay_uses_original_receipt(30101001)

    def test_capture_receipt_precedes_collection_of_replacement_book(self):
        self.assert_replay_uses_original_receipt(40102101)

    def test_adoption_receipt_precedes_collection_of_replacement_book(self):
        self.replace_slot(30101001)
        first = self.dispatch()
        self.assertIn(0x48dd, [int.from_bytes(packet[4:8], 'big') for packet in first])
        self.assertEqual(self.store.state.items, [])
        self.assertEqual(len(self.host.state['activities']['pets']['owned']), 2)
        self.replace_slot(40102101)
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        expected = self.host.pets.handle_request(0x3e80, self.raw)
        self.assertTrue(expected)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        with patch.object(self.host.pets, 'handle_request',
                          wraps=self.host.pets.handle_request) as pets:
            actual = self.dispatch()
        observed = dict(
            pets_calls=pets.call_count,
            wrote=self.path.read_bytes() != saved,
            items=[(item.template_id, item.count) for item in self.store.state.items],
            pet_count=len(self.host.state['activities']['pets']['owned']),
            opcodes=[hex(int.from_bytes(packet[4:8], 'big')) for packet in actual])
        self.assertFalse(observed['wrote'], f'旧认养请求被 atlas 重新提交：{observed}')
        self.assertEqual(actual, expected)
        self.assertEqual(pets.call_count, 1)
        self.assertEqual(self.store.state, before)

    def test_current_plain_item_without_receipt_continues_dispatch(self):
        self.replace_slot(1000049)
        for operation in ('capture_place', 'pet_adopt'):
            self.assertNotIn(self.host.tx.token(operation, self.raw), self.host.state['history'])
        owner = self.store.state
        before, saved = deepcopy(owner), self.path.read_bytes()
        with patch.object(self.host.fishing, 'handle_request',
                          wraps=self.host.fishing.handle_request) as fishing, patch.object(
                self.store, '_commit', wraps=self.store._commit) as committed:
            self.assertIsNone(self.dispatch())
        fishing.assert_called_once_with(0x3e80, self.raw)
        committed.assert_not_called()
        self.assertIs(self.store.state, owner)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def assert_stale_receipt_does_not_collect_book(self, operation):
        if operation == 'capture_place':
            self.commit_capture_receipt()
            adapter = self.host.capture
        else:
            self.replace_slot(30101001)
            self.assertTrue(self.dispatch())
            adapter = self.host.pets
        self.assertIn(self.host.tx.token(operation, self.raw), self.host.state['history'])
        self.replace_slot(40102101)
        external = PurchaseStore(self.path, fixture.ACTOR, self.store.policies,
                                 wall_clock=self.host.clock)
        proposed = deepcopy(external.state)
        proposed.identity['activities']['pets']['owned'][self.case.key]['name'] = '外部新名字'
        external._commit(proposed)
        owner = self.store.state
        before, external_before = deepcopy(owner), deepcopy(external.state)
        saved = self.path.read_bytes()
        with patch.object(self.host.atlas, 'handle_request',
                          wraps=self.host.atlas.handle_request) as atlas, patch.object(
                adapter, 'handle_request', wraps=adapter.handle_request) as routed, patch.object(
                self.store, '_commit', wraps=self.store._commit) as committed, patch.object(
                self.store, 'assert_current_save', wraps=self.store.assert_current_save) as checked:
            if operation == 'capture_place':
                self.assertEqual(self.dispatch(), [])
            else:
                with self.assertRaisesRegex(PurchaseError, '角色存档已在其他会话更新'):
                    self.dispatch()
        routed.assert_called_once_with(0x3e80, self.raw)
        atlas.assert_not_called()
        committed.assert_not_called()
        self.assertGreaterEqual(checked.call_count, 1)
        self.assertIs(self.store.state, owner)
        self.assertEqual(self.store.state, before)
        self.assertEqual(external.state, external_before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_stale_capture_receipt_does_not_collect_replacement_book(self):
        self.assert_stale_receipt_does_not_collect_book('capture_place')

    def test_stale_adoption_receipt_does_not_collect_replacement_book(self):
        self.assert_stale_receipt_does_not_collect_book('pet_adopt')


if __name__ == '__main__':
    unittest.main()
