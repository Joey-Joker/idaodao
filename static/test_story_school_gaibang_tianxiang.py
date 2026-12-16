"""丐帮、天香开场的阵营、触发、离场重入与临时角色连续回放。"""
import copy
from types import SimpleNamespace as NS
import unittest

from camp_protocol import CAMP_INFO_SYNC, decode_camp_info_body
from native_dungeon_runtime import DungeonRuntime
from native_world_npcs import npc_actor_id
from story_opening import SCHOOLS
from story_places import SCHOOL_SCENES
import story_gaibang as gaibang
import story_gaibang_ancestral as ancestral
import story_gaibang_rescue as rescue
from story_tianxiang import TianxiangValley
from story_tianxiang_festival import FlowerFestival, UmbrellaDuel


class SchoolOpeningTests(unittest.TestCase):
    def scene(self, career, map_id, step, controller):
        spec = SCHOOL_SCENES[map_id]
        state = NS(story_opening=dict(quest=spec.quest, bits=step),
                   travel=dict(pending=None, instance=dict(phase='active', created=100)),
                   powers={0: (100, 100)})
        store = NS(state=state, wall_clock=lambda: 100)
        store._commit = lambda proposed: setattr(store, 'state', proposed)
        clock = NS(now=100.)
        points = {}
        for row in SCHOOLS[career]['scene_npcs'].get(str(map_id), {}).get('npcs', []):
            point = dict(copy.deepcopy(row), actor=npc_actor_id(map_id, row['instance_id']),
                         x=row['position']['x'], y=row['position']['y'])
            points[str(row['instance_id'])] = point
        world = NS(points=points, visible={p['actor'] for p in points.values()}, talking=None,
                   heights={key: 500 for key in points},
                   height_details={key: dict(wire_z=500, physical_z=1000, z_factor=2) for key in points},
                   position=(0, 0, 500, 0))
        world._refresh_native_position = lambda: dict(position=world.position,
            physical_position=(world.position[0], world.position[1], 1000))
        instances = NS(designer_instance=None, designer_logic=None, _leave=lambda token: [token])
        d = NS(store=store, c=NS(npcs=world, instances=instances), instance=1,
               context=state.travel['instance'], mall=NS(actor=0x10000034fa033), rows=[],
               dungeon_units={}, clock=lambda: clock.now, _sample=lambda: None)
        d._camp = lambda rows=None: DungeonRuntime._camp(d, rows)
        return controller(d, spec), d, clock

    def camp(self, packets):
        snapshots = [p for p in packets if int.from_bytes(p[4:8], 'big') == CAMP_INFO_SYNC]
        self.assertEqual(len(snapshots), 1)
        return decode_camp_info_body(snapshots[0][12:])

    def persisted_scene(self, career, map_id, step, controller):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from native_purchase_store import PurchaseStore
        from story_opening import PAID, story_path

        event, d, clock = self.scene(career, map_id, step, controller)
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = PurchaseStore(Path(temporary.name) / 'scene.json', 1001, {},
                              wall_clock=lambda: 1000, mono_clock=lambda: 100)
        state = copy.deepcopy(store.state)
        path = story_path(event.spec.quest)
        state.story_opening = dict(quest=event.spec.quest, bits=step, since=1000, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(event.spec.quest)] if qid in PAID])
        origin = dict(map_id=10002, x=0, y=0, z=0, layer=0, direction=0.)
        location = dict(origin, map_id=map_id)
        state.travel['location'] = location
        state.travel['instance'] = dict(id=1, plane_id=event.spec.plane, map_id=map_id,
            created=1000, phase='active', session='school-retry-test', hp={}, dead=[], casts=[],
            origin=origin, location=location)
        store._commit(state)
        d.store, d.context = store, store.state.travel['instance']
        return event, d, clock

    def test_dialogue_save_failure_retries_finished_cue_in_same_session(self):
        from unittest.mock import patch
        from native_purchase_store import PurchaseStore
        from story_chonghua import ChonghuaStory, READ
        from story_xingluo import XingluoStory, NOTICE
        from story_miyun import MiyunStory, WATCH

        cases = ((3, 11900, gaibang.DISPUTE, gaibang.JixianHall),
                 (3, 11902, gaibang.GREEN_PARLEY, gaibang.BambooPavilion),
                 (3, 11903, rescue.RESCUE_OPENING, rescue.DragonMouthRescue),
                 (3, 11904, ancestral.PARLEY, ancestral.AncestralHall),
                 (3, 11905, gaibang.NIGHT_START, gaibang.EldersHall),
                 (7, 13900, 3, TianxiangValley), (7, 13901, READ, ChonghuaStory),
                 (7, 13902, NOTICE, XingluoStory), (7, 13904, WATCH, MiyunStory),
                 (7, 13905, 3, UmbrellaDuel), (7, 13910, 0, FlowerFestival))
        for career, map_id, initial, controller in cases:
            for step in dict.fromkeys((initial, SCHOOL_SCENES[map_id].done - 1)):
                with self.subTest(controller=controller.__name__, step=step):
                    event, d, clock = self.persisted_scene(career, map_id, step, controller)
                    store = d.store
                    d.c.npcs.talking = next(iter(d.c.npcs.visible), None)
                    speaker = d.c.npcs.talking
                    self.assertEqual(event.dialogue([(1, [b'final-cue'])]), [b'final-cue'])
                    deadline = event.next_line
                    clock.now = deadline
                    saved, before = store.path.read_bytes(), copy.deepcopy(store.state)
                    poll = event.poll if controller in (gaibang.EldersHall, FlowerFestival) else (
                        lambda: event.poll(lambda: []))
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('school story save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'school story save failed'):
                            poll()
                    write.assert_called_once()
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(store.state, before)
                    self.assertEqual(d.c.npcs.talking, speaker)
                    self.assertEqual(event.next_line, deadline)
                    self.assertFalse(event.lines)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state.story_opening,
                                     before.story_opening)
                    with patch.object(event, 'dialogue', side_effect=AssertionError('finished dialogue replayed')):
                        poll()
                    self.assertEqual(event.step, step + 1)
                    if event.step != event.spec.done:
                        self.assertEqual(event.next_line, 0)
                    self.assertIsNone(d.c.npcs.talking)
                    expected = 'complete' if event.step == event.spec.done else 'active'
                    self.assertEqual(store.state.travel['instance']['phase'], expected)
                    loaded = PurchaseStore(store.path, store.actor, store.policies).state
                    self.assertEqual(loaded.story_opening, store.state.story_opening)
                    self.assertEqual(loaded.travel, store.state.travel)
                    if event.step == event.spec.done:
                        saved = store.path.read_bytes()
                        self.assertEqual(len(poll()), 1)
                        self.assertEqual(store.path.read_bytes(), saved)

    def test_gaibang_finished_track_save_failure_retries_without_restarting(self):
        from unittest.mock import patch
        from native_purchase_store import PurchaseStore

        cases = ((11900, gaibang.JixianHall, 'tracks',
                  (gaibang.APPROACH, gaibang.MO_ARRIVES, gaibang.DEPART)),
                 (11902, gaibang.BambooPavilion, 'tracks',
                  (gaibang.GREEN_FOLLOW, gaibang.GREEN_ARRIVAL, gaibang.GREEN_ROUTE)),
                 (11903, rescue.DragonMouthRescue, 'track',
                  (rescue.RESCUE_ARRIVAL, rescue.RESCUE_DESCENT)),
                 (11904, ancestral.AncestralHall, 'track',
                  (ancestral.FOLLOW, ancestral.WITHDRAW, ancestral.MEETING, ancestral.DISMISS)))
        for map_id, controller, attribute, steps in cases:
            for step in steps:
                with self.subTest(controller=controller.__name__, step=step):
                    event, d, clock = self.persisted_scene(3, map_id, step, controller)
                    event.poll(lambda: [])
                    track = getattr(event, attribute)
                    self.assertIsNotNone(track)
                    clock.now += max(times[-1] for times in track.times.values()) + 1
                    saved = d.store.path.read_bytes()
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('school track save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'school track save failed'):
                            event.poll(lambda: [])
                    write.assert_called_once()
                    self.assertEqual(d.store.path.read_bytes(), saved)
                    self.assertEqual(event.step, step)
                    self.assertIs(getattr(event, attribute), track)
                    positions = {slot: (d.c.npcs.points[slot]['x'], d.c.npcs.points[slot]['y'])
                                 for slot in track.routes}
                    with patch(controller.__module__ + '.SceneTracks',
                               side_effect=AssertionError('finished route restarted')):
                        event.poll(lambda: [])
                    self.assertEqual(event.step, step + 1)
                    self.assertIsNone(getattr(event, attribute))
                    self.assertEqual({slot: (d.c.npcs.points[slot]['x'], d.c.npcs.points[slot]['y'])
                                      for slot in track.routes}, positions)
                    loaded = PurchaseStore(d.store.path, d.store.actor, d.store.policies).state
                    self.assertEqual(loaded.story_opening, d.store.state.story_opening)

    def test_umbrella_resume_restores_hostile_camp_before_spawn(self):
        event, d, clock = self.scene(7, 13905, 2, UmbrellaDuel)
        info = self.camp(event.start())
        self.assertTrue(info.hostile(9))
        self.assertEqual(info.prestige_values[9], -1200)
        self.assertFalse(event.poll(lambda: []))
        self.assertEqual(event.step, 2)
        self.assertFalse(d.dungeon_units)

    def test_umbrella_enters_and_clears_hostile_camp(self):
        event, d, clock = self.scene(7, 13905, 1, UmbrellaDuel)
        event.start()
        event.advance()
        self.assertTrue(self.camp(event.poll(lambda: [])).hostile(9))
        with self.assertRaises(ValueError):
            event.defeated(d.store.state.story_opening, 2476)
        event.defeated(d.store.state.story_opening, 2477)
        self.assertEqual(event.step, 3)
        self.assertFalse(self.camp(event.poll(lambda: [])).hostile(9))
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == CAMP_INFO_SYNC
                             for p in event.poll(lambda: [])))
        event, d, clock = self.scene(7, 13905, 2, UmbrellaDuel)
        event.start()
        self.assertFalse(self.camp(event.leave()).hostile(9))

    def test_valley_follow_requires_destination_layer_and_radius(self):
        for step, (x, y) in ((4, (69546, 117588)), (5, (86691, 115780))):
            with self.subTest(step=step):
                event, d, clock = self.scene(7, 13900, step, TianxiangValley)
                event.walkers = {slot: NS(arrived=True, poll=lambda: []) for slot in event.routes[step]}
                for position in ((x, y, 500, 1), (x + 500, y, 500, 0)):
                    d.c.npcs.position = position
                    event.poll(lambda: [])
                    self.assertEqual(event.step, step)
                    self.assertFalse(event.next_line)
                d.c.npcs.position = (x, y, 500, 0)
                d.store.state.powers[0] = (0, 100)
                event.poll(lambda: [])
                self.assertEqual(event.step, step)
                self.assertFalse(event.next_line)
                d.store.state.powers[0] = (100, 100)
                d.c.npcs.position = (x + 499, y, 500, 0)
                self.assertIn(event.cue(event.speeches[step][0][1], d.c.npcs.points['2438']['actor']),
                              event.poll(lambda: []))
                self.assertTrue(event.next_line)

    def test_valley_sparring_keeps_original_order_while_down(self):
        expected = ((1, 0, 2430, 20119006), (2, 1, 2429, 20119005))
        for step, index, slot, template in expected:
            with self.subTest(step=step):
                event, d, _ = self.scene(7, 13900, step, TianxiangValley)
                self.assertEqual([(row['boss_id'], row['template_id']) for row in d.rows],
                                 [(2430, 20119006), (2429, 20119005)])
                self.assertEqual(d.index, index)
                self.assertEqual((d.rows[index]['boss_id'], d.rows[index]['template_id']),
                                 (slot, template))
                d.store.state.powers[0] = (0, 100)
                calls = []
                event.poll(lambda: calls.append(step) or [])
                self.assertEqual(calls, [step])
                self.assertEqual(event.step, step)

    def test_valley_routes_and_dialogue_resume_at_each_checkpoint(self):
        for step in (0, 3, 4, 5):
            with self.subTest(step=step):
                event, d, clock = self.scene(7, 13900, step, TianxiangValley)
                for slot, route in event.routes.get(step, {}).items():
                    point = d.c.npcs.points[str(slot)]
                    self.assertEqual((point['x'], point['y']), route[0][:2])
                center = (69546, 117588) if step == 4 else (86691, 115780)
                d.c.npcs.position = (*center, 500, 0)
                for _ in range(100):
                    event.poll(lambda: [])
                    if event.step != step:
                        break
                    clock.now = max(clock.now + 20, event.next_line)
                self.assertEqual(event.step, step + 1)
                self.assertEqual(d.store.state.travel['instance']['phase'],
                                 'complete' if step == 5 else 'active')
                resumed, again, _ = self.scene(7, 13900, event.step, TianxiangValley)
                self.assertEqual(resumed.step, event.step)
                self.assertEqual(again.index, min(2, max(event.step - 1, 0)))

    def test_gaibang_reentry_restores_cast_positions(self):
        cases = (
            (11900, gaibang.LISTEN, gaibang.JixianHall, ('1', '2', '3', '4', '11')),
            (11902, gaibang.GREEN_FAREWELL, gaibang.BambooPavilion,
             ('4', *gaibang.GREEN_ARRIVALS, '170')),
            (11903, rescue.RESCUE_REPORT, rescue.DragonMouthRescue, ('3',)),
            (11904, ancestral.SECRET, ancestral.AncestralHall, ('49', '50')),
            (11904, ancestral.COUNTDOWN, ancestral.AncestralHall, ('47', '49', '50')),
        )
        for map_id, step, controller, slots in cases:
            with self.subTest(map_id=map_id, step=step):
                event, d, clock = self.scene(3, map_id, step, controller)
                stage = SCHOOLS[3]['stages'][str(event.spec.quest)]
                for slot in slots:
                    point = d.c.npcs.points[slot]
                    end = stage['tracks'][slot][-1]
                    self.assertEqual((point['x'], point['y'], point['layer']), (end[0], end[1], end[3]))
                if map_id == 11904:
                    point = d.c.npcs.points['1']
                    self.assertEqual((point['x'], point['y']), tuple(stage['tracks']['1'][3][:2]))

    def test_gaibang_partial_combat_survives_reentry_and_rejects_duplicate_deaths(self):
        cases = ((11900, gaibang.FIGHT, gaibang.AFTERMATH, gaibang.JixianHall, range(2, 11)),
                 (11902, gaibang.GREEN_FIGHT, gaibang.GREEN_ESCAPE, gaibang.BambooPavilion, range(5, 28)),
                 (11903, rescue.RESCUE_AMBUSH, rescue.RESCUE_THREAT, rescue.DragonMouthRescue, range(171, 195)),
                 (11904, ancestral.GUARDS, ancestral.BOSS, ancestral.AncestralHall, range(37, 45)))
        for map_id, start, end, controller, slots in cases:
            with self.subTest(map_id=map_id):
                event, d, clock = self.scene(3, map_id, start, controller)
                first, *remaining = slots
                event.defeated(d.store.state.story_opening, first)
                saved = copy.deepcopy(d.store.state.story_opening)
                with self.assertRaises(ValueError):
                    event.defeated(d.store.state.story_opening, first)
                self.assertEqual(d.store.state.story_opening, saved)
                resumed, again, _ = self.scene(3, map_id, saved['bits'], controller)
                for slot in remaining:
                    resumed.defeated(again.store.state.story_opening, slot)
                self.assertEqual(resumed.step, end)

    def test_gaibang_jixian_out_of_order_reentry_clears_camp_on_final_death_exit(self):
        event, d, _ = self.scene(3, 11900, gaibang.FIGHT, gaibang.JixianHall)
        self.assertTrue(self.camp(event.start()).hostile(14))
        for slot in (10, 3, 8, 2, 9, 4, 7, 5):
            event.defeated(d.store.state.story_opening, slot)
        saved = copy.deepcopy(d.store.state.story_opening)

        resumed, again, _ = self.scene(3, 11900, saved['bits'], gaibang.JixianHall)
        self.assertTrue(self.camp(resumed.start()).hostile(14))
        resumed.defeated(again.store.state.story_opening, 6)
        self.assertEqual(resumed.step, gaibang.AFTERMATH)
        self.assertFalse(self.camp(resumed.leave()).hostile(14))

    def test_gaibang_reentry_keeps_all_required_speakers_visible(self):
        from native_world_npcs import WorldNpcs

        cases = ((11900, gaibang.JixianHall,
                  {gaibang.PLEAD: gaibang.PLEA, gaibang.DISPUTE: gaibang.QUARREL,
                   gaibang.AFTERMATH: ((0, 2084, 2), (0, 2090, 1)), gaibang.LISTEN: gaibang.ARRANGEMENT}),
                 (11902, gaibang.BambooPavilion, gaibang.GREEN_LINES),
                 (11903, rescue.DragonMouthRescue, rescue.LINES),
                 (11904, ancestral.AncestralHall, ancestral.LINES),
                 (11905, gaibang.EldersHall, gaibang.NIGHT_LINES))
        for map_id, controller, speeches in cases:
            for step, lines in speeches.items():
                with self.subTest(map_id=map_id, step=step):
                    event, d, clock = self.scene(3, map_id, step, controller)
                    world = d.c.npcs
                    world.story_progress = lambda: event.step
                    for _, _, slot in lines:
                        if slot:
                            self.assertTrue(WorldNpcs._story_visible(world, world.points[str(slot)]), slot)

    def test_gaibang_area_checkpoints_require_correct_layer(self):
        cases = ((11902, gaibang.BambooPavilion, gaibang.GREEN_AREAS),
                 (11903, rescue.DragonMouthRescue, rescue.AREAS),
                 (11904, ancestral.AncestralHall, ancestral.AREAS))
        for map_id, controller, areas in cases:
            for step, area in areas.items():
                with self.subTest(map_id=map_id, step=step):
                    event, d, clock = self.scene(3, map_id, step, controller)
                    d._sample = lambda: ((area['x'], area['y'], 1000, 1), (area['x'], area['y'], 500, 1))
                    event.poll(lambda: [])
                    self.assertEqual(event.step, step)
                    self.assertFalse(event.next_line)
                    d._sample = lambda: ((area['x'], area['y'], 1000, 0), (area['x'], area['y'], 500, 0))
                    event.poll(lambda: [])
                    if map_id == 11903 and step == rescue.RESCUE_THREAT:
                        self.assertTrue(event.next_line)
                    else:
                        self.assertEqual(event.step, step + 1)

    def test_gaibang_and_festival_completed_scenes_only_leave(self):
        cases = ((3, 11900, gaibang.JixianHall), (3, 11902, gaibang.BambooPavilion),
                 (3, 11903, rescue.DragonMouthRescue), (3, 11904, ancestral.AncestralHall),
                 (3, 11905, gaibang.EldersHall), (7, 13900, TianxiangValley),
                 (7, 13905, UmbrellaDuel), (7, 13910, FlowerFestival))
        for career, map_id, controller in cases:
            with self.subTest(map_id=map_id):
                event, d, clock = self.scene(career, map_id, SCHOOL_SCENES[map_id].done, controller)
                packets = event.poll() if controller in (gaibang.EldersHall, FlowerFestival) else event.poll(lambda: [])
                self.assertEqual(len(packets), 1)
                self.assertIsInstance(packets[0], bytes)
                self.assertEqual(event.step, event.spec.done)



    def test_instance_owned_camp_scope_initializes_and_tracks_loaded_scene(self):
        from native_instances import Instances

        context = dict(id=1, map_id=13905, plane_id=518305, phase='active',
                       created=100, hp={}, dead=[], casts=[])
        mall = NS(actor=0x10000034fa033,
                  store=NS(state=NS(travel=dict(instance=context))))
        world = NS(scene='camp-scene')
        manager = Instances(mall, dict(actor_id=mall.actor), NS(disconnected_instance=None), world,
                            'camp-fixture', lambda *args, **kwargs: None)
        self.assertIsNone(manager.camp_scope)
        self.assertFalse(self.camp(manager.scene_loaded(13905)).hostile(9))
        self.assertEqual(manager.camp_scope, ('camp-scene', 13905, 1))
        self.assertFalse(manager.scene_loaded(13905))
        world.scene = 'new-camp-scene'
        self.assertFalse(self.camp(manager.scene_loaded(13905)).hostile(9))
        self.assertEqual(manager.camp_scope, ('new-camp-scene', 13905, 1))
        context['phase'] = 'complete'
        self.assertFalse(self.camp(manager.scene_loaded(13905)).hostile(9))
        self.assertIsNone(manager.camp_scope)
        mall.store.state.travel['instance'] = None
        self.assertFalse(self.camp(manager.scene_loaded(99999)).hostile(9))


