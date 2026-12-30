"""音乐回执所有者及自然到期回归，仅使用临时档和固定 DEL 解析。"""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import identity_performance_protocol as wire
import native_purchase_store as purchase
from native_purchase_store import PurchaseStore
import static.test_achievement_music_receipt_capacity as capacity

fixture = capacity.fixture


class MusicOwnerRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        capacity.MusicReceiptCapacityTests.setUpClass()
        if fixture.buffs.__globals__['decode_remove'] is not capacity.decode_remove:
            raise AssertionError('音乐测试必须使用固定 DEL 解析器')

    def setUp(self):
        self.capacity = capacity.MusicReceiptCapacityTests()
        self.addCleanup(self.capacity.doCleanups)
        self.capacity.setUp()
        self.case = self.capacity.case

    def external_commit(self):
        case = self.case
        writer = PurchaseStore(case.path, fixture.ACTOR, case.policies, wall_clock=case.clock)
        draft = copy.deepcopy(writer.state)
        draft.wallets['silver'] = 1
        writer._commit(draft)
        self.assertNotEqual(writer.persisted_sha256, case.store.persisted_sha256)
        return writer

    def test_stale_successful_start_replay_rejects_without_stopping_active_score(self):
        case = self.case
        case.play()
        session = case.adapter.active
        producer = case.adapter.gain_producer
        before = copy.deepcopy(case.store.state)
        self.external_commit()
        saved = case.path.read_bytes()
        synced = copy.deepcopy(case.synced)
        with patch.object(case.store, '_commit', side_effect=AssertionError('stale replay commit')), \
             patch.object(case.adapter.gain_producer, 'cancel', side_effect=AssertionError('stale replay cancel')):
            packets = case.adapter.handle_request(0x4fa9, case.last)
        self.assertEqual(packets, [wire.play_result(fixture.ACTOR, 0, 0, -1)])
        self.assertIs(case.adapter.active, session)
        self.assertIs(case.adapter.gain_producer, producer)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertEqual(case.synced, synced)
        self.assertEqual(case.prof(), 0)
        self.assertIn('其他会话更新', case.events[-1][1]['reason'])

    def test_stale_completed_request_does_not_stop_newer_score(self):
        case = self.case
        self.capacity.complete_gain()
        completed_request = case.last
        case.install(1, 0)
        case.play()
        session = case.adapter.active
        before = copy.deepcopy(case.store.state)
        self.external_commit()
        saved = case.path.read_bytes()
        with patch.object(case.store, '_commit', side_effect=AssertionError('old score commit')), \
             patch.object(case.adapter.gain_producer, 'cancel', side_effect=AssertionError('new score cancelled')):
            packets = case.adapter.handle_request(0x4fa9, completed_request)
        self.assertEqual(packets, [wire.play_result(fixture.ACTOR, 0, 0, -1)])
        self.assertIs(case.adapter.active, session)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertIn('其他会话更新', case.events[-1][1]['reason'])

    def test_stale_completed_replay_never_returns_saved_music_or_renews_gain(self):
        case = self.case
        record = self.capacity.complete_gain()
        self.external_commit()
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        presented = copy.deepcopy(case.adapter._gain_presented)
        with patch.object(case.store, '_commit', side_effect=AssertionError('completed replay commit')), \
             patch.object(case.c, 'prepare_music_profile', side_effect=AssertionError('completed replay profile')):
            for _ in range(2):
                packets = case.adapter.handle_request(0x4fa9, case.last)
                self.assertEqual(packets, [wire.play_result(fixture.ACTOR, 0, 0, -1)])
                self.assertIn('其他会话更新', case.events[-1][1]['reason'])
        self.assertEqual(case.state()['completed'][record['start_receipt']], record)
        self.assertEqual(case.adapter._gain_presented, presented)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)

    def test_current_completed_replay_is_readonly_and_keeps_deadline(self):
        case = self.case
        record = self.capacity.complete_gain()
        case.clock.now += 20
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        expected = [*fixture.performance.owned_music(
            case.h.state['core'], case.h.state['activities']['music'])['packets'],
            wire.stop_sync(fixture.ACTOR, fixture.ACTOR), wire.group_remove(fixture.ACTOR)]
        with patch.object(case.store, '_commit', side_effect=AssertionError('current replay commit')), \
             patch.object(case.c, 'prepare_music_profile', side_effect=AssertionError('current replay profile')):
            self.assertEqual(case.adapter.handle_request(0x4fa9, case.last), expected)
            self.assertEqual(case.adapter.handle_request(0x4fa9, case.last), expected)
            self.assertEqual(case.adapter.poll_replies(), [])
        self.assertIsNone(case.adapter.active)
        self.assertEqual(case.prof(), 100)
        self.assertEqual(case.state()['completed'][record['start_receipt']], record)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)

    def test_receipt_read_io_failure_uses_existing_failure_without_stopping_score(self):
        case = self.case
        case.play()
        session = case.adapter.active
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        with patch.object(purchase, 'read_purchase_save', side_effect=OSError('music receipt read failure')) as read, \
             patch.object(case.adapter.gain_producer, 'cancel', side_effect=AssertionError('read failure cancelled score')):
            packets = case.adapter.handle_request(0x4fa9, case.last)
            read.assert_called_once_with(case.path)
        self.assertEqual(packets, [wire.play_result(fixture.ACTOR, 0, 0, -1)])
        self.assertEqual(case.events[-1][0], 'identity_music_io_failure')
        self.assertIs(case.adapter.active, session)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)

    def test_receipt_reader_nonbusiness_exception_is_not_swallowed(self):
        case = self.case
        case.play()
        session = case.adapter.active
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        with patch.object(purchase, 'read_purchase_save', side_effect=RuntimeError('unexpected music reader failure')):
            with self.assertRaisesRegex(RuntimeError, 'unexpected music reader failure'):
                case.adapter.handle_request(0x4fa9, case.last)
        self.assertIs(case.adapter.active, session)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)

    def test_expired_lease_is_settled_once_across_repeated_polls(self):
        case = self.case
        record = self.capacity.complete_gain()
        case.clock.now = record['expires_at_ms'] / 1000
        packets = case.adapter.poll_replies()
        self.assertEqual(fixture.buffs(packets), [])
        self.assertEqual(fixture.buffs(packets, 0x162), [
            dict(buff_id=record['buff_id'], instance=record['instance_id'])])
        expiry_rows = [row for row in case.h.state['history'].values()
                       if row['operation'] == 'music_gain_expire']
        self.assertEqual(len(expiry_rows), 1)
        self.assertEqual(case.state()['leases'], {})
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        with patch.object(case.store, '_commit', side_effect=AssertionError('repeat expiry commit')), \
             patch.object(case.c, 'prepare_music_profile', side_effect=AssertionError('repeat expiry profile')):
            self.assertEqual(case.adapter.poll_replies(), [])
            self.assertEqual(case.adapter.initial(), [])
        self.assertEqual(len([row for row in case.h.state['history'].values()
                              if row['operation'] == 'music_gain_expire']), 1)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)
        self.capacity.cold_load('music-owner-expired-cold')
        with patch.object(case.store, '_commit', side_effect=AssertionError('cold repeat expiry commit')), \
             patch.object(case.c, 'prepare_music_profile', side_effect=AssertionError('cold repeat expiry profile')):
            self.assertEqual(case.adapter.initial(), [])
            self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)

    def test_stale_expiry_rejects_then_current_owner_settles_exactly_once(self):
        case = self.case
        record = self.capacity.complete_gain()
        self.external_commit()
        case.clock.now = record['expires_at_ms'] / 1000
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        presented = copy.deepcopy(case.adapter._gain_presented)
        synced = copy.deepcopy(case.synced)
        with patch.object(case.store, '_commit', side_effect=AssertionError('stale expiry commit')), \
             patch.object(case.c, 'prepare_music_profile', side_effect=AssertionError('stale expiry profile')):
            self.assertEqual(case.adapter.poll_replies(), [])
            self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertEqual(case.adapter._gain_presented, presented)
        self.assertEqual(case.synced, synced)
        self.assertIn('其他会话更新', case.events[-1][1]['reason'])
        self.capacity.cold_load('music-owner-current-expiry')
        packets = case.adapter.initial()
        self.assertEqual(fixture.buffs(packets), [])
        self.assertEqual(fixture.buffs(packets, 0x162), [
            dict(buff_id=record['buff_id'], instance=record['instance_id'])])
        self.assertEqual(case.store.state.wallets['silver'], 1)
        self.assertEqual(case.prof(), 100)
        self.assertEqual(case.state()['completed'][record['start_receipt']], record)
        self.assertEqual(case.state()['leases'], {})
        self.assertEqual(sum(row['operation'] == 'music_complete'
                             for row in case.h.state['history'].values()), 1)
        self.assertEqual(sum(row['operation'] == 'music_gain_expire'
                             for row in case.h.state['history'].values()), 1)
        saved = case.path.read_bytes()
        with patch.object(case.store, '_commit', side_effect=AssertionError('settled expiry commit')):
            self.assertEqual(case.adapter.initial(), [])
            self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
