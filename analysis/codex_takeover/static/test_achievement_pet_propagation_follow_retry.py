"""父母跟随时钟变化后的繁殖重试：真实事务、临时档及原子写盘失败。"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from identity_state import MAX_HISTORY, remaining_receipt_capacity
from native_identity_pets import NativePets
import native_identity_pet_propagation as propagation
import native_purchase_store as purchase
from static.identity import test_native_identity_pet_propagation as fixture


class PropagationFollowRetryTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.Production()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.f = self.case.f
        self.host = self.f.host
        self.original = self.case.raw(28100)

    def follow(self, skill=90011, flow=28101):
        raw = fixture.request(0x48db, b'\x04' + struct.pack(
            '>iQiiiQ', 1, self.case.male['rid'], 0, skill, 0, fixture.ACTOR), flow)
        self.assertEqual(fixture.error(self.host.pets.handle_request(0x48db, raw)), 0)

    def fail_write(self, raw, number):
        replace = purchase.legacy.atomic_replace
        calls = []

        def fail_selected(temp, path):
            self.assertEqual(Path(path), self.f.path)
            calls.append(path)
            if len(calls) == number:
                raise OSError('isolated propagation atomic replace failure')
            return replace(temp, path)

        with patch.object(purchase.legacy, 'atomic_replace', side_effect=fail_selected):
            packets = self.case.send(raw)
        self.assertEqual(len(calls), number)
        self.assertEqual(fixture.error(packets), fixture.SYS_BUSY)
        self.assertEqual(fixture.output_packets(packets), [])
        self.assertEqual(list(self.f.path.parent.glob(self.f.path.name + '.*.tmp')), [])
        return packets

    def reserve(self):
        before = deepcopy(self.f.store.state)
        self.fail_write(self.original, 2)
        generation, = self.case.state()['tickets']
        ticket = deepcopy(self.case.state()['tickets'][generation])
        self.assertEqual(ticket['status'], 'pending')
        self.assertEqual(ticket['token'], self.host.tx.token('pet_propagate', self.original))
        self.assertEqual(self.host.pets.state, before.identity['activities']['pets'])
        self.assertEqual(self.f.store.state.wallets, before.wallets)
        self.assertEqual(self.f.store.state.items, before.items)
        self.assertEqual(self.f.store.state.achievements, before.achievements)
        self.assertEqual(len(self.host.state['history']), len(before.identity['history']) + 1)
        self.assertEqual(purchase.PurchaseStore(
            self.f.path, fixture.ACTOR, self.f.policies, wall_clock=self.f.clock).state,
            self.f.store.state)
        return generation, ticket

    def reload(self, *, new_session=False, initial=True):
        cold = purchase.PurchaseStore(self.f.path, fixture.ACTOR, self.f.policies,
                                      wall_clock=self.f.clock)
        self.assertEqual(cold.state, self.f.store.state)
        self.f.store = self.host.mall.store = cold
        if new_session:
            self.host.tx.nonce += '-cold'
        self.case.rt = self.host.pets = NativePets(self.host)
        self.case.propagation = self.host.pets.propagation
        if initial:
            self.host.pets.initial()

    def cold_cleanup(self, *, new_session=False):
        pending = deepcopy(self.case.state())
        parents = propagation._parents(self.host.pets.state['owned'],
                                      self.case.male['rid'], self.case.female['rid'])
        self.f.clock.now += 600
        self.reload(new_session=new_session)
        self.assertFalse(self.host.pets.state['following'])
        self.assertEqual(self.case.state(), pending)
        self.assertNotEqual(parents, propagation._parents(
            self.host.pets.state['owned'], self.case.male['rid'], self.case.female['rid']))

    def complete_once(self, raw, generation, reserved):
        before = deepcopy(self.f.store.state)
        frozen = {str(row['rid']): row for row in reserved['parents']}
        expected = fixture.rules.quote_breed(
            frozen, self.case.male['rid'], self.case.female['rid'],
            now=reserved['created_at'], self_propagation=True, free_bag_slots=2,
            silver_balance=5000, token=reserved['token'], actor=fixture.ACTOR)
        packets = self.case.send(raw)
        self.assertEqual(fixture.error(packets), 0, self.f.events[-3:])
        self.assertEqual(len(fixture.output_packets(packets)), 1)
        self.assertEqual(set(self.case.state()['tickets']), {generation})
        done = self.case.state()['tickets'][generation]
        for field in ('actor', 'parents', 'token', 'created_at', 'policy',
                      'source_sha256', 'pet_source_sha256'):
            self.assertEqual(done[field], reserved[field], field)
        self.assertEqual(propagation._generation(fixture.ACTOR, done['parents']), generation)
        self.assertEqual(done['outputs'], expected['outputs'])
        self.assertEqual(done['status'], 'complete')
        self.assertEqual(done['completion_receipt'], self.host.tx.token('pet_propagate', raw))
        self.assertEqual(self.f.store.state.wallets['silver'], before.wallets['silver'] - 1000)
        self.assertEqual(self.f.store.state.wallets['bound_silver'], before.wallets['bound_silver'])
        self.assertEqual(len(self.case.cages()), len(expected['outputs']))
        for key, pet in before.identity['activities']['pets']['owned'].items():
            expected_pet = deepcopy(pet)
            if pet['rid'] in (self.case.male['rid'], self.case.female['rid']):
                expected_pet['propagate_count'] += 1
            self.assertEqual(self.host.pets.state['owned'][key], expected_pet)
        history = self.host.state['history']
        for operation in ('pet_propagate_ticket', 'pet_propagate'):
            self.assertEqual(sum(row['operation'] == operation for row in history.values()), 1)
        self.assertEqual(self.f.store.state.achievements['counters']['780'], 1)
        propagation.validate_state(self.case.state(), actor=fixture.ACTOR)
        saved = self.f.path.read_bytes()
        committed = deepcopy(self.f.store.state)
        replay = self.case.send(raw)
        self.assertEqual(fixture.error(replay), 0)
        self.assertEqual(fixture.output_packets(replay), [])
        for retry in (self.original, self.case.raw(28199)):
            self.assertEqual(fixture.output_packets(self.case.send(retry)), [])
        self.assertEqual(self.f.store.state, committed)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.reload(new_session=True, initial=False)
        replay = self.case.send(raw)
        self.assertEqual(fixture.error(replay), fixture.ERRORS['XYERR_PET_PROPAGATION_COUNT_LIMIT'])
        self.assertEqual(fixture.output_packets(replay), [])
        self.assertEqual(self.f.store.state, committed)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_cold_same_request_reuses_original_hash_snapshot_and_seed(self):
        self.follow()
        generation, ticket = self.reserve()
        self.cold_cleanup()
        self.complete_once(self.original, generation, ticket)

    def test_cold_new_flow_and_nonce_cannot_draw_second_ticket(self):
        self.follow()
        generation, ticket = self.reserve()
        self.cold_cleanup(new_session=True)
        retry = self.case.raw(28102)
        self.assertNotEqual(self.host.tx.token('pet_propagate', retry), ticket['token'])
        self.complete_once(retry, generation, ticket)

    def test_live_follow_close_same_request_reuses_pending(self):
        self.follow()
        generation, ticket = self.reserve()
        self.f.clock.now += 30
        self.follow(90041, 28103)
        self.complete_once(self.original, generation, ticket)

    def test_resume_changes_birth_anchor_without_reroll(self):
        generation, ticket = self.reserve()
        self.f.clock.now += 60
        self.follow()
        self.f.clock.now += 30
        self.follow(90041, 28103)
        self.assertNotEqual(self.host.pets.state['owned'][str(self.case.male['rid'])]['birth_time'],
                            ticket['parents'][0]['birth_time'])
        self.complete_once(self.case.raw(28102), generation, ticket)

    def test_zero_spare_poll_cancels_and_settles_original_ticket(self):
        draft = deepcopy(self.f.store.state)
        for index in range(MAX_HISTORY - 4 - len(draft.identity['history'])):
            token = 'id_' + hashlib.sha256(f'propagation-follow-retry-{index}'.encode()).hexdigest()
            draft.identity['history'][token] = dict(operation='pet_follow_tick',
                                                   command=dict(index=index), response=[])
        self.f.store._commit(draft)
        self.follow()
        generation, ticket = self.reserve()
        self.assertEqual(remaining_receipt_capacity(self.host.state), 0)
        vitality = deepcopy(self.host.pets.state['owned'][str(self.case.male['rid'])]['vitality'])
        self.f.clock.now += 60
        self.host.pets.poll_replies()
        self.assertFalse(self.host.pets.state['following'])
        self.assertEqual(self.host.pets.state['owned'][str(self.case.male['rid'])]['vitality'], vitality)
        self.complete_once(self.original, generation, ticket)
        self.assertEqual(len(self.host.state['history']), MAX_HISTORY)

    def test_ticket_write_failure_never_draws_and_cold_retry_is_atomic(self):
        self.follow()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('undurable draw')):
            self.fail_write(self.original, 1)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertIsNone(self.case.state())
        self.f.clock.now += 600
        self.reload(new_session=True)
        self.assertEqual(fixture.error(self.case.send(self.original)), 0)
        self.assertEqual(len(self.case.state()['tickets']), 1)
        self.assertEqual(self.f.store.state.wallets['silver'], 4000)

    def test_failed_retry_after_cleanup_preserves_seed_assets_and_disk(self):
        self.follow()
        generation, ticket = self.reserve()
        self.cold_cleanup()
        for raw in (self.original, self.case.raw(28102)):
            with self.subTest(flow=raw[8:16].hex()):
                before = deepcopy(self.f.store.state)
                saved = self.f.path.read_bytes()
                self.fail_write(raw, 1)
                self.assertEqual(self.f.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)
                self.assertEqual(self.case.state()['tickets'], {generation: ticket})
                self.reload(new_session=True)
        self.complete_once(self.case.raw(28104), generation, ticket)

    def test_current_age_is_requalified_even_when_pending_snapshot_was_eligible(self):
        self.follow()
        generation, ticket = self.reserve()
        self.cold_cleanup()
        draft = deepcopy(self.f.store.state)
        parent = draft.identity['activities']['pets']['owned'][str(self.case.male['rid'])]
        original = fixture.pets.row(parent['type_id'])['original']
        parent['birth_time'] = parent['frozen_time'] - int(original['iLifeTime']) * 60 // 100
        self.f.store._commit(draft)
        saved = self.f.path.read_bytes()
        with patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('ineligible draw')):
            packets = self.case.send(self.case.raw(28102))
        self.assertEqual(fixture.error(packets), fixture.ERRORS['XYERR_PET_PROPAGATION_ADULT'])
        self.assertEqual(self.case.state()['tickets'], {generation: ticket})
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_current_parent_count_limit_still_rejects_pending_retry(self):
        self.follow()
        generation, ticket = self.reserve()
        self.cold_cleanup()
        draft = deepcopy(self.f.store.state)
        draft.identity['activities']['pets']['owned'][str(self.case.female['rid'])]['propagate_count'] = 1
        self.f.store._commit(draft)
        saved = self.f.path.read_bytes()
        packets = self.case.send(self.original)
        self.assertEqual(fixture.error(packets), fixture.ERRORS['XYERR_PET_PROPAGATION_COUNT_LIMIT'])
        self.assertEqual(self.case.state()['tickets'], {generation: ticket})
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_nonclock_parent_change_after_reservation_still_rejects(self):
        commit = self.host._commit

        def change_after_reservation(operation, command, inner, plan):
            result = commit(operation, command, inner, plan)
            if operation == 'pet_propagate_ticket':
                draft = deepcopy(self.f.store.state)
                draft.identity['activities']['pets']['owned'][str(self.case.male['rid'])]['purity_value'] += 1
                self.f.store._commit(draft)
            return result

        with patch.object(self.host, '_commit', side_effect=change_after_reservation):
            with patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('changed parent draw')):
                packets = self.case.send(self.original)
        self.assertEqual(fixture.error(packets), propagation.INVALID_ACTION)
        self.assertIn('pet parent generation changed', self.f.events[-1][1]['reason'])
        ticket, = self.case.state()['tickets'].values()
        self.assertEqual(ticket['status'], 'pending')
        self.assertEqual(self.case.cages(), [])
        self.assertEqual(self.f.store.state.wallets['silver'], 5000)

    def test_multiple_legacy_pending_reject_even_if_current_hash_matches_one(self):
        self.follow()
        self.reserve()
        self.cold_cleanup()
        state = deepcopy(self.case.state())
        previous, = state['tickets'].values()
        duplicate = deepcopy(previous)
        duplicate['parents'] = propagation._parents(
            self.host.pets.state['owned'], self.case.male['rid'], self.case.female['rid'])
        duplicate['created_at'] = int(self.f.clock())
        raw = self.case.raw(28102)
        duplicate['token'] = self.host.tx.token('pet_propagate', raw)
        generation = propagation._generation(fixture.ACTOR, duplicate['parents'])
        self.assertNotIn(generation, state['tickets'])
        state['tickets'][generation] = duplicate
        self.host._commit('pet_propagate_ticket',
                          dict(generation=generation, request_token=duplicate['token']), raw,
                          self.host._plan(self.case.propagation._identity(state), response=[]))
        self.reload()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('ambiguous seed draw')):
            packets = self.case.send(raw)
        self.assertEqual(fixture.error(packets), propagation.INVALID_ACTION)
        self.assertIn('ambiguous pending pet propagation', self.f.events[-1][1]['reason'])
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def settle_by_other_request(self):
        self.follow()
        generation, reserved = self.reserve()
        self.f.clock.now += 30
        self.follow(90041, 28201)
        retry = self.case.raw(28202)
        packets = self.case.send(retry)
        self.assertEqual(fixture.error(packets), 0)
        self.assertEqual(len(fixture.output_packets(packets)), 1)
        self.assertEqual(set(self.case.state()['tickets']), {generation})
        done = self.case.state()['tickets'][generation]
        self.assertEqual(done['status'], 'complete')
        self.assertEqual(done['token'], reserved['token'])
        self.assertEqual(done['completion_receipt'], self.host.tx.token('pet_propagate', retry))
        self.assertNotIn(self.host.tx.token('pet_propagate', self.original),
                         self.host.state['history'])
        self.assertEqual(self.f.store.state.wallets['silver'], 4000)
        self.assertEqual(len(self.case.cages()), len(done['outputs']))
        return retry

    def external_commit(self):
        external = purchase.PurchaseStore(self.f.path, fixture.ACTOR, self.f.policies,
                                          wall_clock=self.f.clock)
        draft = deepcopy(external.state)
        draft.wallets['silver'] += 1
        external._commit(draft)
        self.assertNotEqual(external.persisted_sha256, self.f.store.persisted_sha256)
        return external

    def assert_successful_readonly_replays(self, *requests):
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        expected = [propagation.wire.prop_reply(),
                    propagation.wire.pet_bag(self.host.pets.state['owned'].values()),
                    *self.host.mall.snapshot_packets()]
        with patch.object(self.host, '_commit', side_effect=AssertionError('replay transaction')), \
             patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('replay write')):
            for raw in requests:
                packets = self.case.send(raw)
                self.assertEqual(fixture.error(packets), 0, self.f.events[-3:])
                self.assertEqual(fixture.output_packets(packets), [])
                self.assertEqual(packets, expected)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_completed_original_and_settlement_requests_both_replay_success(self):
        retry = self.settle_by_other_request()
        self.assert_successful_readonly_replays(self.original, retry, self.original, retry)
        self.reload(initial=False)
        self.assert_successful_readonly_replays(self.original, retry)

    def test_completed_original_and_settlement_replays_reject_stale_store(self):
        retry = self.settle_by_other_request()
        external = self.external_commit()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(self.host, '_commit', side_effect=AssertionError('stale replay commit')), \
             patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('stale replay write')), \
             patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('stale replay draw')), \
             patch.object(self.case.propagation, '_replay', side_effect=AssertionError('stale replay snapshot')):
            for raw in (self.original, retry):
                with self.subTest(has_settlement_receipt=raw == retry):
                    packets = self.case.send(raw)
                    self.assertEqual(packets, [propagation.wire.prop_reply(error=propagation.INVALID_ACTION)])
                    self.assertIn('其他会话更新', self.f.events[-1][1]['reason'])
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(purchase.PurchaseStore(
            self.f.path, fixture.ACTOR, self.f.policies, wall_clock=self.f.clock).state, external.state)

    def test_pending_stale_retry_rejects_before_draw_or_commit(self):
        generation, ticket = self.reserve()
        self.external_commit()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(self.host, '_commit', side_effect=AssertionError('stale pending commit')), \
             patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('stale pending write')), \
             patch.object(fixture.rules, 'quote_breed', side_effect=AssertionError('stale pending draw')):
            for raw in (self.original, self.case.raw(28205)):
                packets = self.case.send(raw)
                self.assertEqual(packets, [propagation.wire.prop_reply(error=propagation.INVALID_ACTION)])
                self.assertIn('其他会话更新', self.f.events[-1][1]['reason'])
        self.assertEqual(self.case.state()['tickets'], {generation: ticket})
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_completed_original_and_settlement_read_failure_returns_sys_busy(self):
        retry = self.settle_by_other_request()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(purchase, 'read_purchase_save', side_effect=OSError('replay save read failure')) as read, \
             patch.object(self.host, '_commit', side_effect=AssertionError('read failure commit')), \
             patch.object(self.case.propagation, '_replay', side_effect=AssertionError('read failure snapshot')):
            for raw in (self.original, retry):
                with self.subTest(has_settlement_receipt=raw == retry):
                    packets = self.case.send(raw)
                    self.assertEqual(packets, [propagation.wire.prop_reply(error=fixture.SYS_BUSY)])
                    self.assertEqual(self.f.events[-1][0], 'identity_pet_propagation_io_failure')
            self.assertEqual(read.call_count, 2)
            read.assert_called_with(self.f.path)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_completed_replay_does_not_swallow_nonbusiness_exception(self):
        retry = self.settle_by_other_request()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        with patch.object(purchase, 'read_purchase_save', side_effect=RuntimeError('unexpected replay reader failure')):
            for raw in (self.original, retry):
                with self.subTest(has_settlement_receipt=raw == retry):
                    with self.assertRaisesRegex(RuntimeError, 'unexpected replay reader failure'):
                        self.case.send(raw)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_completed_original_replays_current_snapshot_after_parent_release(self):
        from identity_pet_management_protocol import delete_body
        retry = self.settle_by_other_request()
        raw = fixture.request(0x48db, delete_body(self.case.male['rid']), 28203)
        packets = self.host.pets.handle_request(0x48db, raw)
        self.assertEqual(fixture.error(packets), 0)
        self.assertNotIn(str(self.case.male['rid']), self.host.pets.state['owned'])
        self.assert_successful_readonly_replays(self.original, retry, self.original)

    def test_completed_original_replays_after_parent_generation_and_age_change(self):
        retry = self.settle_by_other_request()
        draft = deepcopy(self.f.store.state)
        parent = draft.identity['activities']['pets']['owned'][str(self.case.male['rid'])]
        parent['propagate_count'] += 1
        parent['purity_value'] += 1
        lifetime = int(fixture.pets.row(parent['type_id'])['original']['iLifeTime'])
        parent['birth_time'] = parent['frozen_time'] - lifetime * 60 // 100
        self.f.store._commit(draft)
        self.assert_successful_readonly_replays(self.original, retry)

    def test_completed_original_replays_after_capability_and_money_lost(self):
        retry = self.settle_by_other_request()
        draft = deepcopy(self.f.store.state)
        draft.wallets['bound_silver'] = self.host.catalog.reset_cost(
            draft.identity['core']['reset_times'])['money']
        self.f.store._commit(draft)
        raw = fixture.request(0xc29, bytes([7]), 28204)
        packets = self.host.handle_request(0xc29, raw)
        ack = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0xc2a)
        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0, self.f.events[-3:])
        draft = deepcopy(self.f.store.state)
        draft.wallets['silver'] = 0
        self.f.store._commit(draft)
        with self.assertRaisesRegex(ValueError, 'XYERR_PET_PROPAGATION_LIMITED'):
            propagation.require_self_propagation(self.host.state['core'], self.host.catalog)
        self.assert_successful_readonly_replays(self.original, retry)

    def test_completed_original_still_requires_owner_and_loaded_scene(self):
        retry = self.settle_by_other_request()
        before = deepcopy(self.f.store.state)
        saved = self.f.path.read_bytes()
        foreign = self.original[:16] + (fixture.ACTOR + 1).to_bytes(8, 'big') + self.original[24:]
        self.assertEqual(self.case.send(foreign), [])
        self.f.c.scene_ready = False
        packets = self.case.send(self.original)
        self.assertEqual(fixture.error(packets), propagation.INVALID_ACTION)
        self.assertEqual(fixture.output_packets(packets), [])
        self.f.c.scene_ready = True
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assert_successful_readonly_replays(self.original, retry)


if __name__ == '__main__':
    unittest.main()
