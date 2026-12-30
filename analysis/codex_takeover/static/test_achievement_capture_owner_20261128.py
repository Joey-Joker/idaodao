"""临时真实 Store：捕捉回执 owner、耗尽格重放与稀有成就一次性。"""
from copy import deepcopy
from dataclasses import replace
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from identity_state import MAX_HISTORY, remaining_receipt_capacity
from native_identity import Identity
from native_identity_capture import NativeCapture
from native_purchase_store import PurchaseError, PurchaseStore
from static.identity import test_native_identity_capture_adapter as fixture


class CaptureOwnerTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.CaptureAdapter()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.f = self.case.f
        self.rt = self.case.rt
        self.store = self.f.store
        self.raw = self.case.raw
        self.target, self.dodge = self.case.rare_target()
        self.rt.definitions[30102001].update(
            nCaptureRate1=0, nCaptureRateRare=100, nCaptureLvUpperLimit=255)

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        for index in range(count - len(draft.identity['history'])):
            token = 'id_' + hashlib.sha256(
                f'capture-owner-history-{index}'.encode()).hexdigest()
            self.assertNotIn(token, draft.identity['history'])
            draft.identity['history'][token] = dict(
                operation='capture_place', command=dict(fixture=index), response=[])
        self.store._commit(draft)
        self.assertEqual(len(self.store.state.identity['history']), count)

    def place(self):
        return self.case.place(self.target['rid'], self.dodge)

    def capture(self):
        self.f.clock.now += 1
        self.assertTrue(self.rt.poll_replies())
        self.assertEqual(self.store.state.achievements['counters']['397'], 1)
        self.assertEqual(len(self.rt.state['captures']), 1)
        self.assertEqual(self.rt.state['traps'], {})
        captured, = self.rt.state['captures'].values()
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == captured['cage_id']), 1)

    def reload(self):
        cold = PurchaseStore(self.f.path, self.f.host.mall.actor, self.f.policies,
                             wall_clock=self.f.clock)
        self.assertEqual(cold.state, self.store.state)
        self.store = self.f.store = self.f.host.mall.store = cold
        self.rt = self.case.rt = NativeCapture(
            self.f.host, self.f.rt, definitions=deepcopy(self.rt.definitions),
            rarity_provider=self.rt.rarity_provider, policy=self.rt.policy)

    def assert_replay(self):
        token = self.f.host.tx.token('capture_place', self.raw)
        receipt = self.store.state.identity['history'][token]
        expected = [*[bytes.fromhex(raw) for raw in receipt['response']],
                    *self.f.host.mall.snapshot_packets()]
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        owner = self.store.state
        with (patch.object(self.store, 'assert_current_save',
                           wraps=self.store.assert_current_save) as checked,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.f.host.mall, '_restore') as restored,
              patch.object(self.rt, '_context') as context,
              patch.object(self.f.host.mall, 'snapshot_packets',
                           wraps=self.f.host.mall.snapshot_packets) as snapshot):
            self.assertEqual(self.rt.handle_request(0x3e80, self.raw), expected)
        checked.assert_called_once_with()
        snapshot.assert_called_once_with()
        committed.assert_not_called()
        restored.assert_not_called()
        context.assert_not_called()
        self.assertIs(self.store.state, owner)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def make_stale(self):
        external = PurchaseStore(self.f.path, self.f.host.mall.actor,
                                 self.f.policies, wall_clock=self.f.clock)
        draft = deepcopy(external.state)
        draft.wallets['bound_silver'] = draft.wallets.get('bound_silver', 0) + 1
        external._commit(draft)
        return external

    def test_full_receipt_history_replays_rare_capture_once_hot_and_cold(self):
        self.seed_history(MAX_HISTORY - 2)
        self.assertTrue(self.place())
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), 0)
        self.assertNotIn('397', self.store.state.achievements.get('counters', {}))
        self.capture()
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.reload()
                self.assert_replay()
                before = deepcopy(self.store.state)
                saved = self.f.path.read_bytes()
                self.f.clock.now += 1
                self.assertEqual(self.rt.poll_replies(), [])
                self.assertEqual(self.rt.close(), [])
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)
                self.assertEqual(self.store.state.achievements['counters']['397'], 1)

    def test_last_trap_replays_from_empty_slot_then_cage_slot_after_reload(self):
        draft = deepcopy(self.store.state)
        draft.items = [replace(item, count=1) for item in draft.items]
        self.store._commit(draft)
        self.assertTrue(self.place())
        self.assertEqual(self.store.state.items, [])
        self.assert_replay()
        self.capture()
        self.assertNotEqual(self.store.state.items[0].template_id, 30102001)
        self.assertEqual(self.store.state.items[0].position, 0)
        self.assert_replay()
        self.reload()
        self.assert_replay()

    def test_stale_cached_placement_returns_existing_rejection_without_snapshot(self):
        self.assertTrue(self.place())
        external = self.make_stale()
        before = deepcopy(self.store.state)
        external_before = deepcopy(external.state)
        saved = self.f.path.read_bytes()
        owner = self.store.state
        with (patch.object(self.store, 'assert_current_save',
                           wraps=self.store.assert_current_save) as checked,
              patch.object(self.store, '_commit') as committed,
              patch.object(self.f.host.mall, 'snapshot_packets') as snapshot,
              patch.object(self.rt, '_context') as context):
            self.assertEqual(self.rt.handle_request(0x3e80, self.raw), [])
        checked.assert_called_once_with()
        committed.assert_not_called()
        snapshot.assert_not_called()
        context.assert_not_called()
        self.assertIs(self.store.state, owner)
        self.assertEqual(self.store.state, before)
        self.assertEqual(external.state, external_before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertTrue(any(event == 'identity_capture_rejected'
                            and '其他会话' in fields['reason']
                            for event, fields in self.f.events))

    def test_stale_settlement_propagates_and_close_skips_old_owner_commit(self):
        self.assertTrue(self.place())
        self.make_stale()
        self.f.clock.now += 1
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        visible = deepcopy(self.f.rt.visible)
        suppressed = set(self.f.rt.suppressed)
        event_count = len(self.f.events)
        for action in (self.rt.poll_replies, self.rt.close):
            with self.subTest(action=action.__name__):
                with (patch.object(self.store, '_commit') as committed,
                      patch.object(self.f.rt, 'suppress_captured') as suppress):
                    if action.__name__ == 'close':
                        self.assertEqual(action(), [])
                    else:
                        with self.assertRaisesRegex(PurchaseError, '其他会话'):
                            action()
                committed.assert_not_called()
                suppress.assert_not_called()
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)
                self.assertEqual(self.f.rt.visible, visible)
                self.assertEqual(self.f.rt.suppressed, suppressed)
                self.assertNotIn('397', self.store.state.achievements.get('counters', {}))
        self.assertFalse(any(event == 'identity_capture_committed'
                             for event, fields in self.f.events[event_count:]))

    def test_identity_close_continues_local_cleanup_after_stale_capture_cancel(self):
        self.assertTrue(self.place())
        external = self.make_stale()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        identity = Identity.__new__(Identity)
        calls = []

        def close_probe(name):
            def close():
                calls.append(name)
                return []
            return SimpleNamespace(close=close)

        identity.pet_shop = close_probe('pet_shop')
        identity.performance = {}
        identity.clock = lambda: self.f.clock.now
        identity.atlas_context = None
        for name in ('fishing', 'atlas', 'contracts', 'treasure', 'assassination',
                     'hunting', 'pets', 'supplies', 'city', 'city_scenery',
                     'merchant', 'music'):
            setattr(identity, name, close_probe(name))
        identity.capture = SimpleNamespace(
            close=lambda: (calls.append('capture'), self.rt.close())[1])
        identity.predicates = SimpleNamespace(revoke=lambda: calls.append('predicates'))
        event_count = len(self.f.events)

        with patch('native_identity.performance.reconcile',
                   return_value=dict(progress=identity.performance, packets=[])):
            with (patch.object(self.store, '_commit') as committed,
                  patch.object(self.f.rt, 'suppress_captured') as suppress):
                self.assertEqual(identity.close(), [])
        self.assertEqual(calls, ['pet_shop', 'fishing', 'atlas', 'contracts',
                                 'treasure', 'assassination', 'capture', 'hunting',
                                 'pets', 'supplies', 'city', 'city_scenery',
                                 'merchant', 'music', 'predicates'])
        committed.assert_not_called()
        suppress.assert_not_called()
        self.assertFalse(any(event == 'identity_capture_committed'
                             for event, fields in self.f.events[event_count:]))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(self.f.path, self.f.host.mall.actor,
                                       self.f.policies, wall_clock=self.f.clock).state,
                         external.state)

    def test_close_propagates_oserror_and_nonstale_purchase_error(self):
        self.assertTrue(self.place())
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        for error in (OSError('capture owner read failed'),
                      PurchaseError('capture transaction rejected')):
            with self.subTest(error=type(error).__name__):
                with patch.object(self.rt, '_commit', side_effect=error):
                    with self.assertRaisesRegex(type(error), str(error)):
                        self.rt.close()
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)

    def test_other_store_capture_keeps_old_session_out_of_cached_success(self):
        self.assertTrue(self.place())
        external = PurchaseStore(self.f.path, self.f.host.mall.actor,
                                 self.f.policies, wall_clock=self.f.clock)
        with (patch.object(self.f.host.mall, 'store', external),
              patch.object(self.f, 'store', external)):
            current = NativeCapture(
                self.f.host, self.f.rt, definitions=deepcopy(self.rt.definitions),
                rarity_provider=self.rt.rarity_provider, policy=self.rt.policy)
            self.f.clock.now += 1
            self.assertTrue(current.poll_replies())
        self.assertEqual(external.state.achievements['counters']['397'], 1)
        self.assertNotIn('397', self.store.state.achievements.get('counters', {}))
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        with (patch.object(self.f.host.mall, 'snapshot_packets') as snapshot,
              patch.object(self.store, '_commit') as committed):
            self.assertEqual(self.rt.handle_request(0x3e80, self.raw), [])
            with self.assertRaisesRegex(PurchaseError, '其他会话'):
                self.rt.poll_replies()
        snapshot.assert_not_called()
        committed.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        loaded = PurchaseStore(self.f.path, self.f.host.mall.actor, self.f.policies,
                               wall_clock=self.f.clock)
        self.assertEqual(loaded.state, external.state)
        self.assertEqual(loaded.state.achievements['counters']['397'], 1)

    def test_receipt_collision_returns_existing_rejection(self):
        self.assertTrue(self.place())
        draft = deepcopy(self.store.state)
        token = self.f.host.tx.token('capture_place', self.raw)
        draft.identity['history'][token]['command']['callback'] += 1
        self.store._commit(draft)
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        self.assertEqual(self.rt.handle_request(0x3e80, self.raw), [])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertTrue(any(event == 'identity_capture_rejected'
                            and fields['reason'] == 'Identity request collision'
                            for event, fields in self.f.events))

    def test_replay_does_not_swallow_nonbusiness_owner_errors(self):
        self.assertTrue(self.place())
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        for error in (OSError('capture owner read failed'),
                      ValueError('capture owner implementation failed')):
            with self.subTest(error=type(error).__name__):
                with patch.object(self.store, 'assert_current_save', side_effect=error):
                    with self.assertRaisesRegex(type(error), str(error)):
                        self.rt.handle_request(0x3e80, self.raw)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
