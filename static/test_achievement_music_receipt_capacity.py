"""音乐回执容量契约：真实演奏产生的每个 lease 都必须保留到期结算容量。

重登和换图只重新呈现剩余效果，不写回执、不刷新期限或重写相同 profile。
只使用 GainTests 的真实适配器及临时角色档，不修改生产或裁剪历史。
"""
import copy
import hashlib
from pathlib import Path
import runpy
import struct
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from identity_state import MAX_HISTORY, remaining_receipt_capacity
import identity_music as rules
from native_identity import Identity
from native_identity_music import Music, GAIN_DURATION_MS
from native_purchase_store import PurchaseStore

def decode_remove(packet):
    size, mid, tag, target, count = struct.unpack_from('>IIIQi', packet)
    if size != len(packet) or mid != tag or mid != 0x162 or len(packet) != 24 + count * 8:
        raise ValueError('DEL packet envelope')
    records = []
    for offset in range(24, len(packet), 8):
        instance, buff_id = struct.unpack_from('>II', packet, offset)
        records.append(dict(buff_id=buff_id, instance=instance))
    return dict(target=target, count=count, records=records)


# 原夹具的 DEL oracle 会加载客户端二进制；容量测试只解析固定回包。
# run_path 隔离夹具命名空间，临时替换只作用于测试解码，不改变生产依赖。
oracle = ModuleType('static.protocol.buff_codec_oracle')
oracle.decode_remove = decode_remove
with patch.dict(sys.modules, {'static.protocol.buff_codec_oracle': oracle}):
    fixture = SimpleNamespace(**runpy.run_path(str(
        Path(__file__).resolve().parent / 'identity/test_native_identity_music_gain.py')))


class MusicReceiptCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.GainTests.setUpClass()

    def setUp(self):
        self.case = fixture.GainTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.h._ensure()

    def complete_gain(self):
        self.case.play()
        packets = self.case.finish()
        added, = fixture.buffs(packets)
        state = self.case.state()
        record = state['completed'][state['leases'][str(added['buff_id'])]]
        self.assertEqual(added['remaining_ms'], GAIN_DURATION_MS)
        self.assertEqual(record['completion_receipt'],
                         self.case.h.tx.token('music_complete', self.case.last))
        self.assertEqual(self.case.h.state['history'][record['start_receipt']]['operation'],
                         'music_start')
        self.assertEqual(self.case.h.state['history'][record['completion_receipt']]['operation'],
                         'music_complete')
        return copy.deepcopy(record)

    def seed_history(self, count):
        draft = copy.deepcopy(self.case.store.state)
        history = draft.identity['history']
        for index in range(count - len(history)):
            token = 'id_' + hashlib.sha256(f'music-capacity-{index}'.encode()).hexdigest()
            self.assertNotIn(token, history)
            history[token] = dict(operation='music_capacity_fixture',
                                  command=dict(index=index), response=[])
        self.assertEqual(len(history), count)
        self.case.store._commit(draft)
        return copy.deepcopy(history)

    def cold_load(self, scene):
        case = self.case
        cold = PurchaseStore(case.path, fixture.ACTOR, case.policies, wall_clock=case.clock)
        case.store = cold
        case.c.active[2].store = cold
        case.c.npcs.scene = scene
        case.c.session_nonce = 'music-capacity-' + scene
        case.h = Identity(case.c, lambda event, **kw: case.events.append((event, kw)),
                          clock=case.clock)
        case.adapter = Music(case.h, monotonic=case.clock)

    def assert_expired(self, packets, previous, records):
        case = self.case
        self.assertEqual(fixture.buffs(packets), [])
        self.assertCountEqual(fixture.buffs(packets, 0x162),
                              [dict(buff_id=row['buff_id'], instance=row['instance_id'])
                               for row in records])
        self.assertEqual(case.state()['leases'], {})
        history = case.h.state['history']
        self.assertEqual(len(history), MAX_HISTORY)
        self.assertEqual({key: history[key] for key in previous}, previous)
        added, = history.keys() - previous.keys()
        self.assertEqual(history[added]['operation'], 'music_gain_expire')
        for record in records:
            self.assertEqual(case.state()['completed'][record['start_receipt']], record)
        self.assertEqual(case.store.state.powers[0][0], 123)
        self.assertEqual(case.store.state.powers[1][0], 17)
        saved = case.path.read_bytes()
        self.assertEqual(case.adapter.poll_replies(), [])
        self.assertEqual(case.path.read_bytes(), saved)

    def test_4095_live_lease_expires_at_deadline_and_cold_replay_is_idle(self):
        record = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 1)
        self.assertEqual(remaining_receipt_capacity(self.case.h.state), 0)
        self.case.clock.now = record['expires_at_ms'] / 1000 - .001
        saved = self.case.path.read_bytes()
        self.assertEqual(self.case.adapter.poll_replies(), [])
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.case.clock.now = record['expires_at_ms'] / 1000
        self.assert_expired(self.case.adapter.poll_replies(), previous, [record])
        settled = copy.deepcopy(self.case.store.state)
        saved = self.case.path.read_bytes()
        self.cold_load('settled-cold-login')
        self.assertEqual(self.case.store.state, settled)
        self.assertEqual(self.case.adapter.initial(), [])
        self.assertEqual(self.case.adapter.poll_replies(), [])
        self.assertEqual(self.case.path.read_bytes(), saved)

    def test_three_scene_transfers_only_present_remaining_gain_without_writes(self):
        record = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 1)
        before = copy.deepcopy(self.case.store.state)
        saved = self.case.path.read_bytes()
        for index in range(1, 4):
            with self.subTest(scene=index):
                self.assertEqual(self.case.adapter.close(), [])
                self.case.clock.now += 100
                self.case.c.npcs.scene = f'transfer-{index}'
                with patch.object(self.case.store, '_commit',
                                  side_effect=AssertionError('纯呈现不能写角色档')), \
                     patch.object(self.case.c, 'prepare_music_profile',
                                  side_effect=AssertionError('纯呈现不能重算相同 profile')), \
                     patch.object(self.case.c, 'sync_shenbing_profile',
                                  side_effect=AssertionError('纯呈现不能同步相同 profile')):
                    packets = self.case.adapter.initial()
                    self.assertEqual(self.case.adapter.initial(), [])
                added, = fixture.buffs(packets)
                self.assertEqual(added, dict(buff_id=record['buff_id'], source=fixture.ACTOR,
                                             instance=record['instance_id'],
                                             remaining_ms=GAIN_DURATION_MS - index * 100000))
                self.assertEqual(self.case.store.state, before)
                self.assertEqual(self.case.path.read_bytes(), saved)
                self.assertEqual(len(self.case.h.state['history']), MAX_HISTORY - 1)
        self.case.clock.now = record['expires_at_ms'] / 1000 + 1
        self.assert_expired(self.case.adapter.poll_replies(), previous, [record])

    def test_cold_login_preserves_deadline_and_offline_expiry_uses_reserved_slot(self):
        record = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 1)
        saved = self.case.path.read_bytes()
        self.assertEqual(self.case.adapter.close(), [])
        self.case.clock.now += 300
        self.cold_load('half-ttl-login')
        packets = self.case.adapter.initial()
        added, = fixture.buffs(packets)
        self.assertEqual(added['remaining_ms'], 300000)
        self.assertEqual(added['instance'], record['instance_id'])
        self.assertEqual(self.case.state()['completed'][record['start_receipt']], record)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertEqual(self.case.adapter.close(), [])
        self.case.clock.now += 301
        self.cold_load('expired-offline-login')
        self.assert_expired(self.case.adapter.initial(), previous, [record])

    def test_two_real_leases_each_reserve_one_slot_and_expire_separately(self):
        first = self.complete_gain()
        self.case.install(1, 0)
        second = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 2)
        self.assertEqual(len(self.case.state()['leases']), 2)
        self.assertEqual(remaining_receipt_capacity(self.case.h.state), 0)
        self.case.clock.now = first['expires_at_ms'] / 1000
        packets = self.case.adapter.poll_replies()
        self.assertEqual(fixture.buffs(packets), [])
        self.assertEqual(fixture.buffs(packets, 0x162),
                         [dict(buff_id=first['buff_id'], instance=first['instance_id'])])
        self.assertEqual(self.case.state()['leases'],
                         {str(second['group_id']): second['start_receipt']})
        history = self.case.h.state['history']
        self.assertEqual(len(history), MAX_HISTORY - 1)
        self.assertEqual({key: history[key] for key in previous}, previous)
        added, = history.keys() - previous.keys()
        self.assertEqual(history[added]['operation'], 'music_gain_expire')
        self.assertEqual(remaining_receipt_capacity(self.case.h.state), 0)
        previous = copy.deepcopy(history)
        self.case.clock.now = second['expires_at_ms'] / 1000
        self.assert_expired(self.case.adapter.poll_replies(), previous, [second])
        self.assertEqual(self.case.state()['completed'][first['start_receipt']], first)

    def test_live_lease_reserved_expiry_slot_cannot_be_taken_by_new_play(self):
        record = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 1)
        before = copy.deepcopy(self.case.store.state)
        saved = self.case.path.read_bytes()
        masks = rules.prelude_masks(fixture.performance.original_song(self.case.song))
        raw = fixture.request(0x4fa9, b'\0' + bytes((len(masks),)) + masks
                              + bytes(16 - len(masks)), 29001)
        packets = self.case.adapter.handle_request(0x4fa9, raw)
        self.assertIsNone(self.case.adapter.active)
        self.assertEqual(fixture.buffs(packets), [])
        self.assertEqual(self.case.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertTrue(any(event == 'identity_music_rejected'
                            and 'pending settlements reserved' in details['reason']
                            for event, details in self.case.events))
        self.case.clock.now = record['expires_at_ms'] / 1000 + 1
        self.assert_expired(self.case.adapter.poll_replies(), previous, [record])

    def test_expiry_profile_failure_is_atomic_and_retry_still_fits(self):
        record = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 1)
        before = copy.deepcopy(self.case.store.state)
        presented = copy.deepcopy(self.case.adapter._gain_presented)
        synced = copy.deepcopy(self.case.synced)
        saved = self.case.path.read_bytes()
        self.case.clock.now = record['expires_at_ms'] / 1000 + 1
        with patch.object(self.case.c, 'prepare_music_profile',
                          side_effect=ValueError('容量边界到期 profile 失败')) as prepare:
            self.assertEqual(self.case.adapter.poll_replies(), [])
        prepare.assert_called_once()
        self.assertEqual(self.case.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertEqual(self.case.adapter._gain_presented, presented)
        self.assertEqual(self.case.synced, synced)
        self.assert_expired(self.case.adapter.poll_replies(), previous, [record])

    def test_expiry_disk_failure_is_atomic_and_retry_still_fits(self):
        record = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 1)
        before = copy.deepcopy(self.case.store.state)
        presented = copy.deepcopy(self.case.adapter._gain_presented)
        synced = copy.deepcopy(self.case.synced)
        saved = self.case.path.read_bytes()
        digest = self.case.store.persisted_sha256
        self.case.clock.now = record['expires_at_ms'] / 1000 + 1
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('容量边界到期写盘失败')) as replace:
            self.assertEqual(self.case.adapter.poll_replies(), [])
        replace.assert_called_once()
        self.assertEqual(self.case.store.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertEqual(self.case.store.persisted_sha256, digest)
        self.assertEqual(self.case.adapter._gain_presented, presented)
        self.assertEqual(self.case.synced, synced)
        self.assert_expired(self.case.adapter.poll_replies(), previous, [record])

    def test_two_stores_reject_stale_presentation_and_expiry_without_clobbering(self):
        record = self.complete_gain()
        previous = self.seed_history(MAX_HISTORY - 1)
        stale = self.case.store
        before = copy.deepcopy(stale.state)
        writer = PurchaseStore(self.case.path, fixture.ACTOR, self.case.policies,
                               wall_clock=self.case.clock)
        draft = copy.deepcopy(writer.state)
        draft.wallets['silver'] = 1
        writer._commit(draft)
        saved = self.case.path.read_bytes()
        synced = copy.deepcopy(self.case.synced)
        self.assertEqual(self.case.adapter.close(), [])
        self.case.c.npcs.scene = 'stale-login'
        with patch.object(stale, '_commit', wraps=stale._commit) as commit, \
             patch.object(stale, 'assert_current_save', wraps=stale.assert_current_save) as check:
            self.assertEqual(self.case.adapter.initial(), [])
        check.assert_called_once()
        commit.assert_not_called()
        self.assertEqual(self.case.adapter._gain_presented, {})
        self.assertEqual(stale.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertTrue(any(event == 'identity_music_gain_initial_failure'
                            and '其他会话更新' in details['reason']
                            for event, details in self.case.events))
        self.case.clock.now = record['expires_at_ms'] / 1000 + 1
        self.assertEqual(self.case.adapter.poll_replies(), [])
        self.assertEqual(stale.state, before)
        self.assertEqual(self.case.path.read_bytes(), saved)
        self.assertEqual(self.case.adapter._gain_presented, {})
        self.assertEqual(self.case.synced, synced)
        self.assertTrue(any(event == 'identity_music_gain_reconcile_failure'
                            and '其他会话更新' in details['reason']
                            for event, details in self.case.events))
        self.cold_load('current-login')
        self.assertEqual(self.case.store.state.wallets['silver'], draft.wallets['silver'])
        self.assert_expired(self.case.adapter.initial(), previous, [record])
        self.assertEqual(self.case.store.state.wallets['silver'], draft.wallets['silver'])


if __name__ == '__main__':
    unittest.main()
