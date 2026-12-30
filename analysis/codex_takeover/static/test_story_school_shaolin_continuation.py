"""三种开场进入少林公共主线的配置、中断恢复和重复加载回归。"""
import copy
import json
import struct
import unittest
from unittest.mock import patch

from static import test_story_opening as opening
from static.test_career_session_integration import op
from native_purchase_store import PurchaseStore
import quest_protocol as q
from story_opening import PAID, SCHOOL_PATHS, SCHOOLS, SCHOOL_TARGETS, rows, validate


class SchoolShaolinContinuationTests(unittest.TestCase):
    def setUp(self):
        self.play = opening.OpeningTests()
        self.play.setUp()
        self.addCleanup(self.play.doCleanups)

    def configure(self, expanded):
        p = self.play
        if expanded:
            p.use_expanded_dungeon_rules()
        else:
            from native_dungeon_runtime import MAPS, POLICY
            rules = dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))
            (p.fixture.root / 'offline_dungeon_rules.json').write_text(json.dumps(rules), encoding='utf8')
            p.session = p.fixture.session = p.fixture.fresh()
            p.fixture.login(p.session)

    def seed(self, career, stage):
        p = self.play
        state = copy.deepcopy(p.store.state)
        path = SCHOOL_PATHS[career]
        state.story_opening = dict(quest=stage, bits=0, since=int(p.session.calendar.force_quick.clock()),
            receipt=[f"{'a'*32}.{qid:064x}" for qid in path[:path.index(stage)] if qid in PAID])
        p.store._commit(state)

    def reload(self):
        p = self.play
        expected = copy.deepcopy(p.store.state.story_opening)
        self.assertEqual(PurchaseStore(p.store.path, p.store.actor, p.store.policies).state.story_opening, expected)
        p.session = p.fixture.session = p.fixture.fresh()
        p.fixture.login(p.session)
        packets = p.fixture.select(p.session, p.role)
        p.store = p.session.active[2].store
        mid = p.session.travel.location['map_id']
        packets += p.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.assertEqual(p.store.state.story_opening, expected)
        validate(p.store.state.story_opening)
        return packets

    def check_handoff(self, career, expanded):
        p = self.play
        self.configure(expanded)
        p.return_from_jiuhua(career)
        self.assertEqual(p.session.expanded, expanded)
        self.assertEqual(p.store.state.story_opening['quest'], {6:25200, 10:26001, 12:17954}[career])
        self.assertEqual(p.session.npcs.map_id, SCHOOLS[career]['destination']['map_id'])
        self.reload()
        parent = {6:25091, 10:2601, 12:3421}[career]
        self.seed(career, parent)
        if career == 6:
            quick = p.session.calendar.force_quick
            started = p.store.state.story_opening['since'] + 20
            with patch.object(quick, 'clock', return_value=started):
                p.talk(parent, 0, 118)
            self.assertEqual(p.store.state.story_opening['bits'], 1)
            self.reload()
            quick = p.session.calendar.force_quick
            with patch.object(quick, 'clock', return_value=started + 14):
                quick.story.poll()
                p.submit(parent, -1)
            with patch.object(quick, 'clock', return_value=started + 15):
                quick.story.poll()
                p.talk(parent, 2, 118)
                p.submit(parent)
        else:
            p.submit(parent)
            letter = {10:25331, 12:25339}[career]
            self.assertEqual(p.store.state.story_opening['quest'], letter)
            started = p.store.state.story_opening['since']
            self.reload()
            quick = p.session.calendar.force_quick
            with patch.object(quick, 'clock', return_value=started + 14):
                quick.story.poll()
                p.submit(letter, -1)
            with patch.object(quick, 'clock', return_value=started + 15):
                quick.story.poll()
                p.submit(letter)
            self.reload()
            quick = p.session.calendar.force_quick
            self.assertIn(0x3fd, map(op, quick.story.poll()))
            self.assertEqual(p.store.state.travel['pending']['teleport_id'], 1034)
            p.send(0xd47, struct.pack('>III', 10034, 0, 0))
            stage = p.store.state.story_opening['quest']
            target, = SCHOOL_TARGETS[stage]
            with p.area_sample(target['x'], target['y'], layer=1):
                quick.story.poll()
            p.submit(stage, -1)
            with p.area_sample(target['x'], target['y'], layer=target['layer']):
                quick.story.poll()
            p.submit(stage)
            for _ in range(2):
                stage = p.store.state.story_opening['quest']
                target, = SCHOOL_TARGETS[stage]
                p.talk(stage, target['index'], target['instance'])
                p.submit(stage)
            p.submit({10:25109, 12:25111}[career])
        current = copy.deepcopy(p.store.state.story_opening)
        self.assertEqual((current['quest'], current['route']), (25093, career))
        self.reload()
        self.assertEqual(p.session.expanded, expanded)
        _, finished = rows(current, p.session.role['level'], p.session.calendar.force_quick.clock())
        self.assertIn({6:25091, 10:25109, 12:25111}[career], finished)
        for other in {25091, 25109, 25111} - {{6:25091, 10:25109, 12:25111}[career]}:
            self.assertNotIn(other, finished)
        wallets = p.store.state.wallets.copy()
        p.submit({6:25091, 10:25109, 12:25111}[career], -1)
        self.assertEqual(p.store.state.story_opening, current)
        self.assertEqual(p.store.state.wallets, wallets)
        target, = SCHOOL_TARGETS[25093]
        p.talk(25093, target['index'], target['instance'])
        p.submit(25093)
        self.assertEqual(p.store.state.story_opening['quest'], 25094)
        self.reload()

    def test_shaolin_normal(self):
        self.check_handoff(6, False)

    def test_shaolin_expanded(self):
        self.check_handoff(6, True)

    def test_conglong_normal(self):
        self.check_handoff(10, False)

    def test_conglong_expanded(self):
        self.check_handoff(10, True)

    def test_changsheng_normal(self):
        self.check_handoff(12, False)

    def test_changsheng_expanded(self):
        self.check_handoff(12, True)

    def check_conglong_tour_duplicate(self, expanded):
        from identity_fishing_waters import catalog
        from intro_protocol import build_generic_event
        from story_places import TOURS
        p = self.play
        self.configure(expanded)
        p.return_from_jiuhua(10)
        self.seed(10, 26005)
        mid, tour = next((mid, tour) for mid, tour in TOURS.items() if tour.quest == 26005)
        gate, = catalog().regions(tour.world, tour.area)
        with p.area_sample(gate['x'], gate['y']):
            self.assertIn(0x3fd, map(op, p.session.calendar.force_quick.story.poll()))
        p.send(0xd47, struct.pack('>III', mid, 0, 0))
        dungeon = p.session.dungeon
        started = dungeon.reference_run_started
        with patch.object(dungeon, 'clock', return_value=started + 5):
            packets = p.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.assertEqual(dungeon.reference_run_started, started)
        for callback in tour.start:
            self.assertNotIn(build_generic_event(0, tour.event, callback), packets)

    def test_conglong_tour_duplicate_load_normal(self):
        self.check_conglong_tour_duplicate(False)

    def test_conglong_tour_duplicate_load_expanded(self):
        self.check_conglong_tour_duplicate(True)


    def check_private_scene_reconnect(self, career, expanded):
        from identity_fishing_waters import catalog
        from static.world_mobs.test_world_mob_runtime import Clock
        from story_places import BY_QUEST
        p = self.play
        self.configure(expanded)
        p.return_from_jiuhua(career)
        quest = {6:25072, 12:17954}[career]
        self.seed(career, quest)
        checkpoint = copy.deepcopy(p.store.state)
        checkpoint.story_opening['bits'] = 1
        p.store._commit(checkpoint)
        mid, scene = BY_QUEST[quest]
        gate, = catalog().regions(scene.world, scene.area)

        def enter():
            with p.area_sample(gate['x'], gate['y'], gate['z'], layer=1 if career == 12 else 0):
                self.assertIn(0x3fd, map(op, p.session.calendar.force_quick.story.poll()))
            p.send(0xd47, struct.pack('>III', mid, 0, 0))
            return p.session.dungeon.school_event

        self.assertEqual(enter().step, 1)
        self.reload()
        self.assertIsNone(p.store.state.travel['instance'])
        self.assertEqual(p.session.npcs.map_id, scene.world)
        event = enter()
        self.assertEqual(event.step, 1)
        dungeon = p.session.dungeon
        dungeon.clock = Clock()
        if career == 6:
            with p.area_sample(105401, 152112, 54355):
                for _ in range(4):
                    dungeon.poll_replies()
                    if event.step == 2:
                        break
                    dungeon.clock.now = event.next_line
        else:
            world = p.session.npcs
            world.visible.add(world.points['6']['actor'])
            with p.area_sample(136591, 268097, 82616):
                dungeon.poll_replies()
        self.assertEqual(event.step, 2)
        self.reload()
        self.assertEqual(enter().step, 2)

    def test_shaolin_private_scene_reconnect_normal(self):
        self.check_private_scene_reconnect(6, False)

    def test_shaolin_private_scene_reconnect_expanded(self):
        self.check_private_scene_reconnect(6, True)

    def test_changsheng_private_scene_reconnect_normal(self):
        self.check_private_scene_reconnect(12, False)

    def test_changsheng_private_scene_reconnect_expanded(self):
        self.check_private_scene_reconnect(12, True)

    def check_conglong_tour_reconnect(self, expanded):
        from identity_fishing_waters import catalog
        from story_places import TOURS
        p = self.play
        self.configure(expanded)
        p.return_from_jiuhua(10)
        self.seed(10, 26005)
        mid, tour = next((mid, tour) for mid, tour in TOURS.items() if tour.quest == 26005)
        gate, = catalog().regions(tour.world, tour.area)

        def enter():
            with p.area_sample(gate['x'], gate['y']):
                self.assertIn(0x3fd, map(op, p.session.calendar.force_quick.story.poll()))
            p.send(0xd47, struct.pack('>III', mid, 0, 0))

        enter()
        self.reload()
        self.assertEqual(p.store.state.story_opening['bits'], 0)
        self.assertIsNone(p.store.state.travel['instance'])
        enter()
        dungeon = p.session.dungeon
        started = dungeon.reference_run_started
        with patch.object(dungeon, 'clock', return_value=started + tour.duration):
            dungeon.poll_replies()
        self.assertEqual(p.store.state.story_opening['bits'], 0)
        with patch.object(dungeon, 'clock', return_value=started + tour.duration + tour.finish_delay):
            self.assertIn(0x3fd, map(op, dungeon.poll_replies()))
        p.send(0xd47, struct.pack('>III', tour.world, 0, 0))
        self.assertEqual(p.store.state.story_opening['bits'], 1)
        p.submit(26005)
        p.submit(2601)
        self.assertEqual(p.store.state.story_opening['quest'], 25331)

    def test_conglong_tour_reconnect_normal(self):
        self.check_conglong_tour_reconnect(False)

    def test_conglong_tour_reconnect_expanded(self):
        self.check_conglong_tour_reconnect(True)




