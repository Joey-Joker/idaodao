"""宠物适配器重放的真实临时 Store 回归；不加载角色或二进制夹具。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from achievement_catalog import catalog as achievements
from achievement_progress import Conditions
from achievement_state import ensure
from identity_core import initial_core
import identity_hunting_pet_catalog as catalog
import identity_hunting_pet_protocol as wire
import identity_pet_management_protocol as management_wire
from identity_transaction import IdentityTransaction
from native_identity import Identity
from native_identity_pet_learning import PetLearning, ERROR_INVALID_REQUEST
from native_identity_pet_management import Management
from native_identity_pets import NativePets, adoption_record, initial_state
from native_items import NormalItem, build_update
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore


ACTOR = 0x10000034fa033


def request(mid, body, sequence):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, ACTOR, mid) + body


class TemporaryHost:
    def __init__(self, store, now):
        self.mall = SimpleNamespace(actor=ACTOR, store=store, _restore=lambda: None)
        self.mall.snapshot_packets = lambda: [build_update(self.mall.store.state.items)]
        self.clock = lambda: now
        self.role = dict(career=5, level=130)
        self.c = SimpleNamespace(travel=SimpleNamespace(location={'map_id': 10011}),
                                 npcs=SimpleNamespace(scene='temporary-owner-scene'))
        self.catalog = SimpleNamespace(attributes=lambda _: [0] * 97)
        self.tx = IdentityTransaction(self.mall, 'pet-actions-owner-test', schedule=())

    @property
    def state(self):
        return self.mall.store.state.identity

    def _ready(self):
        # 仅替代连接/玩家存活环境；存档校验和事务提交使用真实实现。
        return None

    def emit(self, *args, **kwargs):
        return None

    def attribute_packets(self, **kwargs):
        return []

    def _plan(self, identity, **fields):
        return dict(expected_identity=deepcopy(self.state), identity=identity, **fields)

    def _commit(self, operation, command, inner, plan):
        packets, _ = self.tx.commit(operation, command, inner, plan, int(self.clock()))
        return packets


class PetActionsOwnerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='achievement-pet-actions-owner-')
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'temporary-role.json'
        self.now = 1700000100
        self.book_id = int(catalog.skills()[10061]['iLearnCostItemID'])
        self.amount = int(catalog.skills()[10061]['iLearnCostItemCnt'])
        self.policies = {template: ItemPolicy('normal', 99, allowed_flags=(0, 1))
                         for template in (self.book_id, 30101001)}
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(self.book_id, 50001, self.amount * 2, 0, flags=1),
                           NormalItem(30101001, 50002, 2, 1, flags=1)],
            wall_clock=lambda: self.now)
        self.host = TemporaryHost(self.store, self.now)
        # 不相关的用品/繁殖分发仅返回未处理，避免导入完整场景和二进制资源。
        self.pets = NativePets.__new__(NativePets)
        self.pets.h, self.pets.c = self.host, self.host.c
        self.pets.management = Management(self.pets)
        self.pets.learning = PetLearning(self.pets)
        self.pets.consumables = SimpleNamespace(handle_request=lambda *_: None)
        self.pets.propagation = SimpleNamespace(handle_request=lambda *_: None)
        pet = adoption_record(catalog.row(30101161), 3, 'pet-owner-fixture', self.now)
        self.rid, self.key = pet['rid'], str(pet['rid'])
        state = initial_state()
        state['owned'][self.key] = pet
        state['origins'][self.key] = {'fixture': True}
        proposed = deepcopy(self.store.state)
        proposed.identity['core'] = initial_core(130, 'SEX_MALE', self.now)
        proposed.identity['activities']['pets'] = state
        self.store._commit(proposed)

    def raw(self, action, sequence=1):
        if action == 'rename':
            body = management_wire.rename_body(self.rid, '名字甲')
        elif action == 'learn':
            body = bytes([3]) + struct.pack('>Qi', self.rid, 10061)
        elif action == 'status':
            body = bytes([9]) + struct.pack('>QiB', self.rid, 2, 1)
        else:
            skill = 90011 if action == 'follow' else 90041
            body = bytes([4]) + struct.pack('>iQiiiQ', 1, self.rid, 0, skill, 0, ACTOR)
        return request(0x48db, body, sequence)

    def send(self, raw):
        return self.pets.handle_request(0x48db, raw)

    def successful_actions(self):
        actions = {}
        for sequence, action in enumerate(('rename', 'status', 'follow', 'cancel', 'learn'), 1):
            raw = self.raw(action, sequence)
            packets = self.send(raw)
            reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x48dc)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0, action)
            actions[action] = raw
        return actions

    def external_commit(self):
        external = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.now)
        proposed = deepcopy(external.state)
        proposed.identity['activities']['pets']['owned'][self.key]['name'] = '外部新名字'
        ensure(proposed)['counters']['273'] = 41
        external._commit(proposed)
        return external

    def test_current_successful_replays_keep_state_disk_and_receipts(self):
        actions = self.successful_actions()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        owner = self.store.state
        for action, raw in actions.items():
            with self.subTest(action=action), patch.object(self.store, 'assert_current_save',
                    wraps=self.store.assert_current_save) as checked, patch.object(
                    self.store, '_commit', wraps=self.store._commit) as committed:
                packets = self.send(raw)
                self.assertTrue(packets)
                self.assertGreaterEqual(checked.call_count, 1)
                committed.assert_not_called()
                self.assertIs(self.store.state, owner)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.path.read_bytes(), saved)

    def test_stale_successful_replays_return_only_failure_without_refresh_or_write(self):
        actions = self.successful_actions()
        external = self.external_commit()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        external_before = deepcopy(external.state)
        owner = self.store.state
        errors = dict(
            rename=management_wire.rename_reply(self.rid, error=management_wire.ERROR_CANNOT_SET_NAME),
            status=wire.status_reply(self.rid, 2, True, error=-120008),
            follow=wire.skill_reply(self.rid, 90011, ACTOR, error=-120008),
            cancel=wire.skill_reply(self.rid, 90041, ACTOR, error=-120008),
            learn=wire.learn_reply(self.rid, 10061, error=ERROR_INVALID_REQUEST))
        for action, raw in actions.items():
            with self.subTest(action=action), patch.object(self.store, 'assert_current_save',
                    wraps=self.store.assert_current_save) as checked, patch.object(
                    self.store, '_commit', wraps=self.store._commit) as committed, patch.object(
                    self.host.mall, 'snapshot_packets', wraps=self.host.mall.snapshot_packets) as snapshots:
                self.assertEqual(self.send(raw), [errors[action]])
                self.assertGreaterEqual(checked.call_count, 1)
                committed.assert_not_called()
                snapshots.assert_not_called()
                self.assertIs(self.store.state, owner)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(external.state, external_before)

    def test_same_name_without_receipt_still_checks_stale_owner(self):
        name = self.pets.state['owned'][self.key]['name']
        raw = request(0x48db, management_wire.rename_body(self.rid, name), 80)
        self.external_commit()
        saved = self.path.read_bytes()
        self.assertEqual(self.send(raw), [management_wire.rename_reply(
            self.rid, error=management_wire.ERROR_CANNOT_SET_NAME)])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_old_rename_receipt_returns_current_name(self):
        raw = self.raw('rename')
        self.send(raw)
        self.send(request(0x48db, management_wire.rename_body(self.rid, '名字乙'), 2))
        saved = self.path.read_bytes()
        packets = self.send(raw)
        self.assertIn(management_wire.info_sync(self.pets.state['owned'][self.key]), packets)
        self.assertEqual(self.pets.state['owned'][self.key]['name'], '名字乙')
        self.assertEqual(self.path.read_bytes(), saved)

    def test_follow_receipt_after_cancel_does_not_restart_or_charge(self):
        raw = self.raw('follow')
        self.send(raw)
        self.send(self.raw('cancel', 2))
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        self.assertEqual(self.send(raw), [wire.skill_reply(self.rid, 90041, ACTOR)])
        self.assertFalse(self.pets.state['following'])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_close_is_idempotent_and_stale_close_cannot_replace_owner(self):
        self.send(self.raw('follow'))
        before = deepcopy(self.store.state)
        packets = self.pets.close()
        self.assertIn(wire.skill_reply(self.rid, 90041, ACTOR), packets)
        self.assertFalse(self.pets.state['following'])
        self.assertNotEqual(self.store.state, before)
        saved = self.path.read_bytes()
        after = deepcopy(self.store.state)
        self.assertEqual(self.pets.close(), [])
        self.assertEqual(self.store.state, after)
        self.assertEqual(self.path.read_bytes(), saved)

        stale = PetActionsOwnerTests()
        stale.setUp()
        self.addCleanup(stale.doCleanups)
        stale.send(stale.raw('follow'))
        stale_before = deepcopy(stale.store.state)
        external = stale.external_commit()
        owner_before, disk_before = deepcopy(external.state), stale.path.read_bytes()
        stale.host.pets = stale.pets
        stale.host.performance = {}
        stale.host.pet_shop = SimpleNamespace(close=Mock())
        stale.host.atlas_context = SimpleNamespace(close=Mock())
        later_close = SimpleNamespace(close=Mock(return_value=[b'after-pets-close']))
        for name in ('fishing', 'atlas', 'contracts', 'treasure', 'assassination',
                     'capture', 'hunting', 'supplies', 'city', 'city_scenery', 'merchant'):
            setattr(stale.host, name, SimpleNamespace(close=Mock(return_value=[])))
        stale.host.music = later_close
        stale.host.predicates = SimpleNamespace(revoke=Mock())
        with patch('native_identity.performance.reconcile',
                   return_value={'progress': {}, 'packets': []}):
            packets = Identity.close(stale.host)
        self.assertIn(b'after-pets-close', packets)
        self.assertTrue(later_close.close.called)
        self.assertTrue(stale.host.pet_shop.close.called)
        self.assertTrue(stale.host.atlas_context.close.called)
        self.assertTrue(stale.host.predicates.revoke.called)
        for name in ('fishing', 'atlas', 'contracts', 'treasure', 'assassination',
                     'capture', 'hunting', 'supplies', 'city', 'city_scenery', 'merchant'):
            self.assertTrue(getattr(stale.host, name).close.called, name)
        self.assertNotIn(wire.skill_reply(self.rid, 90041, ACTOR), packets)
        self.assertTrue(stale.pets.state['following'])
        self.assertEqual(stale.store.state, stale_before)
        self.assertEqual(external.state, owner_before)
        self.assertEqual(stale.path.read_bytes(), disk_before)

    def test_close_propagates_oserror_and_non_owner_purchase_error(self):
        for error in (OSError('close write failure'), PurchaseError('Identity quote is stale')):
            with self.subTest(error=type(error).__name__):
                host = PetActionsOwnerTests()
                host.setUp()
                self.addCleanup(host.doCleanups)
                host.send(host.raw('follow'))
                with patch.object(host.host, '_commit', side_effect=error):
                    with self.assertRaisesRegex(type(error), str(error)):
                        host.pets.close()

    def test_learning_replay_and_cold_load_keep_one_debit_and_achievement(self):
        raw = self.raw('learn')
        self.assertIn(wire.learn_reply(self.rid, 10061), self.send(raw))
        self.assertEqual(next(item.count for item in self.store.state.items
                              if item.template_id == self.book_id), self.amount)
        saved = self.path.read_bytes()
        self.assertIn(wire.learn_reply(self.rid, 10061), self.send(raw))
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.now)
        for state in (self.store.state, cold.state):
            self.assertEqual(state.achievements['counters']['786'], 1)
            self.assertEqual(Conditions(state, self.host.role).value(
                achievements()['requirements']['786']), 1)
            learned = state.identity['activities']['pets']['owned'][self.key]['common_skills']
            self.assertEqual(sum(entry['skill_id'] == 10061 for entry in learned), 1)
        self.assertEqual(cold.state.identity, self.store.state.identity)
        self.assertEqual(cold.state.achievements, self.store.state.achievements)
        inventory = lambda state: {(item.container, item.position): item for item in state.items}
        self.assertEqual(inventory(cold.state), inventory(self.store.state))
        self.store = self.host.mall.store = cold
        before = deepcopy(cold.state)
        self.assertIn(wire.learn_reply(self.rid, 10061), self.send(raw))
        self.assertEqual(cold.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_adoption_replay_checks_current_store_and_rejects_stale_store(self):
        raw = request(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, 1, 0, 0, 1, 0, 0, 77), 90)
        self.assertTrue(self.pets.handle_request(0x3e80, raw))
        self.assertEqual(len(self.pets.state['owned']), 2)
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as checked:
            packets = self.pets.handle_request(0x3e80, raw)
        self.assertGreaterEqual(checked.call_count, 1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertFalse(any(packet[12] == 2 for packet in packets
                             if int.from_bytes(packet[4:8], 'big') == 0x48dd))
        self.external_commit()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        # 认养入口保留原有事务异常上抛契约；过期会话不得返回已付成功包。
        with self.assertRaises(PurchaseError):
            self.pets.handle_request(0x3e80, raw)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
