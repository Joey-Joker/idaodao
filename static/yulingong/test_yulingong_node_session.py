"""真实临时角色会话中的节点状态、训练和重登同步。"""
import copy
import json
import struct
import unittest
from unittest.mock import patch

from static.yulingong import test_yulingong_forge_session as forge_fixture
from native_purchase_store import VERSION
from yulingong_state import SAVE_VERSION


class YulingongNodeSessionTests(unittest.TestCase):
    def setUp(self):
        self.game = forge_fixture.YulingongForgeSessionTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()

    def assert_query_states(self, expected):
        wire = forge_fixture.wire
        game = self.game
        packets = game.c.handle_request(wire.QUERY,
            game.fixture.req(wire.QUERY, struct.pack('>i', 1)))
        packet, = [data for data in packets
                   if forge_fixture.session_fixture.all65_fixture.f.op(data) == wire.QUERY_REPLY]
        levels, = struct.unpack_from('>i', packet, 12)
        offset = 20 + 4 * levels
        self.assertEqual(struct.unpack_from('>3i', packet, offset), (1, 6, 4))
        offset += 12
        statuses = []
        for _ in range(4):
            status, _, quality, affix_count = struct.unpack_from('>4i', packet, offset)
            self.assertEqual((quality, affix_count), (0, 0))
            statuses.append(status)
            offset += 24 + 4 * affix_count
        self.assertEqual(tuple(statuses), expected)
    def test_training_clear_and_relogin_keep_query_state_in_sync(self):
        game = self.game
        self.assert_query_states((2, 1, 1, 1))
        request, runtime, context = game.final_hit_request(training=True)
        game.finish(request, runtime)
        self.assert_query_states((2, 1, 1, 1))
        game.quit_instance(context)

        request, runtime, context = game.final_hit_request()
        game.finish(request, runtime)
        self.assert_query_states((3, 2, 1, 1))
        saved = json.loads(runtime.store.path.read_bytes())
        self.assertEqual(saved['travel']['yulingong']['cleared_nodes'], [1])
        game.quit_instance(context)
        game.c, _ = game.fixture.relog(game.c)
        self.assert_query_states((3, 2, 1, 1))

        request, runtime, context = game.final_hit_request(node=2)
        game.finish(request, runtime)
        self.assert_query_states((3, 3, 2, 1))
        game.quit_instance(context)

    def test_legacy_progress_refresh_query_commit_survives_cold_relogin(self):
        game = self.game
        wire = forge_fixture.wire
        query_body = struct.pack('>i', 1)
        game.c.handle_request(wire.QUERY, game.fixture.req(wire.QUERY, query_body))
        store = game.c.active[2].store
        document = json.loads(store.path.read_text(encoding='utf-8'))
        progress = document['travel']['yulingong']
        cleared = list(progress['cleared_nodes'])
        from yulingong_catalog import resources
        expected_score = sum(int(node.get('FirstPassForgeScore', 0))
                             for node_id, node in resources()['node_catalog'].items()
                             if int(node_id) in set(cleared))
        now = int(game.fixture.wall_clock.now)
        progress['stamina'] = 57
        progress['stamina_at'] = now - 864
        document['version'] = SAVE_VERSION
        del progress['forge_total_score']
        del progress['local']
        store.path.write_text(json.dumps(document), encoding='utf-8')

        game.c, _ = game.fixture.relog(game.c)
        store = game.c.active[2].store
        migrated = store.state.travel['yulingong']
        self.assertEqual(migrated['cleared_nodes'], cleared)
        self.assertEqual(migrated['forge_total_score'], expected_score)

        def response_stamina(packet):
            route_level, = struct.unpack_from('>i', packet, 12)
            offset = 20 + 4 * route_level
            _, camps = struct.unpack_from('>2i', packet, offset)
            offset += 8
            for _ in range(camps):
                nodes, = struct.unpack_from('>i', packet, offset)
                offset += 4
                for _ in range(nodes):
                    affixes, = struct.unpack_from('>i', packet, offset + 12)
                    offset += 24 + 4 * affixes
                _, camp_imprints = struct.unpack_from('>2i', packet, offset)
                offset += 12 + 8 * camp_imprints + 3 * 8
            return struct.unpack_from('>4i', packet, offset + 4)[0]

        with patch.object(store, '_commit', wraps=store._commit) as commit:
            packets = game.c.handle_request(wire.QUERY,
                game.fixture.req(wire.QUERY, query_body))
            commit.assert_called_once()
        self.assertIn(wire.QUERY_REPLY,
                      [forge_fixture.session_fixture.all65_fixture.f.op(packet)
                       for packet in packets])
        reply, = [packet for packet in packets
                  if forge_fixture.session_fixture.all65_fixture.f.op(packet) == wire.QUERY_REPLY]
        self.assertEqual(response_stamina(reply), 58)
        expected = dict(migrated, stamina=58, stamina_at=now)
        from types import SimpleNamespace
        from native_yulingong import prepare_cycle
        from yulingong_catalog import master_node_ids
        from yulingong_plans import rating
        expected_travel = dict(yulingong=expected, pending=None, instance=None)
        prepare_cycle(SimpleNamespace(travel=expected_travel), 1, now=now, can_reset=True)
        cleared_nodes = set(expected['cleared_nodes'])
        completed_level = max((level for level in range(1, 12)
                               if cleared_nodes.intersection(master_node_ids(level))), default=0)
        expected_travel['yulingong']['local']['season']['observed'] = dict(
            highest_level=completed_level, highest_zhanli=rating(game.c.profile)['zhanli'])
        expected = expected_travel['yulingong']
        self.assertEqual(store.state.travel['yulingong'], expected)
        saved = json.loads(store.path.read_text(encoding='utf-8'))
        self.assertEqual(saved['version'], VERSION)
        self.assertEqual(saved['travel']['yulingong'], expected)

        game.c, _ = game.fixture.relog(game.c)
        store = game.c.active[2].store
        self.assertEqual(store.state.travel['yulingong'], expected)
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            packets = game.c.handle_request(wire.QUERY,
                game.fixture.req(wire.QUERY, query_body))
            commit.assert_not_called()
        self.assertIn(wire.QUERY_REPLY,
                      [forge_fixture.session_fixture.all65_fixture.f.op(packet)
                       for packet in packets])
        reply, = [packet for packet in packets
                  if forge_fixture.session_fixture.all65_fixture.f.op(packet) == wire.QUERY_REPLY]
        self.assertEqual(response_stamina(reply), 58)

    def test_invalid_or_unfunded_recon_preserves_state_then_query_still_works(self):
        game = self.game
        wire = forge_fixture.wire
        self.assert_query_states((2, 1, 1, 1))
        store = game.c.active[2].store
        before = copy.deepcopy(store.state)
        saved = store.path.read_bytes()
        cases = ((1, 0, 4), (1, -1, 0), (111, 0, 0),
                 (1, 2**31 - 1, 2**31 - 1))
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            for route, camp, node in cases:
                with self.subTest(route=route, camp=camp, node=node):
                    packets = game.c.handle_request(wire.RECON,
                        game.fixture.req(wire.RECON, struct.pack('>3i', route, camp, node)))
                    reply, = [data for data in packets
                              if forge_fixture.session_fixture.all65_fixture.f.op(data) == wire.RECON_REPLY]
                    self.assertEqual(struct.unpack('>III10i', reply),
                                     (52, wire.RECON_REPLY, wire.RECON_REPLY,
                                      route, camp, node, -1, 0, 0, 0, 0, 0, 0))
            with patch('yulingong_catalog.scene', return_value=None) as missing_scene:
                packets = game.c.handle_request(wire.RECON,
                    game.fixture.req(wire.RECON, struct.pack('>3i', 1, 0, 0)))
                missing_scene.assert_called_once_with(1, '43001')
            self.assertTrue(any('缺少场景'.encode('utf8') in packet for packet in packets))
            reply, = [data for data in packets
                      if forge_fixture.session_fixture.all65_fixture.f.op(data) == wire.RECON_REPLY]
            self.assertEqual(struct.unpack_from('>10i', reply, 12),
                             (1, 0, 0, -1, 0, 0, 0, 0, 0, 0))
            packets = game.c.handle_request(wire.RECON,
                game.fixture.req(wire.RECON, struct.pack('>3i', 1, 0, 0)))
            self.assertTrue(any('永久道具 19201'.encode('utf8') in packet for packet in packets))
            reply, = [data for data in packets
                      if forge_fixture.session_fixture.all65_fixture.f.op(data) == wire.RECON_REPLY]
            self.assertEqual(struct.unpack_from('>10i', reply, 12),
                             (1, 0, 0, -1, 0, 0, 0, 0, 0, 0))
            commit.assert_not_called()
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assert_query_states((2, 1, 1, 1))


if __name__ == '__main__':
    unittest.main()