class TianbofuTransitionTests(unittest.TestCase):
    def check_return(self, expanded):
        from build_scene_probe import decode_scene
        from career_session import create_career_handlers
        from native_dungeon_portal import Portal
        from native_dungeon_runtime import MAPS, POLICY
        from static import test_all_dungeon_session_integration as fixture
        from tianbofu_dungeon import LEAVE
        base = fixture.AllDungeonSessionIntegrationTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        if not expanded:
            rules = dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))
            (base.f.root / 'offline_dungeon_rules.json').write_text(json.dumps(rules), encoding='utf8')
            factory = lambda *a, **kw: Portal(*a, **dict(kw, start_http=False))
            with patch('native_dungeon_portal.Portal', side_effect=factory):
                base.c = create_career_handlers(fixture.f.CANDIDATE,
                    lambda *a, **kw: base.events.append((a, kw)), terrain=base.terrain)[0]
                base.f.login(base.c)
                base.f.select(base.c, base.role)
            self.addCleanup(base.c.close)
        c = base.c
        self.assertEqual(c.expanded, expanded)
        dungeon = c.dungeon
        for mode, mid in ((0, 750000), (1, 754000)):
            with self.subTest(mode=mode):
                origin = copy.deepcopy(c.travel.location)
                base.loaded(origin['map_id'])
                packets = c.handle_request(0x7fe9, base.req(0x7fe9, struct.pack('>iQii', 0, 0, 1, mode)))
                scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
                self.assertEqual(scene['map_id'], mid)
                base.loaded(mid)
                self.assertTrue(dungeon.active())
                self.assertIsNone(dungeon.attack_provider)
                point = dungeon.rows[0]['position']
                base.sample(point['x'] + 100, point['y'], mid)
                dungeon.poll_replies()
                dungeon.poll_replies()
                self.assertIsNotNone(dungeon.boss)
                packets = c.handle_request(0x7fec, base.req(0x7fec, struct.pack('>i', 0)))
                cues = [struct.unpack_from('>3i', p, 12)[2] for p in packets if op(p) == 0x138d]
                self.assertTrue(set(LEAVE[mode]) <= set(cues))
                scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
                self.assertEqual((scene['map_id'], scene['instance']), (origin['map_id'], 0))
                base.loaded(origin['map_id'])
                self.assertTrue(c.scene_ready)
                self.assertIsNone(c.instances.context)
                self.assertFalse(dungeon.active())
                self.assertIsNone(dungeon.boss)
                self.assertIsNone(dungeon.tianbofu_wave)
                self.assertEqual(dungeon.maps, dungeon.regular_maps)
                self.assertIs(dungeon.intros, dungeon.regular_intros)
                self.assertIs(dungeon.attack_provider, dungeon.regular_attacks)
                npc = base.prepare_npc(10011, 10105543)
                packets = c.handle_request(0x151a,
                    base.req(0x151a, struct.pack('>QiI', npc['actor'], 1010554305, 0)))
                scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
                self.assertEqual(scene['map_id'], 10940)
                base.loaded(10940)
                self.assertTrue(dungeon.active())
                self.assertEqual(dungeon.maps, dungeon.regular_maps)
                self.assertIs(dungeon.intros, dungeon.regular_intros)
                self.assertIs(dungeon.attack_provider, dungeon.regular_attacks)
                expected = dungeon.content_provider(10940)['bosses']
                self.assertEqual(dungeon.rows, expected)
                point = expected[0]['position']
                base.sample(point['x'] + 2000, point['y'], 10940)
                dungeon.poll_replies()
                dungeon.poll_replies()
                self.assertEqual(dungeon.boss['row']['template_id'], expected[0]['template_id'])
                packets = c.instances._leave(b'tianbofu-transition-' + bytes((mode,)))
                scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
                self.assertEqual((scene['map_id'], scene['instance']), (10011, 0))
                base.loaded(10011)
                self.assertIsNone(c.instances.context)
                self.assertIsNone(dungeon.boss)
                self.assertEqual(dungeon.maps, dungeon.regular_maps)

    def test_return_to_public_and_regular_dungeon_normal(self):
        self.check_return(False)

    def test_return_to_public_and_regular_dungeon_expanded(self):
        self.check_return(True)


