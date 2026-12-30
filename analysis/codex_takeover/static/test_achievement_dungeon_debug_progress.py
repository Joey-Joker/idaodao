import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_protocol import COMPLETE_REQ
from native_achievements import handle_completion
from native_all_dungeon_content import content, supported_maps
from native_dungeon_debug import defeat
from native_instance_events import SUPPORTED as TIMED_MAPS
from native_purchase_store import PurchaseStore

ACTOR = (1 << 48) | 73
BOSS_ACTOR = (2 << 48) | 99
ROLE = dict(career=5, level=130, model='00000000')


class DungeonDebugAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'role.json'
        self.grant_path = self.path.parent / 'dungeon_debug_authorizations.json'
        self.wall = 1900
        self.events = []
        self.store = self.cold_store()

    def cold_store(self):
        return PurchaseStore(self.path, ACTOR, {},
                             initial_powers={0: (100, 100), 1: (100, 100)},
                             wall_clock=lambda: self.wall, mono_clock=lambda: 100)

    def runtime(self, map_id=11305, *, final=True, instance=42, grant_id='a' * 32):
        rows = content(map_id)['bosses']
        index = len(rows) - 1 if final else 0
        boss = rows[index]
        position = boss['position']
        location = dict(map_id=map_id, x=position['x'], y=position['y'],
                        z=0, layer=0, direction=0)
        ctx = dict(id=instance, plane_id=map_id, map_id=map_id,
                   origin=dict(map_id=10013, x=0, y=0, z=0, layer=0, direction=0),
                   location=location, created=1000, phase='active', session='debug-test',
                   hp={str(BOSS_ACTOR): [boss['max_hp'], boss['max_hp']]},
                   dead=[], casts=[])
        proposed = copy.deepcopy(self.store.state)
        proposed.travel['instance'] = ctx
        proposed.travel['location'] = copy.deepcopy(location)
        self.store._commit(proposed)
        mall = SimpleNamespace(actor=ACTOR, store=self.store, _restore=lambda: None,
                               snapshot_packets=lambda: [], money=lambda: b'')
        runtime = SimpleNamespace(
            store=self.store, mall=mall, context=self.store.state.travel['instance'],
            instance=instance, rows=rows, index=index,
            boss=dict(actor=BOSS_ACTOR, row=boss, hp=(boss['max_hp'], boss['max_hp']), aggro=True),
            c=SimpleNamespace(npcs=SimpleNamespace(scene='isolated-debug-scene')),
            intros=None, rng=None, active=lambda: True, _sample=lambda: (0, 0, 0),
            _final_boss=lambda: index == len(rows) - 1,
            reward_provider=lambda map_id, boss_id, rng: [], clock=lambda: 100,
            _clear_casts=lambda: [], _notice=lambda message: [],
            emit=lambda event, **fields: self.events.append((event, fields)))

        def commit(state):
            self.store._commit(state)
            runtime.context = self.store.state.travel['instance']

        runtime._commit = commit
        grant = dict(id=grant_id, actor=ACTOR, map_id=map_id,
                     boss_id=boss['boss_id'], expires=self.wall + 60)
        self.grant_path.write_text(json.dumps(dict(
            schema='one-use-local-dungeon-defeat', grants=[grant])), encoding='utf-8')
        command = dict(instance=str(instance), boss_actor=str(BOSS_ACTOR),
                       boss_id=boss['boss_id'], grant_id=grant_id, actor=str(ACTOR),
                       scene=runtime.c.npcs.scene)
        return runtime, command

    def test_timed_final_uses_instance_start_then_claims_602_and_cold_loads(self):
        runtime, command = self.runtime()
        grant = self.grant_path.read_bytes()
        packets = defeat(runtime, command, wall_clock=lambda: self.wall)
        self.assertTrue(packets)
        self.assertEqual(self.store.state.achievements['counters']['257'], 15)
        self.assertEqual(self.store.state.travel['instance']['phase'], 'complete')
        self.assertEqual(runtime.boss['hp'][0], 0)
        conditions = Conditions(self.store.state, ROLE)
        self.assertEqual(conditions.value(catalog()['requirements']['257']), 15)
        self.assertTrue(conditions.eligible(catalog()['definitions']['602'], self.wall))
        self.assertFalse(self.store.state.gm_history['dungeon-debug.' + command['grant_id']]
                         ['result']['normal_combat_validation'])
        self.assertFalse(self.events[-1][1]['normal_combat_validation'])
        self.assertEqual(self.grant_path.read_bytes(), grant)
        self.assertEqual(self.cold_store().state.achievements['counters']['257'], 15)

        raw = struct.pack('>IIQQII', 32, COMPLETE_REQ, 1, ACTOR, COMPLETE_REQ, 602)
        packets = handle_completion(runtime.mall, ROLE, lambda *args, **kwargs: None,
                                    COMPLETE_REQ, raw)
        self.assertEqual(struct.unpack_from('>IiI', packets[0], 12), (602, 0, self.wall))
        saved = self.path.read_bytes()
        handle_completion(runtime.mall, ROLE, lambda *args, **kwargs: None, COMPLETE_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        loaded = self.cold_store().state
        self.assertEqual(loaded.achievements['completed']['602'], self.wall)
        self.assertEqual(loaded.achievements['counters']['257'], 15)
        self.assertEqual(loaded.travel['dungeons']['records']['11305']['clears'], 1)

    def test_same_second_timed_final_persists_one_minute_and_rejects_cold_replay(self):
        self.wall = 1000
        runtime, command = self.runtime()
        self.assertTrue(defeat(runtime, command, wall_clock=lambda: self.wall))
        self.assertEqual(self.store.state.achievements.get('counters', {}).get('257'), 1)

        self.store = self.cold_store()
        runtime.store = runtime.mall.store = self.store
        runtime.context = self.store.state.travel['instance']
        self.assertEqual(runtime.context['phase'], 'complete')
        self.assertEqual(self.store.state.achievements['counters']['257'], 1)
        self.assertEqual(self.store.state.travel['dungeons']['records']['11305']['clears'], 1)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, '没有可调试击败的当前首领'):
            defeat(runtime, command, wall_clock=lambda: self.wall)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_timed_final_before_instance_start_leaves_time_unset(self):
        self.wall = 999
        runtime, command = self.runtime()
        self.assertTrue(defeat(runtime, command, wall_clock=lambda: self.wall))
        loaded = self.cold_store().state
        self.assertEqual(loaded.travel['dungeons']['records']['11305']['clears'], 1)
        self.assertNotIn('257', loaded.achievements.get('counters', {}))

    def test_failed_save_preserves_authorization_and_hp_then_same_grant_retries(self):
        runtime, command = self.runtime()
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        grant = self.grant_path.read_bytes()
        hp = runtime.boss['hp']
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk unavailable')):
            with self.assertRaisesRegex(OSError, 'disk unavailable'):
                defeat(runtime, command, wall_clock=lambda: self.wall)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.grant_path.read_bytes(), grant)
        self.assertEqual(runtime.boss['hp'], hp)
        self.assertEqual(self.events, [])
        self.assertNotIn('dungeon-debug.' + command['grant_id'], self.cold_store().state.gm_history)
        defeat(runtime, command, wall_clock=lambda: self.wall)
        loaded = self.cold_store().state
        self.assertEqual(loaded.achievements['counters']['257'], 15)
        self.assertEqual(loaded.travel['dungeons']['records']['11305']['clears'], 1)
        self.assertIn('dungeon-debug.' + command['grant_id'], loaded.gm_history)
        self.assertEqual(self.grant_path.read_bytes(), grant)

    def test_used_grant_is_rejected_in_a_new_cold_loaded_run(self):
        runtime, command = self.runtime()
        defeat(runtime, command, wall_clock=lambda: self.wall)
        self.store = self.cold_store()
        runtime, command = self.runtime(instance=43)
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, '本次调试授权已使用'):
            defeat(runtime, command, wall_clock=lambda: self.wall)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertGreater(runtime.boss['hp'][0], 0)
        self.assertEqual(self.cold_store().state.travel['dungeons']['records']['11305']['clears'], 1)

    def test_nonfinal_and_nontimed_final_do_not_create_timed_results(self):
        self.wall = 1000
        non_timed = next(mid for mid in sorted(supported_maps()) if mid not in TIMED_MAPS)
        timed_ids = {str(row['dwAchvReqId']) for row in catalog()['requirements'].values()
                     if row['eAchvReqType'] == 10}
        for index, (map_id, final) in enumerate(((11305, False), (non_timed, True)), 1):
            with self.subTest(map_id=map_id, final=final):
                runtime, command = self.runtime(map_id, final=final, instance=42 + index,
                                                grant_id=f'{index:032x}')
                defeat(runtime, command, wall_clock=lambda: self.wall)
                loaded = self.cold_store().state
                self.assertFalse(timed_ids & loaded.achievements.get('counters', {}).keys())
                run = loaded.travel['dungeons']['runs'][str(runtime.instance)]
                self.assertEqual(run['complete'], final)
                self.assertIn(runtime.boss['row']['boss_id'], run['dead'])
                self.assertEqual(loaded.travel['instance']['phase'], 'complete' if final else 'active')


if __name__ == '__main__':
    unittest.main()