class InstanceCampTests(unittest.TestCase):
    def setUp(self):
        from static.test_story_opening import OpeningTests

        self.flow = OpeningTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.flow.use_expanded_dungeon_rules()
        self.flow.start(7)
        self.c = self.flow.session
        self.addCleanup(self.c.close)
        self.client_camp = None

    def receive(self, packets):
        snapshots = []
        for packet in packets:
            self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
            if int.from_bytes(packet[4:8], 'big') == CAMP_INFO_SYNC:
                self.client_camp = decode_camp_info_body(packet[12:])
                snapshots.append(self.client_camp)
        return snapshots

    def load(self, map_id):
        import struct

        packets = self.flow.send(0xd47, struct.pack('>III', map_id, 0, 0))
        self.receive(packets)
        return packets

    def umbrella(self):
        import struct
        from gm_online_level import OnlineLevel
        from story_opening import PAID, story_path

        OnlineLevel(self.c)(self.c.active[2], self.c.role,
                           dict(action='set_level', level=10), 'a'*32)
        state = copy.deepcopy(self.flow.store.state)
        path = story_path(32421)
        state.story_opening.update(quest=32421, bits=2, receipt=[
            f"{'a'*32}.{qid:064x}" for qid in path[:path.index(32421)] if qid in PAID])
        self.flow.store._commit(state)
        school = SCHOOLS[7]
        self.c.travel.story_transfer(school['transfer'], school['destination'])
        self.load(10002)
        self.guide = self.flow.meet(2407, [1011901900])
        self.receive(self.flow.send(0x151a, struct.pack('>QiI', self.guide, 1011901903, 0)))
        packets = self.load(13905)
        self.assertTrue(self.client_camp.hostile(9))
        self.assertEqual(self.c.dungeon.school_event.step, 2)
        return packets

    def test_repeated_d47_keeps_duel_hostile_then_victory_clears_it(self):
        from unittest.mock import patch
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain, request

        self.umbrella()
        d = self.c.dungeon
        event = d.school_event
        instance = d.instance
        for _ in range(3):
            repeated = self.load(13905)
            self.assertIs(d.school_event, event)
            self.assertEqual(d.instance, instance)
            self.assertTrue(self.client_camp.hostile(9))
            self.assertTrue(all(info.hostile(9) for info in self.receive(repeated)))
        self.receive(d.poll_replies())
        self.assertTrue(self.client_camp.hostile(9))
        d.clock = clock = Clock()
        d.terrain = terrain = Terrain()
        world = self.c.npcs
        world.terrain = Terrain()
        world.terrain.pos = (182209, 138384, 1000, 0)
        terrain.pos = world.terrain.pos
        skills = self.c.active[0]
        with patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock):
            world._refresh_native_position()
            self.receive(d.poll_replies())
            terrain.complete()
            self.receive(d.poll_replies())
            node, = d.dungeon_units.values()
            self.assertEqual(node['row']['boss_id'], 2477)
            x, y, z, layer = node['physical']
            terrain.pos = world.terrain.pos = (x - 35, y, z, layer)
            world._refresh_native_position()
            for hit in range(72):
                if not node['hp'][0]:
                    break
                clock.now += 5
                self.receive(self.c.handle_request(0x172,
                    request(ROOTS[7], 50000 + hit, node['actor'], actor=self.flow.role['actor_id'])))
                for _ in range(25):
                    clock.now += .1
                    self.receive(d.accepted(skills.poll_replies()))
                    if not skills.entry_skills.pending:
                        break
            self.assertEqual(node['hp'][0], 0, skills.entry_skills.last_result)
            self.assertEqual(event.step, 3)
            self.receive(d.poll_replies())
            self.assertFalse(self.client_camp.hostile(9))
            self.load(13905)
            self.assertIs(d.school_event, event)
            self.assertFalse(self.client_camp.hostile(9))
            world.visible.add(world.points['2477']['actor'])
            for _ in range(15):
                self.receive(d.poll_replies())
                if event.step == event.spec.done:
                    break
                clock.now = max(clock.now + 10, event.next_line)
            self.assertEqual(event.step, event.spec.done)
            self.assertEqual(self.c.instances.context['phase'], 'complete')
            self.load(13905)
            self.assertFalse(self.client_camp.hostile(9))
            packets = d.poll_replies()
            self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x3fd for p in packets))
            self.receive(packets)
            self.load(10002)
            self.assertIsNone(self.c.instances.context)
            self.assertFalse(self.client_camp.hostile(9))

    def test_exit_d47_clears_hostility_and_new_instance_initializes_again(self):
        import struct

        self.umbrella()
        previous = self.c.instances.context['id']
        self.receive(self.flow.send(0x4e2f, struct.pack('>i', 0)))
        self.assertFalse(self.client_camp.hostile(9))
        self.load(10002)
        self.assertIsNone(self.c.instances.context)
        self.assertFalse(self.client_camp.hostile(9))
        self.assertFalse(self.load(13905))
        self.guide = self.flow.meet(2407, [1011901900])
        self.receive(self.flow.send(0x151a, struct.pack('>QiI', self.guide, 1011901903, 0)))
        self.assertNotEqual(self.c.instances.context['id'], previous)
        first = self.load(13905)
        snapshots = self.receive(first)
        self.assertTrue(any(not info.hostile(9) for info in snapshots))
        self.assertTrue(snapshots[-1].hostile(9))
        self.load(13905)
        self.assertTrue(self.client_camp.hostile(9))

    def test_ordinary_dungeons_keep_camps_on_d47_and_clear_on_exit(self):
        import struct
        from gm_online_level import OnlineLevel

        OnlineLevel(self.c)(self.c.active[2], self.c.role,
                           dict(action='set_level', level=200), 'd'*32)
        for map_id in (10940, 11611):
            with self.subTest(map_id=map_id):
                origin = copy.deepcopy(self.c.travel.location)
                self.receive(self.c.instances.enter_offline(map_id, f'{map_id:032x}'))
                try:
                    self.load(map_id)
                    expected = {int(row['original_definition']['attributes'].get('dwGang', 9))
                                for row in self.c.dungeon.rows}
                    self.assertTrue(expected)
                    self.assertTrue(all(self.client_camp.hostile(camp) for camp in expected))
                    if map_id == 11611:
                        self.assertIsNone(self.c.instances.designer_instance)
                    context = copy.deepcopy(self.c.instances.context)
                    for _ in range(2):
                        repeated = self.load(map_id)
                        self.assertTrue(all(self.client_camp.hostile(camp) for camp in expected))
                        self.assertTrue(all(info.hostile(camp) for info in self.receive(repeated)
                                            for camp in expected))
                        self.assertEqual(self.c.instances.context, context)
                finally:
                    self.receive(self.flow.send(0x5079, b'\x00'))
                    self.load(origin['map_id'])
                self.assertIsNone(self.c.instances.context)
                self.assertFalse(any(self.client_camp.hostile(camp) for camp in expected))

    def test_scene_reset_covers_maps_without_service_npcs(self):
        from native_instances import Instances

        service = NS(context=None, camp_scope=None)
        packets = Instances.scene_loaded(service, 99999)
        self.receive(packets)
        self.assertFalse(any(self.client_camp.hostile(camp) for camp in range(256)))

class FreshChainReplayTests(unittest.TestCase):
    def replay_bamboo(self, career):
        import json
        from pathlib import Path
        import shutil
        import struct
        from unittest.mock import patch

        import quest_protocol as quest
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import actor_id
        from native_purchase_store import PurchaseStore
        from npc_protocol import build_npc_talk_response
        from npc_terrain import TerrainBridge
        from static import test_story_opening as support
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain, request
        from story_opening import rows

        flow = support.OpeningTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json',
                        flow.fixture.root / 'offline_world_mob_rules.json')
        flow.use_expanded_dungeon_rules()
        self.addCleanup(lambda: flow.session.close())
        existing_actors = {role['actor_id'] for role in flow.session.roles.roles}
        self.assertEqual(flow.start(career), 10001)
        self.assertNotIn(flow.role['actor_id'], existing_actors)
        self.assertEqual({role['actor_id'] for role in flow.session.roles.roles},
                         existing_actors | {flow.role['actor_id']})
        self.assertTrue(flow.store.path.is_relative_to(flow.fixture.root))
        self.assertEqual(flow.session.role['level'], 1)
        self.assertEqual((flow.store.state.story_opening['quest'],
                          flow.store.state.story_opening['bits']), (31, 0))
        print(dict(fresh=True, reconstructed=False, evidence_scope='local_offline_reconstruction',
                   career=career, start_quest=31, actor=flow.role['actor_id'],
                   existing_actors=sorted(existing_actors), temporary_store=str(flow.fixture.root)), flush=True)
        world, dungeon = flow.session.npcs, flow.session.dungeon
        position, clock = Terrain(), Clock()
        terrain = TerrainBridge(clock=clock)

        def acknowledge(message):
            if message['type'] == 'npc_height_query':
                query = message['payload']
                points = [dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                          for point in query['points']]
                self.assertTrue(terrain.receive(dict(query, kind='npc_height_result', points=points)))

        terrain.bind(acknowledge)
        flow.enterContext(patch.object(terrain, 'player_sample', side_effect=position.player_sample))
        dungeon.terrain = terrain
        dungeon.clock = world.clock = clock
        flow.enterContext(patch.object(world, 'terrain', terrain))

        def meet(slot, functions=()):
            point = world.points[str(slot)]
            position.pos = point['x'], point['y'], 1000, point['layer']
            for _ in range(3):
                clock.now = max(clock.now, world.retry_at)
                world.poll_replies()
            self.assertIn(point['actor'], world.visible, (career, slot, world.pending, world.retry_at))
            self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1),
                          flow.send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        for qid, index, slot in ((31, 0, 927), (32, 1, 136), (32, 2, 143)):
            self.assertEqual(flow.store.state.story_opening['quest'], qid)
            actor = meet(slot)
            self.assertIn(quest.EVENT_NOTIFY, map(op, flow.send(quest.NPC_TALK_REQ,
                struct.pack('>IQi', qid, actor, index))))
            if slot != 136:
                flow.submit(qid)
        flow.submit(1)
        self.assertEqual(flow.store.state.story_opening['quest'], 2)
        self.assertEqual(flow.session.role['level'], 1)
        flow.submit(2, -1)
        guide = meet(117)
        self.assertIn(0x3fd, map(op, flow.send(0x151a,
            struct.pack('>QiI', guide, 1010100701, 0))))
        flow.send(0xd47, struct.pack('>III', 10042, 0, 0))
        self.assertTrue(dungeon.active())
        self.assertEqual(dungeon.index, 0)
        self.assertEqual(len(dungeon.rows), 39)
        self.assertEqual(dungeon.context['dead'], [])
        batches = []

        def poll_dungeon():
            packets = dungeon.poll_replies()
            query = dungeon.jiuhua_wave.wave.ground_query
            if query is not None:
                batches.append(len(terrain.waiting[query[0]][1]['points']))
                packets += dungeon.poll_replies()
            return packets

        progress = copy.deepcopy(flow.store.state.story_opening)
        clock.now += 120
        poll_dungeon()
        self.assertEqual(flow.store.state.story_opening, progress)
        self.assertEqual(dungeon.context['phase'], 'active')
        flow.submit(2, -1)

        casts, encounters = 0, []

        def fight(count, prior, finished, expected_batches):
            nonlocal casts
            from native_dungeon_units import position as enemy_position

            self.assertEqual(len(dungeon.rows), count)
            killed = []
            targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
            skills = flow.session.active[0]

            def record_deaths(packets):
                for packet in packets:
                    if op(packet) == 0x533:
                        actor = int.from_bytes(packet[16:24], 'big')
                        self.assertIn(actor, targets)
                        self.assertNotIn(actor, killed)
                        self.assertEqual(dungeon.dungeon_units[actor]['hp'][0], 0)
                        killed.append(actor)
                self.assertEqual(sorted(dungeon.context['dead']), sorted(killed))
                self.assertEqual(flow.store.state.story_opening['bits'],
                                 finished if len(killed) == count else prior)
                self.assertEqual(dungeon.context['phase'],
                                 'complete' if len(killed) == count else 'active')

            with patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock):
                for index, row in enumerate(dungeon.rows):
                    actor = actor_id(dungeon.instance, row['boss_id'])
                    if actor in killed:
                        self.assertEqual(dungeon.dungeon_units[actor]['hp'][0], 0)
                        continue
                    point = row['position']
                    position.pos = point['x'] - 40, point['y'], 1000, point['layer']
                    clock.now += 4
                    record_deaths(poll_dungeon())
                    if dungeon.boss is None and any(node['visible'] for node in dungeon.dungeon_units.values()):
                        clock.now = max(node['story_dead_until'] for node in dungeon.dungeon_units.values()
                                        if node['visible'])
                        record_deaths(poll_dungeon())
                    self.assertEqual(dungeon.index, index)
                    self.assertIsNotNone(dungeon.boss, (career, index, flow.fixture.events[-5:]))
                    boss = dungeon.dungeon_units[actor]
                    self.assertEqual(boss['row']['boss_id'], row['boss_id'])
                    for _ in range(360):
                        physical, _ = enemy_position(boss, clock())
                        position.pos = physical[0] - 40, physical[1], physical[2], physical[3]
                        casts += 1
                        raw = request(ROOTS[career], 1000 + casts,
                                      boss['actor'], actor=flow.role['actor_id'])
                        record_deaths(flow.session.handle_request(0x172, raw))
                        for _ in range(14):
                            clock.now += .1
                            record_deaths(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                    self.assertEqual(boss['hp'][0], 0,
                        (career, index, skills.entry_skills.last_result, flow.fixture.events[-5:]))
                    self.assertIn(boss['actor'], killed)
            self.assertEqual(len(killed), count)
            self.assertEqual(set(killed), targets)
            self.assertEqual(batches, expected_batches)
            encounters.append(dict(map_id=dungeon.context['map_id'], defeated=count, casts=casts))
            batches.clear()
            print(json.dumps(dict(career=career, encounter=encounters[-1]), ensure_ascii=False), flush=True)

        fight(39, 0, 1, [24, 1, 12, 1, 1])

        flow.submit(2, -1)
        clock.now += 4
        dungeon.poll_replies()
        self.assertIsNotNone(dungeon.return_at)
        clock.now = dungeon.return_at
        self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
        flow.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIsNone(flow.store.state.travel['instance'])
        silver = flow.store.state.wallets['bound_silver']
        flow.submit(2)
        self.assertEqual(flow.store.state.wallets['bound_silver'], silver + 45)
        self.assertEqual(flow.store.state.story_opening['quest'], 3)
        saved = flow.store.path.read_bytes()
        flow.submit(2, -1)
        self.assertEqual(flow.store.path.read_bytes(), saved)
        loaded = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
        self.assertEqual(loaded.story_opening, flow.store.state.story_opening)
        self.assertEqual(loaded.actor_experience, flow.store.state.actor_experience)
        _, completed = rows(loaded.story_opening, flow.session.role['level'], 100)
        self.assertTrue({31, 32, 1, 2} <= set(completed))
        self.assertNotIn(3, completed)
        self.continue_public_chain(flow, career, terrain, position, clock, meet, fight, encounters)
        return flow, clock, existing_actors

    def continue_public_chain(self, flow, career, terrain, position, clock, meet, fight, encounters):
        import json
        import struct
        from unittest.mock import patch

        import quest_protocol as quest
        from gm_online_level import xp_thresholds
        from native_basic_attacks import ROOTS
        from native_purchase_store import PurchaseStore
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import JIUHUA, REWARDS, rows

        session, store = flow.session, flow.store
        dungeon, story = session.dungeon, session.calendar.force_quick.story
        thresholds = xp_thresholds()
        completed = list(JIUHUA[:4])

        def sample(x, y, layer=0):
            position.pos = x, y, 1000, layer

        def reject(qid):
            saved = store.path.read_bytes()
            flow.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved)

        def commit(qid, following):
            reward = REWARDS.get(qid)
            previous = copy.deepcopy(store.state)
            flow.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            self.assertEqual(store.state.wallets['bound_silver'],
                             previous.wallets['bound_silver'] + (reward['silver'] if reward else 0))
            before, after = previous.actor_experience, store.state.actor_experience
            earned = lambda value: value['current'] + sum(
                thresholds[career, level] for level in range(1, value['level']))
            self.assertEqual(earned(after) - earned(before), reward['experience'] if reward else 0)
            if reward:
                for good in reward['goods']:
                    if good['career'] not in (None, career) or good['kind'] == 'skill':
                        continue
                    old = [item for item in previous.items if item.template_id == good['id']]
                    new = [item for item in store.state.items if item.template_id == good['id']]
                    count = len if good['kind'] == 'equip' else lambda items: sum(item.count for item in items)
                    self.assertEqual(count(new) - count(old), good['count'])
                    self.assertTrue(all(item.flags & 1 for item in new))
            completed.append(qid)
            reject(qid)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
            print(json.dumps(dict(career=career, completed=qid, next_quest=following,
                level=session.role['level'], silver=store.state.wallets['bound_silver'],
                experience=store.state.actor_experience), ensure_ascii=False), flush=True)

        def talk(qid, index, slot):
            self.assertIn(quest.EVENT_NOTIFY, map(op, flow.send(quest.NPC_TALK_REQ,
                struct.pack('>IQi', qid, meet(slot), index))))

        def load(map_id):
            packets = flow.send(0xd47, struct.pack('>III', map_id, 0, 0))
            self.assertEqual(session.npcs.map_id, map_id)
            self.assertTrue(session.scene_ready)
            return packets

        def return_home():
            clock.now += 4
            dungeon.poll_replies()
            self.assertIsNotNone(dungeon.return_at)
            clock.now = max(clock.now, dungeon.return_at)
            self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
            load(10001)
            self.assertIsNone(store.state.travel['instance'])

        reject(3)
        reject(4)
        talk(3, 0, 146)
        commit(3, 4)
        self.assertEqual(store.state.actor_experience['current'], 100)
        reject(4)
        sample(270300, 329300)
        self.assertIn(0x3fd, map(op, story.poll()))
        load(10041)
        self.assertEqual((dungeon.context['plane_id'], len(dungeon.rows)), (10100, 26))
        sample(287904, 309970)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        self.assertIsNone(dungeon.boss)
        meet(237)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        meet(238)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        reject(4)
        fight(26, 1, 2, [10, 8, 1, 6, 1])
        reject(4)
        sample(287904, 309970)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 2)
        meet(237)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 3)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0), (287949, 318528, 0)):
            sample(x, y, layer)
            dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 3)
            self.assertIsNone(store.state.travel['pending'])
        sample(287904, 309970)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 4)
        self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
        self.assertEqual(len(store.state.travel['pending']['previous_instance']['dead']), 26)
        load(10001)
        commit(4, 17)
        self.assertEqual(store.state.actor_experience['current'], 170)

        reject(17)
        for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
            sample(x, y, layer)
            story.poll()
            self.assertEqual(store.state.story_opening['bits'], 0)
        sample(287904, 309970)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        commit(17, 18)
        reject(18)
        talk(18, 1, 133)
        commit(18, 19)
        reject(19)

        mobs = session.world_mobs
        self.assertTrue(mobs.active())
        mobs.terrain, mobs.clock = terrain, clock
        public_deaths, public_counts, public_casts = set(), {20101023: 0, 20101024: 0}, 0

        def record_public_deaths():
            for actor, mob in mobs.state['mobs'].items():
                if mob['template_id'] not in public_counts or mob['alive']:
                    continue
                token = f"{mobs.scene}:{actor}:{mob['generation']}"
                if token in public_deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                public_deaths.add(token)
                public_counts[mob['template_id']] += 1
            self.assertEqual(store.state.story_opening['bits'],
                             min(2, public_counts[20101023]) * 9 + min(8, public_counts[20101024]))

        sample(294501, 308985)
        for _ in range(3):
            mobs.poll_replies()
        initial_batch = {actor for actor in mobs.visible
                         if mobs.state['mobs'][actor]['template_id'] in public_counts}
        for template, required in ((20101023, 2), (20101024, 8)):
            self.assertGreaterEqual(sum(mobs.state['mobs'][actor]['template_id'] == template
                                        for actor in initial_batch), required)
        skills = session.active[0]
        with patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock):
            for template, required in ((20101023, 2), (20101024, 8)):
                while public_counts[template] < required:
                    reject(19)
                    candidates = [mob for actor, mob in mobs.state['mobs'].items()
                                  if actor in initial_batch and mob['alive'] and mob['template_id'] == template]
                    self.assertTrue(candidates, (career, template, public_counts))
                    mob = min(candidates, key=lambda item: item['point_id'])
                    actor = mob['actor']
                    token = f"{mobs.scene}:{actor}:{mob['generation']}"
                    x, y, z, layer = mob['physical_position']
                    position.pos = x - 40, y, z, layer
                    for _ in range(3):
                        mobs.poll_replies()
                    for _ in range(360):
                        public_casts += 1
                        session.handle_request(0x172, request(ROOTS[career], 30000 + public_casts,
                                                             actor, actor=flow.role['actor_id']))
                        record_public_deaths()
                        for _ in range(14):
                            clock.now += .1
                            mobs.accepted(skills.poll_replies())
                            record_public_deaths()
                            mobs.poll_replies()
                            record_public_deaths()
                        if token in public_deaths:
                            break
                    self.assertIn(token, public_deaths,
                                  (career, mob['point_id'], skills.entry_skills.last_result))
                    saved = copy.deepcopy(store.state.story_opening)
                    mobs.accepted([])
                    mobs.poll_replies()
                    self.assertEqual(store.state.story_opening, saved)
                    session.world_experience.settle()
        self.assertGreaterEqual(len(public_deaths), 10)
        self.assertEqual(store.state.story_opening['bits'], 26)
        self.assertEqual(session.world_experience.settle(), [])
        commit(19, 20)
        reject(20)
        talk(20, 4, 134)
        commit(20, 6)
        commit(6, 7)

        reject(7)
        sample(303400, 298700)
        self.assertIn(0x3fd, map(op, story.poll()))
        load(10043)
        sample(303788, 298754, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample(303788, 298754)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        fight(9, 1, 2, [8, 1])
        reject(7)
        return_home()
        commit(7, 21)
        sample(303768, 292887, 1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(21)
        sample(303768, 292887)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        commit(21, 22)
        reject(22)
        talk(22, 0, 212)
        commit(22, 8)
        commit(8, 9)

        reject(9)
        sample(295200, 275700)
        self.assertIn(0x3fd, map(op, story.poll()))
        load(10044)
        fight(37, 0, 1, [26, 3, 7, 1])
        reject(9)
        sample(292121, 266786, 1)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        sample(292121, 266786)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 2)
        self.assertIn(0x3fd, map(op, flow.send(0x4e2f, struct.pack('>i', 0))))
        load(10001)
        commit(9, 10)
        reject(10)
        meet(137)
        self.assertIn(0x3fd, map(op, story.poll()))
        load(10045)
        self.assertEqual(dungeon.rows, [])
        meet(211)
        dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 1)
        return_home()
        following = {3: 13, 7: 16}[career]
        commit(10, following)
        self.assertEqual(completed, list(JIUHUA))
        _, committed = rows(store.state.story_opening, session.role['level'], clock())
        self.assertEqual(set(committed), set(JIUHUA))
        self.assertIs(flow.session, session)
        self.assertIs(flow.store, store)
        saved = copy.deepcopy(store.state)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, saved)
        session.close()
        flow.session = flow.fixture.session = flow.fixture.fresh()
        self.addCleanup(flow.session.close)
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        flow.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertEqual(flow.session.role['actor_id'], store.actor)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'world_experience'):
            self.assertEqual(getattr(flow.store.state, name), getattr(saved, name))
        flow.submit(10, -1)
        self.assertEqual(flow.store.state.story_opening['quest'], following)
        print(json.dumps(dict(career=career, segment=completed, next_quest=following,
            initial_level=1, final_level=flow.session.role['level'], encounters=encounters,
            public_deaths=len(public_deaths), public_cast_requests=public_casts,
            cold_session=True, isolated_store=True), ensure_ascii=False), flush=True)

    def test_gaibang_fresh_role_dialogue_bamboo_battle_and_delivery(self):
        self.replay_bamboo(3)

    def test_tianxiang_fresh_role_dialogue_bamboo_battle_and_delivery(self):
        self.replay_bamboo(7)