class TempleVisitCommitRetryTests(unittest.TestCase):
    def test_each_dialogue_checkpoint_retries_without_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from story_places import TEMPLE
        from story_shaolin_temple import TempleVisit

        for step in range(TEMPLE.done):
            with self.subTest(step=step), TemporaryDirectory() as temporary:
                store = PurchaseStore(Path(temporary) / 'temple.json', 1001, {},
                                      wall_clock=lambda: 1000, mono_clock=lambda: 10)
                state = copy.deepcopy(store.state)
                path = SCHOOL_PATHS[6]
                state.story_opening = dict(quest=TEMPLE.quest, since=1000, bits=step, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(TEMPLE.quest)] if qid in PAID])
                origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=13810)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=TEMPLE.plane, map_id=13810,
                    origin=origin, location=location, created=1000, phase='active',
                    session='temple-retry', hp={}, dead=[], casts=[])
                state.powers[0] = 100, 100
                store._commit(state)
                world = NS(talking=7007, points={'7': dict(actor=7007)},
                           _refresh_native_position=lambda: None)
                instances = NS(designer_instance=None, designer_logic=None,
                               _leave=Mock(return_value=[b'exit']))
                clock = NS(now=10)
                dungeon = NS(store=store, c=NS(npcs=world, instances=instances),
                    clock=lambda: clock.now, context=store.state.travel['instance'],
                    mall=NS(actor=store.actor), instance=1)
                event = TempleVisit(dungeon, TEMPLE)
                event.start()
                self.assertEqual(event.dialogue([(5, [b'last-line'])]), [b'last-line'])
                deadline = event.next_line
                clock.now = deadline
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('temple save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'temple save failed'):
                        event.poll()
                write.assert_called_once()
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state.story_opening,
                                 before.story_opening)
                self.assertEqual(world.talking, 7007)
                self.assertEqual(event.next_line, deadline)
                self.assertFalse(event.lines)
                with (
                    patch.object(event, 'dialogue', side_effect=AssertionError('dialogue replayed')),
                    patch.object(store, '_commit', wraps=store._commit) as commit,
                ):
                    packets = event.poll()
                commit.assert_called_once()
                self.assertEqual((event.step, event.next_line), (step + 1, 0))
                self.assertIsNone(world.talking)
                self.assertNotIn(b'last-line', packets)
                expected = copy.deepcopy(before)
                expected.story_opening['bits'] = step + 1
                if step + 1 == TEMPLE.done:
                    expected.travel['instance']['phase'] = 'complete'
                self.assertEqual(store.state, expected)
                restored = PurchaseStore(store.path, store.actor, store.policies).state
                self.assertEqual(restored.story_opening, expected.story_opening)
                self.assertEqual(restored.travel['instance']['phase'], expected.travel['instance']['phase'])
                instances._leave.assert_not_called()
                self.assertEqual(event.poll(), [b'exit'] if step + 1 == TEMPLE.done else [])
                self.assertEqual(store.state, expected)


