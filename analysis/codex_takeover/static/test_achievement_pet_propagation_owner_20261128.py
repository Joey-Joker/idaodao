"""繁殖成功回执的当前所有者/旧会话回归；仅使用独立临时存档。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from identity_catalog import IdentityCatalog
from identity_core import initial_core
import identity_hunting_pet_catalog as catalog
import identity_hunting_pet_protocol as wire
from identity_pet_cage_catalog import for_pet
from identity_transaction import IdentityTransaction
from native_identity import Identity
import native_identity_pet_propagation as propagation
from native_identity_pets import NativePets, adoption_record, initial_state, _follow_terms
from native_mall import Mall
import native_purchase_store as purchase


class PropagationOwnerTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement-pet-propagation-owner-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'purchase.json'
        self.actor, self.now = 123, 10000000
        self.policies = {for_pet(pid)['template_id']: purchase.ItemPolicy('normal', allowed_flags=(1,))
                         for pid in (30101001, 30101002, 30101005)}
        self.store = self.load_store()
        self.mall = Mall.__new__(Mall)
        self.mall.actor, self.mall.store = self.actor, self.store
        self.mall._restore = Mock()
        self.host = Identity.__new__(Identity)
        self.host.mall, self.host.catalog = self.mall, IdentityCatalog()
        self.host.c = SimpleNamespace(scene_ready=True,
            travel=SimpleNamespace(location=dict(map_id=1)),
            npcs=SimpleNamespace(scene='isolated-owner-scene'))
        self.host.clock = lambda: self.now
        self.host.tx = IdentityTransaction(self.mall, 'propagation-owner', schedule=())
        self.events = []
        self.host.emit = lambda event, **fields: self.events.append((event, fields))
        # 保留真实事务、Store、协议及就绪检查，省略与本回归无关的档案发布。
        self.host._commit = lambda operation, command, inner, plan: self.host.tx.commit(
            operation, command, inner, plan, self.now)[0]
        self.pets = self.host.pets = NativePets(self.host)
        proposed = deepcopy(self.store.state)
        proposed.wallets['silver'] = 5000
        core = initial_core(130, 'SEX_MALE', self.now, self.host.catalog)
        core['identities'] = [dict(identity_index=1, identity_id=7, identity_state=2,
                                  level=self.host.catalog.level_for_talents(7, {26: 1}), consume_exp=0,
                                  talents=[dict(talent_id=26, talent_level=1)])]
        proposed.identity['core'] = core
        pets = initial_state()
        self.parents = []
        for gender, pid in enumerate((30101001, 30101002)):
            resource = catalog.row(pid)
            age = (int(resource['original']['iLifeTime'])
                   * (int(resource['original']['iChildPercent']) + 2) // 100)
            row = adoption_record(resource, 3, f'isolated-parent-{gender}', self.now - age)
            row.update(gender=gender, frozen_time=self.now, purity_value=700)
            self.parents.append(row['rid'])
            pets['owned'][str(row['rid'])] = row
            pets['origins'][str(row['rid'])] = dict(test=True)
        proposed.identity['activities']['pets'] = pets
        self.store._commit(proposed)
        self.original = self.request(b'\x06' + struct.pack('>QQ', *self.parents), 1)

    def load_store(self):
        return purchase.PurchaseStore(self.path, self.actor, self.policies,
                                      wall_clock=lambda: self.now)

    def request(self, body, flow):
        return struct.pack('>IIQQI', 28 + len(body), 0x48db, flow, self.actor, 0x48db) + body

    def send(self, raw):
        return self.pets.handle_request(0x48db, raw)

    def complete(self, *, separate_receipt=False):
        raw = self.original
        if separate_receipt:
            commit = self.store._commit
            calls = []

            def fail_settlement(proposed):
                calls.append(proposed)
                if len(calls) == 2:
                    raise OSError('isolated settlement failure')
                return commit(proposed)

            with patch.object(self.store, '_commit', side_effect=fail_settlement):
                self.assertEqual(self.send(raw), [wire.prop_reply(error=propagation.SYS_BUSY)])
            self.assertEqual(len(calls), 2)
            raw = self.request(b'\x06' + struct.pack('>QQ', *self.parents), 2)
        packets = self.send(raw)
        self.assertEqual(packets[0], wire.prop_reply(), self.events)
        ticket, = self.pets.propagation.state['tickets'].values()
        self.assertEqual(ticket['status'], 'complete')
        self.assertEqual(ticket['completion_receipt'], self.host.tx.token('pet_propagate', raw))
        self.assertEqual(self.store.state.achievements['counters']['780'], 1)
        self.assertEqual(self.store.state.wallets['silver'], 4000)
        self.assertEqual(len(self.store.state.items), len(ticket['outputs']))
        self.assertTrue(all(row['propagate_count'] == 1
                            for row in self.pets.state['owned'].values()))
        if separate_receipt:
            self.assertNotIn(self.host.tx.token('pet_propagate', self.original),
                             self.host.state['history'])
        return raw

    def start_due_follow(self):
        raw = self.request(b'\x04' + struct.pack(
            '>iQiiiQ', 1, self.parents[0], 0, 90011, 0, self.actor), 3)
        self.assertTrue(self.send(raw))
        self.assertTrue(self.pets.state['following'])
        self.now += _follow_terms()[0]
        self.assertGreaterEqual(self.now, self.pets.state['following']['next_cost'])

    def current_packets(self):
        return [wire.prop_reply(), wire.pet_bag(self.pets.state['owned'].values()),
                *self.mall.snapshot_packets()]

    def assert_readonly(self, raw, expected):
        store = self.mall.store
        before, saved = deepcopy(store.state), self.path.read_bytes()
        with (patch.object(store, 'assert_current_save', wraps=store.assert_current_save) as guard,
              patch.object(self.host.tx, 'commit', side_effect=AssertionError('replay transaction')),
              patch.object(store, '_commit', side_effect=AssertionError('replay store commit')),
              patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('replay write')),
              patch.object(self.pets, '_advance', side_effect=AssertionError('replay follow advance')),
              patch.object(self.mall, '_restore', side_effect=AssertionError('replay restore'))):
            self.assertEqual(self.send(raw), expected)
        guard.assert_called_once_with()
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])

    def stale_owner(self):
        stale = self.mall.store
        current = self.load_store()
        proposed = deepcopy(current.state)
        proposed.wallets['silver'] += 17
        proposed.identity['activities']['pets']['owned'][str(self.parents[0])]['name'] = '当前会话宠物'
        current._commit(proposed)
        self.assertNotEqual(stale.persisted_sha256, current.persisted_sha256)
        return current

    def test_current_receipt_replays_without_follow_or_achievement_side_effects(self):
        self.complete()
        self.start_due_follow()
        self.assert_readonly(self.original, self.current_packets())
        self.assert_readonly(self.original, self.current_packets())

    def test_reloaded_current_owner_replays_current_pet_and_bag(self):
        self.complete()
        current = self.stale_owner()
        self.mall.store = self.load_store()
        self.assertEqual(self.mall.store.state, current.state)
        self.assert_readonly(self.original, self.current_packets())

    def test_current_ticket_and_settlement_receipts_both_replay(self):
        settlement = self.complete(separate_receipt=True)
        self.start_due_follow()
        self.assert_readonly(self.original, self.current_packets())
        self.assert_readonly(settlement, self.current_packets())

    def test_stale_success_receipt_rejects_without_state_or_follow_changes(self):
        self.complete()
        self.start_due_follow()
        current = self.stale_owner()
        latest = deepcopy(current.state)
        self.assert_readonly(self.original, [wire.prop_reply(error=propagation.INVALID_ACTION)])
        self.assertEqual(current.state, latest)
        self.assertIn('其他会话更新', self.events[-1][1]['reason'])
        self.assertEqual(self.load_store().state, latest)

    def test_stale_original_ticket_rejects_before_completed_ticket_fallback(self):
        self.complete(separate_receipt=True)
        self.start_due_follow()
        self.stale_owner()
        self.assert_readonly(self.original, [wire.prop_reply(error=propagation.INVALID_ACTION)])
        self.assertIn('其他会话更新', self.events[-1][1]['reason'])

    def test_stale_new_nonce_and_flow_reject_before_new_qualification(self):
        self.complete()
        self.start_due_follow()
        self.stale_owner()
        for nonce, flow in (('propagation-owner', 4), ('new-owner-session', 1)):
            with self.subTest(nonce=nonce, flow=flow):
                self.host.tx.nonce = nonce
                raw = self.request(b'\x06' + struct.pack('>QQ', *self.parents), flow)
                self.assertNotIn(self.host.tx.token('pet_propagate', raw), self.host.state['history'])
                with patch.object(propagation, 'require_self_propagation',
                                  side_effect=AssertionError('stale qualification')):
                    self.assert_readonly(raw, [wire.prop_reply(error=propagation.INVALID_ACTION)])
                self.assertIn('其他会话更新', self.events[-1][1]['reason'])

    def test_receipt_read_failure_returns_existing_busy_reply(self):
        self.complete()
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('isolated read failure')):
            self.assert_readonly(self.original, [wire.prop_reply(error=propagation.SYS_BUSY)])

    def test_unexpected_receipt_failure_is_not_swallowed(self):
        self.complete()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        with patch.object(self.store, 'assert_current_save', side_effect=RuntimeError('unexpected bug')):
            with self.assertRaisesRegex(RuntimeError, 'unexpected bug'):
                self.send(self.original)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
