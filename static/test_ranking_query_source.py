from pathlib import Path
import struct
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
import native_gongli_ranking as ranking
import native_ranking_queries as queries
import native_ranking_query_source as adapter
from emulate_empty_actor import CPU, OUTPUT
from test_ranking_queries import ACTOR, captured_requests, request
from tianbofu_state import initial as initial_tianbofu


class ObservedLock:
    def __init__(self, name, events):
        self.lock = threading.RLock()
        self.name, self.events, self.depth = name, events, 0

    def __enter__(self):
        self.lock.acquire()
        self.depth += 1
        self.events.append(('enter', self.name, self.depth))
        return self

    def __exit__(self, *exc):
        self.events.append(('exit', self.name, self.depth))
        self.depth -= 1
        self.lock.release()


class RankingQuerySourceTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.social_lock = ObservedLock('social', self.events)
        self.save_lock = ObservedLock('purchase', self.events)
        self.clock = Mock(return_value=123.9)
        store = SimpleNamespace(wall_clock=self.clock, state=SimpleNamespace(
            social={'flowers': {}}, sailing_investment={}))
        self.session = SimpleNamespace(
            role={'actor_id': ACTOR, 'career': 0},
            profile={'_ratings': {'gongli': 100, 'zhanli': 200}},
            active=[None, None, SimpleNamespace(store=store)],
            roles=SimpleNamespace(store=Path('offline_roles.json')),
            social=SimpleNamespace(lock=self.social_lock))
        self.items_type, self.profile_for = Mock(), Mock()
        for module in (ranking, adapter):
            patcher = patch.object(module, 'purchase_save_guard', self.save_lock)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(ranking, 'load_roles', return_value=[])
        self.saved_roles = patcher.start()
        self.addCleanup(patcher.stop)

    def handle(self, mid, body):
        return adapter.handle(mid, request(mid, body), self.session,
                              self.items_type, self.profile_for)

    def batch(self, pairs):
        body = struct.pack('>i', len(pairs))
        body += b''.join(struct.pack('>Ii', *pair) for pair in pairs)
        packet, = self.handle(queries.BATCH, body)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], len(pairs))
        return packet, tuple(struct.iter_unpack('>IiH', packet[16:]))

    def assert_native(self, packet):
        cpu = CPU(packet[8:])
        self.assertEqual(cpu.run(0x3C0C020), (0, len(packet) - 8))
        return cpu

    def test_runtime_routes_only_queries_and_requires_active_role(self):
        self.assertEqual(adapter.REQUESTS, frozenset((0x38B9, 0x38BD, 0x38BF)))
        self.assertIsNone(adapter.handle(0x38B5, b'', None, None, None))
        for field, value in (('role', None), ('active', [])):
            with self.subTest(field=field), patch.object(self.session, field, value):
                self.assertEqual(self.handle(queries.SUMMARY, bytes(4)), [])
        self.assertEqual(self.events, [])

    def test_current_self_rank_uses_real_shared_standings_and_prefix_only(self):
        peer = {'actor_id': ACTOR + 1, 'career': 0}
        foreign = {'actor_id': ACTOR + 2, 'career': 1}
        self.saved_roles.return_value = [peer, foreign]
        saved = {ACTOR: self.session.active[2].store.state,
                 ACTOR + 1: SimpleNamespace(gongli=101, zhanli=100),
                 ACTOR + 2: SimpleNamespace(gongli=999, zhanli=1)}
        with patch.object(ranking, '_role_data', side_effect=lambda s, r, *a:
                          (self.session.profile, saved[r['actor_id']])), \
                patch.object(ranking, 'active_selection', return_value=()), \
                patch.object(ranking, 'compose_profile', side_effect=lambda base, state, **kw:
                             {'_ratings': {'gongli': state.gongli, 'zhanli': state.zhanli}}):
            packet, rows = self.batch([(158, 1), (159, 1), (176, 1), (177, 1),
                                       (158, 2), (158, 1), (0xFFFFFFFF, 1)])
        self.assertEqual(rows, ((158, 1, 3), (159, 1, 1), (176, 1, 2), (177, 1, 0),
                                (158, 2, 0), (158, 1, 3), (0xFFFFFFFF, 1, 0)))
        self.assert_native(packet)

    def test_tower_and_flower_use_real_sources_with_different_entry_shapes(self):
        tower = initial_tianbofu()
        tower['modes'][0].update(cleared=10, cleared_at=10, best_time=25, best_round=10)
        tower['modes'][1].update(cleared=0)
        self.session.active[2].store.state.travel = {'tianbofu': tower}
        packet, rows = self.batch([(122, 1), (134, 1), (63, 1), (39, 1), (158, 1)])
        self.assertEqual(rows, ((122, 1, 1), (134, 1, 0), (63, 1, 0),
                                (39, 1, 0), (158, 1, 1)))
        self.assert_native(packet)

    def test_summary_has_no_settlement_versions_or_request_timestamp(self):
        with patch.object(ranking, 'handle', side_effect=AssertionError('不读取实时榜')):
            for boards in ((158, 63, 158), (-1, 0)):
                packet, = self.handle(queries.SUMMARY, struct.pack(
                    '>' + 'i' * (len(boards) + 1), len(boards), *boards))
                expected = struct.pack('>iI', 0, len(boards))
                expected += b''.join(struct.pack('>II', board & 0xFFFFFFFF, 0)
                                     for board in boards)
                self.assertEqual(packet[12:], expected)
                self.assert_native(packet)
        self.clock.assert_not_called()
        self.saved_roles.assert_not_called()

    def test_snapshot_effigy_does_not_substitute_live_top20(self):
        with patch.object(ranking, 'handle', side_effect=AssertionError('实时名次不是雕像')), \
                patch.object(ranking, '_standings', side_effect=AssertionError('不可造结算快照')):
            for ver_type in (2,):
                for board in (158, 63, 122):
                    with self.subTest(board=board, ver_type=ver_type):
                        packet, = self.handle(queries.PERIOD, struct.pack('>Ii', board, ver_type))
                        self.assertEqual(packet[12:], struct.pack('>Iiii', board, ver_type, 0, 0))
                        cpu = self.assert_native(packet)
                        self.assertEqual(cpu.read(OUTPUT + 12, 4), 0)
        self.clock.assert_not_called()
        self.saved_roles.assert_not_called()

    def test_runtime_effigy_uses_ranked_roles_in_order_and_limits_twenty(self):
        peers = [dict(actor_id=ACTOR + index, career=0) for index in range(1, 25)]
        ranked = [(role['actor_id'], 1000 - index) for index, role in enumerate(peers)]
        with patch.object(adapter, 'load_roles', return_value=peers), \
                patch.object(ranking, '_standings', return_value=ranked), \
                patch('native_ranking_appearance.encode_role',
                      side_effect=lambda session, role: struct.pack('>Q', role['actor_id'])) as encode:
            packet, = self.handle(queries.PERIOD, struct.pack('>Ii', 158, 1))
        self.assertEqual(struct.unpack_from('>Iii', packet, 12), (158, 1, 20))
        self.assertEqual(packet[24:-4], b''.join(struct.pack('>Q', actor)
                                               for actor, _score in ranked[:20]))
        self.assertEqual(struct.unpack_from('>i', packet, len(packet) - 4)[0], 123)
        self.assertEqual([call.args[1] for call in encode.call_args_list], peers[:20])

    def test_captured_35_board_summary_and_88_previous_ranks(self):
        for line, mid, inner in captured_requests():
            with self.subTest(line=line), patch.object(ranking, 'handle',
                    side_effect=AssertionError('捕获的上一期无快照，不读实时成绩')):
                inner = inner[:16] + struct.pack('>Q', ACTOR) + inner[24:]
                packet, = adapter.handle(mid, inner, self.session, self.items_type, self.profile_for)
                query = queries.decode_request(mid, inner, ACTOR)
                if mid == queries.SUMMARY:
                    self.assertEqual(len(packet), 20 + 8 * 35)
                    self.assertEqual(tuple(struct.iter_unpack('>II', packet[20:])),
                                     tuple((board, 0) for board in query))
                else:
                    self.assertEqual(len(packet), 16 + 10 * 88)
                    self.assertEqual(tuple(struct.iter_unpack('>IiH', packet[16:])),
                                     tuple((board, ver_type, 0) for board, ver_type in query))
                self.assert_native(packet)
        self.clock.assert_not_called()
        self.saved_roles.assert_not_called()

    def test_same_locks_cover_queries_source_and_serialization(self):
        original_queries = queries.handle
        original_ranking = ranking.handle
        original_batch = queries.build_batch
        def locked_queries(*args):
            self.assertEqual((self.social_lock.depth, self.save_lock.depth), (1, 1))
            return original_queries(*args)
        def locked_ranking(mid, inner, session, items_type, profile_for):
            self.assertEqual((self.social_lock.depth, self.save_lock.depth), (1, 1))
            self.assertEqual((mid, items_type, profile_for),
                             (ranking.SELF, self.items_type, self.profile_for))
            self.assertEqual(struct.unpack('>IIIIQIIi', inner),
                             (36, ranking.SELF, 0, 0, ACTOR, ranking.SELF, 158, 1))
            return original_ranking(mid, inner, session, items_type, profile_for)
        def locked_batch(items):
            result = original_batch(items)
            self.assertEqual((self.social_lock.depth, self.save_lock.depth), (1, 1))
            return result
        with patch.object(queries, 'handle', side_effect=locked_queries), \
                patch.object(ranking, 'handle', side_effect=locked_ranking), \
                patch.object(queries, 'build_batch', side_effect=locked_batch):
            self.batch([(158, 1)])
        self.assertEqual(self.events, [('enter', 'social', 1), ('enter', 'purchase', 1),
                                       ('enter', 'social', 2), ('enter', 'purchase', 2),
                                       ('exit', 'purchase', 2), ('exit', 'social', 2),
                                       ('exit', 'purchase', 1), ('exit', 'social', 1)])

    def test_bad_identity_and_malformed_requests_do_not_read_source(self):
        valid = request(queries.BATCH, struct.pack('>iIi', 1, 158, 1))
        bad_actor = valid[:16] + struct.pack('>Q', ACTOR + 1) + valid[24:]
        bad_selector = valid[:24] + struct.pack('>I', queries.PERIOD) + valid[28:]
        bad_length = request(queries.BATCH, struct.pack('>iIi', 2, 158, 1))
        with patch.object(adapter.RankingQuerySource, 'self_rank',
                          side_effect=AssertionError('请求校验前不能读源')):
            for packet in (b'', valid[:-1], bad_actor, bad_selector, bad_length):
                self.assertEqual(adapter.handle(queries.BATCH, packet, self.session,
                                                self.items_type, self.profile_for), [])
        self.clock.assert_not_called()
        self.saved_roles.assert_not_called()
        self.assertEqual((self.social_lock.depth, self.save_lock.depth), (0, 0))

    def test_current_source_failure_propagates_and_releases_both_locks(self):
        for result in (None, []):
            with self.subTest(result=result), patch.object(ranking, 'handle', return_value=result):
                with self.assertRaises((TypeError, ValueError)):
                    self.batch([(158, 1)])
            self.assertEqual((self.social_lock.depth, self.save_lock.depth), (0, 0))
        with patch.object(ranking, 'handle', side_effect=RuntimeError('真实数据损坏')):
            with self.assertRaisesRegex(RuntimeError, '真实数据损坏'):
                self.batch([(158, 1)])
        self.assertEqual((self.social_lock.depth, self.save_lock.depth), (0, 0))


if __name__ == '__main__':
    unittest.main()