class LuohanArrayCommitRetryTests(unittest.TestCase):
    def test_opening_lesson_and_thanks_retry_without_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from story_places import LUOHAN
        from story_shaolin_array import LuohanArray

        for bits, following in ((0, 1), (13, 14), (55, 56)):
            with self.subTest(bits=bits), TemporaryDirectory() as temporary:
                store = PurchaseStore(Path(temporary) / 'luohan.json', 1001, {},
                                      wall_clock=lambda: 1000, mono_clock=lambda: 10)
                state = copy.deepcopy(store.state)
                path = SCHOOL_PATHS[6]
                state.story_opening = dict(quest=25196, since=1000, bits=bits, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(25196)] if qid in PAID])
                origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=13811)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=LUOHAN.plane, map_id=13811,
                    origin=origin, location=location, created=1000, phase='active',
                    session='luohan-retry', hp={}, dead=[], casts=[])
                state.powers[0] = 100, 100
                state.powers[4] = 120, 1000
                store._commit(state)
                world = NS(talking=7025, points={'25': dict(actor=7025)})
                instances = NS(designer_instance=None, designer_logic=None,
                               _leave=Mock(return_value=[b'exit']))
                clock = NS(now=10)
                effect = NS(powers={4: (120, 1000)})
                dungeon = NS(store=store, c=NS(npcs=world, instances=instances,
                    active=(NS(learn_packet=b'learned'),)), effect=effect,
                    clock=lambda: clock.now, context=store.state.travel['instance'],
                    mall=NS(actor=store.actor), instance=1)
                event = LuohanArray(dungeon, LUOHAN)
                event.start()
                self.assertEqual(event.dialogue([(5, [b'last-line'])]), [b'last-line'])
                deadline = event.next_line
                clock.now = deadline
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('luohan save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'luohan save failed'):
                        event.poll(lambda: [])
                write.assert_called_once()
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state.story_opening,
                                 before.story_opening)
                self.assertEqual(effect.powers[4], (120, 1000))
                self.assertEqual(event.next_line, deadline)
                self.assertFalse(event.lines)
                with (
                    patch.object(event, 'dialogue', side_effect=AssertionError('dialogue replayed')),
                    patch.object(store, '_commit', wraps=store._commit) as commit,
                ):
                    packets = event.poll(lambda: [])
                commit.assert_called_once()
                self.assertEqual((event.step, event.next_line), (following, 0))
                self.assertNotIn(b'last-line', packets)
                self.assertEqual(packets.count(b'learned'), int(bits == 13))
                expected = copy.deepcopy(before)
                expected.story_opening['bits'] = following
                if bits == 13:
                    expected.powers[4] = 500, 1000
                    self.assertEqual(effect.powers[4], (500, 1000))
                if following == LUOHAN.done:
                    expected.travel['instance']['phase'] = 'complete'
                self.assertEqual(store.state, expected)
                restored = PurchaseStore(store.path, store.actor, store.policies).state
                self.assertEqual(restored.story_opening, expected.story_opening)
                self.assertEqual(restored.powers, expected.powers)
                instances._leave.assert_not_called()
                self.assertEqual(event.poll(lambda: []), [b'exit'] if following == LUOHAN.done else [])
                self.assertEqual(store.state, expected)


class ChanCaveCommitRetryTests(unittest.TestCase):
    def test_four_full_dialogues_retry_save_failures_without_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from story_places import CHAN_CAVE
        from story_shaolin_cave import ChanCave

        for step in (0, 1, 2, 4):
            with self.subTest(step=step), TemporaryDirectory() as temporary:
                store = PurchaseStore(Path(temporary) / 'chan-cave.json', 1001, {},
                    wall_clock=lambda: 1000, mono_clock=lambda: 10)
                state = copy.deepcopy(store.state)
                path = SCHOOL_PATHS[6]
                state.story_opening = dict(quest=CHAN_CAVE.quest, since=1000, bits=step, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(CHAN_CAVE.quest)] if qid in PAID])
                origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=13812)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=CHAN_CAVE.plane, map_id=13812,
                    origin=origin, location=location, created=1000, phase='active',
                    session='chan-cave-retry', hp={}, dead=[], casts=[])
                state.powers[0] = 100, 100
                store._commit(state)
                world = NS(talking=7002, points={'2': dict(actor=7002)}, visible={7002},
                    _refresh_native_position=lambda: None)
                instances = NS(designer_instance=None, designer_logic=None,
                    _leave=Mock(return_value=[b'exit']))
                clock = NS(now=10)
                dungeon = NS(store=store, c=NS(npcs=world, instances=instances),
                    clock=lambda: clock.now, context=store.state.travel['instance'],
                    mall=NS(actor=store.actor), instance=1)
                event = ChanCave(dungeon, CHAN_CAVE)
                # 定点重建已满足打坐后的对白提交状态；整条任务另用正式施法验证。
                event.seated_minute = step == 2
                event.start()
                lines = ChanCave.lines_by_step[step]
                expected_packets = [event.cue(cue, 7002 if slot else 0) for _, cue, slot in lines]
                packets = event.dialogue([(delay, [packet])
                    for (delay, _, _), packet in zip(lines, expected_packets)])
                while event.lines:
                    clock.now = event.next_line
                    packets += event.poll()
                self.assertEqual([p for p in packets if p in expected_packets], expected_packets)
                self.assertAlmostEqual(event.next_line - 10, sum(delay for delay, _, _ in lines))
                deadline = event.next_line
                clock.now = deadline
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                        side_effect=OSError('chan cave save failed')) as write:
                    for _ in range(2):
                        with self.assertRaisesRegex(OSError, 'chan cave save failed'):
                            event.poll()
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                        self.assertEqual(event.next_line, deadline)
                        self.assertFalse(event.lines)
                self.assertEqual(write.call_count, 2)
                with (patch.object(event, 'dialogue', side_effect=AssertionError('dialogue replayed')),
                        patch.object(store, '_commit', wraps=store._commit) as commit):
                    packets = event.poll()
                commit.assert_called_once()
                self.assertEqual((event.step, event.next_line), (step + 1, 0))
                self.assertFalse(set(packets) & set(expected_packets))
                expected = copy.deepcopy(before)
                expected.story_opening['bits'] = step + 1
                if step + 1 == CHAN_CAVE.done:
                    expected.travel['instance']['phase'] = 'complete'
                self.assertEqual(store.state, expected)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, expected)
                self.assertIsNone(world.talking)
                instances._leave.assert_not_called()


