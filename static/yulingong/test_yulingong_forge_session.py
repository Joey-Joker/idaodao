"""首次通关锻造积分：真实临时 Coordinator 与角色存档会话。"""
from pathlib import Path
import copy
import json
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / 'static' / 'yulingong'))

import native_purchase_store as purchase_store
import test_yulingong_session as session_fixture
import yulingong_protocol as wire
from build_scene_probe import decode_scene
from native_dungeon_runtime import actor_id
from native_yulingong import battle_rows, prepare_death
from test_dungeon_runtime import request as cast_request
from yulingong_catalog import resources


class YulingongForgeSessionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = session_fixture.YulingongSessionTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.c = self.fixture.c
        self.flow = 200

    def query_forge_data(self):
        packets = self.c.handle_request(wire.QUERY, self.fixture.req(wire.QUERY, struct.pack('>i', 1)))
        packet, = [packet for packet in packets if session_fixture.all65_fixture.f.op(packet) == wire.QUERY_REPLY]
        self.assertEqual(struct.unpack_from('>III', packet), (len(packet), wire.QUERY_REPLY, wire.QUERY_REPLY))
        count, _ = struct.unpack_from('>2i', packet, 12)
        offset = 20 + 4 * count
        route, camps = struct.unpack_from('>2i', packet, offset)
        self.assertEqual((route, camps), (1, 6))
        offset += 8
        # camp 无独立坐标；节点后是两项印记计数、选中值与固定三候选。
        for camp in range(camps):
            nodes, = struct.unpack_from('>i', packet, offset)
            self.assertEqual(nodes, (4, 4, 4, 4, 4, 5)[camp])
            offset += 4
            for _ in range(nodes):
                _, _, _, affix_count = struct.unpack_from('>4i', packet, offset)
                self.assertTrue(0 <= affix_count <= 40)
                offset += 4 * 4 + 4 * affix_count + 2 * 4
            imprint_num, camp_imprints = struct.unpack_from('>2i', packet, offset)
            self.assertEqual((imprint_num, camp_imprints), (0, 0))
            offset += 8 + 8 * camp_imprints
            offset += 4 + 3 * 8
        imprint_count, = struct.unpack_from('>i', packet, offset)
        offset += 4 + 2 * 4 * imprint_count + 4 * 4
        return packet[offset:]

    def assert_score(self, score):
        data = self.query_forge_data()
        level = max(int(level) for level, row in resources()['forge_levels'].items()
                    if int(row['iNeedScoreToUpGrade']) <= score)
        self.assertEqual(struct.unpack_from('>2i', data), (level, score))
        if score == 0:
            self.assertEqual(level, 1)
        store = self.c.active[2].store
        self.assertEqual(store.state.travel['yulingong']['forge_total_score'], score)
        document = json.loads(store.path.read_bytes())
        self.assertEqual(document['travel']['yulingong']['forge_total_score'], score)
        self.assertEqual(document['version'], purchase_store.VERSION)
        return data

    def assert_forge_notice(self, packets, score):
        notice, = [packet for packet in packets if session_fixture.all65_fixture.f.op(packet) == 0x43E3]
        self.assertEqual(struct.unpack_from('>III', notice), (len(notice), 0x43E3, 0x43E3))
        self.assertEqual(notice[12:], self.assert_score(score))

    def final_hit_request(self, *, training=False, node=1, legacy=False):
        if not self.c.scene_ready:
            self.fixture.load(self.c, self.c.travel.location['map_id'])
        raw = self.fixture.req(wire.CHALLENGE, struct.pack('>4iB', 1, 0, node - 1, 0, int(training)))
        packets = self.c.handle_request(wire.CHALLENGE, raw)
        reply, = [packet for packet in packets if session_fixture.all65_fixture.f.op(packet) == wire.CHALLENGE_REPLY]
        self.assertEqual(struct.unpack_from('>4iQ', reply, 12), (1, 0, node - 1, 0, self.fixture.actor))
        scene = decode_scene(next(packet for packet in packets if session_fixture.all65_fixture.f.op(packet) == 0x3FD))
        context = self.c.active[2].store.state.travel['instance']
        self.assertEqual((scene['map_id'], scene['instance']), (context['map_id'], context['id']))
        self.fixture.load(self.c, context['map_id'])
        runtime = self.c._dungeon_runtime()
        if legacy:
            proposed = copy.deepcopy(runtime.store.state)
            del proposed.travel['instance']['yulingong']['fire']
            runtime.store._commit(proposed)
        context = runtime.context
        rows = battle_rows(context)
        row = rows[-1]
        target = actor_id(context['id'], row['boss_id'])
        proposed = copy.deepcopy(runtime.store.state)
        for other in rows[:-1]:
            prepare_death(proposed, rows, actor_id(context['id'], other['boss_id']),
                          now=int(self.fixture.wall_clock()))
        proposed.travel['instance']['hp'][str(target)] = [1, row['max_hp']]
        runtime._commit(proposed)
        self.fixture.spawn_rows(self.c, row, context['map_id'])
        unit = runtime.dungeon_units[target]
        self.fixture.sample(self.c, unit['physical'][0] - 100, unit['physical'][1], context['map_id'])
        self.c.poll_replies()
        self.c.poll_replies()
        self.flow += 1
        return cast_request(17100001, self.flow, target, actor=self.fixture.actor), runtime, context

    def heat_for_forge(self, runtime):
        for _ in range(2):
            if runtime.context['yulingong']['fire']['temp'] >= 830:
                break
            runtime.fire_action('heat')
        self.assertGreaterEqual(runtime.context['yulingong']['fire']['temp'], 830)

    def prepare_final_forge(self, raw, runtime):
        before_score = runtime.store.state.travel['yulingong']['forge_total_score']
        packets = self.c.handle_request(0x172, raw) + self.c.poll_replies()
        result = self.c.active[0].entry_skills.last_result
        self.assertTrue(result['accepted'], result)
        self.assertEqual(len(runtime.context['dead']), len(runtime.rows))
        self.assertEqual(runtime.context['phase'], 'active')
        self.assertNotIn(wire.FINISH, [session_fixture.all65_fixture.f.op(p) for p in packets])
        self.assertNotIn(wire.FORGE_DATA, [session_fixture.all65_fixture.f.op(p) for p in packets])
        self.assertEqual(runtime.store.state.travel['yulingong']['forge_total_score'], before_score)
        runtime.fire_action('start')
        for _ in range(4):
            self.heat_for_forge(runtime)
            packets = runtime.fire_action('forge')
            self.assertNotIn(wire.FINISH, [session_fixture.all65_fixture.f.op(p) for p in packets])
        self.assertEqual(runtime.context['yulingong']['fire']['quality'], 80)
        self.assertEqual(runtime.context['phase'], 'active')
        self.heat_for_forge(runtime)

    def finish(self, raw, runtime):
        forge_data = wire.forge_data

        def committed_forge_data(level, score, *, forge=None):
            saved = runtime.store.state
            self.assertEqual(saved.travel['instance']['phase'], 'complete')
            self.assertEqual(saved.travel['yulingong']['forge_total_score'], score)
            document = json.loads(runtime.store.path.read_bytes())
            self.assertEqual(document['travel']['instance']['phase'], 'complete')
            self.assertEqual(document['travel']['yulingong'], saved.travel['yulingong'])
            return forge_data(level, score, forge=forge)

        local_fire = 'fire' in runtime.context['yulingong']
        if local_fire:
            self.prepare_final_forge(raw, runtime)
        with patch.object(wire, 'forge_data', side_effect=committed_forge_data):
            if local_fire:
                packets = runtime.fire_action('forge', f'{runtime.context["id"]:032x}')
            else:
                packets = self.c.handle_request(0x172, raw) + self.c.poll_replies()
        result = self.c.active[0].entry_skills.last_result
        self.assertTrue(result['accepted'], result)
        finish, = [packet for packet in packets if session_fixture.all65_fixture.f.op(packet) == wire.FINISH]
        self.assertEqual(struct.unpack_from('>7iB', finish, 12)[3], 1)
        self.assertEqual(runtime.context['phase'], 'complete')
        if local_fire:
            self.assertEqual(runtime.context['yulingong']['fire']['quality'], 100)
        return packets

    def quit_instance(self, context):
        packets = self.c.handle_request(wire.QUIT, self.fixture.req(wire.QUIT, struct.pack('>i', 0)))
        self.assertIn(wire.QUIT_REPLY, [session_fixture.all65_fixture.f.op(packet) for packet in packets])
        scene = decode_scene(next(packet for packet in packets if session_fixture.all65_fixture.f.op(packet) == 0x3FD))
        self.assertEqual((scene['map_id'], scene['instance']), (context['origin']['map_id'], 0))
        self.fixture.load(self.c, context['origin']['map_id'])
        self.fixture.clock.advance(2)

    def test_first_victories_add_authored_scores_once_and_relogin_query_agrees(self):
        first = int(resources()['node_catalog']['1']['FirstPassForgeScore'])
        second = int(resources()['node_catalog']['2']['FirstPassForgeScore'])
        self.assert_score(0)
        raw, runtime, context = self.final_hit_request()
        self.assert_score(0)
        self.assert_forge_notice(self.finish(raw, runtime), first)
        replay = self.c.handle_request(0x172, raw) + self.c.poll_replies()
        replay += runtime.fire_action('forge', f'{runtime.context["id"]:032x}')
        self.assertNotIn(wire.FINISH, [session_fixture.all65_fixture.f.op(packet) for packet in replay])
        self.assertNotIn(0x43E3, [session_fixture.all65_fixture.f.op(packet) for packet in replay])
        self.assert_score(first)
        self.quit_instance(context)

        raw, runtime, context = self.final_hit_request()
        self.finish(raw, runtime)
        self.assert_score(first)
        self.assertEqual(runtime.store.state.travel['yulingong']['cleared_nodes'], [1])
        self.quit_instance(context)

        raw, runtime, context = self.final_hit_request(node=2)
        self.assert_score(first)
        self.assert_forge_notice(self.finish(raw, runtime), first + second)
        self.assertEqual(runtime.store.state.travel['yulingong']['cleared_nodes'], [1, 2])
        self.quit_instance(context)
        self.c, scene = self.fixture.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (context['origin']['map_id'], 0))
        self.assert_score(first + second)

    def test_training_victory_keeps_score_and_preserves_first_pass_eligibility(self):
        self.assert_score(0)
        before_wallets = copy.deepcopy(self.c.active[2].store.state.wallets)
        raw, runtime, context = self.final_hit_request(training=True)
        self.finish(raw, runtime)
        self.assertTrue(runtime.context['yulingong']['training'])
        self.assertNotIn(1, runtime.store.state.travel['yulingong']['cleared_nodes'])
        self.assert_score(0)
        self.assertEqual(runtime.store.state.wallets, before_wallets)
        self.quit_instance(context)

        raw, runtime, _ = self.final_hit_request()
        first = int(resources()['node_catalog']['1']['FirstPassForgeScore'])
        self.assert_forge_notice(self.finish(raw, runtime), first)
        self.assertEqual(runtime.store.state.travel['yulingong']['cleared_nodes'], [1])

    def test_failed_victory_write_keeps_score_first_pass_and_query_atomic(self):
        before_forge = self.assert_score(0)
        raw, runtime, context = self.final_hit_request()
        self.prepare_final_forge(raw, runtime)
        store = runtime.store
        token = f'{runtime.context["id"]:032x}'
        failed = []
        replace_bytes = purchase_store._replace_purchase_bytes

        def fail_victory(path, data):
            if path == store.path:
                document = json.loads(data)
                if document['travel']['instance']['phase'] == 'complete':
                    failed.append((document, copy.deepcopy(store.state), path.read_bytes()))
                    raise OSError('forge session victory write failure')
            return replace_bytes(path, data)

        with patch.object(purchase_store, '_replace_purchase_bytes', side_effect=fail_victory), \
                patch.object(wire, 'forge_data', wraps=wire.forge_data) as forge_notice:
            with self.assertRaisesRegex(OSError, 'forge session victory write failure'):
                runtime.fire_action('forge', token)
        forge_notice.assert_not_called()
        self.assertEqual(len(failed), 1)
        candidate, before, before_bytes = failed[0]
        first = int(resources()['node_catalog']['1']['FirstPassForgeScore'])
        self.assertEqual(candidate['travel']['yulingong']['forge_total_score'], first)
        self.assertEqual(candidate['travel']['yulingong']['cleared_nodes'], [1])
        self.assertTrue(self.c.active[0].entry_skills.last_result['accepted'])
        self.assertFalse(runtime.tianbofu_notified)
        self.assertNotIn(token, store.state.gm_history)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), before_bytes)
        self.assertEqual(self.assert_score(0), before_forge)
        self.assertEqual(store.state.travel['instance']['phase'], 'active')
        self.assertEqual(store.state.travel['instance']['yulingong']['fire']['quality'], 80)
        self.assertEqual(store.state.travel['yulingong']['cleared_nodes'], [])
        self.c, scene = self.fixture.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (context['map_id'], context['id']))
        self.assertEqual(self.assert_score(0), before_forge)
        self.assertEqual(self.c.active[2].store.state.travel['yulingong']['cleared_nodes'], [])
        self.fixture.load(self.c, context['map_id'])
        resumed = self.c._dungeon_runtime()
        self.assertEqual(resumed.context['yulingong']['fire'], before.travel['instance']['yulingong']['fire'])
        self.assert_forge_notice(resumed.fire_action('forge', token), first)
        self.assertEqual(resumed.store.state.travel['yulingong']['cleared_nodes'], [1])

    def test_legacy_context_without_fire_still_finishes_by_enemy_clear(self):
        raw, runtime, context = self.final_hit_request(legacy=True)
        self.assertNotIn('fire', runtime.context['yulingong'])
        first = int(resources()['node_catalog']['1']['FirstPassForgeScore'])
        self.assert_forge_notice(self.finish(raw, runtime), first)
        self.quit_instance(context)
        self.c, scene = self.fixture.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (context['origin']['map_id'], 0))
        self.assert_score(first)


if __name__ == '__main__':
    unittest.main()
