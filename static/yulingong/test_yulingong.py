import copy
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace as NS

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from native_dungeon_runtime import actor_id
from native_travel import Travel
from native_instances import Instances
from native_purchase_store import State
from native_yulingong import (Yulingong, battle_rows, challenge_node, node_at,
                              npc_spawn_buffs, prepare_death, wood_reward_buffs, wood_reward_row)
from yulingong_state import FORGE_SAVE_VERSION, SAVE_VERSION, initial, refreshed, validate
import yulingong_protocol as wire
from static.tianbofu.test_tianbofu import TestMall, ACTOR, ROLE, POLICIES


def request(mid, body, actor=ACTOR, tick=1):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body


class YulingongTests(unittest.TestCase):
    @staticmethod
    def stub_reward_poll(runtime):
        runtime._reward_poll = lambda: []

    def test_zero_stamina_timestamp_preserves_spent_stamina_and_cleared_nodes(self):
        value = dict(stamina=60, stamina_at=0, cleared_nodes=[1, 3], forge_total_score=0)

        self.assertEqual(refreshed(value, 100),
                         dict(stamina=60, stamina_at=100, cleared_nodes=[1, 3], forge_total_score=0))

    def test_unhashable_node_in_saved_progress_is_a_validation_error(self):
        with self.assertRaisesRegex(ValueError, '通关节点'):
            validate(dict(stamina=100, stamina_at=100, cleared_nodes=[{}], forge_total_score=0))

    def test_first_node_resolves_from_one_based_camp_and_node_positions(self):
        self.assertEqual(node_at(1, 1, 1)['Id'], '1')
        self.assertEqual(node_at(1, 1, 2)['Id'], '2')
        self.assertEqual(node_at(1, 2, 1)['Id'], '5')
        self.assertIsNone(node_at(1, 6, 1))
        self.assertEqual(node_at(102, 6, 5)['Id'], '3502')

    def test_locked_node_requires_its_source_route_predecessor(self):
        self.assertIsNone(challenge_node(1, 1, 2, []))
        node, scene = challenge_node(1, 1, 2, [1])
        self.assertEqual((node['Id'], scene['activity_map_id']), ('2', 43002))
        self.assertIsNone(challenge_node(1, 1, 3, [1]))
        self.assertIsNone(challenge_node(2, 1, 1, []))
        self.assertEqual(challenge_node(2, 1, 1, [21])[0]['Id'], '22')
        self.assertIsNone(challenge_node(1, 6, 5, [4, 8, 12, 16]))
        self.assertEqual(challenge_node(1, 6, 5, [4, 8, 12, 16, 20])[0]['Id'], '21')
        self.assertEqual(challenge_node(102, 6, 5, [3410])[0]['Id'], '3502')

    def test_every_route_node_reaches_a_nonempty_source_backed_encounter(self):
        from yulingong_catalog import resources, route_level

        catalog = resources()
        tested = 0
        for route_id, slots in catalog['level_nodes'].items():
            route = int(route_id)
            ordinal = route_level(route)
            prior_nodes = {int(node_id) for previous_route, previous_slots in catalog['level_nodes'].items()
                           if route_level(int(previous_route)) < ordinal
                           for node_id in previous_slots if node_id}
            for index, node_id in enumerate(slots):
                if not node_id:
                    continue
                camp_pos, node_pos = divmod(index, 5)
                camp_pos += 1
                node_pos += 1
                node = catalog['node_catalog'][str(node_id)]
                cleared = set(prior_nodes)
                if node['Locked'] == '1':
                    if camp_pos == 6 and node_pos == 5:
                        cleared.update(int(slots[(camp - 1) * 5 + 3]) for camp in range(1, 6))
                    elif node_pos > 1:
                        cleared.add(int(slots[(camp_pos - 1) * 5 + node_pos - 2]))

                selected = challenge_node(route, camp_pos, node_pos, cleared)
                self.assertIsNotNone(selected, (route, camp_pos, node_pos, node_id))
                _, scene = selected
                context = dict(id=400000 + int(node_id), map_id=scene['activity_map_id'],
                               plane_id=scene['plane_id'], dead=[],
                               yulingong=dict(level=route, node_id=int(node_id), wave=0))
                rows = battle_rows(context)
                self.assertTrue(rows, (route, camp_pos, node_pos, node_id))
                tested += 1

        self.assertEqual(tested, 270)

    def test_authored_wood_event_node_is_enterable_without_respawn_groups(self):
        node, scene = challenge_node(1, 5, 1, [])
        self.assertEqual((node['Id'], scene['activity_map_id'], scene['event_id']),
                         ('17', 41001, 44101))

    def test_wood_event_materializes_all_authored_targets_for_each_supported_route(self):
        expected_node_buffs = {17: (), 18: (780026,), 19: (780027,), 359: (780027,)}
        for route, plane, node_id in ((1, 41001, 17), (1, 41002, 18),
                                      (1, 41003, 19), (11, 41003, 359)):
            with self.subTest(route=route, plane=plane):
                context = dict(id=123, map_id=plane, plane_id=plane,
                               yulingong=dict(level=route, node_id=node_id, wave=0))
                rows = battle_rows(context)
                self.assertEqual(len(rows), 74)
                self.assertEqual({row['wave'] for row in rows}, {0, 1})
                self.assertEqual(sum(row['template_id'] == 2692003 for row in rows), 1)
                self.assertEqual(sum(row['template_id'] == 2692002 for row in rows), 10)
                self.assertEqual({row['node_buffs'] for row in rows}, {expected_node_buffs[node_id]})

    def test_wood_reward_row_uses_each_authored_score_tier_point(self):
        context = dict(id=123, map_id=41001, plane_id=41001,
                       yulingong=dict(wood=dict(phase='complete', reward_tier='low')))
        self.assertEqual((wood_reward_row(context)['template_id'],
                          wood_reward_row(context)['position']), (2692101, {'x': 143286, 'y': 226454, 'layer': 0}))
        context['yulingong']['wood']['reward_tier'] = 'medium'
        self.assertEqual(wood_reward_row(context)['template_id'], 2692102)
        context['yulingong']['wood']['reward_tier'] = 'high'
        self.assertEqual(wood_reward_row(context)['template_id'], 2692103)
        context['yulingong']['wood']['phase'] = 'failed'
        self.assertIsNone(wood_reward_row(context))

    def test_wood_reward_spawns_with_its_authored_birth_buffs(self):
        actor = actor_id(123, 75)
        packets = wood_reward_buffs(actor)
        self.assertEqual(len(packets), 6)
        records = []
        for packet in packets:
            self.assertEqual(struct.unpack_from('>III', packet), (len(packet), 0x161, 0x161))
            self.assertEqual((int.from_bytes(packet[12:20], 'big'),
                              int.from_bytes(packet[20:24], 'big')), (actor, 1))
            buff, source, serial, forever, duration, layers, parameters = struct.unpack_from(
                '>IQIBIHB', packet, 24)
            self.assertEqual((source, layers, parameters), (actor, 1, 0))
            records.append((buff, serial, forever, duration))
        self.assertEqual([(buff, duration) for buff, _, _, duration in records], [
            (764036, 0), (761310, 1000), (1016, 1000),
            (2307, 0), (764026, 0), (982472, 0)])
        self.assertEqual([serial for _, serial, _, _ in records],
                         [0x594c4700 + index for index in range(6)])
        self.assertEqual([forever for _, _, forever, _ in records], [1, 0, 0, 1, 1, 1])

    def test_wood_npc_spawns_receive_their_authored_buffs_and_node_modifier(self):
        actor = actor_id(123, 1)
        expected = {
            2692001: (2122, 2511, 764005, 764001, 764009, 764014, 764022,
                      766221, 1029, 2307, 780026),
            2692002: (2122, 2511, 764005, 764002, 764010, 764014, 764023,
                      766221, 1029, 2307, 769358, 780026),
            2692003: (764005, 764003, 764011, 764014, 764025, 766223, 1029, 780026),
        }
        expected_durations = {
            2692001: (0, 0, 0, 0, 0, 0, 0, 0, 1000, 0, 0),
            2692002: (0, 0, 0, 0, 0, 0, 0, 0, 1000, 0, 0, 0),
            2692003: (0, 0, 0, 0, 0, 0, 1000, 0),
        }
        for template, buffs in expected.items():
            packets = npc_spawn_buffs(actor, dict(template_id=template, node_buffs=(780026,)))
            self.assertEqual([struct.unpack_from('>I', packet, 24)[0] for packet in packets], list(buffs))
            self.assertEqual([struct.unpack_from('>I', packet, 41)[0] for packet in packets],
                             list(expected_durations[template]))

    def test_completed_wood_challenge_spawns_its_reward_npc_once(self):
        from tianbofu_dungeon import TianbofuDungeon
        context = dict(id=123, map_id=41001, plane_id=41001, created=1, dead=[], phase='complete',
                       yulingong=dict(level=1, node_id=17, training=False,
                           wood=dict(phase='complete', score=70, rings=0, captured=[],
                                     baby_buffs=0, reward_tier='high', boss_actor=1,
                                     reward_until=610)))
        rt = object.__new__(TianbofuDungeon)
        rt.dungeon_units = {}
        rt.tianbofu_walks = {}
        rt.clock = lambda: 10
        rt.reference_run_started = 0
        store = NS(state=NS(travel={'instance': context}, powers=[(100, 100)]),
                   wall_clock=lambda: 10)
        rt.c = NS(active=(None, None, NS(store=store)))
        rt.instance = context['id']
        rt._sample = lambda: ((0, 0, 0, 0), (0, 0, 100, 0))
        rt.yulingong_reward_spawned = False
        rt.yulingong_event_status = None
        rt.yulingong_phase_notice = 'complete'
        rt.tianbofu_notified = True
        rt._living_primary = lambda: None
        rt._clear_casts = lambda: []
        self.stub_reward_poll(rt)
        spawned = []

        class RewardWave:
            def spawn(self, rows, wire_z):
                spawned.extend(rows)
                actor = actor_id(context['id'], rows[0]['boss_id'])
                rt.dungeon_units = {actor: dict(actor=actor, row=rows[0], hp=(100, 100),
                    wire=(rows[0]['position']['x'], rows[0]['position']['y'], wire_z, 0),
                    physical=(rows[0]['position']['x'], rows[0]['position']['y'], 0, 0),
                    spawn_wire=True)}
                return [b'reward_spawn']

        rt.yulingong_reward_wave = RewardWave()
        packets = rt._poll_yulingong()
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x138B)
        slots = struct.unpack_from('>32i', packets[0], 24)
        self.assertEqual((slots[2], slots[19], slots[22]), (600, 70, 0))
        self.assertEqual(packets[1], b'reward_spawn')
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets[2:]],
                         [0x161] * 6)
        self.assertTrue(rt.yulingong_reward_spawned)
        self.assertEqual(spawned[0]['template_id'], 2692103)
        self.assertEqual(rt._poll_yulingong(), [])
        store.wall_clock = lambda: 11
        countdown, = rt._poll_yulingong()
        self.assertEqual(int.from_bytes(countdown[4:8], 'big'), 0x138B)
        slots = struct.unpack_from('>32i', countdown, 24)
        self.assertEqual((slots[2], slots[19], slots[22]), (599, 70, 0))
        self.assertEqual(len(spawned), 1)

    def test_wood_reward_deadline_removes_npc_and_only_closes_panel(self):
        from npc_protocol import build_npc_leave
        from tianbofu_dungeon import TianbofuDungeon

        for notified in (True, False):
            with self.subTest(completion_already_notified=notified):
                context = dict(id=123, map_id=41001, plane_id=41001, created=1,
                    dead=[1], casts=[], phase='complete',
                    yulingong=dict(level=1, node_id=17, camp_pos=5, node_pos=1,
                        training=False, double_drop=0,
                        wood=dict(phase='complete', score=70, rings=0, captured=[],
                            baby_buffs=0, reward_tier='high', boss_actor=1, reward_until=610)))
                wall_time = [609]
                store = NS(state=NS(travel={'instance': context}, powers=[(100, 100)]),
                           wall_clock=lambda: wall_time[0])
                rt = object.__new__(TianbofuDungeon)
                rt.c = NS(active=(None, None, NS(store=store, money=lambda: b'money_snapshot')))
                rt.instance = context['id']
                rt.clock = lambda: 100
                rt.tianbofu_notified = True
                rt.yulingong_phase_notice = 'complete'
                rt.yulingong_event_status = None
                rt.yulingong_reward_spawned = True
                reward = wood_reward_row(context)
                reward_actor = actor_id(context['id'], reward['boss_id'])
                rt.boss = dict(actor=reward_actor, row=reward, hp=(100, 100), visible=True)
                rt.dungeon_units = {reward_actor: rt.boss}
                rt._clear_casts = lambda: []
                rt.emit = lambda *_args, **_kwargs: None
                self.stub_reward_poll(rt)
                events = []
                rt._wood_event_packets = lambda *names: events.extend(names) or []

                countdown, = rt._poll_yulingong()
                self.assertEqual(int.from_bytes(countdown[4:8], 'big'), 0x138B)
                self.assertEqual(struct.unpack_from('>32i', countdown, 24)[2], 1)
                self.assertIn(reward_actor, rt.dungeon_units)
                self.assertEqual(events, [])

                wall_time[0] = 610
                rt.tianbofu_notified = notified
                packets = rt._poll_yulingong()

                self.assertEqual(packets[0], build_npc_leave(reward_actor))
                if notified:
                    self.assertEqual(packets[1:], [])
                else:
                    self.assertEqual(packets[1:], [
                        wire.finished(1, 5, 1, True, 609, 1, 0, False),
                        b'money_snapshot', wire.forge_data(1, 0)])
                self.assertEqual(events, ['leave'])
                self.assertNotIn(reward_actor, rt.dungeon_units)
                self.assertIsNone(rt.boss)
                self.assertTrue(rt.yulingong_reward_spawned)
                self.assertEqual(rt.yulingong_phase_notice, 'closed')
                wall_time[0] = 611
                self.assertEqual(rt._poll_yulingong(), [])
                self.assertEqual(events, ['leave'])

    def test_authored_rows_are_unique_and_partition_into_source_waves(self):
        from yulingong_catalog import resources
        context = dict(id=123, map_id=43001, plane_id=43001,
                       yulingong=dict(level=1, node_id=1, wave=0))
        rows = battle_rows(context)
        self.assertEqual(len(rows), 170)
        self.assertEqual(len({row['boss_id'] for row in rows}), 170)
        self.assertEqual({row['wave'] for row in rows}, {0})
        water_context = dict(id=124, map_id=40050, plane_id=40050,
                             yulingong=dict(level=1, node_id=13, wave=0))
        water_rows = battle_rows(water_context)
        self.assertEqual({row['wave'] for row in water_rows}, set(range(12)))
        self.assertTrue(any(group['region']['shape'] == 'rectangle'
                            for group in resources()['maps']['1']['40050']['groups']))

    def test_last_death_in_each_group_advances_wave_and_final_death_saves_clear(self):
        context = dict(id=123, map_id=43001, plane_id=43001, dead=[], phase='active',
                       yulingong=dict(level=1, node_id=1, wave=0, training=False, double_drop=0))
        proposed = State([], {}, {}, {}, {})
        proposed.travel = dict(instance=context, yulingong=initial(100))
        rows = battle_rows(context)
        for row in rows:
            prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']))
        self.assertEqual(context['phase'], 'complete')
        self.assertEqual(proposed.travel['yulingong']['cleared_nodes'], [1])
        self.assertEqual(proposed.wallets['native_money_27'], 200)

    def test_legacy_inflight_fixed_reward_and_node_clear_persist_together(self):
        from native_purchase_store import PurchaseStore

        with tempfile.TemporaryDirectory() as temp:
            mall = TestMall(Path(temp) / 'role.json')
            proposed = copy.deepcopy(mall.store.state)
            context = dict(id=123, map_id=43001, plane_id=43001,
                origin=dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0),
                location=dict(map_id=43001, x=1, y=2, z=3, layer=0, direction=0),
                created=1000, phase='active', session='ylg-reward-test', hp={}, dead=[], casts=[],
                yulingong=dict(level=1, camp_pos=1, node_pos=1, node_id=1,
                               training=False, double_drop=0, wave=0))
            proposed.travel['instance'] = context
            rows = battle_rows(context)
            for row in rows:
                prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']))

            mall.store._commit(proposed)
            restored = PurchaseStore(mall.store.path, ACTOR, mall.store.policies)

            self.assertEqual(restored.state.wallets['native_money_27'], 200)
            self.assertEqual(restored.state.travel['yulingong']['cleared_nodes'], [1])

    def test_wood_boss_finishes_only_in_boss_phase_and_saves_clear(self):
        context = dict(id=123, map_id=41001, plane_id=41001, dead=[], phase='active',
                       yulingong=dict(level=1, node_id=17, wave=1, training=False, double_drop=0,
                           wood=dict(phase='boss', score=42, rings=0, captured=[],
                                     baby_buffs=1, reward_tier=None)))
        proposed = NS(travel=dict(instance=context, yulingong=initial(100)),
                      wallets={}, achievements={})
        rows = battle_rows(context)
        boss = next(row for row in rows if row['template_id'] == 2692003)
        prepare_death(proposed, rows, actor_id(context['id'], boss['boss_id']))
        self.assertEqual(context['phase'], 'complete')
        self.assertEqual(context['yulingong']['wood']['reward_tier'], 'medium')
        self.assertEqual(proposed.travel['yulingong']['cleared_nodes'], [17])
        self.assertEqual(proposed.wallets['native_money_27'], 200)

    def test_wood_targets_only_count_as_captured_after_an_authored_ring_skill(self):
        context = dict(id=123, map_id=41001, plane_id=41001, dead=[], phase='active',
                       yulingong=dict(level=1, node_id=17, wave=0, training=False,
                           wood=dict(phase='capture', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)))
        rows = battle_rows(context)
        tree = next(row for row in rows if row['template_id'] == 2692001)
        baby = next(row for row in rows if row['template_id'] == 2692002)
        proposed = NS(travel=dict(instance=context, yulingong=initial(100)))
        tree_actor = actor_id(context['id'], tree['boss_id'])
        baby_actor = actor_id(context['id'], baby['boss_id'])

        with self.assertRaisesRegex(ValueError, '乾金环'):
            prepare_death(proposed, rows, tree_actor, root=62105)

        prepare_death(proposed, rows, tree_actor, root=341015)
        prepare_death(proposed, rows, baby_actor, root=341017)
        wood = context['yulingong']['wood']
        self.assertEqual((wood['score'], wood['rings'], wood['baby_buffs']), (23, 3, 1))
        self.assertEqual(set(wood['captured']), {tree_actor, baby_actor})

    def test_wood_normal_kill_cannot_spend_a_ring_or_capture_a_target(self):
        context = dict(id=123, map_id=41001, plane_id=41001, dead=[], phase='active',
                       yulingong=dict(level=1, node_id=17, wave=0, training=False,
                           wood=dict(phase='capture', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)))
        rows = battle_rows(context)
        tree = next(row for row in rows if row['template_id'] == 2692001)
        proposed = NS(travel=dict(instance=context, yulingong=initial(100)))
        with self.assertRaisesRegex(ValueError, '乾金环'):
            prepare_death(proposed, rows, actor_id(context['id'], tree['boss_id']), root=62105)
        self.assertEqual((context['yulingong']['wood']['score'],
                          context['yulingong']['wood']['rings'],
                          context['yulingong']['wood']['captured'],
                          context['dead']), (0, 5, [], []))

    def test_wood_direct_battle_uses_accepted_172_cast_and_preserves_capture_score(self):
        import copy
        from native_yulingong import wood_cast
        from skill_protocol import decode_cast_request

        location = dict(map_id=41001, x=1, y=2, z=3, layer=0, direction=0.0)
        context = dict(id=123, map_id=41001, plane_id=41001, origin=location.copy(),
                       location=location.copy(), created=1, session='wood-test',
                       dead=[], hp={}, casts=[], phase='active',
                       yulingong=dict(level=1, camp_pos=5, node_pos=1, node_id=17,
                           double_drop=0, wave=0, training=False,
                           wood=dict(phase='capture', score=0, rings=3, captured=[],
                                     baby_buffs=0, reward_tier=None)))

        class Owner:
            def __init__(self):
                self.store = NS(state=NS(travel={'instance': context}, powers=[(100, 100)]))
                self.mall = NS(actor=ACTOR)
                self.cooldowns = {}
                self.dungeon_units = {}
                self.rows = battle_rows(context)
                self.committed = False
                self.clock = lambda: 10

            @property
            def context(self):
                return self.store.state.travel['instance']

            def _commit(self, proposed):
                self.store.state = proposed
                self.committed = True
                return [b'committed']

            def _poll_yulingong(self):
                return [b'boss_spawned']

        owner = Owner()
        body = struct.pack('>IIHB', 1, 341009, 9, 3) + struct.pack('>ffQB', 0, 0, 0, 0)
        cast = dict(hit=False)
        packet = b'accepted_15f'
        packets = wood_cast(owner, decode_cast_request(request(0x172, body)), packet, cast)

        wood = owner.context['yulingong']['wood']
        self.assertTrue(owner.committed)
        self.assertTrue(cast['hit'])
        self.assertEqual(packets, [packet, b'committed', b'boss_spawned'])
        self.assertEqual((owner.context['phase'], owner.context['yulingong']['wave'],
                          wood['phase'], wood['score'], wood['rings']),
                         ('active', 1, 'boss', 0, 3))
        self.assertEqual(owner.context['dead'], [])
        from travel_state import instance as validate_instance
        validate_instance(owner.context, source_version=SAVE_VERSION)
        self.assertEqual(wood_cast(owner, decode_cast_request(request(0x172, body)),
                                   packet, cast), [])

    def test_wood_special_172_roots_pass_the_shared_cast_admission_boundary(self):
        from native_dungeon_runtime import DungeonRuntime
        context = dict(id=123, map_id=41001, plane_id=41001, phase='active',
                       yulingong=dict(wood=dict(phase='capture', rings=5)))
        store = NS(state=NS(travel={'instance': context},
                            powers=[(100, 100), (100, 100)]))
        rt = object.__new__(DungeonRuntime)
        rt.c = NS(active=(NS(entry_skills=None), None,
                          NS(actor=ACTOR, store=store)),
                  profile={'id': 1}, npcs=NS(scene=9))
        rt.instance = context['id']
        rt.scene = 9
        rt.boss = None
        rt.dungeon_units = {}
        rt.shared_npc = None
        rt.intros = None
        rt.cooldowns = {}
        rt.casts = {}
        rt.clock = lambda: 10
        rt.emit = lambda *args, **kwargs: None
        rt.document_control = NS(reject_cast=lambda spell: None)
        rt.document_mechanics = None
        rt.active = lambda: True
        ids = (341009, 341015, 341017, 341019)
        with patch('native_dungeon_runtime.skill_metadata',
                   return_value=dict(mp_cost=0, cooldown_ms=0)), \
             patch('native_zhenwu_self_request.project', side_effect=lambda req, *args: req), \
             patch('native_jump_request.normalize_self_jump_request',
                   side_effect=lambda req, *args: req), \
             patch('native_career_image_entry.preflight',
                   side_effect=lambda owner, entry, inner, req: (None, req)), \
             patch('native_career_image_remote.lock_candidates'), \
             patch('native_zhenwu_dungeon.admission', return_value=None):
            for flow, spell in enumerate(ids, 20):
                body = struct.pack('>IIHB', 1, spell, flow, 3) + struct.pack('>ffQB', 0, 0, 0, 0)
                self.assertIsNone(rt.preflight(0x172, request(0x172, body)))
                self.assertEqual(rt.casts[(spell, flow)]['request']['spell_id'], spell)

    def test_wood_ring_uses_resolve_the_authenticated_root_at_the_selected_offset(self):
        from native_yulingong import wood_cast
        from skill_protocol import decode_cast_request

        context = dict(id=123, map_id=41001, plane_id=41001, dead=[], hp={}, casts=[], phase='active',
                       yulingong=dict(level=1, node_id=17, wave=0, training=False,
                           wood=dict(phase='capture', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)))

        class Owner:
            def __init__(self):
                self.store = NS(state=NS(travel={'instance': context}, powers=[(100, 100)]),
                                wall_clock=lambda: 10)
                self.mall = NS(actor=ACTOR)
                self.cooldowns = {}
                self.rows = battle_rows(context)
                self.clock = lambda: 10
                self.tree = next(row for row in self.rows if row['template_id'] == 2692001)
                actor = actor_id(context['id'], self.tree['boss_id'])
                self.dungeon_units = {actor: dict(actor=actor, row=self.tree, hp=(1, 1),
                    physical=(300, 0, 0, 0), wire=(300, 0, 0, 0), visible=True, step=None)}

            @property
            def context(self):
                return self.store.state.travel['instance']

            def _sample(self):
                return (0, 0, 0, 0), (0, 0, 0, 0)

            def _commit(self, proposed):
                self.store.state = proposed
                return []

            def _wood_event_sync(self):
                return []

            def _wood_event_packets(self, *names):
                return [names[0].encode()]

            def _living_primary(self):
                pass

            def emit(self, *args, **kwargs):
                pass

        owner = Owner()
        body = struct.pack('>IIHB', 1, 341015, 10, 3) + struct.pack('>ffQB', 0, 0, 0, 0)
        cast = dict(hit=False)
        packets = wood_cast(owner, decode_cast_request(request(0x172, body)), b'accepted_15f', cast)
        wood = owner.context['yulingong']['wood']
        self.assertIn(owner.dungeon_units[next(iter(owner.dungeon_units))]['actor'],
                      owner.context['dead'])
        self.assertEqual((wood['score'], wood['rings'], len(wood['captured']), cast['hit']),
                         (3, 4, 1, True))
        self.assertIn(b'accepted_15f', packets)

    def test_wood_capture_targets_reject_normal_and_targetless_casts(self):
        from native_dungeon_runtime import DungeonRuntime
        from skill_support import build_cast_failure
        rt = object.__new__(DungeonRuntime)
        context = dict(map_id=41001, plane_id=41001,
                       yulingong=dict(wood=dict(phase='capture')))
        rt.c = NS(active=(None, None, NS(actor=ACTOR,
                    store=NS(state=NS(travel={'instance': context})))))
        rt.document_mechanics = None
        rt.active = lambda: True
        actor = actor_id(123, 1)
        rt.boss = dict(actor=actor, row=dict(template_id=2692001))
        rt.dungeon_units = {actor: rt.boss}
        body = struct.pack('>IIHB', 1, 62105, 7, 3) + struct.pack('>ffQB', 0, 0, 0, 0)
        inner = struct.pack('>IIIIQI', 28 + len(body), 0x172, 0, 1, ACTOR, 0x172) + body

        self.assertEqual(rt.preflight(0x172, inner), [build_cast_failure(62105, 7)])

    def test_wood_stage_spawns_continue_after_the_64_point_terrain_limit(self):
        from tianbofu_dungeon import TianbofuDungeon
        rt = object.__new__(TianbofuDungeon)
        context = dict(id=123, map_id=41001, plane_id=41001, dead=[], phase='active',
                       yulingong=dict(level=1, node_id=17, wave=0,
                                      wood=dict(phase='capture')))
        store = NS(state=NS(travel={'instance': context}, gm_history={}))
        rt.c = NS(active=(NS(entry_skills=None), None, NS(store=store)))
        rt.instance = context['id']
        rt.rows = battle_rows(context)
        rt.dungeon_units = {}
        rt.wudu_tracking = None
        rt.clock = lambda: 100
        rt._sample = lambda: ((0, 0, 0, 0), (0, 0, 0, 0))
        rt._poll_feique_landing = lambda: []
        rt._living_primary = lambda: None
        rt.emit = lambda *args, **kwargs: None
        batches = []

        def spawn(rows, wire_z):
            batches.append([row['boss_id'] for row in rows])
            units = {}
            for row in rows:
                actor = actor_id(rt.instance, row['boss_id'])
                position = (row['position']['x'], row['position']['y'], wire_z, 0)
                units[actor] = dict(actor=actor, row=row, hp=(1, 1), wire=position,
                                    physical=position)
            rt.dungeon_units = units
            return [b'spawn']

        rt.tianbofu_wave = NS(spawn=spawn)
        with patch('native_entry_motion.poll', side_effect=lambda *_: []), \
             patch('native_career_target_runtime.tick', return_value=[]), \
             patch('native_career_target_runtime.incoming_ready', return_value=False):
            packets = rt._poll_wave() + rt._poll_wave()
        self.assertEqual([len(batch) for batch in batches], [64, 9])
        self.assertEqual(len(rt.dungeon_units), 73)
        spawned_buffs = [struct.unpack_from('>I', packet, 24)[0] for packet in packets
                         if len(packet) >= 49 and struct.unpack_from('>III', packet)[1:] == (0x161, 0x161)]
        self.assertEqual(spawned_buffs.count(769358), 10)

    def test_wood_boss_transition_clears_capture_wave_and_cancels_pending_spawn(self):
        from tianbofu_dungeon import TianbofuDungeon
        rt = object.__new__(TianbofuDungeon)
        context = dict(id=123, map_id=41001, plane_id=41001, created=1,
                       dead=[], phase='active', hp={},
                       yulingong=dict(level=1, node_id=17, wave=1,
                           wood=dict(phase='boss', score=40, rings=0, captured=[],
                                     baby_buffs=0, reward_tier=None)))
        store = NS(state=NS(travel={'instance': context}, powers=[(100, 100)]))
        rt.c = NS(active=(None, None, NS(store=store)))
        rt.instance = context['id']
        rt.clock = lambda: 10
        rt.reference_run_started = 1
        rt.dungeon_units = {}
        rt.tianbofu_walks = {}
        capture = dict(actor=actor_id(rt.instance, 1), row={'wave': 0}, hp=(1, 1),
                       visible=True, wire=(0, 0, 0, 0))
        rt.dungeon_units[capture['actor']] = capture
        rt.tianbofu_wave = NS(ground_query=('pending', 11))
        rt.yulingong_phase_notice = None
        rt.yulingong_event_status = None
        cancelled = []
        rt.terrain = NS(cancel_height=cancelled.append)
        events = []
        rt._wood_event_packets = lambda *names: events.extend(names) or []
        rt._commit = lambda proposed: setattr(store, 'state', proposed) or []
        rt._living_primary = lambda: None
        rt._poll_wave = lambda: []
        rt._clear_casts = lambda: []
        self.stub_reward_poll(rt)
        rt.emit = lambda *args, **kwargs: None
        rt.tianbofu_notified = False
        rt.dead_at = None

        rt._poll_yulingong()
        rt._poll_yulingong()

        self.assertNotIn(capture['actor'], rt.dungeon_units)
        self.assertEqual(cancelled, ['pending'])
        self.assertIsNone(rt.tianbofu_wave.ground_query)
        self.assertEqual(events.count('boss_start'), 1)

    def test_completed_wood_instance_does_not_respawn_capture_targets(self):
        from tianbofu_dungeon import TianbofuDungeon
        rt = object.__new__(TianbofuDungeon)
        context = dict(id=123, map_id=41001, plane_id=41001, dead=[], phase='complete',
                       yulingong=dict(level=1, node_id=17, wave=0,
                                      wood=dict(phase='failed')))
        store = NS(state=NS(travel={'instance': context}))
        rt.c = NS(active=(NS(entry_skills=None), None, NS(store=store)))
        rt.instance = context['id']
        rt.dungeon_units = {}
        rt.wudu_tracking = None
        rt.clock = lambda: 100
        rt._sample = lambda: ((0, 0, 0, 0), (0, 0, 0, 0))
        rt._poll_feique_landing = lambda: []
        rt.tianbofu_wave = NS(spawn=lambda *args: self.fail('completed instance attempted to respawn'))
        with patch('native_entry_motion.poll', return_value=[]), \
             patch('native_career_target_runtime.tick', return_value=[]), \
             patch('native_career_target_runtime.incoming_ready', return_value=True):
            self.assertEqual(rt._poll_wave(), [])

    def test_wood_event_initial_status_uses_authored_ui_slots(self):
        from tianbofu_dungeon import TianbofuDungeon
        rt = object.__new__(TianbofuDungeon)
        context = dict(plane_id=41001, created=1,
                       yulingong=dict(wood=dict(phase='capture', score=43, rings=2)))
        store = NS(state=NS(travel={'instance': context}))
        rt.c = NS(active=(None, None, NS(store=store)))
        rt.reference_run_started = 100
        rt.clock = lambda: 137
        rt.yulingong_event_status = None
        packet, = rt._wood_event_sync()
        slots = struct.unpack_from('>32i', packet, 24)
        self.assertEqual((slots[2], slots[19], slots[22]), (263, 43, 2))

    def test_wood_timeout_blocks_late_skill_casts(self):
        from tianbofu_dungeon import TianbofuDungeon
        from skill_protocol import decode_cast_request
        from skill_support import build_cast_failure
        rt = object.__new__(TianbofuDungeon)
        context = dict(id=123, map_id=41001, phase='active',
                       yulingong=dict(wood=dict(phase='capture')))
        store = NS(state=NS(travel={'instance': context}, gm_history={}))
        rt.c = NS(active=(None, None, NS(store=store)))
        rt.active = lambda: True
        rt.clock = lambda: 301
        rt.reference_run_started = 1
        with patch('skill_protocol.decode_cast_request',
                   return_value=dict(spell_id=1234, request_flow=5)) as decode, \
             patch('skill_support.build_cast_failure', return_value=b'expired') as failure:
            self.assertEqual(rt.preflight(0x172, b'cast'), [b'expired'])
        decode.assert_called_once_with(b'cast')
        failure.assert_called_once_with(1234, 5)

    def test_wood_scene_reload_resumes_timer_from_saved_instance_time(self):
        from tianbofu_dungeon import TianbofuDungeon

        context = dict(id=123, map_id=41001, plane_id=41001, phase='active', created=1000,
                       dead=[], hp={}, casts=[],
                       yulingong=dict(level=1, node_id=17, camp_pos=5, node_pos=1,
                           training=False, double_drop=0, wave=0,
                           wood=dict(phase='capture', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)))
        store = NS(state=NS(travel={'instance': context}, gm_history={}), wall_clock=lambda: 1150)
        rt = object.__new__(TianbofuDungeon)
        rt.c = NS(active=(None, None, NS(store=store, actor=ACTOR)), npcs=NS(scene=1))
        rt.active = lambda: False
        rt.reset = lambda: None
        rt.clock = lambda: 500
        rt.regular_maps = set()
        rt._camp = lambda: b'camp'
        rt._notice = lambda *_: []
        rt._wood_event_packets = lambda *_: []
        rt.yulingong_event_status = None

        with patch('tianbofu_dungeon.SceneWave', return_value=object()), \
             patch('tianbofu_dungeon.actor_membership', return_value=b'membership'), \
             patch('tianbofu_dungeon.full_data', side_effect=lambda *_args, **kwargs: kwargs['event_ints']) as full_data:
            rt.scene_loaded(context['map_id'])

        self.assertEqual(rt.reference_run_started, 350)
        self.assertEqual(full_data.call_args.kwargs['event_ints'][2], 150)

    def test_yulingong_player_death_marks_wood_event_failed_without_unlocking(self):
        from tianbofu_dungeon import TianbofuDungeon

        context = dict(id=123, map_id=41001, plane_id=41001, phase='active', created=1,
                       dead=[], hp={}, casts=[],
                       yulingong=dict(level=1, node_id=17, wave=0, training=False,
                           camp_pos=5, node_pos=1, double_drop=0,
                           wood=dict(phase='capture', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)))
        store = NS(state=NS(travel={'instance': context, 'yulingong': initial(100)},
                            gm_history={},
                            powers=[(0, 100), (80, 100)]), wall_clock=lambda: 10)
        rt = object.__new__(TianbofuDungeon)
        rt.c = NS(active=(None, None, NS(store=store, actor=ACTOR)))
        rt.instance = 123
        rt.shared_npc = None
        rt.checkpoint = (100, 200, 300, 0)
        rt.dead_at = 9
        rt.clock = lambda: 10
        rt.reference_run_started = 1
        rt.dungeon_units = {}
        rt.tianbofu_notified = False
        rt._commit = lambda proposed: setattr(store, 'state', proposed) or []
        rt._clear_casts = lambda: []
        rt._wood_event_sync = lambda: []
        rt._poll_wave = lambda: []
        self.stub_reward_poll(rt)
        events = []
        rt._wood_event_packets = lambda *names: events.extend(names) or []
        rt.emit = lambda *_args, **_kwargs: None

        packets = rt._poll_yulingong()

        self.assertEqual(store.state.travel['instance']['phase'], 'complete')
        self.assertEqual(store.state.travel['instance']['yulingong']['wood']['phase'], 'failed')
        self.assertEqual(store.state.travel['yulingong']['cleared_nodes'], [])
        self.assertIsNone(rt.dead_at)
        self.assertEqual(events, ['leave'])

    def test_wood_victory_shows_reward_and_stays_in_instance(self):
        from tianbofu_dungeon import TianbofuDungeon

        context = dict(id=123, map_id=41001, plane_id=41001, phase='complete', created=1,
                       dead=[1], casts=[],
                       yulingong=dict(level=1, node_id=17, training=False,
                           camp_pos=5, node_pos=1, double_drop=0,
                           wood=dict(phase='complete', score=70, rings=0, captured=[],
                                     baby_buffs=0, reward_tier='high', boss_actor=1,
                                     reward_until=610)))
        store = NS(state=NS(travel={'instance': context}, powers=[(100, 100)]),
                   wall_clock=lambda: 10)
        rt = object.__new__(TianbofuDungeon)
        rt.c = NS(active=(None, None, NS(store=store, money=lambda: b'money_snapshot')))
        rt.instance = context['id']
        rt.clock = lambda: 10
        rt.reference_run_started = 0
        rt.dungeon_units = {}
        rt.tianbofu_notified = False
        rt.yulingong_phase_notice = 'boss'
        rt.yulingong_event_status = None
        rt.yulingong_reward_spawned = True
        rt._clear_casts = lambda: []
        self.stub_reward_poll(rt)
        rt.emit = lambda *_args, **_kwargs: None
        events = []
        rt._wood_event_packets = lambda *names: events.extend(names) or []

        packets = rt._poll_yulingong()

        self.assertEqual(events, ['boss_reveal', 'reward_panel'])
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets[:2]],
                         [0x138B, 0x439B])
        slots = struct.unpack_from('>32i', packets[0], 24)
        self.assertEqual((slots[2], slots[19], slots[22]), (600, 70, 0))
        self.assertEqual(packets[2:], [b'money_snapshot', wire.forge_data(1, 0)])
        self.assertEqual(context['phase'], 'complete')

    def test_training_finish_does_not_unlock_or_spend_stamina(self):
        value = initial(100)
        self.assertEqual(refreshed(value, 100 + 3 * 864)['stamina'], 103)
        context = dict(id=123, map_id=43001, plane_id=43001, dead=[], phase='active',
                       yulingong=dict(level=1, node_id=1, wave=0, training=True))
        proposed = NS(travel=dict(instance=context, yulingong=value), wallets={})
        rows = battle_rows(context)
        for row in rows:
            actor = actor_id(context['id'], row['boss_id'])
            prepare_death(proposed, rows, actor)
        self.assertEqual(context['phase'], 'complete')
        self.assertEqual(proposed.travel['yulingong']['cleared_nodes'], [])
        self.assertEqual(proposed.wallets, {})

    def test_death_must_be_unique_and_belong_to_current_wave(self):
        context = dict(id=123, map_id=43001, plane_id=43001, dead=[], phase='active',
                       yulingong=dict(level=1, node_id=1, wave=0, training=False))
        rows = battle_rows(context)
        proposed = NS(travel=dict(instance=context, yulingong=initial(100)))
        actor = actor_id(context['id'], rows[0]['boss_id'])
        prepare_death(proposed, rows, actor)
        with self.assertRaisesRegex(ValueError, '重复'):
            prepare_death(proposed, rows, actor)
        water_rows = battle_rows(dict(id=context['id'], map_id=40050, plane_id=40050,
                                      yulingong=dict(level=1, node_id=13, wave=0)))
        with self.assertRaisesRegex(ValueError, '当前波次'):
            prepare_death(proposed, water_rows,
                          actor_id(context['id'], next(row['boss_id'] for row in water_rows
                                                       if row['wave'] == 1)))

    def test_training_double_drop_rejects_before_reserving_stamina(self):
        for training in (1,):
            with self.subTest(training=training), tempfile.TemporaryDirectory() as temp:
                mall = TestMall(Path(temp) / 'role.json', policies=dict(POLICIES))
                role = dict(ROLE, level=130)
                c = NS(role=role, active=(None, None, mall), session_nonce='ylg-options',
                       scene_ready=True, dungeon=object(), npcs=NS(scene=1, map_id=10012))
                transfers = []
                def begin(location, *, prepare, instance_id=0):
                    transfers.append(location)
                    return []
                c.travel = Travel(mall, role, c.session_nonce, lambda *a, **k: None,
                                  begin, dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0))
                c.instances = Instances(mall, role, c.travel, c.npcs, c.session_nonce, lambda *a, **k: None)
                service = Yulingong(c, lambda *a, **k: None, wall_clock=lambda: 1000)
                before = copy.deepcopy(mall.store.state)
                body = struct.pack('>4iB', 1, 0, 0, 1, training)
                packets = service.handle_request(wire.CHALLENGE, request(wire.CHALLENGE, body, tick=training + 1))
                self.assertEqual(packets[0], wire.challenge_reply(1, 1, 1, -1, ACTOR))
                self.assertEqual(mall.store.state, before)
                self.assertEqual(transfers, [])

    def test_native_challenge_reserves_stamina_with_instance_entry(self):
        with tempfile.TemporaryDirectory() as temp:
            mall = TestMall(Path(temp) / 'role.json', policies=dict(POLICIES))
            role = dict(ROLE, level=130)
            events = []
            c = NS(role=role, active=(None, None, mall), session_nonce='ylg-test',
                   scene_ready=True, dungeon=object(), npcs=NS(scene=1, map_id=10012))
            begin = lambda location, *, prepare, instance_id=0: [b'scene'] if prepare else []
            c.travel = Travel(mall, role, c.session_nonce, lambda *a, **k: None,
                              begin, dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0))
            c.instances = Instances(mall, role, c.travel, c.npcs, c.session_nonce,
                                    lambda event, **kw: events.append((event, kw)))
            service = Yulingong(c, lambda *a, **k: None, wall_clock=lambda: 1000)
            body = struct.pack('>4iB', 1, 0, 0, 0, 0)
            packets = service.handle_request(wire.CHALLENGE, request(wire.CHALLENGE, body))
            self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), wire.CHALLENGE_REPLY)
            self.assertIn(b'scene', packets)
            self.assertEqual(mall.store.state.travel['yulingong']['stamina'], 80)
            self.assertEqual(mall.store.state.travel['instance']['phase'], 'loading')
            c.travel.cancel_pending()
            self.assertEqual(mall.store.state.travel['yulingong']['stamina'], 100)
            self.assertIsNone(mall.store.state.travel['instance'])
            inner = request(wire.CHALLENGE, body, tick=2)
            service.handle_request(wire.CHALLENGE, inner)
            self.assertTrue(c.travel.loaded(43001, 2))
            self.assertEqual(mall.store.state.travel['yulingong']['stamina'], 80)
            self.assertEqual(mall.store.state.travel['instance']['phase'], 'active')
            c.instances.before_leave = lambda: []
            quit_inner = request(wire.QUIT, struct.pack('>i', 0))
            quit_packets = service.handle_request(wire.QUIT, quit_inner)
            self.assertEqual(int.from_bytes(quit_packets[0][4:8], 'big'), wire.QUIT_REPLY)
            self.assertIsNone(mall.store.state.travel['instance'])
            return_map = mall.store.state.travel['pending']['target']['map_id']
            self.assertTrue(c.travel.loaded(return_map, 3))
            c.scene_ready = True
            mall.store.state.travel['yulingong']['cleared_nodes'] = [1]
            mall.store.state.travel['yulingong']['local']['cycles']['1']['cleared_nodes'] = [1]
            next_body = struct.pack('>4iB', 1, 0, 1, 0, 0)
            next_packets = service.handle_request(
                wire.CHALLENGE, request(wire.CHALLENGE, next_body, tick=4))
            self.assertEqual(int.from_bytes(next_packets[0][4:8], 'big'), wire.CHALLENGE_REPLY)
            next_context = mall.store.state.travel['instance']
            self.assertIsNotNone(next_context, next_packets)
            self.assertEqual((next_context['map_id'], next_context['plane_id'],
                              next_context['yulingong']['node_id']), (43002, 43002, 2))
            self.assertEqual(next_context['location'], dict(map_id=43002, x=208639,
                                                             y=293454, z=65372,
                                                             layer=0, direction=0.0))
            self.assertTrue(c.travel.loaded(43002, 4))
            self.assertEqual(len(battle_rows(next_context)), 200)

    def test_active_yulingong_instance_resumes_after_service_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            mall = TestMall(Path(temp) / 'role.json', policies=dict(POLICIES))
            location = dict(map_id=43001, x=208639, y=293454, z=65372,
                            layer=0, direction=0.0)
            context = dict(id=123, map_id=43001, plane_id=43001, origin=location.copy(),
                           location=location.copy(), created=1000, phase='active',
                           session='old-session', hp={'55': [10, 20]}, dead=[], casts=[],
                           yulingong=dict(level=1, camp_pos=1, node_pos=1, node_id=1,
                                          training=False, double_drop=0, wave=0))
            proposed = copy.deepcopy(mall.store.state)
            proposed.travel['instance'] = context
            proposed.travel['yulingong'] = dict(stamina=80, stamina_at=1000, cleared_nodes=[], forge_total_score=0)
            mall.store._commit(proposed)
            events = []

            travel = Travel(mall, dict(ROLE, actor_id=ACTOR), 'new-session',
                            lambda event, **fields: events.append((event, fields)),
                            lambda *_args, **_kwargs: [], location)

            restored = mall.store.state.travel['instance']
            self.assertEqual(travel.restored_instance_id, context['id'])
            self.assertEqual(travel.location, location)
            self.assertEqual((restored['session'], restored['hp'], restored['dead']),
                             ('new-session', {'55': [10, 20]}, []))
            self.assertEqual(mall.store.state.travel['yulingong']['stamina'], 80)
            self.assertEqual(events[0][0], 'instance_disconnect_resume_pending')

    def test_claimed_wood_reward_does_not_respawn_after_reconnect(self):
        import dungeon_journal
        from intro_protocol import build_generic_event
        from static.dungeons.designer_event_protocol import actor_membership
        from tianbofu_dungeon import TianbofuDungeon
        from yulingong_catalog import wood_event

        for status in ('pending', 'delivered'):
            with self.subTest(reward_status=status), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / 'role.json'
                mall = TestMall(path, policies=dict(POLICIES))
                mall.store.wall_clock = lambda: 1500
                origin = dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0.0)
                location = dict(origin, map_id=41001)
                captured = [actor_id(123, slot) for slot in (10, 11, 12, 30)]
                context = dict(id=123, map_id=41001, plane_id=41001,
                    origin=origin, location=location, created=1000, phase='complete',
                    session='old-session', hp={}, dead=[], casts=[],
                    yulingong=dict(level=1, camp_pos=5, node_pos=1, node_id=17, wave=1,
                        training=False, double_drop=0,
                        wood=dict(phase='complete', score=80, rings=1, captured=captured,
                            baby_buffs=4, reward_tier='high', reward_until=1600)))
                boss = next(row for row in battle_rows(context) if row['template_id'] == 2692003)
                boss_actor = actor_id(context['id'], boss['boss_id'])
                context['dead'] = [*captured, boss_actor]
                context['yulingong']['wood']['boss_actor'] = boss_actor
                proposed = copy.deepcopy(mall.store.state)
                proposed.travel['instance'] = context
                proposed.travel['yulingong'] = dict(stamina=80, stamina_at=1000, cleared_nodes=[17], forge_total_score=0)
                key, created = dungeon_journal.enqueue(proposed, 'yulingong:123:17', 41001, 17,
                    [dict(template=1000928, count=1, bound=True)], now=1100)
                self.assertTrue(created)
                if status == 'delivered':
                    del proposed.travel['dungeons']['pending'][key]
                    proposed.travel['dungeons']['delivered'].append(key)
                mall.store._commit(proposed)

                mall = TestMall(path, policies=dict(POLICIES))
                mall.store.wall_clock = lambda: 1500
                saved_journal = copy.deepcopy(mall.store.state.travel['dungeons'])
                travel = Travel(mall, dict(ROLE, actor_id=ACTOR), 'new-session',
                                lambda *_args, **_kwargs: None,
                                lambda *_args, **_kwargs: [], origin)
                restored = mall.store.state.travel['instance']
                self.assertEqual(travel.restored_instance_id, 123)
                self.assertEqual(travel.location, location)
                self.assertEqual(restored['session'], 'new-session')
                self.assertEqual(restored['yulingong']['wood']['reward_until'], 1600)

                rt = object.__new__(TianbofuDungeon)
                rt.c = NS(active=(None, None, mall), npcs=NS(scene=1))
                rt.active = lambda: False
                rt.reset = lambda: None
                rt.clock = lambda: 500
                rt.regular_maps = set()
                rt.dungeon_units = {}
                rt.tianbofu_notified = False
                rt.yulingong_phase_notice = None
                rt.yulingong_event_status = None
                rt.yulingong_reward_spawned = False
                rt.yulingong_reward_wave = None
                rt._camp = lambda: b'camp'
                rt._notice = lambda *_: []
                rt._clear_casts = lambda: []
                rt._sample = lambda: ((0, 0, 0, 0), (0, 0, 100, 0))
                rt.emit = lambda *_args, **_kwargs: None
                self.stub_reward_poll(rt)

                with patch('tianbofu_dungeon.SceneWave') as wave, \
                     patch.object(rt, '_wood_event_packets', wraps=rt._wood_event_packets) as callbacks:
                    scene_packets = rt.scene_loaded(41001)
                    packets = rt._poll_yulingong()
                    wave.assert_called_once_with(rt, 0)
                    wave.return_value.spawn.assert_not_called()
                    callbacks.assert_called_once_with('leave')

                event = wood_event(41001)
                self.assertEqual(scene_packets, [b'camp', actor_membership(ACTOR, event['logic_id']),
                    build_generic_event(0, event['logic_id'], event['callbacks']['leave'])])
                self.assertEqual(packets, [wire.finished(1, 5, 1, True, 500, 5, 0, False),
                                           mall.money(), wire.forge_data(1, 0)])
                self.assertEqual(rt.dungeon_units, {})
                self.assertTrue(rt.yulingong_reward_spawned)
                self.assertEqual(rt.yulingong_phase_notice, 'closed')
                self.assertEqual(mall.store.state.travel['dungeons'], saved_journal)

    def test_wood_entry_loads_and_timeout_state_passes_store_validation(self):
        import copy
        with tempfile.TemporaryDirectory() as temp:
            mall = TestMall(Path(temp) / 'role.json', policies=dict(POLICIES))
            mall.store.wall_clock = lambda: 1100
            role = dict(ROLE, level=130)
            c = NS(role=role, active=(None, None, mall), session_nonce='ylg-wood',
                   scene_ready=True, dungeon=object(), npcs=NS(scene=1, map_id=10012))
            begin = lambda location, *, prepare, instance_id=0: [b'scene'] if prepare else []
            c.travel = Travel(mall, role, c.session_nonce, lambda *a, **k: None,
                              begin, dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0))
            c.instances = Instances(mall, role, c.travel, c.npcs, c.session_nonce, lambda *a, **k: None)
            service = Yulingong(c, lambda *a, **k: None, wall_clock=lambda: 1000)
            packets = service.handle_request(wire.CHALLENGE, request(
                wire.CHALLENGE, struct.pack('>4iB', 1, 4, 0, 0, 0)))
            self.assertIn(b'scene', packets)
            self.assertTrue(c.travel.loaded(41001, 2))
            proposed = copy.deepcopy(mall.store.state)
            context = proposed.travel['instance']
            self.assertEqual(context['created'], 1100)
            self.assertEqual((context['phase'], context['yulingong']['wood']['phase']),
                             ('active', 'capture'))
            timed_out = copy.deepcopy(context)
            timed_out['phase'] = 'complete'
            timed_out['yulingong']['wood']['phase'] = 'failed'
            from travel_state import instance as validate_instance
            validate_instance(timed_out, source_version=FORGE_SAVE_VERSION)

    def test_wire_challenge_and_finish_layouts(self):
        from yulingong_catalog import resources
        slots = resources()['level_nodes']['1']
        query = wire.query(1, 1, [], 100, slots, [[21]])
        self.assertEqual(len(query), 918)
        self.assertEqual(struct.unpack_from('>5i', query, 12), (1, 0, 0, 1, 6))
        # 首字段来自进度；无词缀品质为白色0，挑战次数来源仍待修复。
        self.assertEqual(struct.unpack_from('>4i', query, 36), (2, 0, 0, 0))
        completed = wire.query(1, 1, [21], 100, slots, [[21]])
        self.assertEqual(struct.unpack_from('>2i', completed, 12), (1, 1))
        branch_masters = [[21], [42], [63], [84], [105], [126], [147], [168], [189], [3410],
                          list(range(3501, 3511))]
        branch = wire.query(102, 11, [], 100, resources()['level_nodes']['102'], branch_masters)
        self.assertEqual(struct.unpack_from('>2i', branch, 12), (11, 0))
        self.assertEqual(struct.unpack_from('>11i', branch, 20), (0,) * 11)
        self.assertEqual(struct.unpack_from('>2i', branch, 64), (102, 6))
        recon = wire.recon(1, 1, 1, 1, [])
        self.assertEqual(len(recon), 52)
        self.assertEqual(struct.unpack_from('>8i', recon, 12), (1, 0, 0, 0, 2, 0, 0, 0))
        reply = wire.challenge_reply(1, 1, 1, 0, ACTOR)
        self.assertEqual(len(reply), 36)
        self.assertEqual(struct.unpack_from('>4iQ', reply, 12), (1, 0, 0, 0, ACTOR))
        finish = wire.finished(1, 1, 1, True, 12, 170, 0, False)
        self.assertEqual(len(finish), 41)
        self.assertEqual(struct.unpack_from('>7iB', finish, 12), (1, 0, 0, 1, 12, 170, 0, 0))

    def test_finished_battle_uses_yulingong_packet(self):
        from tianbofu_dungeon import TianbofuDungeon
        rt = object.__new__(TianbofuDungeon)
        rt.dungeon_units = {}
        rt.clock = lambda: 10
        context = dict(id=123, map_id=43001, plane_id=43001, created=1, dead=[1], phase='complete',
                       casts=[], yulingong=dict(level=1, node_id=1, camp_pos=1, node_pos=1,
                                                double_drop=0, training=False))
        rt.instance = 123
        rt.rows = [object()]
        rt.tianbofu_notified = False
        store = NS(state=NS(travel={'instance': context}, powers=[(100, 100)]), wall_clock=lambda: 10)
        rt.c = NS(active=(None, None, NS(store=store, money=lambda: b'money_snapshot')))
        rt._clear_casts = lambda: []
        self.stub_reward_poll(rt)
        rt.emit = lambda *args, **kwargs: None
        packets = rt._poll_yulingong()
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x439B)
        self.assertEqual(len(packets[0]), 41)
        self.assertEqual(packets[1:], [b'money_snapshot', wire.forge_data(1, 0)])

    def test_fixed_reward_money_type_27_uses_its_original_snapshot_slot(self):
        from native_mall import Mall
        from money_protocol import build_money_sync

        mall = object.__new__(Mall)
        mall.money_template = build_money_sync(ACTOR, (0,) * 38)
        mall.store = NS(state=NS(wallets={'native_money_27': 200,
                                           'bound_points': 0, 'score': 0}))
        packet = mall.money()

        self.assertEqual(int.from_bytes(packet[20 + 27 * 8:28 + 27 * 8], 'big'), 200)


if __name__ == '__main__':
    unittest.main()