class CliffGuestsNightCommitRetryTests(unittest.TestCase):
    def test_full_dialogues_retry_failed_save_without_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from story_places import CLIFF_MYSTERY, SHENDAO_GUESTS, NIGHT_VISIT
        from story_shaolin_cliff import CliffMystery, LINES as CLIFF_LINES
        from story_shaolin_guests import ShendaoGuests, DIALOGUE
        from story_shaolin_night import NightVisit, BOOKS_LINE, LINES as NIGHT_LINES

        cases = ((CliffMystery, CLIFF_MYSTERY, 0, CLIFF_LINES[0]),
                 (ShendaoGuests, SHENDAO_GUESTS, 0, DIALOGUE[0]),
                 (NightVisit, NIGHT_VISIT, BOOKS_LINE, NIGHT_LINES[BOOKS_LINE]))
        for cls, spec, step, lines in cases:
            with self.subTest(quest=spec.quest), TemporaryDirectory() as temporary:
                store = PurchaseStore(Path(temporary) / 'dialogue.json', 1001, {},
                    wall_clock=lambda: 1000, mono_clock=lambda: 10)
                state = copy.deepcopy(store.state)
                path = SCHOOL_PATHS[6]
                state.story_opening = dict(quest=spec.quest, bits=step, since=1000, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in PAID])
                origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=spec.event - 4700)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=location['map_id'],
                    origin=origin, location=location, created=1000, phase='active',
                    session='shaolin-dialogue-retry', hp={}, dead=[], casts=[])
                state.powers[0] = 100, 100
                store._commit(state)
                actor_base = (2 << 48) + 7000
                points = {str(i): dict(actor=actor_base + i, x=0, y=0, layer=0) for i in range(1, 26)}
                world = NS(points=points, talking=actor_base + 12, visible={p['actor'] for p in points.values()},
                    heights={}, height_details={}, _refresh_native_position=lambda: None)
                instances = NS(designer_instance=None, designer_logic=None, _leave=Mock())
                clock = NS(now=10)
                dungeon = NS(store=store, c=NS(npcs=world, instances=instances), clock=lambda: clock.now,
                    context=store.state.travel['instance'], mall=NS(actor=store.actor), instance=1,
                    dungeon_units={}, _camp=Mock(return_value=b'camp'))
                event = cls(dungeon, spec)
                event.start()
                expected_packets = [event.cue(cue, actor_base + slot if slot else 0) for _, cue, slot in lines]
                packets = event.dialogue([(delay, [packet])
                    for (delay, _, _), packet in zip(lines, expected_packets)])
                poll = (lambda: event.poll(lambda: [])) if cls is CliffMystery else event.poll
                while event.lines:
                    clock.now = event.next_line
                    packets += poll()
                self.assertEqual([p for p in packets if p in expected_packets], expected_packets)
                self.assertAlmostEqual(event.next_line - 10, sum(delay for delay, _, _ in lines))
                deadline = event.next_line
                clock.now = deadline
                before, saved = copy.deepcopy(store.state), store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                        side_effect=OSError('shaolin dialogue save failed')) as write:
                    for _ in range(2):
                        with self.assertRaisesRegex(OSError, 'shaolin dialogue save failed'):
                            poll()
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                        self.assertEqual(event.next_line, deadline)
                        self.assertFalse(event.lines)
                self.assertEqual(write.call_count, 2)
                with (patch.object(event, 'dialogue', side_effect=AssertionError('dialogue replayed')),
                        patch.object(store, '_commit', wraps=store._commit) as commit):
                    packets = poll()
                commit.assert_called_once()
                self.assertEqual((event.step, event.next_line), (step + 1, 0))
                self.assertFalse(set(packets) & set(expected_packets))
                expected = copy.deepcopy(before)
                expected.story_opening['bits'] = step + 1
                self.assertEqual(store.state, expected)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, expected)
                instances._leave.assert_not_called()


