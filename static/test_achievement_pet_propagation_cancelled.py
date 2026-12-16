"""失效繁殖票据的真实放生/冷载取消、占用门禁与原子持久化。"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from identity_state import MAX_HISTORY, remaining_receipt_capacity
import identity_pet_management_protocol as management_wire
import native_identity_pet_propagation as propagation
import native_purchase_store as purchase
import pet_lifetime
from static import test_achievement_pet_propagation_follow_retry as retry_fixture

fixture = retry_fixture.fixture


class PropagationCancelledTests(unittest.TestCase):
    def setUp(self):
        self.retry = retry_fixture.PropagationFollowRetryTests()
        self.addCleanup(self.retry.doCleanups)
        self.retry.setUp()
        self.case = self.retry.case
        self.f = self.retry.f
        self.host = self.retry.host
        self.original = self.retry.original

    def reserve(self, *, following=False):
        if following:
            self.retry.follow()
        return self.retry.reserve()

    def release_raw(self):
        return fixture.request(0x48db, management_wire.delete_body(self.case.male['rid']), 28301)

    def assert_cancelled(self, generation, previous, operation, raw=None):
        ticket = self.case.state()['tickets'][generation]
        self.assertEqual(ticket['status'], 'cancelled')
        self.assertEqual(ticket['completed_at'], int(self.f.clock()))
        self.assertEqual(ticket['outputs'], [])
        for field in ('actor', 'parents', 'token', 'created_at', 'policy',
                      'source_sha256', 'pet_source_sha256'):
            self.assertEqual(ticket[field], previous[field], field)
        receipt = self.host.state['history'][ticket['completion_receipt']]
        self.assertEqual(receipt['operation'], operation)
        if raw is not None:
            self.assertEqual(ticket['completion_receipt'], self.host.tx.token(operation, raw))
        else:
            inner = propagation._json(receipt['command']).encode()
            self.assertEqual(ticket['completion_receipt'], self.host.tx.token(operation, inner))
        propagation.validate_state(self.case.state(), actor=fixture.ACTOR)
        return deepcopy(ticket)

    def assert_rejected_readonly(self, *requests):
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(self.host, '_commit', side_effect=AssertionError('cancelled request commit')), \
             patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('cancelled request write')), \
             patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('cancelled request draw')):
            for raw in requests:
                packets = self.case.send(raw)
                self.assertNotEqual(fixture.error(packets), 0, self.f.events[-3:])
                if any(ticket['token'] == self.host.tx.token('pet_propagate', raw)
                       for ticket in self.case.state()['tickets'].values()):
                    self.assertEqual(fixture.error(packets), propagation.INVALID_ACTION)
                self.assertEqual(fixture.output_packets(packets), [])
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def orphan(self, *, count_change=False):
        draft = deepcopy(self.f.store.state)
        pets = draft.identity['activities']['pets']
        key = str(self.case.male['rid'])
        if count_change:
            pets['owned'][key]['propagate_count'] += 1
        else:
            del pets['owned'][key]
            del pets['origins'][key]
        self.f.store._commit(draft)

    def add_pair(self, prefix):
        male = self.case.parent(30101001, 0, prefix + '-male')
        female = self.case.parent(30101002, 1, prefix + '-female')
        draft = deepcopy(self.f.store.state)
        pets = draft.identity['activities']['pets']
        for row in (male, female):
            key = str(row['rid'])
            pets['owned'][key] = row
            pets['origins'][key] = dict(test=True)
        self.f.store._commit(draft)
        return male, female

    def fill_history(self, count):
        draft = deepcopy(self.f.store.state)
        for index in range(count - len(draft.identity['history'])):
            token = 'id_' + hashlib.sha256(f'cancel-clock-capacity-{index}'.encode()).hexdigest()
            draft.identity['history'][token] = dict(operation='pet_follow_tick',
                                                   command=dict(index=index), response=[])
        self.f.store._commit(draft)

    def legacy_clock(self, *rids):
        draft = deepcopy(self.f.store.state)
        for rid in rids:
            row = draft.identity['activities']['pets']['owned'][str(rid)]
            row['status_mask'] |= pet_lifetime.CARRY_MASK
            row['frozen_time'] = 0
        self.f.store._commit(draft)

    def assert_clock_paused(self, rid):
        row = self.host.pets.state['owned'][str(rid)]
        self.assertFalse(row['status_mask'] & pet_lifetime.CARRY_MASK)
        self.assertEqual(row['frozen_time'], int(self.f.clock()))

    def test_cancel_last_slot_still_normalizes_other_legacy_clock(self):
        generation, previous = self.reserve()
        self.orphan()
        self.legacy_clock(self.case.female['rid'])
        self.fill_history(MAX_HISTORY - 1)
        before = deepcopy(self.f.store.state)
        self.assertEqual(remaining_receipt_capacity(self.host.state), 0)
        self.retry.reload(initial=False)
        self.host.pets.initial()
        self.assert_cancelled(generation, previous, 'pet_propagate_cancel')
        self.assert_clock_paused(self.case.female['rid'])
        self.assertEqual(len(self.host.state['history']), MAX_HISTORY)
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)
        saved = self.f.path.read_bytes()
        self.host.pets.initial()
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_close_last_slot_still_normalizes_other_legacy_clock(self):
        self.retry.follow()
        self.legacy_clock(self.case.female['rid'])
        self.fill_history(MAX_HISTORY - 1)
        before = deepcopy(self.f.store.state)
        self.f.clock.now += 600
        self.retry.reload(initial=False)
        self.host.pets.initial()
        self.assertFalse(self.host.pets.state['following'])
        self.assert_clock_paused(self.case.female['rid'])
        self.assertEqual(len(self.host.state['history']), MAX_HISTORY)
        self.assertEqual(sum(row['operation'] == 'pet_follow_close'
                             for row in self.host.state['history'].values()), 1)
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)
        self.assertEqual(self.host.pets.state['owned'][str(self.case.male['rid'])]['vitality'],
                         before.identity['activities']['pets']['owned'][str(self.case.male['rid'])]['vitality'])

    def test_valid_pending_at_reserved_capacity_keeps_ticket_and_normalizes_clocks(self):
        generation, previous = self.reserve()
        self.legacy_clock(self.case.male['rid'], self.case.female['rid'])
        self.fill_history(MAX_HISTORY - 1)
        before = deepcopy(self.f.store.state)
        saved_history = deepcopy(self.host.state['history'])
        self.assertEqual(remaining_receipt_capacity(self.host.state), 0)
        self.retry.reload(initial=False)
        with patch.object(self.host, '_commit', side_effect=AssertionError('clock identity receipt')), \
             patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('clock draw')):
            self.host.pets.initial()
        self.assertEqual(self.case.state()['tickets'], {generation: previous})
        self.assertEqual(self.host.state['history'], saved_history)
        for rid in (self.case.male['rid'], self.case.female['rid']):
            self.assert_clock_paused(rid)
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)

    def test_full_history_clock_save_preserves_earned_life_stage_after_cold_load(self):
        from achievement_events import event_requirements, referenced_requirement_ids
        from achievement_progress import Conditions
        self.legacy_clock(self.case.male['rid'], self.case.female['rid'])
        draft = deepcopy(self.f.store.state)
        row = draft.identity['activities']['pets']['owned'][str(self.case.male['rid'])]
        lifetime = int(fixture.pets.row(row['type_id'])['original']['iLifeTime'])
        row['birth_time'] = int(self.f.clock()) - lifetime
        self.f.store._commit(draft)
        self.fill_history(MAX_HISTORY)
        before = deepcopy(self.f.store.state)
        history = deepcopy(self.host.state['history'])
        requirements = [req for req in event_requirements()[107]
                        if req['iAchvReqParam1'] == 3
                        and req['dwAchvReqId'] in referenced_requirement_ids()]
        self.assertTrue(requirements)
        for req in requirements:
            self.assertNotIn(str(req['dwAchvReqId']), before.achievements.get('counters', {}))
        with patch.object(self.host, '_commit', side_effect=AssertionError('clock identity receipt')):
            packets = self.host.pets.initial()
        self.assertTrue(packets)
        self.assertEqual(self.host.state['history'], history)
        for rid in (self.case.male['rid'], self.case.female['rid']):
            self.assert_clock_paused(rid)
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)
        for req in requirements:
            self.assertEqual(self.f.store.state.achievements['counters'][str(req['dwAchvReqId'])], 1)
        saved = self.f.path.read_bytes()
        self.retry.reload(new_session=True)
        self.assertEqual(self.f.path.read_bytes(), saved)
        for req in requirements:
            self.assertEqual(Conditions(self.f.store.state, self.host.role).value(req), 1)

    def test_clock_save_io_failure_rolls_back_and_retries_without_history(self):
        self.legacy_clock(self.case.male['rid'])
        self.fill_history(MAX_HISTORY)
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(purchase.legacy, 'atomic_replace', side_effect=OSError('clock write failure')), \
             patch.object(self.host.mall, '_restore') as restore:
            with self.assertRaisesRegex(OSError, 'clock write failure'):
                self.host.pets.initial()
        restore.assert_not_called()
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(list(self.f.path.parent.glob(self.f.path.name + '.*.tmp')), [])
        with patch.object(self.host.mall, '_restore', wraps=self.host.mall._restore) as restore:
            self.host.pets.initial()
        restore.assert_called_once_with()
        self.assert_clock_paused(self.case.male['rid'])
        self.assertEqual(self.host.state['history'], before.identity['history'])

    def test_clock_initial_rejects_stale_store_before_commit_or_sync(self):
        self.legacy_clock(self.case.male['rid'])
        stale = purchase.PurchaseStore(self.f.path, fixture.ACTOR, self.f.policies, wall_clock=self.f.clock)
        previous = deepcopy(stale.state)
        draft = deepcopy(self.f.store.state)
        draft.wallets['silver'] += 1
        self.f.store._commit(draft)
        saved = self.f.path.read_bytes()
        self.f.store = self.host.mall.store = stale
        with patch.object(stale, '_commit', side_effect=AssertionError('stale clock commit')), \
             patch.object(self.host.mall, '_restore') as restore:
            with self.assertRaisesRegex(purchase.PurchaseError, '其他会话更新'):
                self.host.pets.initial()
        restore.assert_not_called()
        self.assertEqual(stale.state, previous)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_unchanged_clock_initial_never_saves_even_at_full_history(self):
        self.fill_history(MAX_HISTORY)
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        self.f.clock.now += 600
        with patch.object(self.f.store, '_commit', side_effect=AssertionError('unchanged clock save')), \
             patch.object(self.host.mall, '_restore', side_effect=AssertionError('unchanged clock restore')):
            self.host.pets.initial()
            self.host.pets.initial()
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_live_release_cancels_pending_in_same_receipt_and_cold_replay_stays_failed(self):
        generation, previous = self.reserve(following=True)
        before = deepcopy(self.f.store.state)
        raw = self.release_raw()
        self.f.clock.now += 30
        packets = self.host.pets.handle_request(0x48db, raw)
        self.assertEqual(fixture.error(packets), 0)
        self.assertEqual(fixture.output_packets(packets), [])
        self.assertNotIn(str(self.case.male['rid']), self.host.pets.state['owned'])
        self.assertFalse(self.host.pets.state['following'])
        self.assert_cancelled(generation, previous, 'pet_management_delete_pet', raw)
        self.assertEqual(len(self.host.state['history']), len(before.identity['history']) + 1)
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)
        self.assertEqual(self.f.store.state.achievements, before.achievements)
        self.assert_rejected_readonly(self.original, self.original)
        self.retry.reload(new_session=True)
        self.assert_rejected_readonly(self.original, self.case.raw(28302))
        saved = self.f.path.read_bytes()
        self.host.pets.handle_request(0x48db, raw)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_dead_parent_burial_cancels_pending_without_breed_output(self):
        generation, previous = self.reserve()
        draft = deepcopy(self.f.store.state)
        row = draft.identity['activities']['pets']['owned'][str(self.case.male['rid'])]
        lifetime = int(fixture.pets.row(row['type_id'])['original']['iLifeTime'])
        row['birth_time'] = row['frozen_time'] - lifetime
        self.f.store._commit(draft)
        raw = self.release_raw()
        self.assertEqual(fixture.error(self.host.pets.handle_request(0x48db, raw)), 0)
        self.assert_cancelled(generation, previous, 'pet_management_delete_pet', raw)
        self.assertEqual(self.case.cages(), [])
        self.assertEqual(self.f.store.state.wallets['silver'], 5000)

    def test_cancelled_retry_rejects_stale_store_before_ticket_replay(self):
        generation, previous = self.reserve()
        self.orphan()
        self.host.pets.initial()
        self.assert_cancelled(generation, previous, 'pet_propagate_cancel')
        self.retry.external_commit()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(self.host, '_commit', side_effect=AssertionError('stale cancelled commit')), \
             patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('stale cancelled write')), \
             patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('stale cancelled draw')):
            for raw in (self.original, self.case.raw(28306)):
                packets = self.case.send(raw)
                self.assertEqual(packets, [propagation.wire.prop_reply(error=propagation.INVALID_ACTION)])
                self.assertIn('其他会话更新', self.f.events[-1][1]['reason'])
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_release_replay_rejects_stale_store_without_pet_bag(self):
        generation, previous = self.reserve(following=True)
        raw = self.release_raw()
        self.assertEqual(fixture.error(self.host.pets.handle_request(0x48db, raw)), 0)
        self.assert_cancelled(generation, previous, 'pet_management_delete_pet', raw)
        self.retry.external_commit()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(self.host, '_commit', side_effect=AssertionError('stale release commit')), \
             patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('stale release write')):
            packets = self.host.pets.handle_request(0x48db, raw)
        self.assertEqual(packets, [management_wire.delete_reply(
            self.case.male['rid'], error=management_wire.ERROR_INVALID_REQUEST)])
        self.assertIn('其他会话更新', self.f.events[-1][1]['reason'])
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_release_replay_read_failure_returns_existing_failure_response(self):
        self.reserve()
        raw = self.release_raw()
        self.assertEqual(fixture.error(self.host.pets.handle_request(0x48db, raw)), 0)
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(purchase, 'read_purchase_save', side_effect=OSError('release replay read failure')) as read, \
             patch.object(self.host, '_commit', side_effect=AssertionError('read failure release commit')):
            packets = self.host.pets.handle_request(0x48db, raw)
            read.assert_called_once_with(self.f.path)
        self.assertEqual(packets, [management_wire.delete_reply(
            self.case.male['rid'], error=management_wire.ERROR_INVALID_REQUEST)])
        self.assertEqual(self.f.events[-1][0], 'identity_pet_management_io_failure')
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_release_disk_failure_rolls_back_parent_follow_ticket_and_history(self):
        generation, previous = self.reserve(following=True)
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        raw = self.release_raw()
        with patch.object(purchase.legacy, 'atomic_replace', side_effect=OSError('release write failure')):
            packets = self.host.pets.handle_request(0x48db, raw)
        self.assertEqual(fixture.error(packets), management_wire.ERROR_INVALID_REQUEST)
        self.assertEqual(len(packets), 1)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(list(self.f.path.parent.glob(self.f.path.name + '.*.tmp')), [])
        self.assertEqual(fixture.error(self.host.pets.handle_request(0x48db, raw)), 0)
        self.assert_cancelled(generation, previous, 'pet_management_delete_pet', raw)

    def test_each_parent_blocks_another_partner_before_new_seed(self):
        generation, previous = self.reserve()
        male, female = self.add_pair('other')
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('occupied parent draw')):
            for raw in (self.case.raw(28302, female=female['rid']),
                        self.case.raw(28303, male=male['rid'])):
                packets = self.case.send(raw)
                self.assertEqual(fixture.error(packets), propagation.INVALID_ACTION)
                self.assertIn('reserved by pending', self.f.events[-1][1]['reason'])
        self.assertEqual(self.case.state()['tickets'], {generation: previous})
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.retry.complete_once(self.original, generation, previous)

    def test_initial_missing_parent_cancels_once_with_real_terminal_receipt(self):
        generation, previous = self.reserve()
        self.orphan()
        before = deepcopy(self.f.store.state)
        self.f.clock.now += 600
        self.retry.reload(initial=False)
        self.host.pets.initial()
        self.assert_cancelled(generation, previous, 'pet_propagate_cancel')
        self.assertEqual(len(self.host.state['history']), len(before.identity['history']) + 1)
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)
        self.assertEqual(self.f.store.state.achievements, before.achievements)
        saved = self.f.path.read_bytes()
        self.host.pets.initial()
        self.retry.reload(new_session=True)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assert_rejected_readonly(self.original)

    def test_initial_parent_count_change_cancels_and_prevents_clock_reroll(self):
        generation, previous = self.reserve()
        self.orphan(count_change=True)
        self.retry.reload()
        self.assert_cancelled(generation, previous, 'pet_propagate_cancel')
        self.assert_rejected_readonly(self.original)
        draft = deepcopy(self.f.store.state)
        row = draft.identity['activities']['pets']['owned'][str(self.case.male['rid'])]
        row['propagate_count'] = previous['parents'][0]['propagate_count']
        row['birth_time'] += 1
        self.f.store._commit(draft)
        self.assert_rejected_readonly(self.case.raw(28302))

    def test_initial_write_failure_keeps_invalid_pending_and_retry_cancels(self):
        generation, previous = self.reserve()
        self.orphan()
        self.retry.reload(initial=False)
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(purchase.legacy, 'atomic_replace', side_effect=OSError('cancel write failure')):
            with self.assertRaisesRegex(OSError, 'cancel write failure'):
                self.host.pets.initial()
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(list(self.f.path.parent.glob(self.f.path.name + '.*.tmp')), [])
        self.host.pets.initial()
        self.assert_cancelled(generation, previous, 'pet_propagate_cancel')

    def test_initial_ignores_clock_money_age_and_capability_changes(self):
        self.retry.follow()
        generation, previous = self.reserve()
        self.retry.cold_cleanup()
        draft = deepcopy(self.f.store.state)
        row = draft.identity['activities']['pets']['owned'][str(self.case.male['rid'])]
        lifetime = int(fixture.pets.row(row['type_id'])['original']['iLifeTime'])
        row['birth_time'] = row['frozen_time'] - lifetime * 60 // 100
        draft.wallets['silver'] = 0
        self.f.store._commit(draft)
        self.retry.reload()
        self.assertEqual(self.case.state()['tickets'], {generation: previous})
        draft = deepcopy(self.f.store.state)
        draft.wallets['bound_silver'] = self.host.catalog.reset_cost(
            draft.identity['core']['reset_times'])['money']
        self.f.store._commit(draft)
        raw = fixture.request(0xc29, bytes([7]), 28304)
        packets = self.host.handle_request(0xc29, raw)
        ack = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0xc2a)
        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.retry.reload()
        self.assertEqual(self.case.state()['tickets'], {generation: previous})

    def test_cancelled_validation_requires_time_receipt_and_empty_outputs(self):
        generation, previous = self.reserve()
        self.orphan()
        self.host.pets.initial()
        self.assert_cancelled(generation, previous, 'pet_propagate_cancel')
        for field, value in (('completed_at', 0), ('completed_at', previous['created_at'] - 1),
                             ('completion_receipt', ''), ('outputs', [dict(item_id=30101001, purity_value=700)])):
            with self.subTest(field=field, value=value):
                state = deepcopy(self.case.state())
                state['tickets'][generation][field] = value
                with self.assertRaises(ValueError):
                    propagation.validate_state(state, actor=fixture.ACTOR)

    def test_initial_batch_cancels_orphan_and_old_partner_ticket_in_one_receipt(self):
        generation, first = self.reserve()
        male, female = self.add_pair('legacy')
        state = deepcopy(self.case.state())
        raw = self.case.raw(28305, female=female['rid'])
        parents = propagation._parents(self.host.pets.state['owned'], self.case.male['rid'], female['rid'])
        other_key = propagation._generation(fixture.ACTOR, parents)
        other = deepcopy(first)
        other.update(parents=parents, token=self.host.tx.token('pet_propagate', raw))
        state['tickets'][other_key] = other
        self.host._commit('pet_propagate_ticket',
                          dict(generation=other_key, request_token=other['token']), raw,
                          self.host._plan(self.case.propagation._identity(state), response=[]))
        self.orphan(count_change=True)
        draft = deepcopy(self.f.store.state)
        pets = draft.identity['activities']['pets']
        del pets['owned'][str(self.case.female['rid'])]
        del pets['origins'][str(self.case.female['rid'])]
        self.f.store._commit(draft)
        before = deepcopy(self.f.store.state)
        self.retry.reload()
        a = self.assert_cancelled(generation, first, 'pet_propagate_cancel')
        b = self.assert_cancelled(other_key, other, 'pet_propagate_cancel')
        self.assertEqual(a['completion_receipt'], b['completion_receipt'])
        self.assertEqual(len(self.host.state['history']), len(before.identity['history']) + 1)
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)

    def test_last_reserved_slot_can_cancel_without_deleting_history(self):
        generation, previous = self.reserve()
        self.orphan()
        draft = deepcopy(self.f.store.state)
        for index in range(MAX_HISTORY - 1 - len(draft.identity['history'])):
            token = 'id_' + hashlib.sha256(f'cancel-last-slot-{index}'.encode()).hexdigest()
            draft.identity['history'][token] = dict(operation='pet_follow_tick',
                                                   command=dict(index=index), response=[])
        self.f.store._commit(draft)
        history = deepcopy(self.host.state['history'])
        self.assertEqual(remaining_receipt_capacity(self.host.state), 0)
        self.retry.reload()
        self.assert_cancelled(generation, previous, 'pet_propagate_cancel')
        self.assertEqual(len(self.host.state['history']), MAX_HISTORY)
        self.assertEqual({key: self.host.state['history'][key] for key in history}, history)


if __name__ == '__main__':
    unittest.main()