class SchoolCheckpointReplayTests(unittest.TestCase):
    def checkpoint(self, career):
        from pathlib import Path
        import shutil
        import quest_protocol as quest
        from native_purchase_store import Offer
        from static.test_story_opening import OpeningTests
        from story_opening import JIUHUA, PAID, REWARDS
        from story_skill_rewards import grant

        # 上轮TemporaryDirectory已清理；按已验13/16重建进度与奖励，不冒充fresh或原档快照。
        self.career = career
        self.flow = flow = OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json',
                        flow.fixture.root / 'offline_world_mob_rules.json')
        flow.use_expanded_dungeon_rules()
        self.addCleanup(flow.session.close)
        flow.start(career)
        state = copy.deepcopy(flow.store.state)
        state.story_opening.update(quest=SCHOOLS[career]['quest'], bits=0, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in JIUHUA if qid in PAID])
        for qid in JIUHUA:
            if qid not in REWARDS:
                continue
            grant(state, qid, career, 1)
            for good in REWARDS[qid]['goods']:
                if good['kind'] == 'skill' or good['career'] not in (None, career):
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                flow.store._offer(offer)
                flow.store._deliver(state, offer, 1)
        state.actor_experience = dict(level=1, current=828, extra=0, extra_ratio=0)
        state.wallets['bound_silver'] = 1000940
        flow.store._commit(state)
        self.cold_login(10001)
        self.bind_scene()
        self.assertEqual(flow.session.role['level'], 1)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        self.load(SCHOOLS[career]['destination']['map_id'])
        target, = self.targets(SCHOOLS[career]['quest'])
        self.sample(target['x'], target['y'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.commit(SCHOOLS[career]['quest'], SCHOOLS[career]['first'])

    def school_checkpoint(self, career, stage, current_xp, silver, *, level=2, powers=None):
        from pathlib import Path
        import shutil
        from native_purchase_store import Offer
        from native_role_store import save_roles
        from static.test_story_opening import OpeningTests
        from story_opening import PAID, REWARDS, story_path
        from story_skill_rewards import grant

        # 按上轮已验停点重建奖励、技能和经验；不是fresh或已清理原Store的快照。
        self.career = career
        self.flow = flow = OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json',
                        flow.fixture.root / 'offline_world_mob_rules.json')
        flow.use_expanded_dungeon_rules()
        self.addCleanup(flow.session.close)
        flow.start(career)
        state = copy.deepcopy(flow.store.state)
        path = story_path(stage)
        prefix = path[:path.index(stage)]
        state.story_opening.update(quest=stage, bits=0, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        for qid in prefix:
            if qid not in REWARDS:
                continue
            grant(state, qid, career, 3 if qid in (28826, 28829, 32424) else
                  2 if qid in (28805, 28812, 28813, 28822, 32408, 32413, 32416, 32428) else 1)
            for good in REWARDS[qid]['goods']:
                if good['kind'] == 'skill' or good['career'] not in (None, career):
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                flow.store._offer(offer)
                flow.store._deliver(state, offer, 1)
        if 32605 in prefix:
            offer = Offer('story.32605', 10511006, 1, 'points', 0, 0)
            flow.store._offer(offer)
            flow.store._deliver(state, offer, 1)
        state.actor_experience = dict(level=level, current=current_xp, extra=0, extra_ratio=0)
        state.wallets['bound_silver'] = silver
        if powers is not None:
            state.powers = copy.deepcopy(powers)
        self.assertEqual(silver, 1000000 + sum(REWARDS[q]['silver'] for q in prefix if q in REWARDS))
        state.travel['location'] = dict(SCHOOLS[career]['destination'])
        flow.store._commit(state)
        flow.role['level'] = level
        save_roles(flow.session.roles.store, flow.session.roles.roles)
        self.cold_login(state.travel['location']['map_id'])
        self.bind_scene()
        self.assertEqual(flow.session.role['level'], level)
        if powers is not None:
            self.assertEqual(flow.store.state.powers, powers)
        self.assertEqual((flow.store.state.story_opening['quest'], flow.store.state.story_opening['bits']),
                         (stage, 0))

    def bind_scene(self):
        from unittest.mock import patch
        from npc_terrain import TerrainBridge
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain

        self.session = session = self.flow.session
        self.world, self.d = session.npcs, session.dungeon
        self.story = session.calendar.force_quick.story
        self.clock, self.position = Clock(), Terrain()
        self.terrain = terrain = TerrainBridge(clock=self.clock)

        def acknowledge(message):
            if message['type'] == 'npc_height_query':
                query = message['payload']
                z = self.position.pos[2]
                points = [dict(point, ok=True, wire_z=round(z / 2), physical_z=z, z_factor=2)
                          for point in query['points']]
                self.assertTrue(terrain.receive(dict(query, kind='npc_height_result', points=points)))

        terrain.bind(acknowledge)

        def sample(*_):
            x, y, z, layer = self.position.pos
            return dict(position=(x, y, round(z / 2), layer), physical_position=(x, y, z), z_factor=2)

        self.enterContext(patch.object(terrain, 'player_sample', side_effect=sample))
        for runtime in (self.world, self.d, session.world_mobs):
            self.enterContext(patch.object(runtime, 'terrain', terrain))
            self.enterContext(patch.object(runtime, 'clock', self.clock))
        for runtime in (session.active[0], session.active[0].entry_skills):
            self.enterContext(patch.object(runtime, 'clock', self.clock))

    def ops(self, packets):
        from static.test_career_session_integration import op
        return list(map(op, packets))

    def targets(self, qid):
        from story_opening import SCHOOL_TARGETS
        return SCHOOL_TARGETS[qid]

    def load(self, map_id):
        import struct
        packets = self.flow.send(0xd47, struct.pack('>III', map_id, 0, 0))
        self.assertEqual(self.flow.session.npcs.map_id, map_id)
        self.assertTrue(self.flow.session.scene_ready)
        return packets

    def sample(self, x, y, z=1000, layer=0):
        self.position.pos = x, y, z, layer
        self.world.position = x, y, round(z / 2), layer
        for _ in range(3):
            self.clock.now = max(self.clock.now, self.world.retry_at)
            self.world.poll_replies()

    def meet(self, slot, functions=(), *, z=1000):
        import struct
        from npc_protocol import build_npc_talk_response
        point = self.world.points[str(slot)]
        self.sample(point['x'], point['y'], z, layer=point['layer'])
        self.assertIn(point['actor'], self.world.visible, (slot, self.world.pending, self.world.retry_at))
        self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1),
                      self.flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        return point['actor']

    def talk(self, qid, index, slot):
        import struct
        import quest_protocol as quest
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', qid, self.meet(slot), index))))

    def reject(self, qid):
        store = self.flow.store
        saved = store.path.read_bytes()
        self.flow.submit(qid, -1)
        self.assertEqual(store.path.read_bytes(), saved)

    def commit(self, qid, following):
        from gm_online_level import xp_thresholds
        from native_purchase_store import PurchaseStore
        from story_opening import REWARDS
        store = self.flow.store
        previous = copy.deepcopy(store.state)
        self.flow.submit(qid)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                         (following, 0))
        reward = REWARDS.get(qid, dict(silver=0, experience=0, goods=[]))
        self.assertEqual(store.state.wallets['bound_silver'], previous.wallets['bound_silver'] + reward['silver'])
        thresholds = xp_thresholds()
        earned = lambda value: value['current'] + sum(
            thresholds[self.career, level] for level in range(1, value['level']))
        self.assertEqual(earned(store.state.actor_experience) - earned(previous.actor_experience),
                         reward['experience'])
        for good in reward['goods']:
            if good['kind'] == 'skill' or good['career'] not in (None, self.career):
                continue
            count = lambda state: sum(1 if good['kind'] == 'equip' else item.count
                                      for item in state.items if item.template_id == good['id'])
            self.assertEqual(count(store.state) - count(previous), good['count'])
        self.reject(qid)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)
        print(dict(checkpoint=True, career=self.career, completed=qid, next_quest=following,
                   bits=0, experience=store.state.actor_experience), flush=True)

    def cold_login(self, map_id):
        flow = self.flow
        saved = copy.deepcopy(flow.store.state)
        flow.session.close()
        flow.session = flow.fixture.session = flow.fixture.fresh()
        self.addCleanup(flow.session.close)
        flow.fixture.login(flow.session)
        flow.fixture.select(flow.session, flow.role)
        flow.store = flow.session.active[2].store
        self.load(map_id)
        self.assertEqual(flow.session.role['actor_id'], flow.role['actor_id'])
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'world_experience'):
            self.assertEqual(getattr(flow.store.state, name), getattr(saved, name))

    def test_gaibang_checkpoint13_through_opening_challenger_and_tour(self):
        import struct
        from intro_protocol import build_generic_event
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        from story_places import TOURS
        self.checkpoint(3)
        self.reject(28801)
        self.talk(28801, 0, 1)
        self.commit(28801, 28802)
        self.reject(28802)
        area, target = self.targets(28802)
        self.sample(area['x'], area['y'])
        self.story.poll()
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        self.sample(target['x'] - 40, target['y'])
        mobs = self.session.world_mobs
        for _ in range(3):
            self.clock.now = max(self.clock.now, mobs.retry_at)
            mobs.poll_replies()
        candidates = [m for m in mobs.state['mobs'].values() if m['point_id'] == '26' and m['alive']]
        self.assertEqual(len(candidates), 1, (mobs.active(), mobs.pending, mobs.retry_at, mobs.visible))
        mob, = candidates
        self.assertEqual(mob['template_id'], 20117001)
        actor = mob['actor']
        token = f"{mobs.scene}:{mob['actor']}:{mob['generation']}"
        for hit in range(180):
            mob = mobs.state['mobs'][actor]
            x, y, z, layer = mob['physical_position']
            self.position.pos = x - 40, y, z, layer
            self.session.handle_request(0x172, request(ROOTS[3], 44000 + hit, actor,
                                                     actor=self.flow.role['actor_id']))
            for _ in range(14):
                self.clock.now += .1
                mobs.accepted(self.session.active[0].poll_replies())
                mobs.poll_replies()
            if not mobs.entries['26']['alive']:
                break
        self.assertEqual(mobs.entries['26']['hp'][0], 0, self.session.active[0].entry_skills.last_result)
        self.assertIn(token, mobs.state['deaths'])
        self.assertEqual(self.flow.store.state.story_opening['bits'], 3)
        self.session.world_experience.settle()
        self.commit(28802, 28851)
        guide = self.meet(1, [1011700100])
        self.assertIn(0x3fd, self.ops(self.flow.send(0x151a,
            struct.pack('>QiI', guide, 1011700101, 0))))
        tour = TOURS[11907]
        entered = self.load(11907)
        self.assertEqual(self.d.rows, [])
        self.assertEqual([packet for packet in entered if int.from_bytes(packet[4:8], 'big') == 0x138d],
                         [build_generic_event(0, tour.event, cue) for cue in tour.start])
        self.clock.now = self.d.reference_run_started + tour.duration - .01
        self.assertFalse(self.d.poll_replies())
        self.reject(28851)
        self.clock.now = self.d.reference_run_started + tour.duration
        finished = self.d.poll_replies()
        self.assertIn(0x3fd, self.ops(finished))
        self.assertEqual([packet for packet in finished if int.from_bytes(packet[4:8], 'big') == 0x138d],
                         [build_generic_event(0, tour.event, cue) for cue in (*tour.finish, *tour.stop)])
        self.load(10003)
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        self.commit(28851, 28852)
        self.talk(28852, 1, 2)
        self.commit(28852, 28803)
        self.commit(28803, 10192)
        self.cold_login(10003)
        print(dict(career=3, checkpoint=True, quest=self.flow.store.state.story_opening['quest'], bits=0,
                   cast_requests=hit + 1, deaths=1, cold_session=True), flush=True)

    def test_tianxiang_checkpoint16_through_valley_return(self):
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        self.checkpoint(7)
        self.reject(32401)
        self.talk(32401, 0, 2374)
        self.commit(32401, 32402)
        area, = self.targets(32402)
        self.sample(area['x'], area['y'])
        self.story.poll()
        self.commit(32402, 32403)
        self.reject(32403)
        self.sample(61508, 130234)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        self.load(13900)
        event = self.d.school_event

        def play(step, x, y):
            for _ in range(100):
                self.sample(x, y, 2600)
                self.d.poll_replies()
                if event.step != step:
                    return
                self.clock.now = max(self.clock.now + 12, event.next_line)
            self.fail(('天香谷剧情停滞', step, event.next_line, self.world.pending))

        play(0, 61700, 126420)
        deaths, casts = [], 0
        for index in range(2):
            row = self.d.rows[index]
            point = row['position']
            self.sample(point['x'] - 40, point['y'])
            self.clock.now += 4
            self.d.poll_replies()
            self.d.poll_replies()
            boss = self.d.boss
            self.assertIsNotNone(boss, (index, self.d.pending_height))
            self.assertEqual(boss['row']['boss_id'], row['boss_id'])
            for _ in range(360):
                casts += 1
                self.session.handle_request(0x172, request(ROOTS[7], 45000 + casts, boss['actor'],
                                                         actor=self.flow.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    packets = self.d.accepted(self.session.active[0].poll_replies())
                    deaths.extend(int.from_bytes(packet[16:24], 'big') for packet in packets
                                  if int.from_bytes(packet[4:8], 'big') == 0x533)
                if not boss['hp'][0]:
                    break
            self.assertEqual(boss['hp'][0], 0, self.session.active[0].entry_skills.last_result)
            self.assertEqual(event.step, index + 2)
        self.assertEqual(len(deaths), 2)
        self.assertEqual(set(deaths), set(self.d.context['dead']))
        play(3, 62064, 126019)
        play(4, 69546, 117588)
        play(5, 86691, 115780)
        self.assertEqual(event.step, 6)
        self.assertIn(0x3fd, self.ops(self.d.poll_replies()))
        self.load(10002)
        self.commit(32403, 32605)
        self.cold_login(10002)
        self.reject(32403)
        print(dict(career=7, checkpoint=True, quest=self.flow.store.state.story_opening['quest'], bits=0,
                   cast_requests=casts, deaths=2, cold_session=True), flush=True)


    def test_gaibang_checkpoint10192_through_fellow_disciples_and_meditation(self):
        from unittest.mock import patch
        import quest_protocol as quest
        from static.world_mobs.test_world_mob_runtime import request

        self.school_checkpoint(3, 10192, 43, 1001105)
        for stage, following in ((10192, 10193), (10193, 10194), (10194, 28804), (28804, 28853),
                                 (28853, 28854)):
            for target in self.targets(stage):
                self.reject(stage)
                self.talk(stage, target['index'], target['instance'])
            self.commit(stage, following)
        self.assertTrue({6304001, 6301003} <= {item.template_id for item in self.flow.store.state.items})
        self.meet(6)
        quick = self.session.calendar.force_quick
        entry = self.session.active[0].entry_skills
        with patch.object(quick, 'clock', return_value=self.flow.store.state.story_opening['since'] + 61):
            self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
            self.reject(28854)

        def toggle(flow):
            self.session.handle_request(0x172, request(2104001, flow, 0, actor=self.flow.role['actor_id']))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)

        toggle(51001)
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.clock.now += 59
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.reject(28854)
        toggle(51002)
        self.clock.now += 2
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        toggle(51003)
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        guide = self.world.points['6']
        self.sample(guide['x'] + 400, guide['y'])
        self.clock.now += 61
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.sample(guide['x'], guide['y'])
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        started = self.clock.now
        self.clock.now = started + 59.99
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.reject(28854)
        self.clock.now = started + 60
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        toggle(51004)
        self.commit(28854, 28805)
        experience = copy.deepcopy(self.flow.store.state.actor_experience)
        self.commit(28805, 28806)
        grant = self.flow.store.state.story_opening['skill_grants']['28805']
        self.assertEqual(grant, dict(career=3, level=2, skills=[1101700, 13123001]))
        self.cold_login(10003)
        self.assertEqual(self.flow.store.state.actor_experience,
                         dict(experience, current=experience['current'] + 20))
        self.assertEqual(self.flow.store.state.wallets['bound_silver'], 1001155)
        print(dict(checkpoint=True, career=3, quest=28806, bits=0, meditation_seconds=60,
                   interruption_checked=True, original_rewards=True, cold_session=True), flush=True)

    def test_tianxiang_checkpoint32605_through_riddle_and_forest_tour(self):
        import struct
        import quest_protocol as quest
        from intro_protocol import build_generic_event
        from native_travel_catalog import tables, transfer_location
        from story_places import TOURS

        self.school_checkpoint(7, 32605, 3, 1001095)
        self.reject(32605)
        npc = self.meet(2383, [1011903100])
        before = self.flow.store.path.read_bytes()
        self.flow.send(0x151a, struct.pack('>QiI', npc, 1011903112, 0))
        self.assertEqual(self.flow.store.path.read_bytes(), before)
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.flow.send(0x151a,
            struct.pack('>QiI', npc, 1011903107, 0))))
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        granted = self.flow.store.path.read_bytes()
        self.flow.send(0x151a, struct.pack('>QiI', npc, 1011903107, 0))
        self.assertEqual(self.flow.store.path.read_bytes(), granted)
        self.assertEqual(sum(item.count for item in self.flow.store.state.items
                             if item.template_id == 10511006), 1)
        self.commit(32605, 32606)
        for stage, following in ((32606, 32607), (32607, 32405)):
            target, = self.targets(stage)
            self.reject(stage)
            self.talk(stage, target['index'], target['instance'])
            self.commit(stage, following)
        self.commit(32405, 32600)
        tour = TOURS[13914]
        guide = self.meet(3513, [1011907700])
        self.flow.send(0x151a, struct.pack('>QiI', guide, 1011907704, 0))
        self.assertIsNone(self.flow.store.state.travel['pending'])
        guide = self.meet(3513, [1011907700])
        self.assertIn(0x3fd, self.ops(self.flow.send(0x151a,
            struct.pack('>QiI', guide, 1011907702, 0))))
        self.assertEqual(self.flow.store.state.travel['pending']['target'],
                         transfer_location(tables()[1][tour.entrance]))
        entered = self.load(13914)
        self.assertEqual(self.d.rows, [])
        self.assertEqual([packet for packet in entered if int.from_bytes(packet[4:8], 'big') == 0x138d],
                         [build_generic_event(0, tour.event, cue) for cue in tour.start])
        started = self.d.reference_run_started
        self.assertNotIn(0x138d, self.ops(self.load(13914)))
        self.assertEqual(self.d.reference_run_started, started)
        self.clock.now = started + tour.duration - .01
        self.assertFalse(self.d.poll_replies())
        self.reject(32600)
        self.clock.now = started + tour.duration
        finished = self.d.poll_replies()
        self.assertIn(0x3fd, self.ops(finished))
        self.assertEqual([packet for packet in finished if int.from_bytes(packet[4:8], 'big') == 0x138d],
                         [build_generic_event(0, tour.event, cue) for cue in (*tour.finish, *tour.stop)])
        self.assertEqual(self.flow.store.state.travel['pending']['target'],
                         transfer_location(tables()[1][tour.destination]))
        self.load(10002)
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        self.commit(32600, 32404)
        experience = copy.deepcopy(self.flow.store.state.actor_experience)
        self.commit(32404, 32601)
        self.cold_login(10002)
        self.assertEqual(self.flow.store.state.actor_experience,
                         dict(experience, current=experience['current'] + 75))
        self.assertEqual(self.flow.store.state.wallets['bound_silver'], 1001180)
        print(dict(checkpoint=True, career=7, quest=32601, bits=0, tour_seconds=tour.duration,
                   riddle_item=10511006, original_rewards=True, cold_session=True), flush=True)


    def test_gaibang_checkpoint28806_through_jixian_hall_and_delivery(self):
        from unittest.mock import patch
        from native_basic_attacks import ROOTS
        from native_dungeon_units import position
        from static.world_mobs.test_world_mob_runtime import request

        self.school_checkpoint(3, 28806, 108, 1001155)
        self.assertEqual(self.flow.store.state.story_opening['skill_grants']['28805']['level'], 2)
        for stage, following in ((28806, 28855), (28855, 28856), (28856, 28807),
                                 (28807, 28808), (28808, 28809)):
            for target in self.targets(stage):
                self.reject(stage)
                self.talk(stage, target['index'], target['instance'])
            self.commit(stage, following)
        self.reject(28809)
        self.sample(214427, 154986, 18180)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        self.position.pos = 214383, 146513, 17680, 0
        self.load(11900)
        event = self.d.school_event
        self.assertIsInstance(event, gaibang.JixianHall)
        self.enterContext(patch.object(self.session.active[0].gaibang_xp, 'clock', self.clock))
        deaths, revives = set(), 0

        def record(packets):
            nonlocal revives
            for packet in packets:
                opcode = int.from_bytes(packet[4:8], 'big')
                if opcode == 0x533:
                    deaths.add(int.from_bytes(packet[16:24], 'big'))
                elif opcode == 0x53d:
                    revives += 1
            return packets

        def play(step, x=214473, y=149821):
            packets = []
            for _ in range(64):
                self.sample(x, y, 17680)
                packets.extend(record(self.d.poll_replies()))
                if event.step != step:
                    return packets
                self.clock.now = max(self.clock.now + 1, event.next_line)
            self.fail(('集贤楼演出停滞', step, event.next_line, self.world.pending))

        guide = self.meet(1, z=17680)
        self.assertIn(event.cue(1956, guide), play(gaibang.PLEAD, 214414, 153378))
        self.assertIn(event.cue(1982), play(gaibang.APPROACH, 214414, 153378))
        self.assertIn(event.cue(2066), play(gaibang.DISPUTE))
        for _ in range(3):
            record(self.d.poll_replies())
        units = dict(self.d.dungeon_units)
        self.assertEqual({node['row']['boss_id'] for node in units.values()}, set(range(2, 11)))
        casts = 0
        for actor, node in units.items():
            for _ in range(360):
                if not node['hp'][0]:
                    break
                if not self.flow.store.state.powers[0][0]:
                    self.assertIsNotNone(self.d.dead_at)
                    self.clock.now = self.d.dead_at
                    record(self.d.poll_replies())
                    self.assertGreater(self.flow.store.state.powers[0][0], 0)
                point, _ = position(node, self.clock())
                self.sample(point[0] - 40, point[1], point[2], point[3])
                casts += 1
                record(self.session.handle_request(0x172, request(ROOTS[3], 52000 + casts, actor,
                    actor=self.flow.role['actor_id'])))
                for _ in range(14):
                    self.clock.now += .1
                    record(self.d.accepted(self.session.active[0].poll_replies()))
                    record(self.d.poll_replies())
            self.assertEqual(node['hp'][0], 0, (node['row'], self.session.active[0].entry_skills.last_result))
        self.assertEqual(deaths - {self.flow.role['actor_id']}, set(units))
        self.assertEqual(set(self.flow.store.state.travel['instance']['dead']), set(units))
        self.assertEqual(event.step, gaibang.AFTERMATH)
        self.assertIn(event.cue(2090, self.world.points['1']['actor']), play(gaibang.AFTERMATH))
        self.assertIn(event.cue(2680), play(gaibang.MO_ARRIVES))
        moqi = self.meet(11, z=17680)
        self.assertIn(event.cue(2203, moqi), play(gaibang.LISTEN))
        self.assertIn(event.cue(2323), play(gaibang.DEPART))
        self.assertIn(event.cue(2293), self.d.poll_replies())
        self.clock.now = event.next_line - .01
        self.assertFalse(self.d.poll_replies())
        self.assertEqual(event.step, gaibang.COUNTDOWN)
        self.reject(28809)
        self.clock.now = event.next_line
        self.d.poll_replies()
        self.assertIn(0x3fd, self.ops(self.d.poll_replies()))
        self.load(10003)
        self.session.world_experience.settle()
        self.commit(28809, 28810)
        self.cold_login(10003)
        self.assertEqual(self.flow.store.state.wallets['bound_silver'], 1001320)
        self.assertTrue({6306002, 6303002} <= {item.template_id for item in self.flow.store.state.items})
        print(dict(checkpoint=True, career=3, quest=28810, bits=0, enemies=9, cast_requests=casts,
                   natural_revives=revives, experience=self.flow.store.state.actor_experience,
                   silver=1001320, original_rewards=True, cold_session=True), flush=True)

    def test_tianxiang_checkpoint32601_through_training_parent32429(self):
        from identity_fishing_waters import catalog
        from native_basic_attacks import ROOTS
        import quest_protocol as quest
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import active_story_groups, school_counts

        self.school_checkpoint(7, 32601, 128, 1001180)
        self.assertEqual(sum(item.count for item in self.flow.store.state.items
                             if item.template_id == 10511006), 1)
        for stage, following in ((32601, 32602), (32602, 32406), (32406, 32407), (32407, 32408),
                                 (32408, 32636), (32636, 32631), (32631, 32400), (32400, 32427),
                                 (32427, 32634)):
            for target in self.targets(stage):
                self.reject(stage)
                self.talk(stage, target['index'], target['instance'])
            self.commit(stage, following)
        self.meet(2400)
        entry = self.session.active[0].entry_skills
        self.session.handle_request(0x172, request(2104001, 54001, 0, actor=self.flow.role['actor_id']))
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        started = self.clock.now
        self.clock.now = started + 59.99
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.reject(32634)
        self.clock.now = started + 60
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.session.handle_request(0x172, request(2104001, 54002, 0, actor=self.flow.role['actor_id']))
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.commit(32634, 32635)
        self.talk(32635, 1, 2400)
        self.commit(32635, 32428)
        self.commit(32428, 32639)
        self.assertEqual(self.flow.store.state.story_opening['skill_grants']['32428'],
                         dict(career=7, level=2, skills=[1101700]))
        region, = catalog().regions(10002, 80200)
        self.sample(region['x'], region['y'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.commit(32639, 32611)
        self.reject(32611)
        mobs = self.session.world_mobs
        mobs.poll_replies()
        groups = active_story_groups(self.flow.store.state.story_opening, 10002)
        points = [point for point in mobs.points.values() if point['point_id'] in groups
                  and point['template_id'] in (20119007, 20119008)]
        for template in (20119007, 20119008):
            self.assertGreaterEqual(sum(point['template_id'] == template for point in points), 9)
        casts = 0
        for point in points:
            counts = school_counts(32611, self.flow.store.state.story_opening['bits'])
            index = 0 if point['template_id'] == 20119007 else 1
            if counts[index] == 9:
                continue
            self.sample(point['x'] - 40, point['y'], layer=point['layer'])
            for _ in range(3):
                self.clock.now = max(self.clock.now, mobs.retry_at)
                mobs.poll_replies()
            key = str(point['point_id'])
            mob = mobs.entries[key]
            actor = mob['actor']
            if not mob['alive']:
                continue
            self.assertIn(actor, mobs.visible)
            for _ in range(360):
                mob = mobs.state['mobs'][actor]
                x, y, z, layer = mob['physical_position']
                self.position.pos = x - 40, y, z, layer
                casts += 1
                self.session.handle_request(0x172, request(ROOTS[7], 55000 + casts, actor,
                    actor=self.flow.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    mobs.accepted(self.session.active[0].poll_replies())
                    mobs.poll_replies()
                if not mobs.entries[key]['alive']:
                    break
            self.assertFalse(mobs.entries[key]['alive'], (key, mobs.entries[key]['hp'], entry.last_result))
            print(dict(career=7, training_point=key, casts=casts,
                       counts=school_counts(32611, self.flow.store.state.story_opening['bits'])), flush=True)
        self.assertEqual(school_counts(32611, self.flow.store.state.story_opening['bits']), [9, 9])
        defeated = len(mobs.state['deaths'])
        self.assertGreaterEqual(defeated, 18)
        self.session.world_experience.settle()
        self.commit(32611, 32638)
        region, = catalog().regions(10002, 80207)
        self.sample(region['x'], region['y'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.commit(32638, 32429)
        self.commit(32429, 32613)
        self.cold_login(10002)
        self.assertEqual(self.flow.store.state.wallets['bound_silver'], 1001360)
        self.assertTrue({6606002, 6604001, 6601003, 6603002, 6605002}
                        <= {item.template_id for item in self.flow.store.state.items})
        print(dict(checkpoint=True, career=7, quest=32613, bits=0, enemies=defeated, cast_requests=casts,
                   meditation_seconds=60, experience=self.flow.store.state.actor_experience,
                   silver=1001360, original_rewards=True, cold_session=True), flush=True)


    def test_gaibang_checkpoint28810_completes_approach_parent28811(self):
        import quest_protocol as quest

        self.school_checkpoint(3, 28810, 338, 1001320)
        grants = copy.deepcopy(self.flow.store.state.story_opening['skill_grants'])
        powers = copy.deepcopy(self.flow.store.state.powers)
        self.reject(28810)
        self.talk(28810, 0, 10)
        self.commit(28810, 28871)
        self.reject(28811)
        self.reject(28871)
        target, = self.targets(28871)
        area = target['region']
        for x, y, layer in ((area['x'], area['y'], 1),
                            (area['x'] + area['radius'] + 1, area['y'], 0)):
            self.sample(x, y, layer=layer)
            self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
            self.assertEqual(self.flow.store.state.story_opening['bits'], 0)
        self.sample(area['x'], area['y'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.assertEqual(self.flow.store.state.story_opening['bits'], 1)
        self.commit(28871, 28872)
        self.cold_login(10003)
        self.bind_scene()
        for stage, following in ((28872, 28873), (28873, 28811)):
            self.reject(stage)
            self.reject(28811)
            target, = self.targets(stage)
            self.talk(stage, target['index'], target['instance'])
            self.commit(stage, following)
        experience = copy.deepcopy(self.flow.store.state.actor_experience)
        self.commit(28811, 28812)
        self.reject(28812)
        self.cold_login(10003)
        state = self.flow.store.state
        self.assertEqual(state.actor_experience, dict(experience, current=experience['current'] + 20))
        self.assertEqual(state.wallets['bound_silver'], 1001410)
        self.assertEqual(state.story_opening['skill_grants'], grants)
        self.assertEqual(state.powers, powers)
        self.assertEqual(sum(item.template_id == 6305002 and bool(item.flags & 1) for item in state.items), 1)
        print(dict(checkpoint=True, career=3, start_quest=28810, quest=28812, bits=0,
                   completed_parent=28811, enemies=0, cast_requests=0, natural_revives=0,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)

    def test_tianxiang_checkpoint32613_completes_five_herbs_parent32410(self):
        import struct
        from unittest.mock import patch
        import entity_protocol as wire
        import quest_protocol as quest
        from story_opening import school_counts

        self.school_checkpoint(7, 32613, 673, 1001360)
        grants = copy.deepcopy(self.flow.store.state.story_opening['skill_grants'])
        for source in ('32408', '32428'):
            self.assertEqual(grants[source]['level'], 2)
        assets = copy.deepcopy(self.flow.store.state)
        for stage, following in ((32613, 32614), (32614, 32615)):
            self.reject(stage)
            self.reject(32410)
            target, = self.targets(stage)
            self.talk(stage, target['index'], target['instance'])
            self.commit(stage, following)
        quick = self.session.calendar.force_quick
        self.enterContext(patch.object(quick, 'clock', self.clock))
        self.sample(106798, 98444, 909)
        self.assertEqual(self.ops(self.story.poll()).count(wire.ENTER), 5)
        self.assertEqual(self.story.gathering.duration_ms, 4000)
        self.assertEqual(sorted(obj.instance for obj in self.story.gathering.points.values()),
                         [40099, 40100, 40101, 40102, 40103])
        completed = set()
        for ordinal, index in enumerate((2, 0, 4, 1, 3), 1):
            obj = sorted(self.story.gathering.points.values(), key=lambda point: point.instance)[index]
            self.sample(obj.x + 150, obj.y, obj.z)
            self.story.poll()
            self.assertIn(obj.actor, self.story.gathering.visible)
            activate = struct.pack('>iQQ', 1, obj.actor, self.flow.role['actor_id'])
            saved = self.flow.store.path.read_bytes()
            self.assertIn(wire.build_collect_phase(900202, self.flow.role['actor_id'], obj.actor, 2, 4000),
                          self.flow.send(wire.ACTIVATE_REQ, activate))
            deadline = self.story.gathering.collecting[1]
            self.clock.now = deadline - .01
            self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
            self.assertEqual(self.flow.store.path.read_bytes(), saved)
            self.reject(32615)
            self.reject(32410)
            self.clock.now = deadline
            self.assertIn(quest.build_events([(1, (32615, index, 1, None))]), self.story.poll())
            completed.add(index)
            self.assertEqual(school_counts(32615, self.flow.store.state.story_opening['bits']),
                             [int(i in completed) for i in range(5)])
            saved = self.flow.store.path.read_bytes()
            self.assertIn(wire.build_activate_notify(obj.actor, self.flow.role['actor_id'], -1),
                          self.flow.send(wire.ACTIVATE_REQ, activate))
            self.assertEqual(self.flow.store.path.read_bytes(), saved)
            if ordinal == 2:
                self.cold_login(10002)
                self.bind_scene()
                quick = self.session.calendar.force_quick
                self.enterContext(patch.object(quick, 'clock', self.clock))
                self.sample(106798, 98444, 909)
                self.story.poll()
                self.assertEqual(school_counts(32615, self.flow.store.state.story_opening['bits']),
                                 [1, 0, 1, 0, 0])
        for name in ('items', 'equipped', 'wallets', 'actor_experience', 'powers'):
            self.assertEqual(getattr(self.flow.store.state, name), getattr(assets, name))
        self.commit(32615, 32616)
        self.assertEqual(self.ops(self.story.poll()).count(wire.LEAVE), 5)
        for stage, following in ((32616, 32617), (32617, 32410)):
            self.reject(stage)
            self.reject(32410)
            target, = self.targets(stage)
            self.talk(stage, target['index'], target['instance'])
            self.commit(stage, following)
        self.commit(32410, 32640)
        self.reject(32640)
        self.cold_login(10002)
        state = self.flow.store.state
        self.assertEqual(state.actor_experience,
                         dict(assets.actor_experience, current=assets.actor_experience['current'] + 75))
        self.assertEqual(state.wallets['bound_silver'], 1001410)
        self.assertEqual(state.story_opening['skill_grants'], grants)
        for name in ('items', 'equipped', 'powers'):
            self.assertEqual(getattr(state, name), getattr(assets, name))
        print(dict(checkpoint=True, career=7, start_quest=32613, quest=32640, bits=0,
                   completed_parent=32410, herbs=5, collect_seconds=4, enemies=0, cast_requests=0,
                   natural_revives=0, experience=state.actor_experience, silver=state.wallets['bound_silver'],
                   powers=state.powers, original_rewards=True, cold_session=True,
                   temporary_store=str(self.flow.fixture.root)), flush=True)


    def test_gaibang_checkpoint28812_clears_dragon_gate_and_delivers(self):
        import struct
        from unittest.mock import patch
        from native_basic_attacks import ROOTS
        from native_dungeon_units import position
        from npc_protocol import build_npc_function_response
        from static.world_mobs.test_world_mob_runtime import request
        import story_longtou as gate

        self.school_checkpoint(3, 28812, 463, 1001410)
        self.reject(28812)
        player = self.flow.role['actor_id']
        actor = self.meet(13, (1011701700,), z=15845)
        self.assertIn(build_npc_function_response(actor, 1011701700, error=0),
                      self.flow.send(0x151a, struct.pack('>QiI', actor, 1011701700, 0)))
        self.position.pos = 198282, 164434, 15848, 0
        self.load(11901)
        event = self.d.school_event
        self.assertIsInstance(event, gate.DragonGate)
        skills = self.session.active[0]
        self.enterContext(patch.object(skills.gaibang_xp, 'clock', self.clock))
        casts = player_deaths = revives = 0
        defeated = set()

        def record(packets):
            nonlocal player_deaths, revives
            for packet in packets:
                opcode = int.from_bytes(packet[4:8], 'big')
                if opcode == 0x533 and int.from_bytes(packet[16:24], 'big') == player:
                    player_deaths += 1
                elif opcode == 0x53d:
                    revives += 1
            return packets

        def play(step, x, y, z):
            packets = []
            for _ in range(256):
                self.sample(x, y, z)
                packets.extend(record(self.d.poll_replies()))
                if event.step != step:
                    return packets
                self.clock.now = max(self.clock.now + 1, event.next_line)
                if event.tracks is not None:
                    self.clock.now = max(self.clock.now, event.started +
                                         max(times[-1] for times in event.tracks.times.values()))
            self.fail(('龙头阁演出停滞', step, event.next_line, self.world.pending))

        def attack(node, skill):
            nonlocal casts
            if not self.flow.store.state.powers[0][0]:
                self.assertIsNotNone(self.d.dead_at)
                self.clock.now = self.d.dead_at
                record(self.d.poll_replies())
                self.assertGreater(self.flow.store.state.powers[0][0], 0)
            point, _ = position(node, self.clock())
            self.sample(point[0] - 40, point[1], point[2], point[3])
            casts += 1
            record(self.session.handle_request(0x172, request(skill, 59000 + casts,
                0 if skill == gate.ULTIMATE else node['actor'], actor=player)))
            for _ in range(60 if skill == gate.ULTIMATE else 14):
                self.clock.now += .1
                record(self.d.accepted(skills.poll_replies()))
                record(self.d.poll_replies())

        def defeat_wave(slots, following):
            for _ in range(3):
                record(self.d.poll_replies())
            units = dict(self.d.dungeon_units)
            self.assertEqual({node['row']['boss_id'] for node in units.values()}, set(slots))
            for actor, node in units.items():
                for _ in range(360):
                    if not node['hp'][0]:
                        break
                    attack(node, ROOTS[3])
                self.assertEqual(node['hp'][0], 0, (node['row'], skills.entry_skills.last_result))
                defeated.add(actor)
                print(dict(career=3, dragon_gate_slot=node['row']['boss_id'], casts=casts,
                           bits=event.step, natural_revives=revives), flush=True)
            self.assertEqual(event.step, following)
            self.assertEqual(set(self.flow.store.state.travel['instance']['dead']), defeated)
            return units

        lead = self.meet(80, z=15848)
        self.assertIn(event.cue(2622, lead), play(gate.MEET, 198282, 164434, 15848))
        play(gate.FOLLOW, 198282, 164434, 15848)
        self.assertEqual((self.world.points['80']['x'], self.world.points['80']['layer']), (193425, 1))
        self.sample(192720, 157253, 15128, layer=1)
        self.d.poll_replies()
        self.assertEqual(event.step, gate.INFILTRATE)
        self.sample(192720, 157253, 15128)
        self.d.poll_replies()
        self.assertIn(event.cue(2943, self.world.points['112']['actor']),
                      play(gate.AMBUSH, 192720, 157253, 15128))
        defeat_wave({112, *range(59, 79)}, gate.ROOF)
        self.reject(28812)
        self.sample(194092, 156217, 17335, layer=2)
        self.d.poll_replies()
        self.assertEqual(event.step, gate.ROOF)
        self.assertIn(event.cue(3141), play(gate.ROOF, 194092, 156217, 15128))
        play(gate.ESCORT, 194092, 156217, 15128)
        self.assertEqual((self.world.points['79']['x'], self.world.points['81']['x']), (184897, 184904))
        self.assertIn(event.cue(3319, self.world.points['79']['actor']),
                      play(gate.REJOIN, 184896, 157897, 14368))
        trainee = self.meet(81, z=14368)
        self.assertIn(event.cue(3481, trainee), play(gate.LESSON, 184896, 157897, 14368))
        self.assertIn(event.cue(3505, trainee), play(gate.DEMONSTRATE, 184896, 157897, 14368))
        training = play(gate.RELEASE, 184896, 157897, 14368)
        self.assertIn(skills.learn_packet, training)
        self.assertEqual(self.flow.store.state.powers[4][0], 500)
        self.sample(181918, 158664, 13408)
        for _ in range(3):
            record(self.d.poll_replies())
        units = {node['row']['boss_id']: node for node in self.d.dungeon_units.values()}
        self.assertEqual(set(units), set(range(82, 106)))
        attack(units[88], gate.ULTIMATE)
        self.assertTrue(skills.gaibang_xp.last_result['accepted'], skills.gaibang_xp.last_result)
        self.assertEqual(self.flow.store.state.powers[4][0], 0)
        self.assertLess(units[88]['hp'][0], units[88]['hp'][1])
        defeat_wave(range(82, 106), gate.CHASE)
        self.assertEqual(len(defeated), 45)
        self.reject(28812)
        self.sample(175384, 157767, 12307, layer=1)
        self.d.poll_replies()
        self.assertEqual(event.step, gate.CHASE)
        self.assertIn(event.cue(3639), play(gate.CHASE, 175384, 157767, 12307))
        self.assertIn(0x3fd, self.ops(self.d.poll_replies()))
        self.load(10003)
        self.session.world_experience.settle()
        reward_level = self.flow.store.state.actor_experience['level']
        self.commit(28812, 28813)
        self.reject(28813)
        powers = copy.deepcopy(self.flow.store.state.powers)
        self.cold_login(10003)
        state = self.flow.store.state
        self.assertEqual(state.powers, powers)
        self.assertEqual(state.wallets['bound_silver'], 1001465)
        self.assertEqual(state.story_opening['skill_grants']['28812'],
                         dict(career=3, level=reward_level, skills=[13400001]))
        self.assertEqual(sum(item.template_id == 6302003 and bool(item.flags & 1) for item in state.items), 1)
        self.assertEqual(player_deaths, revives)
        print(dict(checkpoint=True, career=3, start_quest=28812, quest=28813, bits=0, enemies=len(defeated),
                   cast_requests=casts, ultimate_requests=1, player_deaths=player_deaths, natural_revives=revives,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)

    def test_tianxiang_checkpoint32640_clears_raiders_parent32411(self):
        from identity_fishing_waters import catalog
        from native_basic_attacks import ROOTS
        import quest_protocol as quest
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import active_story_groups, school_counts

        self.school_checkpoint(7, 32640, 748, 1001410)
        grants = copy.deepcopy(self.flow.store.state.story_opening['skill_grants'])
        items = copy.deepcopy(self.flow.store.state.items)
        self.reject(32640)
        region, = catalog().regions(10002, 80208)
        self.sample(region['x'], region['y'], layer=1)
        self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.assertEqual(self.flow.store.state.story_opening['bits'], 0)
        self.sample(region['x'], region['y'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.commit(32640, 32618)
        self.reject(32618)
        self.reject(32411)
        mobs = self.session.world_mobs
        mobs.poll_replies()
        groups = active_story_groups(self.flow.store.state.story_opening, 10002)
        points = [point for point in mobs.points.values() if point['point_id'] in groups
                  and point['template_id'] in (20119011, 20119012)]
        for template in (20119011, 20119012):
            self.assertGreaterEqual(sum(point['template_id'] == template for point in points), 9)
        casts = 0
        for point in points:
            counts = school_counts(32618, self.flow.store.state.story_opening['bits'])
            index = 0 if point['template_id'] == 20119011 else 1
            if counts[index] == 9:
                continue
            self.sample(point['x'] - 40, point['y'], layer=point['layer'])
            for _ in range(3):
                self.clock.now = max(self.clock.now, mobs.retry_at)
                mobs.poll_replies()
            key = str(point['point_id'])
            mob = mobs.entries[key]
            actor = mob['actor']
            if not mob['alive']:
                continue
            self.assertIn(actor, mobs.visible)
            for _ in range(360):
                mob = mobs.state['mobs'][actor]
                x, y, z, layer = mob['physical_position']
                self.position.pos = x - 40, y, z, layer
                casts += 1
                self.session.handle_request(0x172, request(ROOTS[7], 61000 + casts, actor,
                    actor=self.flow.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    mobs.accepted(self.session.active[0].poll_replies())
                    mobs.poll_replies()
                self.assertGreater(self.flow.store.state.powers[0][0], 0)
                if not mobs.entries[key]['alive']:
                    break
            self.assertFalse(mobs.entries[key]['alive'],
                             (key, mobs.entries[key]['hp'], self.session.active[0].entry_skills.last_result))
            print(dict(career=7, raider_point=key, casts=casts,
                       counts=school_counts(32618, self.flow.store.state.story_opening['bits'])), flush=True)
        self.assertEqual(school_counts(32618, self.flow.store.state.story_opening['bits']), [9, 9])
        defeated = len(mobs.state['deaths'])
        self.assertGreaterEqual(defeated, 18)
        self.session.world_experience.settle()
        self.commit(32618, 32411)
        self.commit(32411, 32412)
        self.reject(32412)
        powers = copy.deepcopy(self.flow.store.state.powers)
        self.cold_login(10002)
        state = self.flow.store.state
        self.assertEqual(state.powers, powers)
        self.assertEqual(state.items, items)
        self.assertEqual(state.story_opening['skill_grants'], grants)
        self.assertEqual(state.wallets['bound_silver'], 1001460)
        print(dict(checkpoint=True, career=7, start_quest=32640, quest=32412, bits=0, completed_parent=32411,
                   enemies=defeated, cast_requests=casts, player_deaths=0, natural_revives=0,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)


    def test_gaibang_checkpoint28813_breaks_interception_and_delivers(self):
        from native_basic_attacks import ROOTS
        import quest_protocol as quest
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import active_story_groups, school_counts

        self.school_checkpoint(3, 28813, 548, 1001465)
        self.assertEqual(self.flow.store.state.story_opening['skill_grants']['28812'],
                         dict(career=3, level=2, skills=[13400001]))
        items = copy.deepcopy(self.flow.store.state.items)
        self.reject(28813)
        area = self.targets(28813)[0]['region']
        self.sample(area['x'], area['y'], layer=1)
        self.story.poll()
        self.assertEqual(school_counts(28813, self.flow.store.state.story_opening['bits']), [0, 0, 0, 0])
        self.sample(area['x'], area['y'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        mobs = self.session.world_mobs
        mobs.poll_replies()
        groups = active_story_groups(self.flow.store.state.story_opening, 10003)
        requirements = {20117005: (1, 5), 20117007: (2, 15), 20117006: (3, 15)}
        points = [point for point in mobs.points.values() if point['point_id'] in groups
                  and point['template_id'] in requirements]
        for template, (_, needed) in requirements.items():
            self.assertGreaterEqual(sum(point['template_id'] == template for point in points), needed)
        casts = 0
        for point in points:
            index, needed = requirements[point['template_id']]
            if school_counts(28813, self.flow.store.state.story_opening['bits'])[index] == needed:
                continue
            self.sample(point['x'] - 40, point['y'], layer=point['layer'])
            for _ in range(3):
                self.clock.now = max(self.clock.now, mobs.retry_at)
                mobs.poll_replies()
            key = str(point['point_id'])
            mob = mobs.entries[key]
            if not mob['alive']:
                continue
            actor = mob['actor']
            self.assertIn(actor, mobs.visible)
            for _ in range(360):
                mob = mobs.state['mobs'][actor]
                x, y, z, layer = mob['physical_position']
                self.position.pos = x - 40, y, z, layer
                casts += 1
                self.session.handle_request(0x172, request(ROOTS[3], 20000 + casts, actor,
                    actor=self.flow.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    mobs.accepted(self.session.active[0].poll_replies())
                    mobs.poll_replies()
                self.assertGreater(self.flow.store.state.powers[0][0], 0)
                if not mobs.entries[key]['alive']:
                    break
            self.assertFalse(mobs.entries[key]['alive'],
                             (key, mobs.entries[key]['hp'], self.session.active[0].entry_skills.last_result))
            print(dict(career=3, interception_point=key, casts=casts,
                       counts=school_counts(28813, self.flow.store.state.story_opening['bits'])), flush=True)
        self.assertEqual(school_counts(28813, self.flow.store.state.story_opening['bits']), [1, 5, 15, 15])
        defeated = len(mobs.state['deaths'])
        self.assertGreaterEqual(defeated, 35)
        self.session.world_experience.settle()
        reward_level = self.flow.store.state.actor_experience['level']
        self.commit(28813, 28845)
        self.reject(28845)
        powers = copy.deepcopy(self.flow.store.state.powers)
        self.cold_login(10003)
        state = self.flow.store.state
        self.assertEqual(state.powers, powers)
        self.assertEqual(state.items, items)
        self.assertEqual(state.story_opening['skill_grants']['28813'],
                         dict(career=3, level=reward_level, skills=[1103200]))
        self.assertEqual(state.wallets['bound_silver'], 1001510)
        print(dict(checkpoint=True, career=3, start_quest=28813, quest=28845, bits=0,
                   enemies=defeated, cast_requests=casts, player_deaths=0, natural_revives=0,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)

    def test_tianxiang_checkpoint32412_completes_chonghua_battle_and_delivery(self):
        from unittest.mock import patch
        from native_basic_attacks import ROOTS
        from native_dungeon_units import position
        from static.world_mobs.test_world_mob_runtime import request
        import story_chonghua as chonghua

        self.school_checkpoint(7, 32412, 1183, 1001460)
        self.reject(32412)
        for x, layer in ((121884, 1), (122885, 0)):
            self.sample(x, 86036, 1095, layer=layer)
            self.assertNotIn(0x3fd, self.ops(self.story.poll()))
        self.sample(121884, 86036, 1095)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        self.position.pos = 121884, 86036, 1095, 0
        self.load(13901)
        event = self.d.school_event
        self.assertIsInstance(event, chonghua.ChonghuaStory)
        skills = self.session.active[0]
        self.enterContext(patch.object(self.session.fashion_summons, 'clock', self.clock))
        player = self.flow.role['actor_id']
        casts = ultimates = player_deaths = revives = 0
        defeated = set()

        def record(packets):
            nonlocal player_deaths, revives
            for packet in packets:
                opcode = int.from_bytes(packet[4:8], 'big')
                if opcode == 0x533 and int.from_bytes(packet[16:24], 'big') == player:
                    player_deaths += 1
                elif opcode == 0x53d:
                    revives += 1
            return packets

        def play(step, x, y, z):
            packets = []
            for _ in range(128):
                self.sample(x, y, z)
                packets.extend(record(self.d.poll_replies()))
                if event.step != step:
                    return packets
                self.clock.now = max(self.clock.now + 1, event.next_line)
                if event.track_step == step:
                    self.clock.now = max(self.clock.now, event.track_started +
                                         max(times[-1] for times in event.tracks.times.values()))
            self.fail(('重华乱舞演出停滞', step, event.next_line, self.world.pending))

        def spawn(start):
            for _ in range(3):
                record(self.d.poll_replies())
            units = dict(self.d.dungeon_units)
            self.assertEqual({node['row']['boss_id'] for node in units.values()},
                             {row['boss_id'] for row in event.waves[start]})
            return units

        def cast(root, node=None):
            nonlocal casts, ultimates
            if not self.flow.store.state.powers[0][0]:
                self.assertIsNotNone(self.d.dead_at)
                self.clock.now = self.d.dead_at
                record(self.d.poll_replies())
                self.assertGreater(self.flow.store.state.powers[0][0], 0)
            if node is not None:
                point, _ = position(node, self.clock())
                self.sample(point[0] - 35, point[1], point[2], point[3])
            if root == chonghua.XP:
                self.clock.now += 130
                ultimates += 1
            casts += 1
            record(self.session.handle_request(0x172, request(root, 26000 + casts,
                0 if root == chonghua.XP else node['actor'], actor=player)))
            for _ in range(95 if root == chonghua.XP else 14):
                self.clock.now += .1
                record(self.d.accepted(skills.poll_replies()))
                if root != chonghua.XP:
                    record(self.d.poll_replies())

        def defeat_wave(start, end):
            units = spawn(start)
            for actor, node in units.items():
                for _ in range(360):
                    if not node['hp'][0]:
                        break
                    cast(ROOTS[7], node)
                self.assertEqual(node['hp'][0], 0, (node['row'], skills.entry_skills.last_result))
                defeated.add(actor)
                print(dict(career=7, chonghua_slot=node['row']['boss_id'], casts=casts,
                           bits=event.step, natural_revives=revives), flush=True)
            self.assertEqual(event.step, end)
            self.assertEqual(set(self.flow.store.state.travel['instance']['dead']), defeated)

        self.assertIn(event.cue(40), play(0, 121884, 86036, 1095))
        defeat_wave(chonghua.FARM, chonghua.SEARCH)
        self.assertIn(event.cue(221), play(chonghua.SEARCH, 121884, 86036, 1095))
        self.sample(125941, 84395, 1120, layer=1)
        self.d.poll_replies()
        self.assertEqual(event.step, chonghua.APPROACH)
        self.sample(125941, 84395, 1120)
        self.d.poll_replies()
        self.assertIn(event.cue(1754), play(chonghua.QUESTION, 125941, 84395, 1120))
        for start, end, destination, following in (
                (chonghua.RONIN, chonghua.FOLLOW, (126952, 87108, 1011), chonghua.ASSASSINS),
                (chonghua.ASSASSINS, chonghua.FURTHER, (128210, 89243, 1023), chonghua.REAR),
                (chonghua.REAR, chonghua.CROSS, (126108, 102010, 931), chonghua.LESSON)):
            defeat_wave(start, end)
            play(end, *destination)
            self.assertEqual(event.step, following)
        self.assertIn(skills.learn_packet, play(chonghua.LESSON, 126108, 102010, 931))
        self.assertEqual(self.flow.store.state.powers[4][0], 500)
        enemies = spawn(chonghua.DEADLY)
        node = next(iter(enemies.values()))
        cast(ROOTS[7], node)
        self.assertTrue(all(target['hp'][0] == target['hp'][1] == 47 for target in enemies.values()))
        self.assertEqual(event.step, chonghua.DEADLY)
        self.sample(126253 - 5000, 101335, 1000)
        cast(chonghua.XP)
        self.assertTrue(all(target['hp'][0] == 47 for target in enemies.values()))
        self.d.poll_replies()
        self.assertEqual(self.flow.store.state.powers[4][0], 500)
        self.sample(126253, 101335, 1000)
        for _ in range(4):
            if event.step == chonghua.VICTORY:
                break
            cast(chonghua.XP)
            if event.step != chonghua.VICTORY:
                self.d.poll_replies()
        self.assertEqual(event.step, chonghua.VICTORY, skills.entry_skills.last_result)
        self.assertTrue(all(node['hp'][0] == 0 for node in enemies.values()))
        defeated.update(enemies)
        self.assertEqual(len(defeated), 44)
        self.assertEqual(set(self.flow.store.state.travel['instance']['dead']), defeated)
        self.assertEqual(self.flow.store.state.powers[4][0], 0)
        self.assertIn(event.cue(794), play(chonghua.VICTORY, 126253, 101335, 1000))
        play(chonghua.CLUE, 130787, 97903, 2138)
        self.assertIn(event.cue(1793), play(chonghua.READ, 130787, 97903, 2138))
        self.assertIn(event.cue(2547), play(chonghua.FAREWELL, 130787, 97903, 2138))
        self.assertEqual(event.step, chonghua.DONE)
        self.reject(32412)
        self.assertIn(0x3fd, self.ops(self.d.poll_replies()))
        self.load(10002)
        self.session.world_experience.settle()
        self.commit(32412, 32637)
        self.reject(32637)
        powers = copy.deepcopy(self.flow.store.state.powers)
        self.cold_login(10002)
        state = self.flow.store.state
        self.assertEqual(state.powers, powers)
        self.assertEqual(state.wallets['bound_silver'], 1001550)
        self.assertEqual(sum(item.template_id == 6602003 and bool(item.flags & 1) for item in state.items), 1)
        self.assertEqual(player_deaths, revives)
        print(dict(checkpoint=True, career=7, start_quest=32412, quest=32637, bits=0, enemies=len(defeated),
                   cast_requests=casts, ultimate_requests=ultimates, player_deaths=player_deaths, natural_revives=revives,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)


    def test_gaibang_checkpoint28845_completes_herbs_parent28814(self):
        import struct
        from unittest.mock import patch
        import entity_protocol as wire
        import quest_protocol as quest
        from story_opening import school_counts

        self.school_checkpoint(3, 28845, 1113, 1001510)
        assets = copy.deepcopy(self.flow.store.state)
        self.assertEqual(assets.story_opening['skill_grants']['28813'],
                         dict(career=3, level=2, skills=[1103200]))
        self.reject(28845)
        self.reject(28814)
        self.sample(145914, 148194, 6350)
        self.story.poll()
        self.assertIsNone(self.story.gathering)
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', 28845, self.meet(14, z=6350), 0))))
        self.commit(28845, 28846)
        self.reject(28846)
        self.enterContext(patch.object(self.session.calendar.force_quick, 'clock', self.clock))
        self.sample(145914, 148194, 6350)
        self.story.poll()
        self.assertEqual(len(self.story.gathering.points), 43)
        self.assertEqual(self.story.gathering.duration_ms, 3000)
        self.assertEqual(self.story.gathering.refresh_seconds, 5)
        slots = sorted(obj.instance for obj in self.story.gathering.points.values())[:5]
        player = self.flow.role['actor_id']
        for number, slot in enumerate(slots, 1):
            obj = next(obj for obj in self.story.gathering.points.values() if obj.instance == slot)
            activate = struct.pack('>iQQ', 1, obj.actor, player)
            if number == 1:
                for x, layer in ((obj.x + 201, 0), (obj.x, 1)):
                    self.sample(x, obj.y, obj.z, layer=layer)
                    self.story.poll()
                    self.assertIn(wire.build_activate_notify(obj.actor, player, -1),
                                  self.flow.send(wire.ACTIVATE_REQ, activate))
                self.sample(obj.x, obj.y, obj.z)
                self.story.poll()
                self.assertIn(wire.build_collect_phase(900202, player, obj.actor, 2, 3000),
                              self.flow.send(wire.ACTIVATE_REQ, activate))
                self.sample(obj.x + 201, obj.y, obj.z)
                self.assertIn(wire.build_collect_phase(900202, player, obj.actor, 0x200), self.story.poll())
                self.assertEqual(school_counts(28846, self.flow.store.state.story_opening['bits']), [0])
            self.sample(obj.x, obj.y, obj.z)
            self.story.poll()
            saved = self.flow.store.path.read_bytes()
            self.assertIn(wire.build_collect_phase(900202, player, obj.actor, 2, 3000),
                          self.flow.send(wire.ACTIVATE_REQ, activate))
            deadline = self.story.gathering.collecting[1]
            self.clock.now = deadline - .01
            self.assertNotIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
            self.assertEqual(self.flow.store.path.read_bytes(), saved)
            self.reject(28846)
            self.reject(28814)
            self.clock.now = deadline
            self.assertIn(quest.build_events([(1, (28846, 0, number, None))]), self.story.poll())
            row = self.flow.store.state.story_opening
            self.assertEqual(school_counts(28846, row['bits']), [number])
            self.assertEqual(row['picked'][str(slot)], round((deadline + 5) * 1000))
            saved = self.flow.store.path.read_bytes()
            self.assertIn(wire.build_activate_notify(obj.actor, player, -1),
                          self.flow.send(wire.ACTIVATE_REQ, activate))
            self.assertEqual(self.flow.store.path.read_bytes(), saved)
            if number == 2:
                picked = copy.deepcopy(row['picked'])
                saved_time = self.clock.now
                self.cold_login(10003)
                self.bind_scene()
                self.clock.now = saved_time
                self.enterContext(patch.object(self.session.calendar.force_quick, 'clock', self.clock))
                self.assertEqual(self.flow.store.state.story_opening['picked'], picked)
                self.sample(obj.x, obj.y, obj.z)
                self.story.poll()
                self.assertEqual(school_counts(28846, self.flow.store.state.story_opening['bits']), [2])
        for name in ('items', 'equipped', 'wallets', 'actor_experience', 'powers'):
            self.assertEqual(getattr(self.flow.store.state, name), getattr(assets, name))
        self.commit(28846, 28847)
        self.reject(28847)
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', 28847, self.meet(14, z=6350), 2))))
        self.commit(28847, 28814)
        self.assertIs(self.flow.store.state.story_opening['gaibang_28814_reported'], True)
        self.commit(28814, 28874)
        self.reject(28874)
        powers = copy.deepcopy(self.flow.store.state.powers)
        self.cold_login(10003)
        state = self.flow.store.state
        self.assertEqual(state.actor_experience,
                         dict(assets.actor_experience, current=assets.actor_experience['current'] + 20))
        self.assertEqual(state.wallets['bound_silver'], 1001530)
        self.assertNotIn('picked', state.story_opening)
        self.assertEqual(state.story_opening['skill_grants'], assets.story_opening['skill_grants'])
        self.assertEqual(state.powers, powers)
        for name in ('items', 'equipped', 'powers'):
            self.assertEqual(getattr(state, name), getattr(assets, name))
        print(dict(checkpoint=True, career=3, start_quest=28845, completed_parent=28814, quest=28874, bits=0,
                   herbs=5, collect_seconds=3, enemies=0, cast_requests=0, player_deaths=0, natural_revives=0,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)

    def test_tianxiang_checkpoint32637_clears_swordsmen_parent32413(self):
        from identity_fishing_waters import catalog
        from native_basic_attacks import ROOTS
        import quest_protocol as quest
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import active_story_groups, school_counts

        self.school_checkpoint(7, 32637, 1313, 1001550)
        items = copy.deepcopy(self.flow.store.state.items)
        grants = copy.deepcopy(self.flow.store.state.story_opening['skill_grants'])
        self.reject(32637)
        self.reject(32413)
        area, = catalog().regions(10002, 80201)
        for x, layer in ((area['x'], 1), (area['x'] + area['radius'] + 1, 0)):
            self.sample(x, area['y'], area['z'], layer=layer)
            self.story.poll()
            self.assertEqual(self.flow.store.state.story_opening['bits'], 0)
        self.sample(area['x'], area['y'], area['z'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
        self.commit(32637, 32619)
        self.reject(32619)
        self.reject(32413)
        mobs = self.session.world_mobs
        mobs.poll_replies()
        groups = active_story_groups(self.flow.store.state.story_opening, 10002)
        requirements = {20119009: (0, 1), 20119010: (1, 4)}
        points = [point for point in mobs.points.values() if point['point_id'] in groups
                  and point['template_id'] in requirements]
        for template, (_, needed) in requirements.items():
            self.assertGreaterEqual(sum(point['template_id'] == template for point in points), needed)
        casts = 0
        for point in points:
            index, needed = requirements[point['template_id']]
            if school_counts(32619, self.flow.store.state.story_opening['bits'])[index] == needed:
                continue
            self.sample(point['x'] - 40, point['y'], layer=point['layer'])
            for _ in range(3):
                self.clock.now = max(self.clock.now, mobs.retry_at)
                mobs.poll_replies()
            key = str(point['point_id'])
            mob = mobs.entries[key]
            if not mob['alive']:
                continue
            actor = mob['actor']
            self.assertIn(actor, mobs.visible)
            for _ in range(360):
                mob = mobs.state['mobs'][actor]
                x, y, z, layer = mob['physical_position']
                self.position.pos = x - 40, y, z, layer
                casts += 1
                self.session.handle_request(0x172, request(ROOTS[7], 43000 + casts, actor,
                    actor=self.flow.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    mobs.accepted(self.session.active[0].poll_replies())
                    mobs.poll_replies()
                self.assertGreater(self.flow.store.state.powers[0][0], 0)
                if not mobs.entries[key]['alive']:
                    break
            self.assertFalse(mobs.entries[key]['alive'],
                             (key, mobs.entries[key]['hp'], self.session.active[0].entry_skills.last_result))
            print(dict(career=7, swordsman_point=key, casts=casts,
                       counts=school_counts(32619, self.flow.store.state.story_opening['bits'])), flush=True)
        self.assertEqual(school_counts(32619, self.flow.store.state.story_opening['bits']), [1, 4])
        defeated = len(mobs.state['deaths'])
        self.assertGreaterEqual(defeated, 5)
        self.session.world_experience.settle()
        self.commit(32619, 32413)
        reward_level = self.flow.store.state.actor_experience['level']
        self.commit(32413, 32414)
        self.reject(32414)
        powers = copy.deepcopy(self.flow.store.state.powers)
        self.cold_login(10002)
        state = self.flow.store.state
        self.assertEqual(state.powers, powers)
        self.assertEqual(state.wallets['bound_silver'], 1001600)
        self.assertEqual([item for item in state.items if item.template_id != 2002009],
                         [item for item in items if item.template_id != 2002009])
        self.assertEqual(sum(item.count for item in state.items if item.template_id == 2002009 and item.flags & 1),
                         sum(item.count for item in items if item.template_id == 2002009 and item.flags & 1) + 5)
        self.assertEqual(state.story_opening['skill_grants'],
                         dict(grants, **{'32413': dict(career=7, level=reward_level, skills=[1103200])}))
        print(dict(checkpoint=True, career=7, start_quest=32637, completed_parent=32413, quest=32414, bits=0,
                   enemies=defeated, cast_requests=casts, player_deaths=0, natural_revives=0,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)


    def late_checkpoint(self, career, quest, experience, silver, *, level=2, powers=None):
        from unittest.mock import patch

        self.school_checkpoint(career, quest, experience, silver, level=level, powers=powers)
        quick = self.session.calendar.force_quick
        self.late_epoch = quick.clock() - self.clock.now
        self.enterContext(patch.object(quick, 'clock', lambda: self.late_epoch + self.clock.now))
        self.enterContext(patch.object(self.session.fashion_summons, 'clock', self.clock))
        self.late_stats = dict(start_quest=quest, casts=0, player_deaths=0, revives=0, deaths=set())

    def late_record(self, packets):
        for packet in packets:
            opcode = int.from_bytes(packet[4:8], 'big')
            if opcode == 0x533 and int.from_bytes(packet[16:24], 'big') == self.flow.role['actor_id']:
                self.late_stats['player_deaths'] += 1
            elif opcode == 0x53d:
                self.late_stats['revives'] += 1
        return packets

    def late_talk(self, qid, index, slot):
        import struct
        import quest_protocol as quest

        z = self.world.height_details[str(slot)]['physical_z'] if str(slot) in self.world.height_details else 1000
        actor = self.meet(slot, z=z)
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.flow.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', qid, actor, index))))

    def late_menu(self, slot, root, leaf, destination):
        import struct
        from npc_protocol import build_npc_function_response

        z = self.world.height_details[str(slot)]['physical_z'] if str(slot) in self.world.height_details else 1000
        actor = self.meet(slot, [root], z=z)
        self.assertIn(build_npc_function_response(actor, leaf, error=0),
                      self.flow.send(0x151a, struct.pack('>QiI', actor, leaf, 0)))
        target = self.flow.store.state.travel['pending']['target']
        self.assertEqual(target['map_id'], destination)
        self.position.pos = target['x'], target['y'], target['z'], target['layer']
        return self.late_record(self.load(destination))

    def late_area(self, qid):
        from identity_fishing_waters import catalog
        import quest_protocol as quest

        target = next(target for target in self.targets(qid) if target['kind'] == 'QRT_ENTER_AREA')
        area = target['region'] if 'region' in target else catalog().regions(target['target'], target['second'])[0]
        before = self.flow.store.state.story_opening['bits']
        self.sample(area['x'], area['y'], layer=1)
        self.story.poll()
        self.assertEqual(self.flow.store.state.story_opening['bits'], before)
        self.sample(area['x'], area['y'])
        self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))

    def late_gather(self, qid, slot, seconds):
        import struct
        import entity_protocol as wire

        point = next(point for target in self.targets(qid) for point in target.get('points', ()) if point[0] == slot)
        self.sample(*point[1:4])
        self.story.poll()
        gather = self.story.gathering
        self.assertEqual(gather.duration_ms, seconds * 1000)
        obj = next(obj for obj in gather.points.values() if obj.instance == slot)
        player = self.flow.role['actor_id']
        request = struct.pack('>iQQ', 1, obj.actor, player)
        self.assertIn(wire.build_collect_phase(gather.skill, player, obj.actor, 2, seconds * 1000),
                      self.flow.send(wire.ACTIVATE_REQ, request))
        deadline = gather.collecting[1]
        before = copy.deepcopy(self.flow.store.state.story_opening)
        self.clock.now = deadline - self.late_epoch - .01
        self.story.poll()
        self.assertEqual(self.flow.store.state.story_opening, before)
        self.clock.now = deadline - self.late_epoch
        self.assertIn(wire.build_activate_notify(obj.actor, player, 0), self.story.poll())
        saved = self.flow.store.path.read_bytes()
        self.assertIn(wire.build_activate_notify(obj.actor, player, -1), self.flow.send(wire.ACTIVATE_REQ, request))
        self.assertEqual(self.flow.store.path.read_bytes(), saved)

    def late_public_fight(self, qid):
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import active_story_groups, school_counts

        mobs = self.session.world_mobs
        mobs.poll_replies()
        groups = active_story_groups(self.flow.store.state.story_opening, self.world.map_id)
        requirements = {t['target']: (i, t['second']) for i, t in enumerate(self.targets(qid))
                        if t['kind'] in ('QRT_KILL_MONSTER', 'QRT_KILL_MONSTER_ASSOCIATION')}
        points = [p for p in mobs.points.values() if p['point_id'] in groups and p['template_id'] in requirements]
        self.assertTrue(points, (qid, groups))
        for point in points:
            index, needed = requirements[point['template_id']]
            if school_counts(qid, self.flow.store.state.story_opening['bits'])[index] == needed:
                continue
            self.sample(point['x'] - 40, point['y'], layer=point['layer'])
            for _ in range(3):
                self.clock.now = max(self.clock.now, mobs.retry_at)
                self.late_record(mobs.poll_replies())
            key = str(point['point_id'])
            actor = mobs.entries[key]['actor']
            for _ in range(360):
                if (not mobs.entries[key]['alive'] or
                        school_counts(qid, self.flow.store.state.story_opening['bits'])[index] == needed):
                    break
                mob = mobs.state['mobs'][actor]
                x, y, z, layer = mob['physical_position']
                self.position.pos = x - 40, y, z, layer
                self.late_stats['casts'] += 1
                self.late_record(self.session.handle_request(0x172, request(ROOTS[self.career],
                    10000 + self.late_stats['casts'], actor, actor=self.flow.role['actor_id'])))
                for _ in range(14):
                    self.clock.now += .1
                    self.late_record(mobs.accepted(self.session.active[0].poll_replies()))
                    self.late_record(mobs.poll_replies())
                self.assertGreater(self.flow.store.state.powers[0][0], 0)
            self.assertTrue(not mobs.entries[key]['alive'] or
                school_counts(qid, self.flow.store.state.story_opening['bits'])[index] == needed,
                (qid, key, mobs.entries[key]['hp']))
        counts = school_counts(qid, self.flow.store.state.story_opening['bits'])
        for index, needed in requirements.values():
            self.assertEqual(counts[index], needed)
        self.late_stats['deaths'].update(('public', self.world.map_id, actor) for actor in mobs.state['deaths'])
        self.session.world_experience.settle()
        print(dict(career=self.career, public_quest=qid, counts=counts, casts=self.late_stats['casts']), flush=True)

    def late_play(self, step, x, y, z=1000, layer=0):
        event = self.d.school_event
        packets = []
        for _ in range(400):
            self.sample(x, y, z, layer)
            packets.extend(self.late_record(self.d.poll_replies()))
            if event.step != step:
                return packets
            self.clock.now = max(self.clock.now + 1, event.next_line)
        self.fail(('原演出未推进', event.spec.quest, step, event.next_line, self.world.pending))

    def late_scene_fight(self, size, following):
        from native_basic_attacks import ROOTS
        from native_dungeon_units import position
        from static.world_mobs.test_world_mob_runtime import request

        event = self.d.school_event
        for _ in range(3):
            self.late_record(self.d.poll_replies())
        slots = {node['row']['boss_id'] for node in self.d.dungeon_units.values() if node['hp'][0]}
        self.assertEqual(len(slots), size, (event.spec.quest, event.step))
        for slot in sorted(slots):
            for _ in range(360):
                if not self.flow.store.state.powers[0][0]:
                    self.assertIsNotNone(self.d.dead_at)
                    self.clock.now = self.d.dead_at
                    self.late_record(self.d.poll_replies())
                    self.assertGreater(self.flow.store.state.powers[0][0], 0)
                node = next((node for node in self.d.dungeon_units.values() if node['row']['boss_id'] == slot), None)
                if node is None or not node['hp'][0]:
                    break
                point, _ = position(node, self.clock())
                self.sample(point[0] - 35, point[1], point[2], point[3])
                self.late_stats['casts'] += 1
                self.late_record(self.session.handle_request(0x172, request(ROOTS[self.career],
                    10000 + self.late_stats['casts'], node['actor'], actor=self.flow.role['actor_id'])))
                for _ in range(14):
                    self.clock.now += .1
                    self.late_record(self.d.accepted(self.session.active[0].poll_replies()))
                    self.late_record(self.d.poll_replies())
            else:
                self.fail(('正式战斗未击败', event.spec.quest, slot, node['hp'], self.session.active[0].entry_skills.last_result))
        self.assertEqual(event.step, following)
        self.late_stats['deaths'].update((self.d.instance, actor)
                                       for actor in self.flow.store.state.travel['instance']['dead'])
        print(dict(career=self.career, instance_quest=event.spec.quest, bits=event.step,
                   enemies=len(self.late_stats['deaths']), casts=self.late_stats['casts'],
                   deaths=self.late_stats['player_deaths'], revives=self.late_stats['revives']), flush=True)

    def late_exit(self, map_id):
        self.assertEqual(self.d.school_event.step, self.d.school_event.spec.done)
        self.assertIn(0x3fd, self.ops(self.late_record(self.d.poll_replies())))
        self.load(map_id)

    def late_finish(self, map_id, quest, silver):
        self.reject(quest)
        powers = copy.deepcopy(self.flow.store.state.powers)
        groups = set(self.session.active[0].groups)
        self.cold_login(map_id)
        state = self.flow.store.state
        self.assertEqual(state.powers, powers)
        self.assertEqual(set(self.flow.session.active[0].groups), groups)
        self.assertEqual((state.story_opening['quest'], state.story_opening['bits']), (quest, 0))
        self.assertEqual(state.wallets['bound_silver'], silver)
        self.assertEqual(self.late_stats['player_deaths'], self.late_stats['revives'])
        print(dict(checkpoint=True, career=self.career, start_quest=self.late_stats['start_quest'], quest=quest, bits=0,
                   enemies=len(self.late_stats['deaths']), cast_requests=self.late_stats['casts'],
                   player_deaths=self.late_stats['player_deaths'], natural_revives=self.late_stats['revives'],
                   experience=state.actor_experience, silver=silver, powers=state.powers,
                   original_rewards=True, cold_session=True, temporary_store=str(self.flow.fixture.root)), flush=True)

    def test_gaibang_checkpoint28874_completes_token_jiangshan_and_bamboo(self):
        self.late_checkpoint(3, 28874, 1133, 1001530)
        self.reject(28815)
        self.late_public_fight(28874)
        self.commit(28874, 28875)
        self.late_area(28875)
        self.late_public_fight(28875)
        self.late_gather(28875, 40026, 3)
        self.commit(28875, 28815)
        self.commit(28815, 28816)
        self.late_talk(28816, 0, 15)
        self.commit(28816, 28817)
        self.reject(28817)
        self.late_menu(15, 1011702300, 1011702300, 11902)
        self.late_play(gaibang.GREEN_ENTRANCE, 122155, 138220)
        self.late_play(gaibang.GREEN_FOLLOW, 115100, 135400)
        self.late_play(gaibang.GREEN_PAVILION, 115100, 135400)
        self.late_play(gaibang.GREEN_ARRIVAL, 114435, 135470)
        self.late_play(gaibang.GREEN_PARLEY, 114435, 135470)
        self.late_scene_fight(23, gaibang.GREEN_ESCAPE)
        self.late_play(gaibang.GREEN_ESCAPE, 114435, 135470)
        self.late_play(gaibang.GREEN_ROUTE, 118175, 130150, layer=1)
        self.late_play(gaibang.GREEN_FAREWELL, 118175, 130150, layer=1)
        self.late_exit(10003)
        self.commit(28817, 28818)
        self.late_finish(10003, 28818, 1001680)

    def test_gaibang_checkpoint28818_completes_elders_movie_and_report(self):
        self.late_checkpoint(3, 28818, 1948, 1001680)
        self.late_talk(28818, 0, 17)
        self.commit(28818, 28819)
        self.reject(28819)
        self.late_menu(17, 1011702900, 1011702900, 11905)
        self.late_play(gaibang.NIGHT_START, 200647, 147404)
        self.late_play(gaibang.NIGHT_LISTEN, 200647, 147404)
        event = self.d.school_event
        self.assertIn(event.cue(339), self.d.poll_replies())
        self.clock.now = event.next_line
        self.assertIn(event.cue(320), self.d.poll_replies())
        self.assertAlmostEqual(event.next_line - self.clock.now, 68)
        self.clock.now = event.next_line - .01
        self.d.poll_replies()
        self.assertEqual(event.step, gaibang.NIGHT_MOVIE)
        self.clock.now = event.next_line
        self.d.poll_replies()
        self.assertEqual(event.step, gaibang.NIGHT_LANDING)
        self.assertIn(0x3fd, self.ops(self.d.poll_replies()))
        target = self.flow.store.state.travel['pending']['target']
        self.position.pos = target['x'], target['y'], target['z'], target['layer']
        self.load(11905)
        self.late_play(gaibang.NIGHT_LANDING, target['x'], target['y'], target['z'], target['layer'])
        self.late_exit(10003)
        self.commit(28819, 10198)
        self.late_talk(10198, 0, 33)
        self.commit(10198, 28820)
        self.commit(28820, 28891)
        self.late_finish(10003, 28891, 1001825)

    def test_tianxiang_checkpoint32414_completes_xingluo_chess_and_bailu(self):
        import story_xingluo as chess

        self.late_checkpoint(7, 32414, 1528, 1001600)
        self.reject(32414)
        self.late_menu(2414, 1011904500, 1011904502, 13902)
        self.late_play(chess.MEET, 149320, 64274)
        self.late_play(chess.NOTICE, 149320, 64274)
        self.late_play(chess.INTERRUPT, 149320, 64274)
        for size, following in ((8, chess.RALLY), (7, chess.SAMURAI_ORDER), (4, chess.CHALLENGE), (1, chess.RETREAT)):
            self.late_scene_fight(size, following)
            if following != chess.RETREAT:
                self.late_play(following, 149320, 64274)
        for step in (chess.RETREAT, chess.RESULT, chess.FAREWELL):
            self.late_play(step, 149320, 64274)
        self.late_exit(10002)
        self.commit(32414, 32620)
        self.late_talk(32620, 0, 2416)
        self.commit(32620, 32621)
        self.late_public_fight(32621)
        self.commit(32621, 32415)
        self.commit(32415, 32416)
        self.reject(32416)
        self.late_menu(2419, 1011901700, 1011901702, 13903)
        self.late_play(0, 160793, 88398)
        self.late_play(1, 160793, 88398)
        self.late_play(2, 160793, 88398)
        self.late_exit(10002)
        self.commit(32416, 32622)
        self.late_finish(10002, 32622, 1001830)


    def test_gaibang_checkpoint28891_completes_bait_hidden_lake_and_moqi(self):
        import struct
        from npc_protocol import build_npc_function_response

        self.late_checkpoint(3, 28891, 2128, 1001825)
        self.late_area(28891)
        self.commit(28891, 28892)
        self.late_talk(28892, 1, 19)
        self.commit(28892, 28848)
        point = self.world.points['220']
        z = self.world.height_details['220']['physical_z'] if '220' in self.world.height_details else 1000
        actor = self.meet(220, [1011709807], z=z)
        raw = struct.pack('>QiI', actor, 1011709807, 0)
        self.assertIn(build_npc_function_response(actor, 1011709807, error=0), self.flow.send(0x151a, raw))
        self.assertEqual(sum(item.count for item in self.flow.store.state.items if item.template_id == gaibang.BAIT), 1)
        saved = self.flow.store.path.read_bytes()
        self.assertIn(build_npc_function_response(actor, 1011709807, error=-1), self.flow.send(0x151a, raw))
        self.assertEqual(self.flow.store.path.read_bytes(), saved)
        self.late_gather(28848, 40025, 3)
        self.commit(28848, 28849)
        self.late_talk(28849, 4, 19)
        self.commit(28849, 28821)
        self.commit(28821, 28822)
        self.assertFalse(any(item.template_id == gaibang.BAIT for item in self.flow.store.state.items))
        self.late_area(28822)
        self.late_public_fight(28822)
        self.commit(28822, 29983)
        self.late_area(29983)
        self.commit(29983, 28894)
        self.late_talk(28894, 1, 32)
        self.commit(28894, 28823)
        self.commit(28823, 28824)
        self.late_finish(10003, 28824, 1001945)

    def test_gaibang_checkpoint28824_completes_red_plum_interview_and_counterattack(self):
        self.late_checkpoint(3, 28824, 2733, 1001945)
        self.reject(28824)
        self.late_area(28824)
        self.late_public_fight(28824)
        self.commit(28824, 28825)
        self.late_talk(28825, 0, 34)
        self.commit(28825, 28895)
        self.late_area(28895)
        self.commit(28895, 28896)
        self.late_public_fight(28896)
        self.commit(28896, 28826)
        self.commit(28826, 28827)
        self.assertIn(13115001, self.session.active[0].groups)
        self.late_finish(10003, 28827, 1002165)

    def test_gaibang_checkpoint28827_completes_rescue_ancestral_and_hangzhou_handoff(self):
        import story_gaibang_ancestral as hall
        import story_gaibang_rescue as rescue

        self.late_checkpoint(3, 28827, 1393, 1002165, level=3,
                             powers={0: (629, 629), 1: (540, 540), 4: (0, 1000)})
        self.reject(28827)
        self.sample(101828, 64971, 12394)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        target = self.flow.store.state.travel['pending']['target']
        self.assertEqual(target['map_id'], 11903)
        self.position.pos = target['x'], target['y'], target['z'], target['layer']
        self.load(11903)
        self.late_play(rescue.RESCUE_ENTRY, 91592, 65112, 10408)
        self.late_play(rescue.RESCUE_APPROACH, 101490, 64954, 12394)
        self.late_play(rescue.RESCUE_OPENING, 101490, 64954, 12394)
        self.late_scene_fight(24, rescue.RESCUE_THREAT)
        for step in (rescue.RESCUE_THREAT, rescue.RESCUE_ARRIVAL, rescue.RESCUE_ANSWER, rescue.RESCUE_DESCENT):
            self.late_play(step, 99813, 64941, 12158)
        self.late_scene_fight(1, rescue.RESCUE_REPORT)
        self.late_play(rescue.RESCUE_REPORT, 99177, 64414, 12159)
        self.late_exit(10003)
        self.commit(28827, 28897)
        self.late_area(28897)
        self.commit(28897, 28898)
        self.late_public_fight(28898)
        self.commit(28898, 28828)
        self.commit(28828, 28829)
        self.reject(28829)
        self.late_menu(20, 1011704200, 1011704200, 11904)
        self.late_play(hall.ENTRY, 166114, 94969, 8363)
        self.late_play(hall.FOLLOW, 166114, 94969, 8363)
        self.late_play(hall.FIELD, 173864, 93106, 10131)
        self.late_play(hall.PARLEY, 173864, 93106, 10131)
        self.late_play(hall.WITHDRAW, 173864, 93106, 10131)
        self.late_scene_fight(8, hall.BOSS)
        self.late_scene_fight(1, hall.AFTERMATH)
        self.late_play(hall.AFTERMATH, 173864, 93106, 10131)
        self.late_play(hall.REBUKE, 173864, 93106, 10131)
        for step in (hall.COURTYARD, hall.MEETING, hall.SECRET, hall.DISMISS, hall.COUNTDOWN):
            self.late_play(step, 182195, 89459, 11703)
        self.late_exit(10003)
        self.commit(28829, 28840)
        self.assertIn(2110001, self.session.active[0].groups)
        self.late_talk(28840, 0, 35)
        self.late_talk(28840, 1, 36)
        self.commit(28840, 28841)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        target = self.flow.store.state.travel['pending']['target']
        self.assertEqual(target['map_id'], 10010)
        self.position.pos = target['x'], target['y'], target['z'], target['layer']
        self.load(10010)
        self.late_area(28841)
        self.commit(28841, 28830)
        self.commit(28830, 5414)
        self.late_finish(10010, 5414, 1002400)

    def test_tianxiang_checkpoint32622_completes_uninvited_miyun_and_remnants(self):
        import story_miyun as miyun

        self.late_checkpoint(7, 32622, 2103, 1001830)
        self.late_talk(32622, 0, 2419)
        self.commit(32622, 32623)
        self.late_public_fight(32623)
        self.commit(32623, 32624)
        self.late_talk(32624, 3, 2420)
        self.commit(32624, 32417)
        self.commit(32417, 32418)
        self.reject(32418)
        self.sample(173299, 78866)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        target = self.flow.store.state.travel['pending']['target']
        self.assertEqual(target['map_id'], 13904)
        self.position.pos = target['x'], target['y'], target['z'], target['layer']
        self.load(13904)
        self.late_play(miyun.WATCH, 175068, 75537)
        self.late_play(miyun.OBSERVE, 176451, 75632)
        self.late_play(miyun.MEETING, 176451, 75632)
        self.late_play(miyun.DEPART, 176451, 75632)
        self.late_play(miyun.FOLLOW, 195775, 56903)
        self.late_play(miyun.ARRIVAL, 195775, 56903)
        self.late_scene_fight(16, miyun.CHALLENGE)
        self.late_play(miyun.CHALLENGE, 195775, 56903)
        self.late_scene_fight(1, miyun.VICTORY)
        self.late_play(miyun.VICTORY, 195775, 56903)
        self.late_exit(10002)
        self.commit(32418, 32625)
        self.late_public_fight(32625)
        self.commit(32625, 32419)
        self.commit(32419, 32632)
        self.late_finish(10002, 32632, 1002030)

    def test_tianxiang_checkpoint32632_completes_report_lamps_and_umbrella_duel(self):
        self.late_checkpoint(7, 32632, 1093, 1002030, level=3,
                             powers={0: (616, 616), 1: (540, 540), 4: (0, 1000)})
        self.late_talk(32632, 0, 2409)
        self.commit(32632, 32426)
        self.commit(32426, 32627)
        self.late_talk(32627, 0, 2407)
        self.commit(32627, 32628)
        self.reject(32628)
        for slot in (40107, 40138, 40141, 40146, 40149):
            self.late_gather(32628, slot, 2)
        self.commit(32628, 32420)
        self.commit(32420, 32421)
        self.reject(32421)
        self.late_menu(2407, 1011901900, 1011901903, 13905)
        self.late_play(0, 182209, 138384, 22850)
        self.late_play(1, 182209, 138384, 22850)
        self.late_scene_fight(1, 3)
        self.late_play(3, 182209, 138384, 22850)
        self.late_exit(10002)
        self.commit(32421, 32629)
        self.late_finish(10002, 32629, 1002230)

    def test_tianxiang_checkpoint32629_completes_festival_farewell_and_hangzhou_handoff(self):
        self.late_checkpoint(7, 32629, 1313, 1002230, level=3,
                             powers={0: (616, 616), 1: (540, 540), 4: (0, 1000)})
        self.late_talk(32629, 0, 2407)
        self.commit(32629, 32630)
        self.assertIn(0x3fd, self.ops(self.story.poll()))
        pending = self.flow.store.state.travel['pending']
        self.assertEqual(pending['teleport_id'], 16239)
        target = pending['target']
        self.assertEqual(target['map_id'], 10002)
        self.position.pos = target['x'], target['y'], target['z'], target['layer']
        self.load(10002)
        point = self.world.points['2401']
        self.sample(point['x'], point['y'], target['z'], point['layer'])
        self.late_talk(32630, 1, 2401)
        self.commit(32630, 32422)
        self.commit(32422, 32423)
        self.reject(32423)
        packets = self.late_menu(2400, 1011900800, 1011900801, 13910)
        event = self.d.school_event
        self.assertIn(event.cue(32), packets)
        self.assertAlmostEqual(event.next_line - self.clock.now, 1.8)
        self.clock.now = event.next_line
        self.assertIn(event.cue(267), self.d.poll_replies())
        self.assertAlmostEqual(event.next_line - self.clock.now, 42.5)
        deadline = event.next_line
        self.clock.now = deadline - .01
        self.d.poll_replies()
        self.assertEqual(event.step, 0)
        self.clock.now = deadline
        self.assertIn(event.cue(241), self.d.poll_replies())
        self.assertAlmostEqual(event.next_line - self.clock.now, .5)
        self.clock.now = event.next_line - .01
        self.d.poll_replies()
        self.assertEqual(event.step, 0)
        self.clock.now = event.next_line
        self.d.poll_replies()
        self.late_exit(10002)
        self.commit(32423, 32424)
        self.late_talk(32424, 0, 2401)
        self.commit(32424, 32425)
        self.assertIn(2110001, self.session.active[0].groups)
        self.late_menu(2982, 8003200, 8003201, 10010)
        self.late_area(32425)
        self.commit(32425, 5414)
        self.late_finish(10010, 5414, 1002400)

    def replay_fresh_handoff(self, career, methods):
        from unittest.mock import patch
        import quest_protocol as quest

        prefix = FreshChainReplayTests()
        self.addCleanup(prefix.doCleanups)
        self.flow, self.clock, existing_actors = prefix.replay_bamboo(career)
        self.career = career
        actor, path = self.flow.store.actor, self.flow.store.path
        entries, cold_logins = [], []
        original_bind, original_cold = self.bind_scene, self.cold_login

        def bind_existing():
            now = self.clock.now
            original_bind()
            self.clock.now = now

        def verify_entry(selected, stage, experience, silver, **_):
            self.assertEqual(selected, career)
            self.assertEqual((self.flow.store.actor, self.flow.store.path), (actor, path))
            self.assertEqual((self.flow.store.state.story_opening['quest'],
                              self.flow.store.state.story_opening['bits']), (stage, 0))
            self.assertEqual(self.flow.store.state.wallets['bound_silver'], silver)
            entries.append(stage)
            self.bind_scene()
            print(dict(fresh=True, reconstructed=False, career=career, continuing=stage,
                       experience=self.flow.store.state.actor_experience), flush=True)

        def school_entry(selected):
            verify_entry(selected, SCHOOLS[career]['quest'], None, 1000940)
            self.assertIn(0x3fd, self.ops(self.story.poll()))
            target = self.flow.store.state.travel['pending']['target']
            self.position.pos = target['x'], target['y'], target['z'], target['layer']
            self.load(target['map_id'])
            area, = self.targets(SCHOOLS[career]['quest'])
            self.sample(area['x'], area['y'])
            self.assertIn(quest.EVENT_NOTIFY, self.ops(self.story.poll()))
            self.commit(SCHOOLS[career]['quest'], SCHOOLS[career]['first'])

        def cold_existing(map_id):
            powers = copy.deepcopy(self.flow.store.state.powers)
            groups = set(self.flow.session.active[0].groups)
            original_cold(map_id)
            self.assertEqual((self.flow.store.actor, self.flow.store.path), (actor, path))
            self.assertEqual(self.flow.store.state.powers, powers)
            self.assertEqual(set(self.flow.session.active[0].groups), groups)
            live = self.flow.session.active[1].bag.effect_handler.powers
            for index in (0, 1, 4):
                self.assertEqual(live[index], powers[index])
            cold_logins.append(self.flow.store.state.story_opening['quest'])

        # 仅替换重建入口为连续角色核对；10200 原服务端成功转换仍缺原证据。
        with patch.object(self, 'checkpoint', side_effect=school_entry), \
             patch.object(self, 'school_checkpoint', side_effect=verify_entry), \
             patch.object(self, 'bind_scene', side_effect=bind_existing), \
             patch.object(self, 'cold_login', side_effect=cold_existing):
            for method in methods:
                getattr(self, method)()
        state = self.flow.store.state
        self.assertEqual((state.story_opening['quest'], state.story_opening['bits']), (5414, 0))
        self.assertEqual(self.flow.session.npcs.map_id, 10010)
        self.assertEqual(len(entries), len(methods))
        self.assertEqual({role['actor_id'] for role in self.flow.session.roles.roles},
                         existing_actors | {actor})
        print(dict(fresh=True, reconstructed=False, evidence_scope='local_offline_reconstruction',
                   authority_10200_closed=False, career=career, start_quest=31, quest=5414, bits=0,
                   same_actor=actor, same_store=str(path), existing_actors=sorted(existing_actors),
                   entries=entries, cold_logins=cold_logins,
                   experience=state.actor_experience, silver=state.wallets['bound_silver'], powers=state.powers,
                   temporary_store=str(self.flow.fixture.root)), flush=True)

    def test_gaibang_fresh_role_continuously_reaches_public5414(self):
        self.replay_fresh_handoff(3, (
            'test_gaibang_checkpoint13_through_opening_challenger_and_tour',
            'test_gaibang_checkpoint10192_through_fellow_disciples_and_meditation',
            'test_gaibang_checkpoint28806_through_jixian_hall_and_delivery',
            'test_gaibang_checkpoint28810_completes_approach_parent28811',
            'test_gaibang_checkpoint28812_clears_dragon_gate_and_delivers',
            'test_gaibang_checkpoint28813_breaks_interception_and_delivers',
            'test_gaibang_checkpoint28845_completes_herbs_parent28814',
            'test_gaibang_checkpoint28874_completes_token_jiangshan_and_bamboo',
            'test_gaibang_checkpoint28818_completes_elders_movie_and_report',
            'test_gaibang_checkpoint28891_completes_bait_hidden_lake_and_moqi',
            'test_gaibang_checkpoint28824_completes_red_plum_interview_and_counterattack',
            'test_gaibang_checkpoint28827_completes_rescue_ancestral_and_hangzhou_handoff',
        ))

    def test_tianxiang_fresh_role_continuously_reaches_public5414(self):
        self.replay_fresh_handoff(7, (
            'test_tianxiang_checkpoint16_through_valley_return',
            'test_tianxiang_checkpoint32605_through_riddle_and_forest_tour',
            'test_tianxiang_checkpoint32601_through_training_parent32429',
            'test_tianxiang_checkpoint32613_completes_five_herbs_parent32410',
            'test_tianxiang_checkpoint32640_clears_raiders_parent32411',
            'test_tianxiang_checkpoint32412_completes_chonghua_battle_and_delivery',
            'test_tianxiang_checkpoint32637_clears_swordsmen_parent32413',
            'test_tianxiang_checkpoint32414_completes_xingluo_chess_and_bailu',
            'test_tianxiang_checkpoint32622_completes_uninvited_miyun_and_remnants',
            'test_tianxiang_checkpoint32632_completes_report_lamps_and_umbrella_duel',
            'test_tianxiang_checkpoint32629_completes_festival_farewell_and_hangzhou_handoff',
        ))


class TianxiangRouteSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        cls.audit = json.loads((root / 'static/story_tianxiang_route_source_audit.json').read_text('utf8'))
        cls.raw = {}
        with Path(cls.audit['source']['table']).open('rb') as stream:
            for category in ('quests', 'groups', 'menu_objects'):
                for identity, row in cls.audit['source'][category].items():
                    stream.seek(row['offset'])
                    cls.raw[category, identity] = stream.read(row['end_offset'] - row['offset'])

    def test_source_bytes_and_all_three_chapter_parent_sets(self):
        import hashlib
        from static.audit_story_career_modern_bridge import ROW, HEADER, attrs

        for category in ('quests', 'groups', 'menu_objects'):
            for identity, row in self.audit['source'][category].items():
                with self.subTest(category=category, identity=identity):
                    self.assertEqual(hashlib.sha256(self.raw[category, identity]).hexdigest(), row['sha256'])
        original = set()
        for group in ('1121', '1122', '1123'):
            for match in ROW.finditer(self.raw['groups', group]):
                original.add(int(attrs(HEADER.match(match[0])[0])['dwQuestID']))
        school = SCHOOLS[7]
        self.assertEqual(original, {school['first'], *school['following']})
        self.assertEqual(len(original), 29)

    def test_original_prerequisites_expand_to_the_implemented_route(self):
        import re
        from static.audit_story_career_modern_bridge import CHILD, FORWARD, HEADER, attrs
        from story_opening import SCHOOL_PATHS, STAGES

        order = self.audit['source_parent_order']
        self.assertEqual(order[:2], [10, 16])
        self.assertEqual(order[-2:], [32425, 5414])
        for previous, following in zip(order, order[1:]):
            prerequisites = [(m[1].decode(), int(v[1]))
                for m in FORWARD.finditer(self.raw['quests', str(following)])
                for v in re.finditer(rb'\bv=["\']([0-9]+)["\']', m[2]) if int(v[1])]
            field = 'dwAnyForwardQuestsIdArray' if following == 5414 else 'dwForwardQuestsIdArray'
            self.assertIn((field, previous), prerequisites, following)
        school = SCHOOLS[7]
        self.assertEqual(order[1:-1], [school['quest'], school['first'], *school['following']])
        handoff = attrs(HEADER.match(self.raw['quests', '16'])[0])
        self.assertEqual(handoff['enCareer'], 'BAIHUA')
        self.assertEqual(handoff['acceptEvent'], 'TranferActor(' + str(school['transfer']) + ')')
        self.assertEqual(attrs(HEADER.match(self.raw['quests', '32401'])[0])['enCareer'], 'BAIHUA')
        expanded = []
        for parent in order[1:-1]:
            children = [int(re.search(rb'\bnID=["\']([0-9]+)["\']', m[0])[1])
                        for m in CHILD.finditer(self.raw['quests', str(parent)])]
            self.assertEqual(list(STAGES.get(parent, ())), children, parent)
            expanded.extend([*children, parent])
        expanded.append(5414)
        path = SCHOOL_PATHS[7]
        self.assertEqual(list(path[path.index(16):path.index(5414) + 1]), expanded)
        self.assertEqual(len(expanded), 64)
        self.assertEqual(len(expanded), len(set(expanded)))

    def test_all_child_indices_targets_counts_npcs_and_chapters_match_source(self):
        import re
        from static.audit_story_career_modern_bridge import CHILD, HEADER, REQUEST_HEADER, attrs
        from story_opening import GROUPS, SCHOOL_MAPS, SCHOOL_TARGETS

        children_seen, targets_seen = 0, 0
        for parent in self.audit['source_parent_order'][1:]:
            raw = self.raw['quests', str(parent)]
            group = int(attrs(HEADER.match(raw)[0])['dwGroupID'])
            requests = {int(a['requestIndex']): a for m in REQUEST_HEADER.finditer(raw)
                        for a in (attrs(m[0]),)}
            children = [(int(re.search(rb'\bnID=["\']([0-9]+)["\']', m[0])[1]),
                         [int(v[1]) for v in re.finditer(rb'<vecRequestIndex v=["\']([0-9]+)["\']', m[0])])
                        for m in CHILD.finditer(raw)]
            children_seen += len(children)
            if children:
                self.assertEqual(sorted(i for _, indices in children for i in indices), sorted(requests), parent)
            segments = [*children, (parent, [] if children else list(requests))]
            for stage, indices in segments:
                with self.subTest(parent=parent, stage=stage):
                    expected = [(i, requests[i]['enumGoal'], int(requests[i]['dwGoalParam1']),
                                 int(requests[i]['nGoalParam2'])) for i in indices]
                    targets = SCHOOL_TARGETS[stage]
                    self.assertEqual([(t['index'], t['kind'], t['target'], t['second']) for t in targets], expected)
                    self.assertEqual(GROUPS[stage], group if stage == parent else 900000 + group)
                    for target, index in zip(targets, indices, strict=True):
                        if target['kind'] == 'QRT_NPC_TALK':
                            trace = re.search(r'\[PathNpc(?:Layer)?,[^,\]]*,([0-9]+),([0-9]+)(?:,([0-9]+))?\]', requests[index]['szTraceText'])
                            self.assertIsNotNone(trace, (parent, stage, index))
                            self.assertEqual((SCHOOL_MAPS[stage], target['instance']), tuple(map(int, trace.group(1, 2))))
                            if trace[3] is not None:
                                self.assertEqual(target['layer'], int(trace[3]))
                    targets_seen += len(targets)
        self.assertEqual((children_seen, targets_seen), (33, 60))

    def test_menu_parent_gates_paths_items_and_planes_match_source(self):
        import ast
        import inspect
        import re
        import story_opening
        from native_instances import STORY_DIALOGUE_ENTRIES
        from static.audit_story_career_modern_bridge import TAG_END, attrs
        from story_places import BY_QUEST

        def values(raw, name):
            array = re.search(b'<' + name + rb'\b[^>]*>(.*?)</' + name + b'>', raw, re.S)[1]
            return [int(m[1]) for m in re.finditer(rb'\bv=["\'](-?[0-9]+)["\']', array)]

        for menu in self.audit['menus']:
            stage, parent, leaf = menu['stage'], menu['condition_parent'], menu['leaf']
            path = menu['path']
            with self.subTest(stage=stage, leaf=leaf):
                entry = self.raw['menu_objects', 'NpcFuncEntryTable:' + str(menu['template'])]
                self.assertIn(path[0], values(entry, b'func'))
                condition_ids = []
                for index, node in enumerate(path):
                    raw = self.raw['menu_objects', 'NpcFuncTreeCfgTable:' + str(node)]
                    condition_ids.extend(n for n in values(raw, b'cond_idx_lst') if n)
                    if index + 1 < len(path):
                        self.assertIn(path[index + 1], values(raw, b'child_idx'))
                self.assertEqual(path[-1], leaf)
                leaf_attrs = attrs(re.match(rb'<m_NPCFunctionVector\s+' + TAG_END, raw)[0])
                self.assertEqual(int(leaf_attrs['iEvent_group']), menu['event_group'])
                gates = []
                for identity in condition_ids:
                    raw = self.raw['menu_objects', 'NpcFuncCondTable:' + str(identity)]
                    head = attrs(re.match(rb'<m_NPCFunctionVector\s+' + TAG_END, raw)[0])
                    gates.append((int(head['iType']), values(raw, b'data')))
                self.assertIn((21, [parent, 2, 0, 0]), gates)
                # 仅检验任务快照投影：子段执行时原父任务仍在已接取集合中。
                held, completed = story_opening.rows(dict(quest=stage, route=7, bits=0, since=0), 1, 0)
                self.assertIn(parent, {row.quest_id for row in held})
                self.assertNotIn(parent, completed)
                raw = self.raw['menu_objects', 'NpcFuncEventGroupTable:' + str(menu['event_group'])]
                actions = [(int(m[1]), values(m[2], b'param')) for m in re.finditer(
                    rb'<astEvent\s+iType=["\']([0-9]+)["\']>(.*?)</astEvent>', raw, re.S) if int(m[1])]
                if stage == 32605:
                    self.assertEqual(actions, [(1, [10511006, 1, 0, 0])])
                    mappings = [ast.literal_eval(node) for node in ast.walk(ast.parse(inspect.getsource(story_opening.riddle_gift)))
                                if isinstance(node, ast.Dict) and any(isinstance(key, ast.Constant) and key.value == leaf for key in node.keys)]
                    self.assertEqual(mappings[0][leaf], (stage, 10002, menu['template'], 2383, 10511006))
                else:
                    self.assertEqual(STORY_DIALOGUE_ENTRIES[leaf], stage)
                    self.assertEqual(actions, [(3, [BY_QUEST[stage][1].plane, 0, 0, 0])])
        self.assertEqual(len(self.audit['menus']), 6)


if __name__ == '__main__':
    unittest.main()