class DoubtAbbotDisciplinePenanceCommitRetryTests(unittest.TestCase):
    def test_penance_completed_escort_retries_save_at_same_time_without_restart(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from story_places import PENANCE
        from story_shaolin_penance import Penance, ESCORT, ARRIVE, STOPS, WALK

        with TemporaryDirectory() as temporary:
            store = PurchaseStore(Path(temporary) / 'escort.json', 1001, {},
                wall_clock=lambda: 1000, mono_clock=lambda: 10)
            state = copy.deepcopy(store.state)
            path = SCHOOL_PATHS[6]
            state.story_opening = dict(quest=25090, bits=ESCORT, since=1000, receipt=[
                f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(25090)] if qid in PAID])
            origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
            location = dict(origin, map_id=13819)
            state.travel['location'] = location
            state.travel['instance'] = dict(id=1, plane_id=PENANCE.plane, map_id=13819,
                origin=origin, location=location, created=1000, phase='active',
                session='shaolin-escort-retry', hp={}, dead=[], casts=[])
            state.powers[0] = 100, 100
            store._commit(state)
            guide = (2 << 48) + 7002
            world = NS(points={'2': dict(actor=guide, x=0, y=0, layer=0)}, talking=guide,
                visible=set(), heights={'2': 32756},
                height_details={'2': dict(wire_z=32756, physical_z=65513, z_factor=2)})
            instances = NS(designer_instance=None, designer_logic=None, _leave=Mock())
            clock = NS(now=10)
            sample = NS(layer=0)
            x,y,_ = STOPS[ESCORT]
            dungeon = NS(store=store, c=NS(npcs=world, instances=instances,
                calendar=NS(force_quick=NS(story=NS(meditation=None)))),
                clock=lambda: clock.now, context=store.state.travel['instance'],
                mall=NS(actor=store.actor), instance=1,
                _sample=lambda: ((x,y,65516,sample.layer),(x,y,32758,sample.layer)))
            event = Penance(dungeon, PENANCE)
            event.start()
            world.heights['2'] = 32756
            world.height_details['2'] = dict(wire_z=32756,physical_z=65513,z_factor=2)
            world.visible.add(guide)
            packets = event.poll()
            started = event.started
            duration = event.escort.times['2'][-1]
            while event.lines:
                clock.now = event.next_line
                packets += event.poll()
            clock.now = event.next_line
            packets += event.poll()
            self.assertFalse(event.next_line)
            self.assertEqual([p for p in packets if p in {event.cue(c,guide if slot else 0) for _,c,slot in WALK}],
                [event.cue(c,guide if slot else 0) for _,c,slot in WALK])
            clock.now = started+duration-.001
            event.poll()
            self.assertEqual(event.step,ESCORT)
            clock.now = started+duration+.001
            sample.layer = 1
            event.poll()
            self.assertEqual(event.step,ESCORT)
            sample.layer = 0
            before, saved = copy.deepcopy(store.state), store.path.read_bytes()
            with patch('native_purchase_store.legacy.atomic_replace',
                    side_effect=OSError('penance escort save failed')) as write:
                for _ in range(2):
                    with self.assertRaisesRegex(OSError,'penance escort save failed'):
                        event.poll()
                    self.assertEqual(store.state,before)
                    self.assertEqual(store.path.read_bytes(),saved)
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                    self.assertEqual(event.started,started)
                    self.assertFalse(event.lines)
                    self.assertEqual(event.next_line,0)
            self.assertEqual(write.call_count,2)
            with (patch.object(event,'speak',side_effect=AssertionError('escort dialogue replayed')),
                    patch.object(store,'_commit',wraps=store._commit) as commit):
                event.poll()
            commit.assert_called_once()
            self.assertEqual(event.step,ARRIVE)
            self.assertIsNone(event.started)
            self.assertEqual(clock.now,started+duration+.001)
            expected = copy.deepcopy(before)
            expected.story_opening['bits'] = ARRIVE
            self.assertEqual(store.state,expected)
            self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,expected)
            self.assertEqual((world.points['2']['x'],world.points['2']['y']),tuple(event.escort.routes['2'][-1][:2]))
            self.assertIsNone(world.talking)
            instances._leave.assert_not_called()

    def test_full_dialogues_retry_failed_save_without_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from story_places import SHAOLIN_DOUBT, SHAOLIN_ABBOT, DISCIPLINE, PENANCE
        from story_shaolin_doubt import ShaolinDoubt, INQUIRE, LINES as DOUBT_LINES
        from story_shaolin_abbot import AbbotReturns, HISTORY, LINES as ABBOT_LINES
        from story_shaolin_discipline import DisciplineTrial, ASK, LINES as TRIAL_LINES
        from story_shaolin_penance import Penance, CONFESS, CONFESSION

        cases = ((ShaolinDoubt, SHAOLIN_DOUBT, INQUIRE, DOUBT_LINES[INQUIRE]),
                 (AbbotReturns, SHAOLIN_ABBOT, HISTORY, ABBOT_LINES[HISTORY]),
                 (DisciplineTrial, DISCIPLINE, ASK, TRIAL_LINES[ASK]),
                 (Penance, PENANCE, CONFESS, CONFESSION))
        for cls, spec, step, lines in cases:
            with self.subTest(quest=spec.quest), TemporaryDirectory() as temporary:
                store = PurchaseStore(Path(temporary) / 'dialogue.json', 1001, {},
                    wall_clock=lambda: 1000, mono_clock=lambda: 10)
                state = copy.deepcopy(store.state)
                path = SCHOOL_PATHS[6]
                state.story_opening = dict(quest=spec.quest, bits=step, since=1000, receipt=[
                    f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(spec.quest)] if qid in PAID])
                origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=spec.event - 4700)
                state.travel['location'] = location
                state.travel['instance'] = dict(id=1, plane_id=spec.plane, map_id=location['map_id'],
                    origin=origin, location=location, created=1000, phase='active',
                    session='shaolin-dialogue-retry', hp={}, dead=[], casts=[])
                state.powers[0] = 100, 100
                store._commit(state)
                actor_base = (2 << 48) + 7000
                points = {str(i): dict(actor=actor_base + i, x=0, y=0, layer=0) for i in range(1, 53)}
                world = NS(points=points, talking=actor_base + 12, visible={p['actor'] for p in points.values()},
                    heights={}, height_details={}, _refresh_native_position=lambda: None)
                instances = NS(designer_instance=None, designer_logic=None, _leave=Mock())
                clock = NS(now=10)
                dungeon = NS(store=store, c=NS(npcs=world, instances=instances, calendar=NS(force_quick=NS(story=NS(meditation=None)))), clock=lambda: clock.now,
                    context=store.state.travel['instance'], mall=NS(actor=store.actor), instance=1,
                    dungeon_units={}, _camp=Mock(return_value=b'camp'))
                event = cls(dungeon, spec)
                event.start()
                expected_packets = [event.cue(cue, actor_base + slot if slot else 0) for _, cue, slot in lines]
                packets = event.dialogue([(delay, [packet])
                    for (delay, _, _), packet in zip(lines, expected_packets)])
                poll = (lambda: event.poll(lambda: [])) if cls in (ShaolinDoubt, DisciplineTrial) else event.poll
                while event.lines:
                    clock.now = event.next_line
                    packets += poll()
                self.assertEqual([p for p in packets if p in expected_packets], expected_packets)
                self.assertAlmostEqual(event.next_line - 10, sum(delay for delay, _, _ in lines))
                deadline = event.next_line
                clock.now = deadline
                before, saved = copy.deepcopy(store.state), store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                        side_effect=OSError('shaolin dialogue save failed')) as write:
                    for _ in range(2):
                        with self.assertRaisesRegex(OSError, 'shaolin dialogue save failed'):
                            poll()
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                        self.assertEqual(event.next_line, deadline)
                        self.assertFalse(event.lines)
                self.assertEqual(write.call_count, 2)
                with (patch.object(event, 'dialogue', side_effect=AssertionError('dialogue replayed')),
                        patch.object(store, '_commit', wraps=store._commit) as commit):
                    packets = poll()
                commit.assert_called_once()
                self.assertEqual((event.step, event.next_line), (step + 1, 0))
                self.assertFalse(set(packets) & set(expected_packets))
                expected = copy.deepcopy(before)
                expected.story_opening['bits'] = step + 1
                self.assertEqual(store.state, expected)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, expected)
                instances._leave.assert_not_called()


