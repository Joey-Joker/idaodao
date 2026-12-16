"""成就被动同步和场景观察只使用当前临时存档的会话。"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import struct
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import achievement_protocol as wire
from achievement_catalog import event_requirements
from achievement_state import ensure
from native_achievements import Achievements, initial_packets
from native_purchase_store import PurchaseError, PurchaseStore


class AchievementSyncOwnerTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'role.json'
        self.store = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1000)
        draft = deepcopy(self.store.state)
        draft.wallets['silver'] = 300
        self.store._commit(draft)
        self.mall = SimpleNamespace(actor=73, store=self.store)
        self.context = SimpleNamespace(
            active=[None, None, self.mall], scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            role=dict(actor_id=73, career=5, level=150),
            travel=SimpleNamespace(location=dict(map_id=10011)), npcs=SimpleNamespace(scene='jiangnan'),
            profile={'_ratings': dict(gongli=0, zhanli=0), 'fight': [0] * 169},
            social=SimpleNamespace(achievement_family_context=lambda: (2, (False, False))),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})))
        self.emit = Mock()
        self.service = Achievements(self.context, self.emit)
        self.sample = dict(scene='jiangnan', actor=73, map_id=10011, region_id=0,
                           sampled_at_ms=1000000, game_hour=6.5, reached_areas=[])

    def external_update(self):
        owner = PurchaseStore(self.path, 73, {}, wall_clock=lambda: 1000)
        draft = deepcopy(owner.state)
        draft.wallets['silver'] = 0
        ensure(draft)['completed']['101'] = 1000
        owner._commit(draft)
        return owner

    def test_stale_regular_and_forced_sync_publish_nothing_and_preserve_cache(self):
        owner = self.external_update()
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        cache = deepcopy(vars(self.service))
        with patch.object(self.store, '_commit', side_effect=AssertionError('同步不得写盘')):
            for force in (False, True):
                with self.subTest(force=force):
                    self.assertEqual(self.service.sync(force=force), [])
                    for name in ('values', 'ready', 'last_state', 'last_profile', 'last_family_context',
                                 'last_time_values', 'time_context', 'next_sync'):
                        self.assertEqual(getattr(self.service, name), cache[name])
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)

    def test_stale_initial_family_context_stops_initial_publication_before_cache_update(self):
        owner = self.external_update()
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        self.service.values = {2: 7}
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            self.service.initial_family_context()
        self.assertEqual(self.service.values, {2: 7})
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)

    def test_stale_identity_root_stops_sampling_and_context_before_cache_mutation(self):
        from native_identity import Identity
        self.service.observe_context(self.sample)
        cached = deepcopy(self.service.time_context)
        owner = self.external_update()
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        self.context.achievements = self.service
        sampling = Mock(side_effect=AssertionError('旧会话不得环境采样'))
        identity = SimpleNamespace(mall=self.mall, c=self.context,
                                   atlas_context=SimpleNamespace(prime=sampling))
        with patch.object(self.service, 'observe_context', wraps=self.service.observe_context) as observe:
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                Identity.poll_replies(identity)
            sampling.assert_not_called()
            observe.assert_not_called()
        self.assertEqual(self.service.time_context, cached)
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)

    def test_current_initial_and_sync_publish_ready_state_once_without_writing(self):
        before = self.path.read_bytes(), deepcopy(self.store.state)
        family_level, union_status = self.service.initial_family_context()
        packets = initial_packets(self.store.state, self.context.role, family_level=family_level,
                                  family_union_status=union_status, now=1000,
                                  condition_values=self.service.values)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x1D6B)
        self.assertEqual(self.service.values[2], 300)
        self.assertEqual(self.service.values[252], 2)
        self.service.observe_context(self.sample)
        with patch.object(self.store, '_commit', side_effect=AssertionError('同步不得写盘')):
            packets = self.service.sync(force=True)
            self.assertIn(wire.build_requirement_value(342, 1), packets)
            ready = {rid for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x1D79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", packet, 12)[0]}I', packet, 16)}
            self.assertIn(1, ready)
            self.assertEqual(self.service.sync(force=True), [])
        self.assertEqual((self.path.read_bytes(), self.store.state), before)

    def test_cold_cultivation_initial_seeds_ready_before_first_poll(self):
        from native_cultivation import Cultivation

        cold = PurchaseStore(self.path, self.store.actor, self.store.policies, wall_clock=self.store.wall_clock)
        self.mall.store = cold
        cultivation = Cultivation(self.mall, self.context.role, 'ready-cold-login', self.emit, adapters={})
        self.context.cultivation = cultivation
        service = Achievements(self.context, self.emit)

        def initialize():
            family_level, union_status = service.initial_family_context()
            return cultivation.initial(gongli=0, zhanli=0, attributes=self.context.profile['fight'],
                                       family_level=family_level, family_union_status=union_status,
                                       condition_values=service.values, ready_conditions=service.ready)

        self.assertFalse(cultivation._condition_state_sent)
        self.assertEqual(service.sync(), [])

        login_packets = initialize()
        self.assertTrue(cultivation._condition_state_sent)
        self.assertEqual(int.from_bytes(login_packets[0][4:8], 'big'), 0x1D6B)
        initial_ready = [rid for packet in login_packets if int.from_bytes(packet[4:8], 'big') == 0x1D79
                         for rid, in struct.iter_unpack('>I', packet[16:])]
        self.assertIn(1, initial_ready)
        self.assertNotIn(342, initial_ready)
        self.assertEqual(initial_ready, sorted(service.ready))

        before = self.path.read_bytes(), deepcopy(cold.state)
        with (patch.object(cold, '_commit', side_effect=AssertionError('同步不得写盘')),
              patch('native_achievements.time.monotonic', return_value=1000)):
            self.assertEqual(service.sync(), [])
            self.assertIs(service.last_state, cold.state)
            service.observe_context(self.sample)
            packets = service.sync(force=True)
            self.assertIn(wire.build_requirement_value(342, 1), packets)
            self.assertEqual([packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x1D79],
                             [wire.build_requirement_refresh([342])])
            self.assertEqual(service.sync(force=True), [])

            selected_state = cold.state
            cultivation.begin_client_login()
            service.begin_client_login()
            self.assertFalse(cultivation._condition_state_sent)
            self.assertEqual(initialize(), login_packets)
            self.assertTrue(cultivation._condition_state_sent)
            self.assertIs(cold.state, selected_state)

            service.observe_context(self.sample)
            self.assertEqual(service.sync(), packets)
            self.assertEqual(service.sync(force=True), [])
        self.assertEqual((self.path.read_bytes(), cold.state), before)

    def test_current_context_commits_once_and_talk_rejects_stale_writes(self):
        sample = dict(self.sample, region_id=9)
        self.service.observe_context(sample)
        self.assertEqual(self.store.state.achievements['counters']['347'], 1)
        before = self.path.read_bytes(), deepcopy(self.store.state)
        with patch.object(self.store, '_commit', side_effect=AssertionError('观察重放不得写盘')):
            self.service.observe_context(sample)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)
        owner = self.external_update()
        before = self.path.read_bytes(), deepcopy(self.store.state), deepcopy(owner.state)
        with patch.object(self.store, '_commit', side_effect=AssertionError('旧会话不得写盘')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                self.service.observe_context(dict(self.sample, region_id=10))
            packets = self.service.observe_talk(dict(template_id=event_requirements()[29][0]['iAchvReqParam1']))
        self.assertEqual(len(packets), 1)
        self.assertEqual(self.emit.call_args.args[0], 'achievement_talk_save_failed')
        self.assertEqual((self.path.read_bytes(), self.store.state, owner.state), before)

    def test_passive_guards_preserve_oserror_and_unexpected_exception_contracts(self):
        before = self.path.read_bytes(), deepcopy(self.store.state)
        for error in (OSError('存档读取失败'), RuntimeError('内部错误')):
            with self.subTest(error=type(error).__name__):
                with patch.object(self.store, 'assert_current_save', side_effect=error):
                    for action in (self.service.initial_family_context,
                                   lambda: self.service.sync(force=True),
                                   lambda: self.service.observe_context(dict(self.sample, region_id=9))):
                        with self.assertRaises(type(error)) as caught:
                            action()
                        self.assertIs(caught.exception, error)
        with patch.object(self.store, '_commit', side_effect=OSError('写入失败')):
            with self.assertRaisesRegex(OSError, '写入失败'):
                self.service.observe_context(dict(self.sample, region_id=9))
            packets = self.service.observe_talk(dict(template_id=event_requirements()[29][0]['iAchvReqParam1']))
            self.assertEqual(len(packets), 1)
        self.assertEqual((self.path.read_bytes(), self.store.state), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
