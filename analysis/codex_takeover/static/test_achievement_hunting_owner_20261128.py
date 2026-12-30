"""临时真实 Store：狩猎终态重放、旧 owner 拒绝与一次性成就。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import identity_hunting_protocol as wire
from achievement_catalog import catalog
from achievement_progress import Conditions
from native_identity_hunting import NativeHunting, local_material_reward
from native_items import build_update
from native_purchase_store import PurchaseStore
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure
from static.identity import test_native_identity_hunting_adapter as fixture


class HuntingOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.HuntingAdapter.setUpClass()

    def setUp(self):
        self.f = fixture.HuntingAdapter()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.store = self.f.store
        self.rt = self.f.rt
        self.rt.reward_resolver = local_material_reward
        self.rid = self.f.spawn()
        self.f.enable_mount()
        self.mode_raw = self.f.mode_packet()
        self.mode_packets = self.rt.handle_request(0x172, self.mode_raw)
        self.assertEqual([int.from_bytes(raw[4:8], 'big')
                          for raw in self.mode_packets], [0x15f, 0x161])

    def prepare_release(self):
        self.assertTrue(self.f.send(0))
        self.f.clock.now += 2
        fields = {key: 0 for key in wire.FIELDS[1]}
        fields['angle_x'] = 1.
        fields['strength'] = 9999.
        fields['target'] = 999
        self.raw = fixture.request(0x48e6, wire.request_payload(1, fields), 900)
        self.operation = 'hunt_' + self.rt.state['pending']['id'] + '_shoot_release'

    def lethal(self):
        self.assertTrue(self.f.shot())
        self.assertNotIn('21042', self.store.state.achievements.get('counters', {}))
        self.prepare_release()
        self.assertTrue(self.rt.handle_request(0x48e6, self.raw))
        self.assertEqual(self.store.state.achievements['counters']['21042'], 1)
        self.assertEqual(self.store.state.achievements['counters']['790'], 1)
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 530032), 1)
        self.assertEqual(next(item.use_count for item in self.store.state.equipped
                              if item.position == 2), 48)
        self.assertEqual(self.rt.state['pending'], {})
        self.assertTrue(self.rt.state['animals'][f'{self.rid}:1']['dead'])

    def reload(self):
        cold = PurchaseStore(self.f.path, self.f.host.mall.actor, self.f.policies,
                             wall_clock=self.f.clock)
        self.assertEqual(cold.state, self.store.state)
        self.store = self.f.store = self.f.host.mall.store = cold
        self.rt = self.f.rt = NativeHunting(
            self.f.host, terrain=self.f.terrain, policy=self.rt.policy,
            reward_resolver=local_material_reward, resources=self.f.resources,
            monotonic=self.f.clock)

    def assert_replay(self):
        token = self.f.host.tx.token(self.operation, self.raw)
        receipt = self.store.state.identity['history'][token]
        ack = [bytes.fromhex(raw) for raw in receipt['response']]
        ack = [raw for raw in ack if int.from_bytes(raw[4:8], 'big')
               not in (0x3e82, 0x3e83)]
        expected = [*ack, *self.f.host.mall.snapshot_packets(),
                    build_update(self.store.state.equipped),
                    self.f.host.mall.money(), self.f.host.vitality_packet()]
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        visible = deepcopy(self.rt.visible)
        with (patch.object(self.store, 'assert_current_save',
                           wraps=self.store.assert_current_save) as checked,
              patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.f.host.mall, '_restore') as restored,
              patch.object(self.rt, '_context') as context,
              patch('native_identity_hunting.quote') as quoted,
              patch.object(self.rt, 'reward_resolver') as reward):
            self.assertEqual(self.rt.handle_request(0x48e6, self.raw), expected)
        checked.assert_called_once_with()
        committed.assert_not_called()
        restored.assert_not_called()
        context.assert_not_called()
        quoted.assert_not_called()
        reward.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.rt.visible, visible)

    def make_stale(self):
        external = PurchaseStore(self.f.path, self.f.host.mall.actor,
                                 self.f.policies, wall_clock=self.f.clock)
        draft = deepcopy(external.state)
        draft.wallets['bound_silver'] = draft.wallets.get('bound_silver', 0) + 1
        external._commit(draft)
        return external

    def assert_cancel_without_write(self):
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        visible = deepcopy(self.rt.visible)
        owner = self.store.state
        with (patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.f.host.mall, '_restore') as restored,
              patch.object(self.f.host.mall, 'snapshot_packets') as snapshot):
            self.assertEqual(self.rt.handle_request(0x48e6, self.raw),
                             [wire.result(1, wire.NATIVE_CANCEL)])
        committed.assert_not_called()
        restored.assert_not_called()
        snapshot.assert_not_called()
        self.assertIs(self.store.state, owner)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.rt.visible, visible)

    def test_lethal_result_replays_hot_and_cold_without_reward_or_achievement_again(self):
        self.lethal()
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.reload()
                self.assert_replay()
                self.assertEqual(self.store.state.achievements['counters']['21042'], 1)
                self.assertEqual(self.store.state.achievements['counters']['790'], 1)

    def test_legacy_lethal_history_restores_only_21042_after_cold_reload(self):
        self.lethal()
        draft = deepcopy(self.store.state)
        draft.achievements['counters'].pop('21042')
        draft.achievements['counters'].pop('790')
        self.store._commit(draft)
        self.reload()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        conditions = Conditions(self.store.state, self.f.host.role)
        self.assertEqual(conditions.value(catalog()['requirements']['21042']), 1)
        self.assertTrue(conditions.term(21042, 1))
        self.assertIsNone(conditions.value(catalog()['requirements']['790']))
        self.assertFalse(conditions.term(790, 1))
        self.assertNotIn('790', self.store.state.achievements['counters'])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_legacy_nonlethal_release_does_not_restore_a_death(self):
        self.prepare_release()
        self.assertTrue(self.rt.handle_request(0x48e6, self.raw))
        self.assertFalse(self.rt.state['animals'][f'{self.rid}:1']['dead'])
        self.assert_replay()
        self.reload()
        conditions = Conditions(self.store.state, self.f.host.role)
        self.assertEqual(conditions.value(catalog()['requirements']['21042']), 0)
        self.assertFalse(conditions.term(21042, 1))
        self.assertIsNone(conditions.value(catalog()['requirements']['790']))

    def test_legacy_failed_lethal_release_has_no_committed_death(self):
        self.assertTrue(self.f.shot())
        self.prepare_release()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('hunting history write failed')):
            with self.assertRaisesRegex(OSError, 'hunting history write failed'):
                self.rt.handle_request(0x48e6, self.raw)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertNotIn(self.f.host.tx.token(self.operation, self.raw),
                         self.store.state.identity['history'])
        self.reload()
        conditions = Conditions(self.store.state, self.f.host.role)
        self.assertEqual(conditions.value(catalog()['requirements']['21042']), 0)
        self.assertIsNone(conditions.value(catalog()['requirements']['790']))

    def test_legacy_history_preserves_a_higher_committed_counter(self):
        self.lethal()
        draft = deepcopy(self.store.state)
        draft.achievements['counters']['21042'] = 7
        self.store._commit(draft)
        self.reload()
        conditions = Conditions(self.store.state, self.f.host.role)
        self.assertEqual(conditions.value(catalog()['requirements']['21042']), 7)
        self.assertEqual(conditions.value(catalog()['requirements']['790']), 1)

    def test_legacy_death_receipts_require_exact_release_and_deduplicate_shot(self):
        self.lethal()
        state = deepcopy(self.store.state)
        state.achievements['counters'].pop('21042')
        state.achievements['counters'].pop('790')
        token = self.f.host.tx.token(self.operation, self.raw)
        receipt = state.identity['history'][token]
        death = next(raw for raw in receipt['response']
                     if int.from_bytes(bytes.fromhex(raw)[4:8], 'big') == 0x533)
        operations = ('hunt__shoot_release',
                      'hunt_' + 'g' * 32 + '_shoot_release',
                      'other_' + self.operation,
                      self.operation + '_extra',
                      self.operation.replace('_shoot_release', '_shoot_prepare'))
        state.identity['history'] = {
            self.f.host.tx.token(operation, self.raw):
                dict(receipt, operation=operation) for operation in operations}
        req = catalog()['requirements']['21042']
        self.assertEqual(Conditions(state, self.f.host.role).value(req), 0)
        state.identity['history'][token] = dict(receipt, response=[*receipt['response'], death])
        state.identity['history'][self.f.host.tx.token(self.operation, b'alias')] = deepcopy(receipt)
        self.assertEqual(Conditions(state, self.f.host.role).value(req), 1)

    def test_legacy_history_preserves_time_expression_and_other_type_filters(self):
        self.lethal()
        state = deepcopy(self.store.state)
        state.achievements['counters'].pop('21042')
        conditions = Conditions(state, self.f.host.role)
        req = catalog()['requirements']['21042']
        self.assertEqual(conditions.value(req), 1)
        for changed in (dict(req, eTimeType=1),
                        dict(req, achvReqCondition='audit_condition'),
                        dict(req, eAchvReqType=111)):
            with self.subTest(condition=changed):
                self.assertIsNone(conditions.value(changed))

    def test_committed_nonlethal_replay_preserves_next_pending_shot(self):
        self.prepare_release()
        self.assertTrue(self.rt.handle_request(0x48e6, self.raw))
        self.assertFalse(self.rt.state['animals'][f'{self.rid}:1']['dead'])
        self.assertTrue(self.f.send(0))
        self.f.clock.now += 2
        self.assertTrue(self.rt.state['pending'])
        self.assert_replay()
        self.assertNotIn('21042', self.store.state.achievements.get('counters', {}))
        self.assertNotIn('790', self.store.state.achievements.get('counters', {}))

    def test_stale_committed_result_rejects_without_success_snapshot_or_cleanup(self):
        self.lethal()
        external = self.make_stale()
        self.assert_cancel_without_write()
        self.assertTrue(any(event == 'identity_hunting_rejected'
                            and '其他会话' in fields['reason']
                            for event, fields in self.f.events))
        loaded = PurchaseStore(self.f.path, self.f.host.mall.actor, self.f.policies,
                               wall_clock=self.f.clock)
        self.assertEqual(loaded.state, external.state)
        self.assertEqual(loaded.state.achievements['counters']['21042'], 1)
        self.assertEqual(loaded.state.achievements['counters']['790'], 1)

    def test_stale_lethal_settlement_returns_cancel_without_second_cleanup_write(self):
        self.assertTrue(self.f.shot())
        self.prepare_release()
        self.make_stale()
        self.assert_cancel_without_write()
        self.assertTrue(self.rt.state['pending'])
        self.assertFalse(self.rt.state['animals'][f'{self.rid}:1']['dead'])
        self.assertNotIn('21042', self.store.state.achievements.get('counters', {}))
        self.assertNotIn('790', self.store.state.achievements.get('counters', {}))

    def test_current_mode_cache_checks_owner_and_does_not_write(self):
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        with (patch.object(self.store, 'assert_current_save',
                           wraps=self.store.assert_current_save) as checked,
              patch.object(self.store, '_commit') as committed):
            self.assertEqual(self.rt.handle_request(0x172, self.mode_raw),
                             self.mode_packets)
        checked.assert_called_once_with()
        committed.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_current_store_balance_rejection_keeps_existing_pending_cleanup(self):
        self.assertTrue(self.f.shot())
        self.prepare_release()
        draft = deepcopy(self.store.state)
        draft.identity['vitality']['current'] = 4
        self.store._commit(draft)
        expected = deepcopy(self.store.state)
        expected.identity['activities']['hunting']['pending'] = {}
        self.assertEqual(self.rt.handle_request(0x48e6, self.raw),
                         [wire.result(1, wire.NATIVE_CANCEL)])
        self.assertEqual(self.store.state, expected)
        loaded = PurchaseStore(self.f.path, self.f.host.mall.actor, self.f.policies,
                               wall_clock=self.f.clock)
        self.assertEqual(loaded.state, expected)

    def test_stale_mode_cache_returns_cast_failure_without_success_or_write(self):
        self.make_stale()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        mode = deepcopy(self.rt.mode)
        cache = deepcopy(self.rt.mode_replies)
        with (patch.object(self.store, 'assert_current_save',
                           wraps=self.store.assert_current_save) as checked,
              patch.object(self.store, '_commit') as committed):
            self.assertEqual(self.rt.handle_request(0x172, self.mode_raw),
                             [build_cast_failure(910035, decode_cast_request(
                                 self.mode_raw)['request_flow'])])
        checked.assert_called_once_with()
        committed.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.rt.mode, mode)
        self.assertEqual(self.rt.mode_replies, cache)

    def test_cached_mode_and_terminal_do_not_swallow_owner_io_errors(self):
        self.lethal()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        for mid, raw in ((0x48e6, self.raw), (0x172, self.mode_raw)):
            with self.subTest(mid=mid):
                with patch.object(self.store, 'assert_current_save',
                                  side_effect=OSError('hunting owner read failed')):
                    with self.assertRaisesRegex(OSError, 'hunting owner read failed'):
                        self.rt.handle_request(mid, raw)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)

    def test_stale_close_does_not_overwrite_current_store_or_publish_success(self):
        self.prepare_release()
        self.assertTrue(self.rt.state['pending'])
        external = self.make_stale()
        owner = self.store.state
        stale_before = deepcopy(owner)
        current_before = deepcopy(external.state)
        saved = self.f.path.read_bytes()
        with (patch.object(self.store, '_commit', wraps=self.store._commit) as committed,
              patch.object(self.f.host.mall, '_restore') as restored,
              patch.object(self.f.host.mall, 'snapshot_packets') as snapshot):
            packets = self.f.host.close()
        committed.assert_called_once()
        restored.assert_not_called()
        snapshot.assert_not_called()
        self.assertIs(self.store.state, owner)
        self.assertEqual(self.store.state, stale_before)
        self.assertEqual(external.state, current_before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertFalse(any(int.from_bytes(packet[4:8], 'big') in (0x3e82, 0x3e83)
                             for packet in packets))

    def test_current_close_persists_pending_cleanup_and_write_errors_propagate(self):
        self.prepare_release()
        before = deepcopy(self.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('hunting close write failed')):
            with self.assertRaisesRegex(OSError, 'hunting close write failed'):
                self.rt.close()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

        with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
            self.rt.close()
        committed.assert_called_once()
        self.assertEqual(self.rt.state['pending'], {})
        self.assertNotEqual(self.f.path.read_bytes(), saved)
        loaded = PurchaseStore(self.f.path, self.f.host.mall.actor, self.f.policies,
                               wall_clock=self.f.clock)
        self.assertEqual(loaded.state, self.store.state)


if __name__ == '__main__':
    unittest.main()