class NightJumpCommitRetryTests(unittest.TestCase):
    def test_cross_and_climb_landings_retry_two_failed_saves_without_rejump(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from native_air_fact import POLICY as AIR_POLICY
        from skill_movement_protocol import build_big_jump_path
        from story_places import NIGHT_VISIT
        from story_shaolin_night import NightVisit, CROSS, CLIMB, CLIMB_START, CLIMB_LANDING

        for step, start_layer in ((CROSS, 0), (CLIMB, 0), (CLIMB, 1)):
            with self.subTest(step=step, start_layer=start_layer):
                with TemporaryDirectory() as temporary:
                    store = PurchaseStore(Path(temporary) / 'night-jump.json', 1001, {},
                        wall_clock=lambda: 1000, mono_clock=lambda: 10)
                    state = copy.deepcopy(store.state)
                    path = SCHOOL_PATHS[6]
                    # 定点重建原轻功步骤；起跳资格必须由带身份校验的原生采样取得。
                    state.story_opening = dict(quest=NIGHT_VISIT.quest, bits=step, since=1000, receipt=[
                        f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(NIGHT_VISIT.quest)] if qid in PAID])
                    origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
                    location = dict(origin, map_id=13815)
                    state.travel['location'] = location
                    state.travel['instance'] = dict(id=1, plane_id=NIGHT_VISIT.plane, map_id=13815,
                        origin=origin, location=location, created=1000, phase='active',
                        session='shaolin-night-jump-retry', hp={}, dead=[], casts=[])
                    state.powers = {0: (73, 100), 1: (41, 80), 4: (7, 1000)}
                    store._commit(state)
                    actor_base = (2 << 48) + 7000
                    points = {str(i): dict(actor=actor_base + i, x=0, y=0, layer=0) for i in range(1, 16)}
                    sampled = NS(value=None, sequence=0)
                    world = NS(points=points, talking=actor_base + 2, visible=set(),
                        heights={}, height_details={}, _refresh_native_position=lambda: sampled.value)
                    instances = NS(designer_instance=None, designer_logic=None, _leave=Mock())
                    dungeon = NS(store=store, c=NS(npcs=world, instances=instances), clock=lambda: 10,
                        context=store.state.travel['instance'], mall=NS(actor=store.actor), instance=1, scene='b' * 32)
                    event = NightVisit(dungeon, NIGHT_VISIT)
                    event.start()
                    start = event.crossing[0][:3] if step == CROSS else CLIMB_START
                    landing = event.crossing[-1][:3] if step == CROSS else CLIMB_LANDING
                    radius = 1000 if step == CROSS else 300

                    def poll_at(position, layer=0, *, air=False, known=True):
                        sampled.sequence += 1
                        x, y, z = position
                        sampled.value = dict(actor=str(store.actor), map_id=13815, scene=dungeon.scene,
                            position=[x, y, round(z / 2), layer], physical_position=[x, y, z], z_factor=2,
                            source_sequence=sampled.sequence, native_air=dict(policy=AIR_POLICY, known=known,
                                value=air, flags=0x40000 if air else 0, forced=0, extra=0))
                        return event.poll()

                    before, saved = copy.deepcopy(store.state), store.path.read_bytes()
                    with (patch.object(event, 'advance', wraps=event.advance) as advance,
                            patch('story_shaolin_night.build_big_jump_path', wraps=build_big_jump_path) as jump_path):
                        poll_at(landing)
                        poll_at(start, start_layer, known=False)
                        poll_at(start, 1 if step == CROSS else 2, air=True)
                        poll_at((start[0] + 1001, *start[1:]), start_layer, air=True)
                        self.assertFalse(event.jump_started)
                        advance.assert_not_called()
                        jump_path.assert_not_called()
                        poll_at(start, start_layer)
                        launch = poll_at(start, start_layer, air=True)
                        self.assertTrue(event.jump_started)
                        self.assertEqual(sum(op(packet) == 0x14 for packet in launch), int(step == CROSS))
                        self.assertNotIn(0x14, map(op, poll_at(start, start_layer, air=True)))
                        poll_at(landing, air=True)
                        poll_at(landing, known=False)
                        poll_at(landing, 1)
                        poll_at((landing[0] + radius + 1, *landing[1:]))
                        self.assertTrue(event.jump_started)
                        advance.assert_not_called()
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        failures = []
                        with patch('native_purchase_store.legacy.atomic_replace',
                                side_effect=OSError('night landing save failed')) as write:
                            for _ in range(2):
                                try:
                                    poll_at(landing)
                                except OSError as error:
                                    failures.append(str(error))
                                else:
                                    failures.append(None)
                                self.assertEqual(store.state, before)
                                self.assertEqual(store.path.read_bytes(), saved)
                                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                        self.assertEqual((write.call_count, advance.call_count, failures, event.jump_started),
                            (2, 2, ['night landing save failed'] * 2, True))
                        with patch.object(store, '_commit', wraps=store._commit) as commit:
                            packets = poll_at(landing)
                            self.assertEqual(event.step, step + 1)
                            self.assertFalse(event.jump_started)
                            repeated = poll_at(landing)
                        commit.assert_called_once()
                        self.assertEqual(advance.call_count, 3)
                        self.assertEqual(jump_path.call_count, int(step == CROSS))
                        self.assertNotIn(0x14, map(op, packets + repeated))
                        self.assertEqual(packets.count(event.cue(658476)), int(step == CROSS))
                        self.assertNotIn(event.cue(658476), repeated)
                        self.assertEqual(dungeon.clock(), 10)
                        expected = copy.deepcopy(before)
                        expected.story_opening['bits'] = step + 1
                        self.assertEqual(store.state, expected)
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, expected)
                        self.assertEqual(store.state.powers, {0: (73, 100), 1: (41, 80), 4: (7, 1000)})
                        self.assertIsNone(world.talking)
                        instances._leave.assert_not_called()
                self.assertFalse(Path(temporary).exists())


