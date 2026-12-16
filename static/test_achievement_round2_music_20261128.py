"""音乐轮询归属：临时双 Store、真实租约及固定 DEL 解析。"""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import native_purchase_store as purchase
from native_purchase_store import PurchaseError, PurchaseStore
import static.test_achievement_music_receipt_capacity as capacity

fixture = capacity.fixture


class MusicPollingOwnerTests(unittest.TestCase):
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

    def make_stale(self):
        case = self.case
        writer = PurchaseStore(case.path, fixture.ACTOR, case.policies,
                               wall_clock=case.clock)
        draft = copy.deepcopy(writer.state)
        draft.wallets['silver'] = 1
        writer._commit(draft)
        self.assertNotEqual(writer.persisted_sha256, case.store.persisted_sha256)
        return writer

    def assert_root_rejects_before_music(self, entry):
        case = self.case
        case.h.music = case.adapter
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        presented = copy.deepcopy(case.adapter._gain_presented)
        synced = copy.deepcopy(case.synced)
        session = case.adapter.active
        producer = case.adapter.gain_producer
        started, completed = producer._active, producer._completed
        with (patch.object(case.adapter, 'initial') as initial,
              patch.object(case.adapter, 'poll_replies') as poll,
              patch.object(case.store, '_commit') as committed):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                getattr(case.h, entry)()
        initial.assert_not_called()
        poll.assert_not_called()
        committed.assert_not_called()
        self.assertIs(case.adapter.active, session)
        self.assertIs(producer._active, started)
        self.assertIs(producer._completed, completed)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertEqual(case.adapter._gain_presented, presented)
        self.assertEqual(case.synced, synced)

    def test_root_due_score_without_lease_rejects_before_adapter(self):
        self.case.play()
        self.make_stale()
        self.case.clock.now += 10
        self.assert_root_rejects_before_music('poll_replies')

    def test_root_revoked_context_rejects_before_adapter_or_throttle(self):
        self.case.play()
        self.make_stale()
        self.case.c.npcs.scene = 'revoked-old-scene'
        self.case.h._next_poll = self.case.clock.now + 100
        self.assert_root_rejects_before_music('poll_replies')

    def test_root_live_lease_and_due_score_reject_before_adapter(self):
        self.capacity.complete_gain()
        self.case.play()
        self.make_stale()
        self.case.clock.now += 10
        self.assert_root_rejects_before_music('initial')
        self.assert_root_rejects_before_music('poll_replies')

    def test_new_owner_replacement_survives_old_initial_and_expiry_poll(self):
        case = self.case
        old_record = self.capacity.complete_gain()
        old_adapter, old_store = case.adapter, case.store
        case.c = copy.copy(case.c)
        case.c.active = list(case.c.active)
        case.c.active[2] = copy.copy(case.c.active[2])
        case.c.npcs = copy.copy(case.c.npcs)
        case.c.role = copy.deepcopy(case.c.role)
        self.capacity.cold_load('round2-new-music-owner')
        case.flow += 100
        case.adapter.handle_request(0x4fa7, fixture.request(0x4fa7, b'\1', case.flow))
        case.adapter.initial()
        new_record = self.capacity.complete_gain()
        self.assertEqual(new_record['group_id'], old_record['group_id'])
        self.assertNotEqual(new_record['instance_id'], old_record['instance_id'])
        self.assertGreater(new_record['expires_at_ms'], old_record['expires_at_ms'])
        self.assertNotEqual(case.store.persisted_sha256, old_store.persisted_sha256)
        current = copy.deepcopy(case.store.state)
        stale = copy.deepcopy(old_store.state)
        saved = case.path.read_bytes()
        synced = copy.deepcopy(case.synced)
        with (patch.object(old_store, '_commit') as committed,
              patch.object(old_adapter.h.c, 'prepare_music_profile') as prepared):
            self.assertEqual(old_adapter.initial(), [])
            self.assertEqual(old_adapter.poll_replies(), [])
            old_adapter.close()
            self.assertEqual(old_adapter.initial(), [])
            case.clock.now = old_record['expires_at_ms'] / 1000
            self.assertEqual(old_adapter.initial(), [])
            self.assertEqual(old_adapter.poll_replies(), [])
        committed.assert_not_called()
        prepared.assert_not_called()
        self.assertEqual(old_store.state, stale)
        self.assertEqual(case.store.state, current)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertEqual(case.synced, synced)
        self.assertEqual(case.state()['leases'],
                         {str(new_record['group_id']): new_record['start_receipt']})
        case.clock.now = new_record['expires_at_ms'] / 1000
        packets = case.adapter.poll_replies()
        self.assertEqual(fixture.buffs(packets, 0x162), [
            dict(buff_id=new_record['buff_id'], instance=new_record['instance_id'])])
        self.assertEqual(case.state()['leases'], {})
        self.assertEqual(sum(row['operation'] == 'music_gain_expire'
                             for row in case.h.state['history'].values()), 1)
        saved = case.path.read_bytes()
        self.assertEqual(case.adapter.initial(), [])
        self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.path.read_bytes(), saved)

    def test_root_owner_read_errors_propagate_without_stopping_score(self):
        case = self.case
        case.play()
        case.h.music = case.adapter
        session = case.adapter.active
        saved = case.path.read_bytes()
        for entry in ('initial', 'poll_replies'):
            for error in (OSError('round2 music owner read failed'),
                          RuntimeError('round2 unexpected owner failure')):
                with self.subTest(entry=entry, error=type(error).__name__):
                    with (patch.object(purchase, 'read_purchase_save',
                                       side_effect=error) as read,
                          patch.object(case.adapter, entry) as adapter_entry):
                        with self.assertRaisesRegex(type(error), str(error)):
                            getattr(case.h, entry)()
                    read.assert_called_once_with(case.path)
                    adapter_entry.assert_not_called()
                    self.assertIs(case.adapter.active, session)
                    self.assertEqual(case.path.read_bytes(), saved)

    def test_direct_completion_io_failure_preserves_receipt_and_deadline_on_retry(self):
        case = self.case
        case.play()
        session = case.adapter.active
        case.clock.now += 10
        before = copy.deepcopy(case.store.state)
        saved = case.path.read_bytes()
        with patch.object(case.store, '_commit', side_effect=OSError('round2 completion disk failure')):
            self.assertEqual(case.adapter.poll_replies(), [])
        proof = case.adapter.gain_producer._completed
        self.assertIsNotNone(proof)
        self.assertIs(case.adapter.active, session)
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertEqual(case.synced, [])
        case.clock.now += 5
        packets = case.adapter.poll_replies()
        added, = fixture.buffs(packets)
        self.assertEqual(added['remaining_ms'], 595000)
        self.assertEqual(case.prof(), 100)
        record = case.state()['completed'][session['id']]
        self.assertEqual(record['completed_at_ms'], proof.completed_at_ms)
        self.assertEqual(record['completion_receipt'], proof.completion_receipt)
        self.assertEqual(sum(row['operation'] == 'music_complete'
                             for row in case.h.state['history'].values()), 1)
        saved = case.path.read_bytes()
        self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.path.read_bytes(), saved)

    def test_expiry_disk_failure_preserves_presentation_and_settles_once(self):
        case = self.case
        record = self.capacity.complete_gain()
        case.clock.now = record['expires_at_ms'] / 1000
        before = copy.deepcopy(case.store.state)
        presented = copy.deepcopy(case.adapter._gain_presented)
        synced = copy.deepcopy(case.synced)
        saved = case.path.read_bytes()
        with patch.object(purchase, '_replace_purchase_bytes',
                          side_effect=OSError('round2 expiry disk failure')):
            self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertEqual(case.adapter._gain_presented, presented)
        self.assertEqual(case.synced, synced)
        packets = case.adapter.poll_replies()
        self.assertEqual(fixture.buffs(packets, 0x162), [
            dict(buff_id=record['buff_id'], instance=record['instance_id'])])
        self.assertEqual(case.state()['leases'], {})
        self.assertEqual(sum(row['operation'] == 'music_gain_expire'
                             for row in case.h.state['history'].values()), 1)
        saved = case.path.read_bytes()
        self.assertEqual(case.adapter.initial(), [])
        self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