class GuestsEscortCommitRetryTests(unittest.TestCase):
    def test_complete_original_escort_retries_two_failed_saves_at_same_time_without_restart(self):
        from bisect import bisect_right
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from story_dialogue import SceneTracks
        from story_places import SHENDAO_GUESTS
        from story_shaolin_guests import ShendaoGuests, ESCORT, ROOM, READY, AREAS

        with TemporaryDirectory() as temporary:
            store = PurchaseStore(Path(temporary) / 'guests-escort.json', 1001, {},
                wall_clock=lambda: 1000, mono_clock=lambda: 10)
            state = copy.deepcopy(store.state)
            path = SCHOOL_PATHS[6]
            # 重建护送入口检查点；完整原路线由真实 SceneTracks 逐段运行。
            state.story_opening = dict(quest=SHENDAO_GUESTS.quest, bits=ESCORT, since=1000, receipt=[
                f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(SHENDAO_GUESTS.quest)] if qid in PAID])
            origin = dict(map_id=10034, x=0, y=0, z=0, layer=0, direction=0.0)
            location = dict(origin, map_id=13814)
            state.travel['location'] = location
            state.travel['instance'] = dict(id=1, plane_id=SHENDAO_GUESTS.plane, map_id=13814,
                origin=origin, location=location, created=1000, phase='active',
                session='shaolin-guests-escort-retry', hp={}, dead=[], casts=[])
            state.powers = {0: (73, 100), 1: (41, 80), 4: (7, 1000)}
            store._commit(state)
            actor_base = (2 << 48) + 7000
            points = {str(i): dict(actor=actor_base + i, x=0, y=0, layer=0) for i in range(1, 26)}
            sampled = NS(value=None)
            world = NS(points=points, talking=actor_base + 15, visible=set(), heights={}, height_details={},
                _refresh_native_position=lambda: sampled.value)
            instances = NS(designer_instance=None, designer_logic=None, _leave=Mock())
            clock = NS(now=10)
            dungeon = NS(store=store, c=NS(npcs=world, instances=instances), clock=lambda: clock.now,
                context=store.state.travel['instance'], mall=NS(actor=store.actor), instance=1)
            event = ShendaoGuests(dungeon, SHENDAO_GUESTS)
            event.start()
            routes = event.routes[ESCORT]
            for slot, route in routes.items():
                x, y, z, layer = route[0][:4]
                points[slot].update(x=x, y=y, layer=layer)
                world.visible.add(points[slot]['actor'])
                world.heights[slot] = round(z / 2)
                world.height_details[slot] = dict(wire_z=round(z / 2), physical_z=z, z_factor=2)

            def poll_at(position, layer=0):
                sampled.value = dict(position=[*position[:2], round(position[2] / 2), layer],
                    physical_position=list(position), z_factor=2)
                return event.poll()

            ready = AREAS[READY]
            start = ready['x'], ready['y'], routes['15'][0][2]
            before, saved = copy.deepcopy(store.state), store.path.read_bytes()
            with (patch('story_shaolin_guests.SceneTracks', wraps=SceneTracks) as create_tracks,
                    patch.object(event, 'advance', wraps=event.advance) as advance):
                event.poll()
                poll_at(start, 1)
                poll_at((start[0] + ready['radius'] + 1, *start[1:]))
                self.assertIsNone(event.tracks)
                create_tracks.assert_not_called()
                packets = poll_at(start)
                tracks, started = event.tracks, event.started
                create_tracks.assert_called_once()
                duration = max(times[-1] for times in tracks.times.values())
                offsets = {duration - .001}
                for times in tracks.times.values():
                    offsets.update(t + .000001 for t in times[1:] if t < duration)
                    offsets.update((a + b) / 2 for a, b in zip(times, times[1:]))
                for elapsed in sorted(offsets):
                    clock.now = started + elapsed
                    expected_positions = {}
                    for slot, route in routes.items():
                        times = tracks.times[slot]
                        leg = min(bisect_right(times, elapsed) - 1, len(route) - 1)
                        a, b = route[leg], route[min(leg + 1, len(route) - 1)]
                        fraction = 1 if leg == len(route) - 1 else (elapsed - times[leg]) / (times[leg + 1] - times[leg])
                        expected_positions[slot] = tuple(round(u + (v - u) * fraction) for u, v in zip(a[:3], b[:3]))
                    following = tuple(round(sum(p[axis] for p in expected_positions.values()) / len(routes))
                        for axis in range(3))
                    packets += poll_at(following)
                    self.assertEqual(event.step, ESCORT)
                    for slot, xyz in expected_positions.items():
                        self.assertEqual((points[slot]['x'], points[slot]['y'], world.height_details[slot]['physical_z']), xyz)
                        self.assertEqual(points[slot]['layer'], 0)
                self.assertEqual(sum(op(packet) == 7 for packet in packets), sum(len(route) - 1 for route in routes.values()))
                advance.assert_not_called()
                clock.now = started + duration + .001
                endpoint = routes['15'][-1][:3]
                poll_at(endpoint, 1)
                poll_at((endpoint[0] + 400, *endpoint[1:]))
                advance.assert_not_called()
                for slot, route in routes.items():
                    self.assertEqual((points[slot]['x'], points[slot]['y'], world.height_details[slot]['physical_z']), tuple(route[-1][:3]))
                landing = endpoint[0] + 399, *endpoint[1:]
                failures = []
                with patch('native_purchase_store.legacy.atomic_replace',
                        side_effect=OSError('guests escort save failed')) as write:
                    for _ in range(2):
                        try:
                            poll_at(landing)
                        except OSError as error:
                            failures.append(str(error))
                        else:
                            failures.append(None)
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                self.assertEqual((write.call_count, advance.call_count, failures, event.tracks is tracks),
                    (2, 2, ['guests escort save failed'] * 2, True))
                self.assertEqual(event.started, started)
                create_tracks.assert_called_once()
                with patch.object(store, '_commit', wraps=store._commit) as commit:
                    delivered = poll_at(landing)
                    self.assertEqual(event.step, ROOM)
                    self.assertIsNone(event.tracks)
                    repeated = poll_at(landing)
                commit.assert_called_once()
                self.assertEqual(advance.call_count, 3)
                create_tracks.assert_called_once()
                self.assertNotIn(7, map(op, delivered + repeated))
                self.assertEqual(clock.now, started + duration + .001)
                expected = copy.deepcopy(before)
                expected.story_opening['bits'] = ROOM
                self.assertEqual(store.state, expected)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, expected)
                self.assertIsNone(world.talking)
                instances._leave.assert_not_called()
        self.assertFalse(Path(temporary).exists())


if __name__ == '__main__':
    unittest.main()
