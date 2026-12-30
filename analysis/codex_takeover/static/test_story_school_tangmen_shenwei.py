"""唐门、神威开场的原目标、击败事务、重入与交付约束。"""
import copy
import json
from pathlib import Path
import random
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import quest_protocol as quest
from native_dungeon_units import prepare_death
from native_dungeon_runtime import actor_id
from story_opening import SCHOOLS, SCHOOL_PATHS, StoryOpening, rows
from story_places import SCHOOL_SCENES
from story_dialogue import SchoolBattle
from story_shenwei import FlyingBlade, TiandaoCamp, YangjiaAssault
from story_tangmen import (AFTERMATH, DUEL, PUPPET_XP, TRAINING_DONE, TRAINING_START,
                           PuppetLesson, PuppetTrial, SuixingHall, TangmenJudgment, WangyouValley)


BATTLES = ((4, 12300, PuppetTrial), (4, 12304, WangyouValley),
           (4, 12305, SuixingHall), (2, 10051, TiandaoCamp),
           (2, 10301, FlyingBlade), (2, 10304, YangjiaAssault))
ORIGINAL_CHECKPOINTS = {
    12300: (*range(2, 10), *range(11, 16)),
    12304: tuple(range(1, 10)),
    12305: (2,),
    10051: (*range(1, 7), *range(9, 16), *range(17, 21), 22),
    10301: tuple(range(1, 16)),
    10304: (*range(1, 8), 9, 11, *range(13, 19), *range(20, 25)),
}


def dungeon(career, map_id, step):
    spec = SCHOOL_SCENES[map_id]
    state = SimpleNamespace(
        story_opening=dict(quest=spec.quest, bits=step, since=100), story_quick={},
        travel=dict(pending=None, instance=dict(map_id=map_id, plane_id=spec.plane,
                                                phase='active', dead=[], hp={}, created=100)),
        powers=[(100, 100)] * 5)
    scene = SCHOOLS[career]['scene_npcs'][str(map_id)]
    points = {str(p['instance_id']): dict(p, actor=p['instance_id'])
              for p in scene['npcs']}
    world = SimpleNamespace(points=points, talking=None, visible=set(),
                            height_details={}, heights={})
    store = SimpleNamespace(state=state)
    store._commit = lambda proposed: setattr(store, 'state', proposed)
    return SimpleNamespace(store=store, c=SimpleNamespace(npcs=world), clock=lambda: 100,
                           context=state.travel['instance'], dungeon_units={}, instance=1,
                           boss=None, document_mechanics=None)


class SchoolTangmenShenweiTests(unittest.TestCase):
    def test_shenwei_panels_restore_completed_prefix_at_every_checkpoint(self):
        for career, map_id, controller in BATTLES:
            if career != 2:
                continue
            spec = SCHOOL_SCENES[map_id]
            for step in range(spec.done):
                with self.subTest(map_id=map_id, step=step):
                    d = dungeon(career, map_id, step)
                    event = controller(d, spec)
                    d.school_event = event
                    with patch.object(SchoolBattle, 'poll', return_value=[]):
                        event.poll(Mock())
                    if map_id == 10051:
                        ranges = ((0, 2), (2, 6), (6, 13), (13, 17), (17, 18))
                        actual = event.counts[:2] + event.counts[3:]
                    elif map_id == 10301:
                        ranges = ((0, 15),)
                        actual = event.counts[:1]
                    else:
                        ranges = ((0, 7), (7, 8), (8, 9), (9, 15), (15, 19), (19, 20))
                        actual = tuple(event.panel[1][slot] for slot in (8, 2, 3, 9, 5, 7))
                    expected = tuple(sum(step > checkpoint for checkpoint in event.combat_steps[a:b])
                                     for a, b in ranges)
                    self.assertEqual(actual, expected)
                    self.assertEqual(d.store.state.story_opening['bits'], step)
                    self.assertEqual(d.context['dead'], [])

    def test_shenwei_panels_keep_unordered_wave_death_credit(self):
        for career, map_id, controller in BATTLES:
            if career != 2:
                continue
            with self.subTest(map_id=map_id):
                d = dungeon(career, map_id, 1)
                event = controller(d, SCHOOL_SCENES[map_id])
                d.school_event = event
                _, start, stop = event.batch_spans[0]
                actors = [actor_id(d.instance, row['boss_id']) for row in d.rows[start:stop]]
                d.context['hp'] = {str(actor): [100, 100] for actor in actors}
                d.context['dead'] = [actors[-1]]
                d.context['hp'][str(actors[-1])] = [0, 100]
                d.store.state.story_opening['bits'] = 2
                with patch.object(SchoolBattle, 'poll', return_value=[]):
                    event.poll(Mock())
                if map_id == 10051:
                    self.assertEqual(event.counts[:2], (0, 1))
                elif map_id == 10301:
                    self.assertEqual(event.counts[0], 1)
                else:
                    self.assertEqual(event.panel[1][8], 1)

    def test_original_opponent_credit_and_resume_at_every_combat_checkpoint(self):
        for career, map_id, controller in BATTLES:
            spec = SCHOOL_SCENES[map_id]
            self.assertEqual(controller.combat_steps, ORIGINAL_CHECKPOINTS[map_id])
            for index, step in enumerate(controller.combat_steps):
                with self.subTest(map_id=map_id, step=step):
                    d = dungeon(career, map_id, step)
                    event = controller(d, spec)
                    d.school_event = event
                    self.assertEqual(d.index, index)
                    self.assertEqual(len(d.rows), len(controller.combat_steps))
                    d.boss = dict(actor=actor_id(d.instance, d.rows[index]['boss_id']), row=d.rows[index])
                    proposed = copy.deepcopy(d.store.state)
                    prepare_death(d, proposed, d.boss, random.Random(0))
                    self.assertEqual(proposed.story_opening['bits'], step + 1)
                    self.assertEqual(proposed.travel['instance']['phase'], 'active')
                    self.assertEqual(d.store.state.story_opening['bits'], step)
                    with self.assertRaisesRegex(ValueError, '重复死亡'):
                        prepare_death(d, proposed, d.boss, random.Random(0))
                    resumed = dungeon(career, map_id, step + 1)
                    controller(resumed, spec)
                    self.assertEqual(resumed.index, index + 1)

    def test_defeat_rejects_wrong_quest_checkpoint_and_original_target(self):
        for career, map_id, controller in BATTLES:
            spec = SCHOOL_SCENES[map_id]
            for invalid in ('quest', 'checkpoint', 'target'):
                with self.subTest(map_id=map_id, invalid=invalid):
                    d = dungeon(career, map_id, controller.combat_steps[0])
                    d.school_event = controller(d, spec)
                    d.boss = dict(actor=actor_id(d.instance, d.rows[0]['boss_id']), row=dict(d.rows[0]))
                    proposed = copy.deepcopy(d.store.state)
                    if invalid == 'quest':
                        proposed.story_opening['quest'] += 1
                    elif invalid == 'checkpoint':
                        proposed.story_opening['bits'] += 1
                    else:
                        d.boss['row']['boss_id'] += 1000000
                        d.boss['actor'] = actor_id(d.instance, d.boss['row']['boss_id'])
                    before = copy.deepcopy(d.store.state)
                    with self.assertRaisesRegex(ValueError, '剧情与当前击败进度不符|职业波次'):
                        prepare_death(d, proposed, d.boss, random.Random(0))
                    self.assertEqual(d.store.state, before)

    def test_puppet_training_preserves_unordered_kills_and_respawns_only_remaining(self):
        d = dungeon(4, 12303, TRAINING_START)
        event = PuppetLesson(d, SCHOOL_SCENES[12303])
        event.wave_ready = True
        row = d.store.state.story_opening
        order = [379, 368, 376, 373, 370, 378, 369, 377, 371, 375, 372, 374]
        for index, slot in enumerate(order, 1):
            event.defeated(row, slot, PUPPET_XP)
            self.assertEqual((row['bits'] - TRAINING_START).bit_count(), index)
            if index < len(order):
                before = row.copy()
                with self.assertRaisesRegex(ValueError, '重复'):
                    event.defeated(row, slot, PUPPET_XP)
                self.assertEqual(row, before)
            if index == 6:
                event = PuppetLesson(d, SCHOOL_SCENES[12303])
                with patch.object(event.wave, 'spawn', return_value=[b'spawn']) as spawn:
                    event.spawn_wave(500)
                remaining = spawn.call_args.args[0]
                self.assertEqual({r['boss_id'] for r in remaining}, set(order[index:]))
                self.assertTrue(event.wave_ready)
        self.assertEqual(row['bits'], TRAINING_DONE)
        row['bits'] = DUEL
        event.defeated(row, 367, None)
        self.assertEqual(row['bits'], AFTERMATH)

    def test_puppet_training_failed_death_proposal_can_retry_before_respawning_survivors(self):
        d = dungeon(4, 12303, TRAINING_START)
        event = PuppetLesson(d, SCHOOL_SCENES[12303])
        event.wave_ready = True
        d.school_event = event
        d.active = lambda: True
        d.boss = None
        actor = 9001
        node = dict(actor=actor, row=d.rows[0], hp=(100, 100))
        d.dungeon_units = {actor: node}

        failed = copy.deepcopy(d.store.state)
        prepare_death(d, failed, node, random.Random(0), root=PUPPET_XP)
        self.assertEqual(failed.story_opening['bits'], TRAINING_START + 1)
        self.assertEqual(failed.travel['instance']['dead'], [actor])
        self.assertEqual(d.store.state.story_opening['bits'], TRAINING_START)
        self.assertEqual(d.store.state.travel['instance']['dead'], [])

        committed = copy.deepcopy(d.store.state)
        prepare_death(d, committed, node, random.Random(0), root=PUPPET_XP)
        d.store._commit(committed)
        d.context = d.store.state.travel['instance']
        self.assertEqual(d.store.state.story_opening['bits'], TRAINING_START + 1)
        d.dungeon_units = {}
        resumed = PuppetLesson(d, SCHOOL_SCENES[12303])
        with patch.object(resumed.wave, 'spawn', return_value=[b'spawn']) as spawn:
            self.assertEqual(resumed.spawn_wave(500), [b'spawn'])
        remaining = spawn.call_args.args[0]
        self.assertEqual({row['boss_id'] for row in remaining}, set(range(369, 380)))

    def test_puppet_training_rejects_wrong_skill_slot_phase_and_quest(self):
        for invalid in ('skill', 'slot', 'phase', 'quest', 'not_spawned'):
            with self.subTest(invalid=invalid):
                d = dungeon(4, 12303, TRAINING_START)
                event = PuppetLesson(d, SCHOOL_SCENES[12303])
                event.wave_ready = invalid != 'not_spawned'
                row = d.store.state.story_opening
                slot, skill = 368, PUPPET_XP
                if invalid == 'skill':
                    skill = 14119001
                elif invalid == 'slot':
                    slot = 367
                elif invalid == 'phase':
                    row['bits'] = DUEL
                elif invalid == 'quest':
                    row['quest'] = 27035
                before = row.copy()
                with self.assertRaises(ValueError):
                    event.defeated(row, slot, skill)
                self.assertEqual(row, before)

    def test_event_objective_requires_final_dialogue_and_completed_instance(self):
        cases = (*BATTLES, (4, 12303, PuppetLesson), (4, 12306, TangmenJudgment))
        for career, map_id, controller in cases:
            spec = SCHOOL_SCENES[map_id]
            with self.subTest(map_id=map_id):
                d = dungeon(career, map_id, spec.done - 1)
                event = controller(d, spec)
                held, finished = rows(d.store.state.story_opening, 20, 100)
                current = next(r for r in held if r.quest_id == spec.quest)
                self.assertEqual(current.counters[0], 0)
                self.assertNotIn(spec.quest, finished)
                event.advance()
                self.assertEqual(d.store.state.travel['instance']['phase'], 'complete')
                held, finished = rows(d.store.state.story_opening, 20, 100)
                current = next(r for r in held if r.quest_id == spec.quest)
                self.assertEqual(current.counters[0], 1)
                self.assertNotIn(spec.quest, finished)

    def test_scripted_speakers_remain_visible_at_required_checkpoints(self):
        from native_world_npcs import WorldNpcs

        required = []
        for step, cues in PuppetTrial.dialogue_cues.items():
            required.append((4, 12300, step, {str(slot) for _, _, slot in cues if slot}))
        for step, cues in ((0, WangyouValley.opening), (10, WangyouValley.pursuit),
                           (11, WangyouValley.ending)):
            required.append((4, 12304, step, {str(slot) for _, _, slot in cues if slot}))
        for step, cues in ((1, SuixingHall.opening), (3, SuixingHall.ending)):
            required.append((4, 12305, step, {str(slot) for _, _, slot in cues if slot}))
        for step, cues in ((1, PuppetLesson.opening), (AFTERMATH, PuppetLesson.ending)):
            required.append((4, 12303, step, {str(slot) for _, _, slot in cues if slot}))
        required.extend(((4, 12303, TRAINING_DONE, {'380'}),
                         (4, 12306, 0, {'21', '24'}),
                         (2, 10051, 8, {'21', '319'}),
                         (2, 10051, 23, {'21', '20'}),
                         (2, 10301, 16, {'561'}),
                         (2, 10301, 19, {'144'}),
                         (2, 10301, 20, {'136'}),
                         (2, 10301, 23, {'136'}),
                         (2, 10304, 0, {'422'}),
                         (2, 10304, 25, {'661'})))
        for career, map_id, step, slots in required:
            spec = SCHOOL_SCENES[map_id]
            d = dungeon(career, map_id, step)
            world = d.c.npcs
            world.story_stage = lambda: spec.quest
            world.story_progress = lambda: step
            for slot in slots:
                with self.subTest(map_id=map_id, step=step, slot=slot):
                    self.assertTrue(WorldNpcs._story_visible(world, world.points[slot]))

    def test_delivery_rejects_incomplete_future_and_unreturned_events(self):
        for career, map_id, controller in BATTLES:
            spec = SCHOOL_SCENES[map_id]
            for reason in ('incomplete', 'future', 'unreturned'):
                with self.subTest(map_id=map_id, reason=reason):
                    d = dungeon(career, map_id, spec.done - 1)
                    qid = spec.quest
                    if reason == 'future':
                        sequence = SCHOOL_PATHS[career]
                        qid = sequence[sequence.index(qid) + 1]
                    if reason != 'unreturned':
                        d.store.state.travel['instance'] = None
                    else:
                        d.store.state.story_opening['bits'] = spec.done
                        d.store.state.travel['instance']['phase'] = 'complete'
                    d.store._commit = Mock()
                    quick = SimpleNamespace(mall=SimpleNamespace(actor=123, store=d.store),
                        c=SimpleNamespace(scene_ready=True,
                            travel=SimpleNamespace(location=dict(map_id=spec.world))),
                        snapshot=lambda state: b'snapshot', clock=lambda: 100)
                    story = StoryOpening.__new__(StoryOpening)
                    story.quick = quick
                    story.cloud_glass = SimpleNamespace(handle=lambda *_: None)
                    body = struct.pack('>IBI', qid, 0, 0)
                    request = struct.pack('>IIQQI', 28 + len(body), quest.COMMIT_REQ,
                                          1, 123, quest.COMMIT_REQ) + body
                    before = copy.deepcopy(d.store.state)
                    packets = story.handle(quest.COMMIT_REQ, request)
                    self.assertIn(quest.build_result(quest.COMMIT_RSP, qid, -1), packets)
                    self.assertEqual(d.store.state, before)
                    d.store._commit.assert_not_called()

    def test_completed_event_can_be_delivered_after_return_only_once(self):
        career, map_id, _ = next(row for row in BATTLES if row[1] == 10051)
        spec = SCHOOL_SCENES[map_id]
        d = dungeon(career, map_id, spec.done)
        d.store.state.story_opening['route'] = career
        d.store.state.travel['instance'] = None
        d.store._commit = Mock(side_effect=lambda proposed: setattr(d.store, 'state', proposed))
        quick = SimpleNamespace(mall=SimpleNamespace(actor=123, store=d.store),
            c=SimpleNamespace(scene_ready=True,
                travel=SimpleNamespace(location=dict(map_id=spec.world))),
            role={'career': career}, snapshot=lambda state: b'snapshot', clock=lambda: 100)
        story = StoryOpening.__new__(StoryOpening)
        story.quick = quick
        story.cloud_glass = SimpleNamespace(handle=lambda *_: None)
        body = struct.pack('>IBI', spec.quest, 0, 0)
        request = struct.pack('>IIQQI', 28 + len(body), quest.COMMIT_REQ,
                              1, 123, quest.COMMIT_REQ) + body

        with patch('achievement_events.record'):
            packets = story.handle(quest.COMMIT_REQ, request)
            self.assertIn(quest.build_result(quest.COMMIT_RSP, spec.quest, 0), packets)
            self.assertEqual(d.store.state.story_opening['quest'], 1809)
            self.assertEqual(d.store.state.story_opening['bits'], 0)
            duplicate = story.handle(quest.COMMIT_REQ, request)

        self.assertIn(quest.build_result(quest.COMMIT_RSP, spec.quest, -1), duplicate)
        d.store._commit.assert_called_once()


class SchoolFreshChainTests(unittest.TestCase):
    """新角色自然推进；仅提供客户端地形采样、ACK 和测试时钟。"""

    def play_fresh_chain(self, career, *, world_rules=False):
        from intro_protocol import build_generic_event
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from native_dungeon_units import position
        from native_purchase_store import PurchaseStore
        from npc_protocol import build_npc_talk_response
        from npc_terrain import TerrainBridge
        from static import test_story_opening as support
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain, request
        from story_opening import REWARDS

        play = support.OpeningTests()
        self.addCleanup(play.doCleanups)
        play.setUp()
        if world_rules:
            (play.fixture.root / 'offline_world_mob_rules.json').write_bytes(
                (Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json').read_bytes())
        play.use_expanded_dungeon_rules()
        self.addCleanup(lambda: play.session.close())
        existing_actors = {role['actor_id'] for role in play.session.roles.roles}
        self.assertEqual(play.start(career), 10001)
        self.assertNotIn(play.role['actor_id'], existing_actors)
        self.assertEqual({role['actor_id'] for role in play.session.roles.roles} - existing_actors,
                         {play.role['actor_id']})
        self.assertTrue(play.store.path.is_relative_to(play.fixture.root))
        self.assertEqual(play.session.role['level'], 1)
        self.assertEqual((play.store.state.story_opening['quest'],
                          play.store.state.story_opening['bits']), (31, 0))
        accepted, completed = rows(play.store.state.story_opening, play.session.role['level'], 100)
        self.assertTrue({1, 31} <= {row.quest_id for row in accepted})
        self.assertNotIn(31, completed)
        world, d = play.session.npcs, play.session.dungeon
        sample, clock = Terrain(), Clock()
        terrain = TerrainBridge(clock=clock)

        def acknowledge(message):
            if message['type'] == 'npc_height_query':
                query = message['payload']
                points = [dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                          for point in query['points']]
                self.assertTrue(terrain.receive(dict(query, kind='npc_height_result', points=points)))

        terrain.bind(acknowledge)
        play.enterContext(patch.object(terrain, 'player_sample', side_effect=sample.player_sample))
        d.terrain = terrain
        d.clock = world.clock = play.session.fashion_summons.clock = clock
        play.enterContext(patch.object(world, 'terrain', terrain))
        play.enterContext(patch.object(play.session.travel, 'clock', clock))
        quick = play.session.calendar.force_quick

        def meet(slot):
            point = world.points[str(slot)]
            sample.pos = point['x'], point['y'], 1000, point['layer']
            world.poll_replies()
            clock.now = max(clock.now, world.retry_at)
            world.poll_replies()
            if world.pending:
                world.poll_replies()
            self.assertIn(point['actor'], world.visible, (career, slot, world.pending, world.retry_at))
            self.assertIn(build_npc_talk_response(point['actor'], npc_type=1),
                          play.send(0xcdc, struct.pack('>Q', point['actor'])))
            return point['actor']

        for qid, index, slot in ((31, 0, 927), (32, 1, 136), (32, 2, 143)):
            self.assertEqual(play.store.state.story_opening['quest'], qid)
            npc = meet(slot)
            packets = play.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, index))
            self.assertIn(quest.EVENT_NOTIFY, map(op, packets))
            if slot != 136:
                play.submit(qid)
        play.submit(1)
        self.assertEqual(play.store.state.story_opening['quest'], 2)
        combat_level = play.session.role['level']
        play.submit(2, -1)
        guide = meet(117)
        self.assertIn(0x3fd, map(op, play.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))))
        play.send(0xd47, struct.pack('>III', 10042, 0, 0))
        self.assertTrue(d.active())
        self.assertEqual(d.index, 0)
        self.assertEqual(len(d.rows), 39)
        self.assertEqual(d.context['dead'], [])
        before_combat = copy.deepcopy(play.store.state.story_opening)
        clock.now += 120
        d.poll_replies()
        self.assertEqual(play.store.state.story_opening, before_combat)
        self.assertEqual(d.context['phase'], 'active')
        basic = (ROOTS | DIRECT_ONLY)[career]
        skills = play.session.active[0]
        casts = player_deaths = revives = 0
        scenes = []

        def fight_scene(qid, initial_bits, final_bits, batch_sizes):
            nonlocal casts, player_deaths, revives
            killed, batches, tickets = [], [], set()
            targets = {actor_id(d.instance, row['boss_id']) for row in d.rows}
            query = d.jiuhua_wave.wave.ground_query
            if query is not None:
                tickets.add(query[0])
                batches.append(len(terrain.waiting[query[0]][1]['points']))

            def record(packets):
                nonlocal player_deaths
                for packet in packets:
                    if op(packet) == 0x533:
                        actor = int.from_bytes(packet[16:24], 'big')
                        if actor == play.role['actor_id']:
                            player_deaths += 1
                            self.assertEqual(play.store.state.powers[0][0], 0)
                            continue
                        self.assertIn(actor, targets)
                        self.assertNotIn(actor, killed)
                        self.assertEqual(d.dungeon_units[actor]['hp'][0], 0)
                        killed.append(actor)
                self.assertEqual(set(d.context['dead']), set(killed))
                self.assertEqual(len(d.context['dead']), len(killed))
                complete = len(killed) == len(targets)
                self.assertEqual((play.store.state.story_opening['quest'],
                                  play.store.state.story_opening['bits']),
                                 (qid, final_bits if complete else initial_bits))
                self.assertEqual(d.context['phase'], 'complete' if complete else 'active')

            def poll():
                nonlocal revives
                before_hp = play.store.state.powers[0][0]
                packets = play.session.poll_replies()
                record(packets)
                query = d.jiuhua_wave.wave.ground_query
                if query is not None and query[0] not in tickets:
                    tickets.add(query[0])
                    batches.append(len(terrain.waiting[query[0]][1]['points']))
                    record(d.poll_replies())
                if before_hp > 0 and play.store.state.powers[0][0] == 0:
                    self.assertIsNotNone(d.dead_at)
                if 0x53d in map(op, packets):
                    revives += 1
                    self.assertEqual(before_hp, 0)
                    self.assertEqual(play.store.state.powers[0][0], play.store.state.powers[0][1])
                    self.assertIsNone(d.dead_at)
                return packets

            with patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock):
                for index, row in enumerate(d.rows):
                    actor = actor_id(d.instance, row['boss_id'])
                    if actor in killed:
                        self.assertEqual(d.dungeon_units[actor]['hp'][0], 0)
                        continue
                    point = row['position']
                    sample.pos = point['x']-40, point['y'], 1000, point['layer']
                    clock.now += 4
                    poll()
                    if d.boss is None and any(node['visible'] for node in d.dungeon_units.values()):
                        self.assertTrue(all(node['hp'][0] == 0 for node in d.dungeon_units.values()))
                        clock.now = max(node['story_dead_until'] for node in d.dungeon_units.values()
                                        if node['visible'])
                        poll()
                    self.assertEqual(d.index, index)
                    self.assertIn(actor, d.dungeon_units, (career, qid, index, play.fixture.events[-5:]))
                    boss = d.dungeon_units[actor]
                    self.assertEqual(boss['row']['boss_id'], row['boss_id'])
                    for hit in range(150):
                        physical, _ = position(boss, clock())
                        sample.pos = round(physical[0])-40, round(physical[1]), round(physical[2]), physical[3]
                        casts += 1
                        record(play.session.handle_request(0x172,
                            request(basic, casts, actor, actor=play.role['actor_id'])))
                        for _ in range(14):
                            clock.now += .1
                            physical, _ = position(boss, clock())
                            sample.pos = round(physical[0])-40, round(physical[1]), round(physical[2]), physical[3]
                            poll()
                        if boss['hp'][0] == 0:
                            break
                    self.assertEqual(boss['hp'][0], 0,
                        (career, qid, index, basic, skills.entry_skills.last_result, play.fixture.events[-5:]))
                    self.assertIn(actor, killed)
                    if len(killed) % 10 == 0:
                        print(f'[fresh-chain] career={career} quest={qid} defeated={len(killed)}', flush=True)
            self.assertEqual(set(killed), targets)
            self.assertEqual(batches, batch_sizes)
            scenes.append(dict(quest=qid, defeated=len(killed), batches=batches))

        fight_scene(2, 0, 1, [24, 1, 12, 1, 1])
        play.submit(2, -1)
        clock.now += 4
        d.poll_replies()
        self.assertIsNotNone(d.return_at)
        clock.now = d.return_at
        self.assertIn(0x3fd, map(op, d.poll_replies()))
        play.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIsNone(play.store.state.travel['instance'])
        silver = play.store.state.wallets['bound_silver']
        play.submit(2)
        self.assertEqual(play.store.state.wallets['bound_silver'], silver+45)
        self.assertEqual(play.store.state.story_opening['quest'], 3)
        after_delivery = play.store.path.read_bytes()
        play.submit(2, -1)
        self.assertEqual(play.store.path.read_bytes(), after_delivery)

        play.submit(3, -1)
        npc = meet(146)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(quest.NPC_TALK_REQ,
            struct.pack('>IQi', 3, npc, 0))))
        play.submit(3)
        self.assertEqual(play.store.state.story_opening['quest'], 4)
        self.assertEqual(play.store.state.wallets['bound_silver'], silver+45+65)
        weapon_id = next(good['id'] for good in REWARDS[3]['goods'] if good['career'] == career)
        weapon = [item for item in play.store.state.items if item.template_id == weapon_id]
        self.assertEqual(len(weapon), 1)
        self.assertEqual(weapon[0].flags, 1)
        after_delivery = play.store.path.read_bytes()
        play.submit(3, -1)
        self.assertEqual(play.store.path.read_bytes(), after_delivery)
        play.submit(4, -1)
        sample.pos = 270300, 329300, 1000, 0
        self.assertIn(0x3fd, map(op, quick.story.poll()))
        water_intro = build_generic_event(0, 10210, 547534)
        load_water = struct.pack('>III', 10041, 0, 0)
        self.assertIn(water_intro, play.send(0xd47, load_water))
        self.assertNotIn(water_intro, play.send(0xd47, load_water))
        self.assertEqual(len(d.rows), 26)
        self.assertEqual(d.context['dead'], [])
        meet(238)
        d.poll_replies()
        self.assertEqual(play.store.state.story_opening['bits'], 1)
        fight_scene(4, 1, 2, [10, 8, 1, 6, 1])
        play.submit(4, -1)
        meet(237)
        d.poll_replies()
        self.assertEqual(play.store.state.story_opening['bits'], 3)
        sample.pos = 287904, 309970, 10802, 1
        self.assertFalse(d.water_poll())
        self.assertEqual(play.store.state.story_opening['bits'], 3)
        sample.pos = 287904, 309970, 10802, 0
        self.assertTrue(d.water_poll())
        self.assertEqual(play.store.state.story_opening['bits'], 4)
        play.submit(4, -1)
        self.assertIn(0x3fd, map(op, d.water_poll()))
        play.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIsNone(play.store.state.travel['instance'])
        silver = play.store.state.wallets['bound_silver']
        play.submit(4)
        self.assertEqual(play.store.state.wallets['bound_silver'], silver+90)
        self.assertEqual(play.store.state.story_opening['quest'], 17)
        after_delivery = play.store.path.read_bytes()
        play.submit(4, -1)
        self.assertEqual(play.store.path.read_bytes(), after_delivery)
        loaded = PurchaseStore(play.store.path, play.store.actor, play.store.policies).state
        self.assertEqual(loaded.story_opening, play.store.state.story_opening)
        self.assertEqual(loaded.actor_experience, play.store.state.actor_experience)
        _, completed = rows(loaded.story_opening, play.session.role['level'], 100)
        self.assertTrue({31, 32, 1, 2, 3, 4} <= set(completed))
        self.assertNotIn(17, completed)
        print(json.dumps(dict(career=career, segment=[31, 32, 1, 2, 3, 4], next_quest=17,
            combat_level=combat_level, final_level=play.session.role['level'],
            scenes=scenes, casts=casts, player_deaths=player_deaths, revives=revives,
            experience=loaded.actor_experience, isolated_store=True), ensure_ascii=False))
        return play, clock, dict(defeated=sum(scene['defeated'] for scene in scenes),
                                 casts=casts, deaths=player_deaths, revives=revives,
                                 existing_actors=existing_actors)

    def test_tangmen_fresh_role_dialogue_bamboo_battle_and_delivery(self):
        self.play_fresh_chain(4)

    def test_shenwei_fresh_role_dialogue_bamboo_battle_and_delivery(self):
        self.play_fresh_chain(2)


class SchoolCheckpointChainTests(unittest.TestCase):
    """从既有17归档的临时副本接续；不重复fresh前缀。"""

    source_kind = 'reconstructed_checkpoint'

    def checkpoint(self, career):
        import hashlib
        import shutil
        from static import test_story_opening as support

        root = Path(__file__).resolve().parents[1]
        relative, digest = {
            4: ('tmp/story_tangmen_fresh_after_water_chain_20261126/replay_hsu38b3w/prefix_quest17_store',
                'eeefaf91aee187ebf21acec929ee7145cd89b2b82a25f6d2fed7da6298cf68b7'),
            2: ('tmp/story_shenwei_fresh_task4_20261128/session_runs/task4-resume-20261128-r14/checkpoints/cold_read_verified/fixture',
                'de82d95dd4ed580e3cc650de50a8a013dee03e5e672ea4d14003542ca7c2f2a2'),
        }[career]
        source = root / relative
        original = source / 'role_inventory_281475032260658.mall.json'
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), digest)
        self.addCleanup(lambda: self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), digest))
        play = self.flow = support.OpeningTests()
        self.addCleanup(play.doCleanups)
        play.setUp()
        play.session.close()
        shutil.copytree(source, play.fixture.root, dirs_exist_ok=True)
        shutil.copyfile(root / 'offline_world_mob_rules.json', play.fixture.root / 'offline_world_mob_rules.json')
        play.use_expanded_dungeon_rules()
        self.addCleanup(lambda: play.session.close())
        play.role = next(role for role in play.session.roles.roles if role['actor_id'] == 281475032260658)
        self.assertEqual((play.role['career'], play.role['level']), (career, 1))
        play.fixture.select(play.session, play.role)
        play.send(0xd47, struct.pack('>III', 10001, 0, 0))
        play.store = play.session.active[2].store
        self.assertTrue(play.store.path.is_relative_to(play.fixture.root))
        self.assertEqual((play.store.state.story_opening['quest'], play.store.state.story_opening['bits']), (17, 0))
        self.assertEqual(play.store.state.actor_experience['current'], 170)
        self.scenes, self.completed = [], []
        self.casts = self.player_deaths = self.revives = 0
        self.bind_runtime()
        print(json.dumps(dict(career=career, source=relative, source_kind='checkpoint', quest=17, bits=0)), flush=True)

    def bind_runtime(self):
        from npc_terrain import TerrainBridge
        from static.world_mobs.test_world_mob_runtime import Clock, Terrain

        self.clock, self.sample = Clock(), Terrain()
        self.terrain = TerrainBridge(clock=self.clock)

        def acknowledge(message):
            if message['type'] == 'npc_height_query':
                query = message['payload']
                points = [dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                          for point in query['points']]
                self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

        self.terrain.bind(acknowledge)
        self.flow.enterContext(patch.object(self.terrain, 'player_sample', side_effect=self.sample.player_sample))
        session = self.flow.session
        session.dungeon.terrain = session.npcs.terrain = session.world_mobs.terrain = self.terrain
        session.dungeon.clock = session.npcs.clock = session.world_mobs.clock = session.travel.clock = self.clock
        session.fashion_summons.clock = self.clock

    def meet(self, slot, functions=()):
        from npc_protocol import build_npc_talk_response

        session = self.flow.session
        world = session.npcs
        world.terrain = session.dungeon.terrain = self.terrain
        world.clock = session.dungeon.clock = session.travel.clock = self.clock
        point = world.points[str(slot)]
        self.sample.pos = point['x'], point['y'], 1000, point['layer']
        world.poll_replies()
        self.clock.now = max(self.clock.now, world.retry_at)
        world.poll_replies()
        if world.pending:
            world.poll_replies()
        self.assertIn(point['actor'], world.visible, (slot, world.pending, world.retry_at))
        self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1),
                      self.flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        return point['actor']

    def reject(self, qid):
        saved = self.flow.store.path.read_bytes()
        self.flow.submit(qid, -1)
        self.assertEqual(self.flow.store.path.read_bytes(), saved)

    def commit(self, qid, following):
        from gm_online_level import xp_thresholds
        from native_purchase_store import PurchaseStore
        from story_opening import REWARDS

        play, career = self.flow, self.flow.role['career']
        reward = REWARDS.get(qid)
        previous = copy.deepcopy(play.store.state)
        play.submit(qid)
        self.assertEqual((play.store.state.story_opening['quest'], play.store.state.story_opening['bits']),
                         (following, 0))
        self.assertEqual(play.store.state.wallets['bound_silver'],
                         previous.wallets['bound_silver'] + (reward['silver'] if reward else 0))
        thresholds = xp_thresholds()
        def earned(value):
            return value['current'] + sum(thresholds[career, level] for level in range(1, value['level']))
        self.assertEqual(earned(play.store.state.actor_experience) - earned(previous.actor_experience),
                         reward['experience'] if reward else 0)
        if reward:
            for good in reward['goods']:
                if good['career'] not in (None, career) or good['kind'] == 'skill':
                    continue
                old = [item for item in previous.items if item.template_id == good['id']]
                new = [item for item in play.store.state.items if item.template_id == good['id']]
                count = len if good['kind'] == 'equip' else lambda items: sum(item.count for item in items)
                self.assertEqual(count(new) - count(old), good['count'])
                self.assertTrue(all(item.flags & 1 for item in new))
        self.completed.append(qid)
        self.reject(qid)
        self.assertEqual(PurchaseStore(play.store.path, play.store.actor, play.store.policies).state,
                         play.store.state)
        print(json.dumps(dict(career=career, completed=qid, next_quest=following, bits=0,
            level=play.session.role['level'], experience=play.store.state.actor_experience), ensure_ascii=False), flush=True)

    def fight_scene(self, qid, initial_bits, final_bits, batch_sizes):
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from native_dungeon_units import position
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import request

        play, clock, sample, terrain = self.flow, self.clock, self.sample, self.terrain
        career = play.role['career']
        d, skills = play.session.dungeon, play.session.active[0]
        basic = (ROOTS | DIRECT_ONLY)[career]
        casts = player_deaths = revives = 0
        scenes = self.scenes
        killed, batches, tickets = list(d.context['dead']), [], set()
        targets = {actor_id(d.instance, row['boss_id']) for row in d.rows}
        query = d.jiuhua_wave.wave.ground_query
        if query is not None:
            tickets.add(query[0])
            batches.append(len(terrain.waiting[query[0]][1]['points']))

        def record(packets):
            nonlocal player_deaths
            for packet in packets:
                if op(packet) == 0x533:
                    actor = int.from_bytes(packet[16:24], 'big')
                    if actor == play.role['actor_id']:
                        player_deaths += 1
                        self.assertEqual(play.store.state.powers[0][0], 0)
                        continue
                    self.assertIn(actor, targets)
                    self.assertNotIn(actor, killed)
                    self.assertEqual(d.dungeon_units[actor]['hp'][0], 0)
                    killed.append(actor)
            self.assertEqual(set(d.context['dead']), set(killed))
            self.assertEqual(len(d.context['dead']), len(killed))
            complete = len(killed) == len(targets)
            self.assertEqual((play.store.state.story_opening['quest'],
                              play.store.state.story_opening['bits']),
                             (qid, final_bits if complete else initial_bits))
            self.assertEqual(d.context['phase'], 'complete' if complete else 'active')

        def poll():
            nonlocal revives
            before_hp = play.store.state.powers[0][0]
            packets = play.session.poll_replies()
            record(packets)
            query = d.jiuhua_wave.wave.ground_query
            if query is not None and query[0] not in tickets:
                tickets.add(query[0])
                batches.append(len(terrain.waiting[query[0]][1]['points']))
                record(d.poll_replies())
            if before_hp > 0 and play.store.state.powers[0][0] == 0:
                self.assertIsNotNone(d.dead_at)
            if 0x53d in map(op, packets):
                revives += 1
                self.assertEqual(before_hp, 0)
                self.assertEqual(play.store.state.powers[0][0], play.store.state.powers[0][1])
                self.assertIsNone(d.dead_at)
            return packets

        with patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock):
            for index, row in enumerate(d.rows):
                actor = actor_id(d.instance, row['boss_id'])
                if actor in killed:
                    self.assertEqual(d.context['hp'][str(actor)][0], 0)
                    continue
                point = row['position']
                sample.pos = point['x']-40, point['y'], 1000, point['layer']
                clock.now += 4
                poll()
                if d.boss is None and any(node['visible'] for node in d.dungeon_units.values()):
                    self.assertTrue(all(node['hp'][0] == 0 for node in d.dungeon_units.values()))
                    clock.now = max(node['story_dead_until'] for node in d.dungeon_units.values()
                                    if node['visible'])
                    poll()
                self.assertEqual(d.index, index)
                self.assertIn(actor, d.dungeon_units, (career, qid, index, play.fixture.events[-5:]))
                boss = d.dungeon_units[actor]
                self.assertEqual(boss['row']['boss_id'], row['boss_id'])
                for hit in range(360):
                    physical, _ = position(boss, clock())
                    sample.pos = round(physical[0])-40, round(physical[1]), round(physical[2]), physical[3]
                    casts += 1
                    record(play.session.handle_request(0x172,
                        request(basic, casts, actor, actor=play.role['actor_id'])))
                    for _ in range(14):
                        clock.now += .1
                        physical, _ = position(boss, clock())
                        sample.pos = round(physical[0])-40, round(physical[1]), round(physical[2]), physical[3]
                        poll()
                    if boss['hp'][0] == 0:
                        break
                self.assertEqual(boss['hp'][0], 0,
                    (career, qid, index, basic, skills.entry_skills.last_result, play.fixture.events[-5:]))
                self.assertIn(actor, killed)
                if len(killed) % 10 == 0:
                    print(f'[checkpoint-chain] career={career} quest={qid} defeated={len(killed)}', flush=True)
        self.assertEqual(set(killed), targets)
        self.assertEqual(batches, batch_sizes)
        scenes.append(dict(quest=qid, defeated=len(killed), batches=batches))

        self.casts += casts
        self.player_deaths += player_deaths
        self.revives += revives
        print(json.dumps(dict(career=career, source_kind=self.source_kind, quest=qid, bits=final_bits,
            defeated=len(targets), casts=casts, player_deaths=player_deaths, revives=revives)), flush=True)

    def continue_public(self):
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import request

        flow, clock, position, terrain = self.flow, self.clock, self.sample, self.terrain
        session, store, career = flow.session, flow.store, flow.role['career']
        dungeon, story = session.dungeon, session.calendar.force_quick.story
        reject, commit, meet = self.reject, self.commit, self.meet

        def sample(x, y, layer=0):
            position.pos = x, y, 1000, layer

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
            packets = dungeon.poll_replies()
            self.assertIsNotNone(dungeon.return_at)
            clock.now = max(clock.now, dungeon.return_at)
            packets += dungeon.poll_replies()
            self.assertIn(0x3fd, map(op, packets))
            load(10001)
            self.assertIsNone(store.state.travel['instance'])

        def fight(count, prior, finished, batches):
            self.assertEqual(len(dungeon.rows), count)
            self.fight_scene(store.state.story_opening['quest'], prior, finished, batches)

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
                        current = mobs.state['mobs'].get(actor)
                        entry = mobs.entries[mob['point_id']]
                        if (current is None or actor not in mobs.visible
                                or entry['actor'] != actor or entry['generation'] != mob['generation']):
                            break
                        public_casts += 1
                        session.handle_request(0x172, request((ROOTS | DIRECT_ONLY)[career], 30000 + public_casts,
                                                             actor, actor=flow.role['actor_id']))
                        record_public_deaths()
                        for _ in range(14):
                            clock.now += .1
                            mobs.accepted(skills.poll_replies())
                            record_public_deaths()
                            mobs.poll_replies()
                            record_public_deaths()
                        if token in public_deaths or public_counts[template] >= required:
                            break
                    self.assertTrue(token in public_deaths or public_counts[template] >= required,
                        dict(career=career, point=mob['point_id'], selected_actor=actor,
                             selected_generation=mob['generation'], selected_hp=mob['hp'],
                             current=mobs.state['mobs'].get(actor), entry=mobs.entries[mob['point_id']],
                             visible=actor in mobs.visible, counts=public_counts,
                             task_bits=store.state.story_opening['bits'],
                             death_record=token in mobs.state['deaths'],
                             last_result=skills.entry_skills.last_result))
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
        following = SCHOOLS[career]['quest']
        commit(10, following)
        self.assertEqual([entry['defeated'] for entry in self.scenes], [9, 37])
        print(json.dumps(dict(career=career, source_kind=self.source_kind, public_deaths=len(public_deaths),
            public_casts=public_casts, dungeon_casts=self.casts, player_deaths=self.player_deaths,
            revives=self.revives, quest=following, bits=0)), flush=True)
        return dict(public_kills=len(public_deaths), public_casts=public_casts)

    def continue_school(self):
        from native_purchase_store import PurchaseStore
        from static.test_career_session_integration import op
        from story_opening import SCHOOL_TARGETS

        play, career = self.flow, self.flow.role['career']
        school = SCHOOLS[career]
        story = play.session.calendar.force_quick.story
        if play.session.npcs.map_id == 10001:
            self.assertIn(0x3fd, map(op, story.poll()))
            pending = play.store.state.travel['pending']
            self.assertEqual(pending['teleport_id'], school['transfer'])
            play.send(0xd47, struct.pack('>III', school['destination']['map_id'], 0, 0))
        self.assertEqual(play.session.npcs.map_id, school['destination']['map_id'])
        stop = {4: 27026, 2: 1811}[career]
        while play.store.state.story_opening['quest'] != stop:
            stage = play.store.state.story_opening['quest']
            targets = SCHOOL_TARGETS[stage]
            if targets:
                self.reject(stage)
            for target in targets:
                kind = target['kind']
                if kind == 'QRT_NPC_TALK':
                    actor = self.meet(target['instance'])
                    self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(quest.NPC_TALK_REQ,
                        struct.pack('>IQi', stage, actor, target['index']))))
                elif kind == 'QRT_ENTER_AREA':
                    z = sum(target.get('height_bounds', (1000, 1000))) // 2
                    self.sample.pos = target['x'], target['y'], z, target['layer']
                    self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
                elif kind == 'QRT_WAIT':
                    play.meditate(stage)
                elif kind == 'QRT_COMPLETE_EVENT':
                    with patch.object(play, 'meet', side_effect=self.meet):
                        play.play_school_tour(stage, target['target'])
                    self.bind_runtime()
                    story = play.session.calendar.force_quick.story
                else:
                    self.fail((stage, target))
            path = SCHOOL_PATHS[career]
            self.commit(stage, path[path.index(stage) + 1])
        saved = copy.deepcopy(play.store.state)
        play.session.close()
        play.session = play.fixture.session = play.fixture.fresh()
        play.fixture.login(play.session)
        play.fixture.select(play.session, play.role)
        play.store = play.session.active[2].store
        play.send(0xd47, struct.pack('>III', school['destination']['map_id'], 0, 0))
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'world_experience'):
            self.assertEqual(getattr(play.store.state, name), getattr(saved, name))
        self.assertEqual(PurchaseStore(play.store.path, play.store.actor, play.store.policies).state, play.store.state)
        self.assertEqual((play.store.state.story_opening['quest'], play.store.state.story_opening['bits']), (stop, 0))
        print(json.dumps(dict(career=career, source_kind='checkpoint', completed=self.completed,
            quest=stop, bits=0, level=play.session.role['level'], cold_session=True)), flush=True)

    def test_tangmen_checkpoint17_through_school_tour(self):
        self.checkpoint(4)
        self.continue_public()
        self.continue_school()

    def test_shenwei_checkpoint17_through_school_tour(self):
        self.checkpoint(2)
        self.continue_public()
        self.continue_school()


class SchoolStageContinuationTests(unittest.TestCase):
    """按上轮原奖励与实测阅历重建检查点，不回放已验公共前缀。"""

    source_kind = 'reconstructed_checkpoint'

    reject = SchoolCheckpointChainTests.reject
    commit = SchoolCheckpointChainTests.commit

    def checkpoint(self, career, *, start=None):
        import time
        import actor_experience_state
        from native_purchase_store import Offer
        from static import test_story_opening as support
        from static.test_story_school_taibai_zhenwu import SchoolTerrain
        from static.world_mobs.test_world_mob_runtime import Clock
        from story_opening import PAID, REWARDS
        from story_skill_rewards import grant

        play = self.flow = support.OpeningTests()
        play.setUp()
        self.addCleanup(play.doCleanups)
        self.addCleanup(lambda: play.session.close())
        play.use_expanded_dungeon_rules()
        (play.fixture.root / 'offline_world_mob_rules.json').write_bytes(
            (Path(__file__).resolve().parents[1] / 'offline_world_mob_rules.json').read_bytes())
        play.start(career)
        if start is None:
            start = {4: 27026, 2: 1811}[career]
        experience, world_experience = {
            (4, 27026): (93, 128), (2, 1811): (78, 128),
            (4, 27056): (418, 128), (2, 1909): (599, 364),
            (4, 27061): (868, 458), (2, 1911): (729, 364),
            (4, 27080): (1558, 1028), (2, 1941): (1334, 814),
            (4, 27101): (1708, 1028), (2, 1918): (1459, 814),
            (4, 27065): (1768, 1028), (2, 19401): (2044, 1294),
            (4, 27071): (1918, 1028), (2, 1920): (2119, 1294),
            (4, 27090): (2068, 1028), (2, 1870): (2329, 1294),
            (4, 27127): (2838, 1658), (2, 1864): (2899, 1654),
            (4, 27141): (643, 2258), (2, 1872): (1639, 3174),
            (4, 27155): (848, 2258),
        }[career, start]
        prior = SCHOOL_PATHS[career][:SCHOOL_PATHS[career].index(start)]
        state = copy.deepcopy(play.store.state)
        state.story_opening.update(quest=start, bits=0, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in prior if qid in PAID])
        total = 0
        for qid in prior:
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            total += reward['experience']
            state.wallets['bound_silver'] += reward['silver']
            grant(state, qid, career, 1)
            for good in reward['goods']:
                if good['career'] not in (None, career) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                play.store._offer(offer)
                play.store._deliver(state, offer, 1)
        # 只重建已验任务奖励与原野怪阅历，不生成击杀或胜利回调。
        actor_experience_state.credit(state, play.role, total + world_experience)
        level = 3 if (career, start) in ((4, 27141), (2, 1872), (4, 27155)) else 2
        self.assertEqual(state.actor_experience, dict(level=level, current=experience, extra=0, extra_ratio=0))
        play.session.experience.commit(state, 'story', state.story_opening['receipt'][-1])
        checkpoint_hp = {(4, 27071): (401, 457), (4, 27090): (401, 457),
                         (4, 27127): (401, 457), (2, 1870): (181, 491),
                         (2, 1864): (181, 491), (4, 27141): (503, 598),
                         (2, 1872): (237, 644), (4, 27155): (503, 598)}
        if (career, start) in checkpoint_hp:
            # 保留上批自然战斗结束的玩家血量；仅检查点重建时恢复。
            hp = checkpoint_hp[career, start]
            self.assertEqual(play.store.state.powers[0][1], hp[1])
            state = copy.deepcopy(play.store.state)
            state.powers[0] = hp
            play.store._commit(state)
            play.session.active[2]._restore()
        school = SCHOOLS[career]
        play.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(school['destination']['map_id'])
        self.assertEqual(play.session.role['level'], level)
        self.assertTrue(play.store.path.is_relative_to(play.fixture.root))
        self.completed = []
        self.casts = self.player_deaths = self.revives = self.public_kills = 0
        self.public_deaths = set()
        self.scene_kills = []
        self.clock, self.terrain = Clock(), SchoolTerrain()
        self.clock.now = time.monotonic()
        self.bind_runtime()
        print(json.dumps(dict(career=career, source_kind='reconstructed_checkpoint', quest=start,
            bits=0, experience=play.store.state.actor_experience,
            silver=play.store.state.wallets['bound_silver'])), flush=True)

    def bind_runtime(self):
        session = self.flow.session
        for owner in (session.npcs, session.world_mobs, session.dungeon):
            owner.terrain = self.terrain
        for owner in (session.npcs, session.world_mobs, session.dungeon, session.travel,
                      session.active[0], session.active[0].entry_skills, session.fashion_summons):
            owner.clock = self.clock

    def load(self, map_id):
        packets = self.flow.send(0xd47, struct.pack('>III', map_id, 0, 0))
        self.assertEqual(self.flow.session.npcs.map_id, map_id)
        self.assertTrue(self.flow.session.scene_ready)
        return packets

    def meet(self, slot, functions=()):
        from npc_protocol import build_npc_talk_response
        world = self.flow.session.npcs
        point = world.points[str(slot)]
        z = self.terrain.pos[2]
        self.terrain.pos = point['x'], point['y'], z, point['layer']
        for _ in range(6):
            self.clock.now = max(self.clock.now, world.retry_at)
            self.terrain.complete()
            world.poll_replies()
            if point['actor'] in world.visible:
                break
        self.assertIn(point['actor'], world.visible, (slot, world.pending, world.retry_at))
        self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1),
                      self.flow.send(0xcdc, struct.pack('>Q', point['actor'])))
        return point['actor']

    def poll(self):
        from static.test_career_session_integration import op
        packets = []
        for _ in range(2):
            self.terrain.complete()
            packets.extend(self.flow.session.poll_replies())
        actor = self.flow.role['actor_id']
        self.player_deaths += sum(op(p) == 0x533 and int.from_bytes(p[16:24], 'big') == actor for p in packets)
        self.revives += sum(op(p) == 0x53d for p in packets)
        mobs = self.flow.session.world_mobs
        if mobs.map_id in (10329, 10005, 10004):
            for actor, node in mobs.state['mobs'].items():
                if not node['alive']:
                    self.assertEqual(node['hp'][0], 0)
                    token = f"{mobs.scene}:{actor}:{node['generation']}"
                    self.assertIn(token, mobs.state['deaths'])
                    self.public_deaths.add(token)
            self.public_kills = len(self.public_deaths)
        return packets

    def plain_until(self, stop):
        from static.test_career_session_integration import op
        from story_opening import SCHOOL_TARGETS
        play = self.flow
        while play.store.state.story_opening['quest'] != stop:
            stage = play.store.state.story_opening['quest']
            story = play.session.calendar.force_quick.story
            transfer = {27036: 16231, 27031: 16232, 1805: 16117, 1808: 5008,
                        1920: 1004, 1928: 16241, 27155: 16231}.get(stage)
            if transfer is not None:
                self.assertIn(0x3fd, map(op, story.poll()))
                pending = play.store.state.travel['pending']
                self.assertEqual(pending['teleport_id'], transfer)
                self.load(pending['target']['map_id'])
            targets = SCHOOL_TARGETS[stage]
            if targets:
                self.reject(stage)
            for target in targets:
                if target['kind'] == 'QRT_NPC_TALK':
                    actor = self.meet(target['instance'])
                    self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(quest.NPC_TALK_REQ,
                        struct.pack('>IQi', stage, actor, target['index']))))
                elif target['kind'] == 'QRT_ENTER_AREA':
                    z = sum(target.get('height_bounds', (1000, 1000))) // 2
                    self.terrain.pos = target['x'], target['y'], z, target['layer']
                    self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
                elif target['kind'] in ('QRT_KILL_MONSTER', 'QRT_KILL_MONSTER_ASSOCIATION'):
                    self.fight_world(stage, target)
                else:
                    self.fail((stage, target))
            path = SCHOOL_PATHS[play.role['career']]
            self.commit(stage, path[path.index(stage) + 1])

    def fight_world(self, stage, objective):
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import active_story_groups, school_counts, SCHOOL_TARGETS
        play, mobs = self.flow, self.flow.session.world_mobs
        local = SCHOOL_TARGETS[stage].index(objective)
        if school_counts(stage, play.store.state.story_opening['bits'])[local] == objective['second']:
            return
        active = active_story_groups(play.store.state.story_opening, mobs.map_id)
        points = [point for point in mobs.points.values()
                  if point['point_id'] in active and point['template_id'] == objective['target']]
        self.assertGreaterEqual(len(points), objective['second'])
        for point in points:
            if school_counts(stage, play.store.state.story_opening['bits'])[local] == objective['second']:
                break
            self.clock.now += 3
            self.terrain.pos = point['x'] - 40, point['y'], 1000, point['layer']
            self.poll()
            node = mobs.entries[str(point['point_id'])]
            if not node['alive']:
                continue
            self.assertIn(node['actor'], mobs.visible)
            x, y, z, layer = mobs.state['mobs'][node['actor']]['physical_position']
            self.terrain.pos = x - 40, y, z, layer
            event_start = len(play.fixture.events)
            accepted = rejected = 0
            clocks = []
            for _ in range(360):
                self.casts += 1
                play.session.handle_request(0x172, request((ROOTS | DIRECT_ONLY)[play.role['career']], self.casts,
                    node['actor'], actor=play.role['actor_id']))
                result = play.session.active[0].entry_skills.last_result
                if result.get('flow') == self.casts and result.get('accepted'):
                    accepted += 1
                else:
                    rejected += 1
                clocks.append((self.clock(), mobs.clock(), play.session.active[0].entry_skills.clock(),
                               play.session.fashion_summons.clock()))
                for _ in range(14):
                    self.clock.now += .1
                    self.poll()
                if not node['alive']:
                    break
            if node['alive']:
                entry = play.session.active[0].entry_skills
                events = [dict(event=args[0], **data) for args, data in play.fixture.events[event_start:]
                          if args and args[0] in ('world_mob_hit', 'career_world_entry_phase_committed',
                              'career_entry_rejected', 'entry_sequence_cancelled', 'world_mob_hit_rejected')]
                hits = [event for event in events if event['event'] == 'world_mob_hit'
                        and str(event['point']) == str(point['point_id'])]
                reasons = {}
                for event in events:
                    if event.get('reason'):
                        reason = event['reason']
                        reasons[reason] = reasons.get(reason, 0) + 1
                current = mobs.state['mobs'].get(node['actor'])
                print(json.dumps(dict(failed_world_target=point, quest=stage,
                    bits=play.store.state.story_opening['bits'], selected=node,
                    current=current, current_entry=mobs.entries[str(point['point_id'])],
                    visible=node['actor'] in mobs.visible, powers=play.store.state.powers,
                    accepted=accepted, rejected=rejected, damage=sum(hit['damage'] for hit in hits),
                    hit_count=len(hits), reasons=reasons, recent=events[-6:],
                    clock_first=clocks[0], clock_last=clocks[-1],
                    clock_monotone=all(a[0] <= b[0] for a, b in zip(clocks, clocks[1:])),
                    sample=self.terrain.pos, pending=None if entry.pending is None else
                        dict(index=entry.pending['index'], mode=entry.pending['mode'],
                             next_at=entry.pending['next_at'], spell=entry.pending['plan']['spell']),
                    issued=[dict(skill=value['skill'], kind=value['kind'], done=value.get('done'),
                                 generation=value['generation']) for value in entry.issued.values()],
                    last_result=entry.last_result)), flush=True)
            self.assertFalse(node['alive'], (stage, point, play.session.active[0].entry_skills.last_result))
            progress = copy.deepcopy(play.store.state.story_opening)
            mobs.accepted([])
            self.assertEqual(play.store.state.story_opening, progress)
            play.session.world_experience.settle()
        self.assertEqual(school_counts(stage, play.store.state.story_opening['bits'])[local], objective['second'])

    def enter_battle(self, slot, function, map_id, physical_z):
        from static.test_career_session_integration import op
        actor = self.meet(slot, (function,))
        self.assertIn(0x3fd, map(op, self.flow.send(0x151a, struct.pack('>QiI', actor, function, 0))))
        self.assertEqual(self.flow.store.state.travel['pending']['target']['map_id'], map_id)
        self.battle_z = physical_z
        self.terrain.pos = (*self.terrain.pos[:2], physical_z, self.terrain.pos[3])
        self.load(map_id)
        return self.flow.session.dungeon.school_event

    def listen(self, event):
        play, d = self.flow, self.flow.session.dungeon
        step = event.step
        packets = []
        for _ in range(512):
            self.terrain.complete()
            play.session.npcs.poll_replies()
            packets.extend(d.poll_replies())
            if event.step != step:
                self.assertEqual(event.step, step + 1)
                return packets
            self.clock.now = max(self.clock.now + 1, event.next_line)
        self.fail(('dialogue', event.spec.quest, step, event.next_line, play.session.npcs.visible))

    def fight_rows(self, event, start, stop, *, teaching=False, expected_step=None):
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from native_dungeon_units import position, target
        from static.world_mobs.test_world_mob_runtime import request
        play, d = self.flow, self.flow.session.dungeon
        for index in range(start, stop):
            row = d.rows[index]
            actor = actor_id(d.instance, row['boss_id'])
            if actor in d.context['dead']:
                self.assertEqual(d.context['hp'][str(actor)][0], 0)
                continue
            point = row['position']
            self.terrain.pos = point['x'] - 40, point['y'], self.battle_z, point['layer']
            self.clock.now += 4
            self.poll()
            boss = target(d, actor)
            self.assertIsNotNone(boss, (index, d.index, event.step, d.pending_height))
            if teaching and event.step == event.combat_steps[index]:
                self.assertEqual(event.step % 2, 0)
                before = play.store.state.powers[4][0]
                self.casts += 1
                play.session.handle_request(0x172, request(15400001, self.casts, actor,
                    actor=play.role['actor_id']))
                self.assertEqual(play.store.state.powers[4][0], before - 500,
                                 play.session.active[0].entry_skills.last_result)
                for _ in range(85):
                    self.clock.now += .1
                    self.poll()
                self.assertGreaterEqual(event.step, event.combat_steps[index] + 1)
            for _ in range(0 if boss['hp'][0] == 0 else 360):
                physical, _ = position(boss, self.clock())
                self.terrain.pos = round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3]
                self.casts += 1
                play.session.handle_request(0x172, request((ROOTS | DIRECT_ONLY)[play.role['career']],
                    self.casts, actor, actor=play.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    physical, _ = position(boss, self.clock())
                    self.terrain.pos = round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3]
                    self.poll()
                if boss['hp'][0] == 0:
                    break
            self.assertEqual(boss['hp'][0], 0, (index, event.step, play.session.active[0].entry_skills.last_result))
            self.assertIn(actor, d.context['dead'])
            if expected_step is not None:
                self.assertEqual(event.step, expected_step)
                continue
            span = next((span for span in event.batch_spans if span[1] <= index < span[2]), None)
            if span is not None:
                play.assert_school_batch_step(event, index)
            else:
                if teaching:
                    self.assertGreaterEqual(event.step, event.combat_steps[index] + 2)
                else:
                    self.assertEqual(event.step, event.combat_steps[index] + 1)
        print(json.dumps(dict(career=play.role['career'], quest=event.spec.quest, bits=event.step,
            defeated=len(d.context['dead']), casts=self.casts, deaths=self.player_deaths, revives=self.revives)), flush=True)

    def finish_battle(self, event):
        from static.test_career_session_integration import op
        play, d = self.flow, self.flow.session.dungeon
        self.assertEqual(event.step, event.spec.done)
        self.assertEqual(d.context['phase'], 'complete')
        self.assertEqual(set(d.context['dead']), {actor_id(d.instance, row['boss_id']) for row in d.rows})
        self.scene_kills.append(len(d.context['dead']))
        self.reject(event.spec.quest)
        packets = d.poll_replies()
        self.assertIn(0x3fd, map(op, packets))
        self.load(event.spec.world)
        self.assertIsNone(play.store.state.travel['instance'])
        path = SCHOOL_PATHS[play.role['career']]
        self.commit(event.spec.quest, path[path.index(event.spec.quest) + 1])

    def assert_cold_stop(self, stop):
        from native_purchase_store import PurchaseStore
        play = self.flow
        saved = copy.deepcopy(play.store.state)
        play.session.close()
        play.session = play.fixture.session = play.fixture.fresh()
        play.fixture.login(play.session)
        play.fixture.select(play.session, play.role)
        play.store = play.session.active[2].store
        self.load(saved.travel['location']['map_id'])
        self.bind_runtime()
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'world_experience'):
            self.assertEqual(getattr(play.store.state, name), getattr(saved, name))
        self.assertEqual(PurchaseStore(play.store.path, play.store.actor, play.store.policies).state, play.store.state)
        inventory = play.session.active[1]
        self.assertEqual(inventory.bag.items, {(item.container, item.position): item for item in saved.items})
        self.assertEqual(inventory.equipment, tuple(saved.equipped))
        for power, value in saved.powers.items():
            self.assertEqual(inventory.bag.effect_handler.powers[power], value)
        self.assertEqual((play.store.state.story_opening['quest'], play.store.state.story_opening['bits']), (stop, 0))
        self.assertEqual(self.player_deaths, self.revives)
        print(json.dumps(dict(career=play.role['career'], source_kind=self.source_kind,
            completed=self.completed, quest=stop, bits=0, public_kills=self.public_kills,
            scene_kills=self.scene_kills, casts=self.casts, deaths=self.player_deaths, revives=self.revives,
            level=play.session.role['level'], experience=play.store.state.actor_experience,
            silver=play.store.state.wallets['bound_silver'], powers=play.store.state.powers,
            cold_session=True)), flush=True)

    def test_tangmen_checkpoint27026_through_puppet_trial_and_report(self):
        self.checkpoint(4)
        self.plain_until(27035)
        event = self.enter_battle(8, 1011600600, 12300, 48604)
        self.terrain.pos = (*self.terrain.pos[:2], 48604, 0)
        self.meet(4)
        self.listen(event)
        self.meet(4)
        self.listen(event)
        self.fight_rows(event, 0, 8)
        self.terrain.pos = (*self.terrain.pos[:2], 48604, 0)
        self.meet(5)
        self.listen(event)
        self.fight_rows(event, 8, 13)
        self.terrain.pos = (*self.terrain.pos[:2], 48604, 0)
        self.meet(5)
        self.listen(event)
        self.finish_battle(event)
        self.plain_until(27040)
        self.assertTrue(self.flow.store.state.story_opening['tangmen_reported'])
        self.plain_until(27056)
        self.assert_cold_stop(27056)

    def test_shenwei_checkpoint1811_through_tiandao_camp_and_report(self):
        from static.test_career_session_integration import op
        self.checkpoint(2)
        self.plain_until(1808)
        play = self.flow
        story = play.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(play.store.state.travel['pending']['teleport_id'], 5008)
        self.load(10004)
        event = self.enter_battle(8, 1010200300, 10051, 1000)
        self.listen(event)
        self.fight_rows(event, 0, 6)
        self.listen(event)
        self.terrain.pos = (196491, 285792, 1000, 1)
        play.session.dungeon.poll_replies()
        self.assertFalse(event.next_line)
        self.terrain.pos = (196491, 285792, 1000, 0)
        self.listen(event)
        self.fight_rows(event, 6, 13)
        self.listen(event)
        self.fight_rows(event, 13, 17)
        self.listen(event)
        self.fight_rows(event, 17, 18)
        self.meet(21)
        self.listen(event)
        self.finish_battle(event)
        self.plain_until(1909)
        self.assertEqual(self.public_kills, 21)
        self.assert_cold_stop(1909)

    def test_tangmen_checkpoint27056_completes_puppet_parent27055(self):
        from story_opening import school_counts
        self.checkpoint(4, start=27056)
        self.reject(27055)
        self.plain_until(27058)
        self.assertEqual(school_counts(27058, self.flow.store.state.story_opening['bits']), [0, 0, 0])
        self.plain_until(27059)
        self.assertGreaterEqual(self.public_kills, 24)
        self.reject(27055)
        self.plain_until(27055)
        self.assertTrue(self.flow.store.state.story_opening['tangmen_27055_reported'])
        self.plain_until(27061)
        self.assert_cold_stop(27061)

    def test_shenwei_checkpoint1909_completes_diqiao_teaching_and_capture(self):
        import entity_protocol as wire
        from static.test_career_session_integration import op
        self.checkpoint(2, start=1909)
        event = self.enter_battle(75, 1010200600, 10300, 1000)
        play, d = self.flow, self.flow.session.dungeon
        self.reject(1909)
        for _ in range(80):
            step = event.step
            if step == event.spec.done:
                break
            self.assertNotEqual(step, 18, '教学星河倒卷未完整命中，不能跳过重入条件')
            if event.combat_step() in event.combat_steps:
                if event.wave.single_corpse():
                    self.clock.now += 4
                    self.poll()
                event.wave.select_live()
                index = d.index if event.wave.active(step) is not None else event.combat_steps.index(event.combat_step())
                self.fight_rows(event, index, index + 1, teaching=2 <= step < 18)
                continue
            if step == 59:
                self.poll()
                self.assertEqual(len(event.entities), 2)
                actor, (obj, _) = next((actor, pair) for actor, pair in event.entities.items()
                    if pair[0].instance == 40002)
                self.terrain.pos = (*obj.position, 0)
                body = struct.pack('>iQQ', 1, actor, play.role['actor_id'])
                self.assertIn(0x15f, map(op, play.send(wire.ACTIVATE_REQ, body)))
                self.clock.now += 2
                self.poll()
                self.assertEqual(event.step, 63)
                continue
            if step in event.areas:
                x, y, _ = event.areas[step]
            else:
                slot = {1: '330', 19: '330', 35: '131', 55: '707', 60: '709', 63: '710'}[step]
                point = play.session.npcs.points[slot]
                x, y = point['x'], point['y']
            self.terrain.pos = (x, y, 1000, 0)
            self.listen(event)
        self.assertEqual(event.step, 66)
        self.assertTrue(event.reported_capture)
        self.finish_battle(event)
        self.assertEqual(self.scene_kills, [42])
        self.assert_cold_stop(1911)

    def test_tangmen_checkpoint27061_completes_pursuit_parent27060(self):
        self.checkpoint(4, start=27061)
        self.assertEqual(self.flow.session.profile['level'], 2)
        self.reject(27060)
        self.plain_until(27066)
        self.assertGreaterEqual(self.public_kills, 33)
        self.reject(27060)
        self.plain_until(27060)
        self.assertTrue(self.flow.store.state.story_opening['tangmen_27060_reported'])
        self.plain_until(27080)
        powers = copy.deepcopy(self.flow.store.state.powers)
        attributes = copy.deepcopy((self.flow.session.profile['primary'], self.flow.session.profile['fight']))
        self.assert_cold_stop(27080)
        self.assertEqual(self.flow.store.state.powers, powers)
        self.assertEqual((self.flow.session.profile['primary'], self.flow.session.profile['fight']), attributes)
        print(json.dumps(dict(career=4, powers=self.flow.store.state.powers, cold_attributes=True)), flush=True)

    def test_shenwei_checkpoint1911_completes_baihu_parent1915(self):
        self.checkpoint(2, start=1911)
        self.assertEqual(self.flow.session.profile['level'], 2)
        self.plain_until(1835)
        self.reject(1915)
        self.plain_until(1915)
        self.assertGreaterEqual(self.public_kills, 21)
        self.plain_until(1941)
        self.assertIn(1103200, self.flow.store.state.story_opening['skill_grants']['1915']['skills'])
        powers = copy.deepcopy(self.flow.store.state.powers)
        attributes = copy.deepcopy((self.flow.session.profile['primary'], self.flow.session.profile['fight']))
        self.assert_cold_stop(1941)
        self.assertEqual(self.flow.store.state.powers, powers)
        self.assertEqual((self.flow.session.profile['primary'], self.flow.session.profile['fight']), attributes)
        print(json.dumps(dict(career=2, powers=self.flow.store.state.powers, cold_attributes=True)), flush=True)

    def test_tangmen_checkpoint27080_completes_puppet_xp_lesson_and_duel(self):
        from static.world_mobs.test_world_mob_runtime import request
        from story_tangmen import AFTERMATH, DUEL, PUPPET_XP, TRAINING_DONE, TRAINING_START

        self.checkpoint(4, start=27080)
        play = self.flow
        self.reject(27080)
        event = self.enter_battle(28, 1011602800, 12303, 51158)
        d, entry = play.session.dungeon, play.session.active[0].entry_skills
        self.terrain.pos = (47747, 82256, 51158, 1)
        d.poll_replies()
        self.assertEqual(event.step, 0)
        self.terrain.pos = (47747, 82256, 51158, 0)
        self.listen(event)
        self.terrain.pos = (48130, 81000, 51158, 0)
        self.assertIn(play.session.active[0].learn_packet, self.listen(event))
        self.assertEqual(event.step, TRAINING_START)
        self.poll()
        self.assertTrue(event.wave_ready)
        self.assertEqual({node['row']['boss_id'] for node in d.dungeon_units.values()}, set(range(368, 380)))
        for _ in range(40):
            if event.step == TRAINING_DONE:
                break
            first = next(node for node in d.dungeon_units.values() if node['hp'][0] > 0)
            x, y, z, layer = first['physical']
            self.terrain.pos = (x - 40, y, z, layer)
            self.clock.now += 21
            self.poll()
            before = event.step
            self.casts += 1
            play.session.handle_request(0x172, request(PUPPET_XP, self.casts, 0, actor=play.role['actor_id']))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            for _ in range(150):
                self.clock.now += .1
                self.poll()
                if not entry.pending:
                    break
            self.assertFalse(entry.pending, '万点繁星原技能段未结束')
            self.assertGreater(event.step, before)
        self.assertEqual(event.step, TRAINING_DONE)
        self.assertEqual(len(d.context['dead']), 12)
        print(json.dumps(dict(career=4, quest=27080, bits=event.step, teaching_casts=self.casts,
            defeated=len(d.context['dead']))), flush=True)
        self.terrain.pos = (48130, 81000, 51158, 0)
        self.listen(event)
        self.assertEqual(event.step, DUEL)
        self.fight_rows(event, 12, 13, expected_step=AFTERMATH)
        self.terrain.pos = (48130, 81000, 51158, 0)
        self.assertIn(event.cue(5215), self.listen(event))
        self.finish_battle(event)
        self.assertEqual(self.completed, [27080])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(27101)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)
        print(json.dumps(dict(career=4, powers=play.store.state.powers, cold_attributes=True)), flush=True)

    def test_shenwei_checkpoint1941_completes_flying_blade_ambush(self):
        from static.test_career_session_integration import op

        self.checkpoint(2, start=1941)
        play = self.flow
        self.plain_until(1917)
        self.reject(1917)
        event = self.enter_battle(150, 1010203100, 10301, 11927)
        self.assertEqual(len(play.session.dungeon.rows), 15)
        self.listen(event)
        self.fight_rows(event, 0, 15)
        self.terrain.pos = (175115, 203616, 11927, 0)
        self.listen(event)
        self.assertEqual(event.step, 17)
        self.terrain.pos = (175115, 203616, 11927, 1)
        play.session.dungeon.poll_replies()
        self.assertEqual(event.step, 17)
        self.assertFalse(event.next_line)
        self.terrain.pos = (175115, 203616, 11927, 0)
        for step in range(17, 24):
            self.assertEqual(event.step, step)
            packets = self.listen(event)
            if step == 21:
                self.assertEqual(sum(op(packet) == 0x533 for packet in packets), 11)
        self.finish_battle(event)
        self.assertEqual(self.completed, [1941, 1916, 1917])
        self.assertIn(2101001, play.store.state.story_opening['skill_grants']['1917']['skills'])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(1918)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)
        print(json.dumps(dict(career=2, powers=play.store.state.powers, cold_attributes=True)), flush=True)

    def test_tangmen_checkpoint27101_completes_pursuit_parent27100(self):
        from static.test_career_session_integration import op

        self.checkpoint(4, start=27101)
        play = self.flow
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        assets = copy.deepcopy((play.store.state.items, play.store.state.equipped,
                               play.store.state.story_opening['skill_grants']))
        self.reject(27100)
        self.plain_until(27102)
        story = play.session.calendar.force_quick.story
        before = copy.deepcopy(play.store.state.story_opening)
        self.terrain.pos = (59354, 84592, 47243, 1)
        story.poll()
        self.assertEqual(play.store.state.story_opening, before)
        self.reject(27102)
        self.reject(27100)
        self.terrain.pos = (59354, 84592, 47243, 0)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.commit(27102, 27103)
        self.reject(27100)
        self.plain_until(27100)
        self.assertTrue(play.store.state.story_opening['tangmen_27100_reported'])
        self.plain_until(27065)
        self.assertEqual(self.completed, [27101, 27102, 27103, 27100])
        self.assertEqual((play.store.state.items, play.store.state.equipped,
                          play.store.state.story_opening['skill_grants']), assets)
        self.assertEqual(play.store.state.powers, powers)
        self.assert_cold_stop(27065)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)
        print(json.dumps(dict(career=4, powers=play.store.state.powers, cold_attributes=True)), flush=True)

    def test_shenwei_checkpoint1918_completes_fox_map_battle1919(self):
        from story_opening import active_story_groups, school_counts, SCHOOL_TARGETS

        self.checkpoint(2, start=1918)
        play, mobs = self.flow, self.flow.session.world_mobs
        self.plain_until(1919)
        self.reject(1919)
        self.assertEqual(school_counts(1919, play.store.state.story_opening['bits']), [0, 0])
        self.assertIn(843, active_story_groups(play.store.state.story_opening, mobs.map_id))
        self.poll()
        for target in SCHOOL_TARGETS[1919]:
            self.fight_world(1919, target)
        self.assertFalse(mobs.entries['843']['alive'])
        self.assertEqual(mobs.points['843']['template_id'], 20102028)
        self.assertEqual(school_counts(1919, play.store.state.story_opening['bits']), [1, 12])
        self.assertEqual(self.public_kills, 13)
        self.assertFalse(active_story_groups(play.store.state.story_opening, mobs.map_id))
        self.commit(1919, 19401)
        self.assertEqual(self.completed, [1918, 1919])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(19401)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)
        print(json.dumps(dict(career=2, powers=play.store.state.powers, cold_attributes=True)), flush=True)

    def test_tangmen_checkpoint27065_clears_wangyou_valley(self):
        from static.test_career_session_integration import op

        self.checkpoint(4, start=27065)
        play = self.flow
        story = play.session.calendar.force_quick.story
        self.reject(27065)
        before = copy.deepcopy(play.store.state.story_opening)
        self.terrain.pos = (70601, 72892, 36835, 1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        self.assertEqual(play.store.state.story_opening, before)
        self.terrain.pos = (71527, 72892, 36835, 0)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        self.terrain.pos = (71526, 72892, 36835, 0)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(play.store.state.travel['pending']['target']['map_id'], 12304)
        self.battle_z = 36835
        self.load(12304)
        d = play.session.dungeon
        event = d.school_event
        self.assertEqual([row['boss_id'] for row in d.rows], [41, 39, 38, 33, 34, 35, 36, 37, 85])
        self.meet(30)
        self.listen(event)
        self.fight_rows(event, 0, 8)
        self.fight_rows(event, 8, 9)
        self.terrain.pos = (72624, 71779, 36835, 0)
        self.listen(event)
        self.terrain.pos = (68256, 80000, 36835, 0)
        self.assertIn(event.cue(2038), self.listen(event))
        self.finish_battle(event)
        self.assertEqual(self.scene_kills, [9])
        self.assertEqual(self.completed, [27065])
        self.assertIn(1103200, play.store.state.story_opening['skill_grants']['27065']['skills'])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(27071)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)
        print(json.dumps(dict(career=4, powers=play.store.state.powers, cold_attributes=True)), flush=True)

    def test_shenwei_checkpoint19401_completes_borrowed_horse_parent1940(self):
        import math
        from native_career_speed_owner import decode
        from static.test_career_session_integration import op

        self.checkpoint(2, start=19401)
        play = self.flow
        powers = copy.deepcopy(play.store.state.powers)
        assets = copy.deepcopy((play.store.state.items, play.store.state.equipped,
                               play.store.state.story_opening['skill_grants']))
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.reject(1940)
        self.plain_until(19402)
        event = self.enter_battle(687, 1010206000, 10305, 11900)
        d = play.session.dungeon
        self.reject(19402)
        self.assertEqual((len(event.route), len(event.pursuit)), (14, 20))
        actor = self.meet(771, (1010206400,))
        play.send(0x151a, struct.pack('>QiI', actor, 1010206400, 0))
        self.assertEqual(event.step, 1)
        self.terrain.pos = (159291, 208586, 11900, 0)
        ride_started = self.clock.now
        for index, point in enumerate(event.route):
            self.assertEqual(event.step, index + 1)
            packets = self.poll()
            cast = next(packet for packet in packets if op(packet) == 0x15f)
            self.assertIn(bytes([59]) + struct.pack('>i', point[5]), cast)
            rider_speed = next(packet for packet in packets if op(packet) == 0xda3
                and packet[22] == 11 and int.from_bytes(packet[12:20], 'big') == play.role['actor_id'])
            self.assertEqual(decode(rider_speed)['walk'], point[4])
            previous = self.terrain.pos
            self.clock.now += math.dist(previous[:3], point[:3]) / point[4]
            self.terrain.pos = (*point[:3], point[3] + 1)
            self.poll()
            self.assertEqual(event.step, index + 1)
            self.reject(19402)
            self.terrain.pos = tuple(point[:4])
            d.poll_replies()
            self.assertEqual(event.step, index + 2)
            self.assertEqual((play.store.state.items, play.store.state.equipped,
                              play.store.state.story_opening['skill_grants']), assets)
        self.assertEqual(event.step, 15)
        self.reject(1940)
        self.listen(event)
        self.assertEqual(event.step, 16)
        self.assertFalse(event.riding)
        self.assertIsNone(event.loan_page)
        self.assertIsNone(event.buff)
        actor = self.meet(749, (1010201401,))
        play.send(0x151a, struct.pack('>QiI', actor, 1010201401, 0))
        self.assertEqual(event.step, event.spec.done)
        self.assertEqual(d.context['phase'], 'complete')
        self.assertIn(0x3fd, map(op, d.poll_replies()))
        self.load(10004)
        self.commit(19402, 1940)
        self.plain_until(1920)
        self.assertEqual(self.completed, [19401, 19402, 1940])
        self.assertEqual((play.store.state.items, play.store.state.equipped,
                          play.store.state.story_opening['skill_grants']), assets)
        self.assertEqual(play.store.state.powers, powers)
        print(json.dumps(dict(career=2, ride_points=14, pursuit_actors=20,
            simulated_seconds=self.clock.now - ride_started)), flush=True)
        self.assert_cold_stop(1920)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)
        print(json.dumps(dict(career=2, powers=play.store.state.powers, cold_attributes=True)), flush=True)


    def test_tangmen_checkpoint27071_completes_warning_and_three_reports(self):
        from static.test_career_session_integration import op

        self.checkpoint(4, start=27071)
        play = self.flow
        self.reject(27071)
        story = play.session.calendar.force_quick.story
        before = copy.deepcopy(play.store.state.story_opening)
        self.terrain.pos = (51864, 84565, 51173, 1)
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.assertEqual(play.store.state.story_opening, before)
        self.terrain.pos = (51864, 84565, 51173, 0)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.commit(27071, 27072)
        self.plain_until(27090)
        self.assertEqual(self.completed, [27071, 27072, 27070, 27076, 27077, 27078, 27075, 27086, 27085])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(27090)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)

    def test_shenwei_checkpoint1920_completes_camp_reports_and_jiangfeng_capture(self):
        from static.test_career_session_integration import op

        self.checkpoint(2, start=1920)
        play = self.flow
        self.plain_until(1921)
        self.reject(1921)
        self.meet(401)
        story = play.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(play.store.state.travel['pending']['target']['map_id'], 10303)
        self.battle_z = 17886
        self.terrain.pos = (147401, 283123, self.battle_z, 0)
        self.load(10303)
        event = play.session.dungeon.school_event
        for step in range(4):
            self.assertEqual(event.step, step)
            self.listen(event)
        self.assertEqual(len(play.session.dungeon.rows), 1)
        self.fight_rows(event, 0, 1)
        self.listen(event)
        self.listen(event)
        self.finish_battle(event)
        self.assertEqual(self.completed, [1920, 19421, 19422, 1942, 1921])
        self.assertEqual(self.scene_kills, [1])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(1870)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)


    def test_tangmen_checkpoint27090_flies_cliff_and_clears_qinglong_groups(self):
        from native_buff_protocol import build_buff_add
        from static.test_career_session_integration import op
        from story_opening import SCHOOL_TARGETS

        self.checkpoint(4, start=27090)
        play = self.flow
        story = play.session.calendar.force_quick.story
        self.reject(27090)
        guide = self.meet(24, (1011602700,))
        packets = play.send(0x151a, struct.pack('>QiI', guide, 1011602700, 0))
        self.assertNotIn(0x3fd, map(op, packets))
        self.assertIn('cliff_at', play.store.state.story_opening)
        records = play.session.active[0].entry_skills.state['buffs'][str(play.store.actor)]
        for buff, group in ((15004, 11023), (11029, 11017)):
            record = records[str(buff)]
            self.assertEqual(record['group'], group)
            self.assertIn(build_buff_add(play.store.actor, buff, guide, record['serial'], 10000), packets)
        before = copy.deepcopy(play.store.state.story_opening)
        self.terrain.pos = (41417, 20510, 49271, 1)
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.assertEqual(play.store.state.story_opening, before)
        self.terrain.pos = (41417, 20510, 49271, 0)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.commit(27090, 27095)
        self.assertNotIn('cliff_at', play.store.state.story_opening)
        guide = self.meet(403, (1011610500,))
        self.assertIn(0x3fd, map(op, play.send(0x151a, struct.pack('>QiI', guide, 1011610500, 0))))
        self.assertEqual(play.store.state.travel['pending']['teleport_id'], 1040)
        self.load(10005)
        self.plain_until(27127)
        self.assertEqual(self.completed, [27090, 27095, 27120])
        self.assertGreaterEqual(self.public_kills, sum(t['second'] for t in SCHOOL_TARGETS[27120]))
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(27127)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)

    def test_shenwei_checkpoint1870_completes_trial_and_yangjia_sentries(self):
        from static.test_career_session_integration import op

        self.checkpoint(2, start=1870)
        play = self.flow
        self.plain_until(1871)
        event = self.enter_battle(191, 1010201500, 10302, 17000)
        d, world = play.session.dungeon, play.session.npcs
        master = world.points['391']
        self.terrain.pos = (master['x'], master['y'], 17000, 0)
        for step in range(7):
            self.assertEqual(event.step, step)
            self.listen(event)
        self.reject(1871)
        self.assertIn(0x3fd, map(op, d.poll_replies()))
        self.load(10004)
        self.commit(1871, 1880)
        self.plain_until(1864)
        self.assertEqual(self.completed, [1870, 1871, 1880, 1922, 1923, 1924])
        self.assertGreaterEqual(self.public_kills, 24)
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(1864)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)


    def test_tangmen_checkpoint27127_defeats_leader_and_completes_suixing_hall(self):
        self.checkpoint(4, start=27127)
        play = self.flow
        self.reject(27125)
        self.plain_until(27135)
        event = self.enter_battle(21, 1011603302, 12305, 55826)
        d = play.session.dungeon
        self.assertEqual([(row['template_id'], row['max_hp']) for row in d.rows], [(20116906, 283)])
        self.reject(27135)
        self.terrain.pos = (23440, 28408, 55826, 0)
        self.listen(event)
        self.assertEqual(event.step, 1)
        self.terrain.pos = (27936, 24840, 50071, 0)
        self.listen(event)
        self.fight_rows(event, 0, 1)
        self.terrain.pos = (27936, 24840, 50071, 0)
        self.listen(event)
        self.finish_battle(event)
        self.assertEqual(self.completed, [27127, 27125, 27130, 27135])
        self.assertEqual(self.public_kills, 1)
        self.assertEqual(self.scene_kills, [1])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(27141)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)

    def test_shenwei_checkpoint1864_clears_yangjia_grain_leader_and_watchtowers(self):
        self.checkpoint(2, start=1864)
        play = self.flow
        self.reject(1925)
        self.plain_until(1872)
        self.assertEqual(self.completed, [1864, 1865, 1925, 1830, 1926])
        self.assertGreaterEqual(self.public_kills, 40)
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(1872)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)


    def test_tangmen_checkpoint27141_returns_to_school_and_completes_judgment(self):
        from native_buff_protocol import build_buff_add
        from static.test_career_session_integration import op

        self.checkpoint(4, start=27141)
        play = self.flow
        self.reject(27140)
        self.plain_until(27143)
        guide = self.meet(21, (1011603300,))
        packets = play.send(0x151a, struct.pack('>QiI', guide, 1011603300, 0))
        self.assertNotIn(0x3fd, map(op, packets))
        self.assertIn('suixing_return_at', play.store.state.story_opening)
        records = play.session.active[0].entry_skills.state['buffs'][str(play.store.actor)]
        for buff, group, duration in ((15007, 11023, 10000), (11029, 11017, 20000)):
            record = records[str(buff)]
            self.assertEqual(record['group'], group)
            self.assertIn(build_buff_add(play.store.actor, buff, guide, record['serial'], duration), packets)
        story = play.session.calendar.force_quick.story
        before = copy.deepcopy(play.store.state.story_opening)
        self.terrain.pos = (48260, 81046, 51171, 1)
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.assertEqual(play.store.state.story_opening, before)
        self.terrain.pos = (48260, 81046, 51171, 0)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.commit(27143, 27144)
        guide = self.meet(403, (1011610500,))
        self.assertIn(0x3fd, map(op, play.send(0x151a, struct.pack('>QiI', guide, 1011610500, 0))))
        self.load(10005)
        self.plain_until(27145)
        self.assertNotIn('suixing_return_at', play.store.state.story_opening)
        event = self.enter_battle(25, 1011603400, 12306, 51158)
        self.terrain.pos = (47338, 80618, 51158, 0)
        self.listen(event)
        self.assertEqual(event.step, 1)
        self.assertTrue(event.movie_sent)
        self.reject(27145)
        # 按既有片尾离开请求结算，不推定片长或调用胜利回调。
        returned = play.send(0x4e2f, struct.pack('>i', 0))
        self.assertIn(event.cue(459), returned)
        self.assertIn(0x3fd, map(op, returned))
        self.assertEqual(event.step, event.spec.done)
        self.load(10005)
        self.commit(27145, 27150)
        self.plain_until(27155)
        self.assertEqual(self.completed, [27141, 27142, 27143, 27144, 27140, 27145, 27150])
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(27155)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)

    def test_shenwei_checkpoint1872_wins_yangjia_assault_and_hands_over_hangzhou(self):
        from identity_fishing_waters import catalog
        from static.test_career_session_integration import op

        self.checkpoint(2, start=1872)
        play = self.flow
        self.reject(1927)
        event = self.enter_battle(20, 1010201700, 10304, 17000)
        d = play.session.dungeon
        self.assertEqual(len(d.rows), 20)
        self.listen(event)
        self.fight_rows(event, 0, 7)
        self.listen(event)
        self.fight_rows(event, 7, 8)
        self.listen(event)
        self.fight_rows(event, 8, 9)
        self.listen(event)
        self.fight_rows(event, 9, 15)
        self.listen(event)
        self.fight_rows(event, 15, 20)
        self.listen(event)
        self.finish_battle(event)
        self.plain_until(1929)
        self.assertTrue(any(item.template_id == 1000572 and item.flags & 1 for item in play.store.state.items))
        guide = self.meet(404, (8000500,))
        self.assertIn(0x3fd, map(op, play.send(0x151a, struct.pack('>QiI', guide, 8000501, 0))))
        self.assertEqual(play.store.state.travel['pending']['teleport_id'], 1031)
        self.load(10010)
        area, = catalog().regions(10010, 80122)
        story = play.session.calendar.force_quick.story
        self.reject(1929)
        before = copy.deepcopy(play.store.state.story_opening)
        self.terrain.pos = (area['x'], area['y'], area['z'], 1)
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.assertEqual(play.store.state.story_opening, before)
        self.terrain.pos = (area['x'], area['y'], area['z'], 0)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.commit(1929, 5414)
        self.assertEqual(self.completed, [1872, 1873, 1927, 1928, 1929])
        self.assertEqual(self.scene_kills, [20])
        self.assertEqual(play.session.npcs.map_id, 10010)
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(5414)
        self.assertEqual(play.session.npcs.map_id, 10010)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)


    def test_tangmen_checkpoint27155_receives_departure_assets_and_hands_over_hangzhou(self):
        from identity_fishing_waters import catalog
        from static.test_career_session_integration import op

        self.checkpoint(4, start=27155)
        play = self.flow
        self.plain_until(27160)
        self.assertTrue(any(item.template_id == 1000572 and item.flags & 1 for item in play.store.state.items))
        guide = self.meet(26, (8002700,))
        self.assertIn(0x3fd, map(op, play.send(0x151a, struct.pack('>QiI', guide, 8002701, 0))))
        self.assertEqual(play.store.state.travel['pending']['teleport_id'], 1031)
        self.load(10010)
        area, = catalog().regions(10010, 80122)
        story = play.session.calendar.force_quick.story
        self.reject(27160)
        before = copy.deepcopy(play.store.state.story_opening)
        self.terrain.pos = (area['x'], area['y'], area['z'], 1)
        self.assertNotIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.assertEqual(play.store.state.story_opening, before)
        self.terrain.pos = (area['x'], area['y'], area['z'], 0)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        self.commit(27160, 5414)
        self.assertEqual(self.completed, [27155, 27160])
        self.assertEqual(play.session.npcs.map_id, 10010)
        self.assertEqual(play.store.state.story_opening['route'], 4)
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        self.assert_cold_stop(5414)
        self.assertEqual(play.session.npcs.map_id, 10010)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)



class SchoolContinuousFreshChainTests(unittest.TestCase):
    """新角色离线重建集成；10200后沿用生产计时返回，原成功转换仍未知。"""

    source_kind = 'fresh_continuous_offline_reconstruction'
    reject = SchoolStageContinuationTests.reject
    commit = SchoolStageContinuationTests.commit
    bind_runtime = SchoolStageContinuationTests.bind_runtime
    load = SchoolStageContinuationTests.load
    meet = SchoolStageContinuationTests.meet
    plain_until = SchoolStageContinuationTests.plain_until
    fight_world = SchoolStageContinuationTests.fight_world
    enter_battle = SchoolStageContinuationTests.enter_battle
    listen = SchoolStageContinuationTests.listen
    fight_rows = SchoolStageContinuationTests.fight_rows
    finish_battle = SchoolStageContinuationTests.finish_battle

    def checkpoint(self, career, *, start=None):
        # 这里只核对实走段入口并清空段内统计，绝不重建或恢复角色状态。
        expected = {4: 27026, 2: 1811}[career] if start is None else start
        play = self.flow
        self.assertIs(play.session, self.initial_session)
        self.assertIs(play.store, self.initial_store)
        self.assertEqual((play.role['actor_id'], play.role['career'], play.store.path), self.identity)
        self.assertEqual((play.store.state.story_opening['quest'], play.store.state.story_opening['bits']),
                         (expected, 0))
        self.assertIsNone(play.store.state.travel['pending'])
        self.assertIsNone(play.store.state.travel['instance'])
        self.completed, self.scene_kills, self.public_deaths = [], [], set()
        mobs = play.session.world_mobs
        self.prior_public_deaths = {f"{mobs.scene}:{actor}:{node['generation']}"
                                   for actor, node in mobs.state['mobs'].items() if not node['alive']}
        self.public_kills = 0
        print(json.dumps(dict(career=career, source_kind=self.source_kind,
            actual_segment_start=expected, powers=play.store.state.powers,
            experience=play.store.state.actor_experience)), flush=True)

    def poll(self):
        packets = SchoolStageContinuationTests.poll(self)
        self.public_kills = len(self.public_deaths - self.prior_public_deaths)
        return packets

    def assert_cold_stop(self, stop):
        from native_purchase_store import PurchaseStore
        play = self.flow
        self.assertIs(play.session, self.initial_session)
        self.assertIs(play.store, self.initial_store)
        self.assertEqual((play.role['actor_id'], play.role['career'], play.store.path), self.identity)
        self.assertEqual((play.store.state.story_opening['quest'], play.store.state.story_opening['bits']),
                         (stop, 0))
        self.assertEqual(PurchaseStore(play.store.path, play.store.actor, play.store.policies).state,
                         play.store.state)
        self.assertEqual(self.player_deaths, self.revives)
        self.all_completed.extend(self.completed)
        self.all_scene_kills.extend(self.scene_kills)
        self.all_public_kills += self.public_kills
        print(json.dumps(dict(career=play.role['career'], source_kind=self.source_kind,
            segment_complete=self.completed, quest=stop, bits=0, casts=self.casts,
            scene_kills=self.scene_kills, public_kills=self.public_kills,
            deaths=self.player_deaths, revives=self.revives,
            experience=play.store.state.actor_experience, powers=play.store.state.powers,
            cold_store=True, same_session=True)), flush=True)

    def enter_school(self):
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import SCHOOL_TARGETS
        from story_places import TOURS

        play, career = self.flow, self.flow.role['career']
        school = SCHOOLS[career]
        story = play.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(play.store.state.travel['pending']['teleport_id'], school['transfer'])
        self.load(school['destination']['map_id'])
        stop = {4: 27026, 2: 1811}[career]
        while play.store.state.story_opening['quest'] != stop:
            stage = play.store.state.story_opening['quest']
            for target in SCHOOL_TARGETS[stage]:
                kind = target['kind']
                if kind == 'QRT_NPC_TALK':
                    actor = self.meet(target['instance'])
                    self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(quest.NPC_TALK_REQ,
                        struct.pack('>IQi', stage, actor, target['index']))))
                elif kind == 'QRT_ENTER_AREA':
                    self.terrain.pos = (target['x'], target['y'], 1000, target['layer'])
                    self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
                elif kind == 'QRT_WAIT':
                    self.reject(stage)
                    self.casts += 1
                    play.session.handle_request(0x172, request(2104001, self.casts, 0,
                        actor=play.role['actor_id']))
                    self.assertTrue(play.session.active[0].entry_skills.last_result['accepted'])
                    self.assertNotIn(quest.EVENT_NOTIFY, map(op, story.poll()))
                    self.clock.now += target['target'] - .001
                    self.assertNotIn(quest.EVENT_NOTIFY, map(op, story.poll()))
                    self.clock.now += .0011
                    self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
                    self.casts += 1
                    play.session.handle_request(0x172, request(2104001, self.casts, 0,
                        actor=play.role['actor_id']))
                    self.assertTrue(play.session.active[0].entry_skills.last_result['accepted'])
                elif kind == 'QRT_COMPLETE_EVENT':
                    mid, tour = next((mid, tour) for mid, tour in TOURS.items()
                                     if tour.event == target['target'])
                    slot, root, leaf = {4: (64, 1011605800, 1011605802),
                                        2: (22, 1010201900, 1010201902)}[career]
                    actor = self.meet(slot, (root,))
                    self.assertIn(0x3fd, map(op, play.send(0x151a,
                        struct.pack('>QiI', actor, leaf, 0))))
                    self.load(mid)
                    dungeon = play.session.dungeon
                    started = dungeon.reference_run_started
                    self.clock.now = started + tour.duration - .001
                    self.assertNotIn(0x3fd, map(op, dungeon.poll_replies()))
                    self.reject(stage)
                    self.clock.now = started + tour.duration
                    packets = dungeon.poll_replies()
                    self.assertIn(0x3fd, map(op, packets))
                    self.assertEqual(play.store.state.story_opening['bits'], 1)
                    self.load(tour.world)
                else:
                    self.fail((stage, target))
            path = SCHOOL_PATHS[career]
            self.commit(stage, path[path.index(stage) + 1])
        self.all_completed.extend(self.completed)

    def play_continuous_fresh(self, career):
        import hashlib
        import time
        from native_purchase_store import PurchaseStore
        from static.test_story_school_taibai_zhenwu import SchoolTerrain

        started = time.perf_counter()
        source_names = ('story_dialogue.py', 'story_dungeon.py', 'story_opening.py',
                        'story_jiuhua_wave.py', 'story_school_step_wave.py',
                        'story_tangmen.py', 'story_shenwei.py')
        root = Path(__file__).resolve().parents[1]
        sources = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in source_names}
        play, prefix_clock, prefix = SchoolFreshChainTests.play_fresh_chain(self, career, world_rules=True)
        self.flow = play
        self.initial_session, self.initial_store = play.session, play.store
        self.identity = play.role['actor_id'], career, play.store.path
        public = SchoolCheckpointChainTests()
        public.source_kind = self.source_kind
        public.flow = play
        public.scenes, public.completed = [], []
        public.casts = public.player_deaths = public.revives = 0
        public.bind_runtime()
        public.clock.now = prefix_clock.now
        public_counts = public.continue_public()
        self.clock, self.terrain = public.clock, SchoolTerrain()
        self.bind_runtime()
        self.casts = prefix['casts'] + public.casts + public_counts['public_casts']
        self.player_deaths = prefix['deaths'] + public.player_deaths
        self.revives = prefix['revives'] + public.revives
        self.all_completed = [31, 32, 1, 2, 3, 4, *public.completed]
        self.all_scene_kills = [prefix['defeated'], *[scene['defeated'] for scene in public.scenes]]
        self.all_public_kills = public_counts['public_kills']
        self.completed = []
        self.enter_school()
        routes = {
            4: ('27026_through_puppet_trial_and_report', '27056_completes_puppet_parent27055',
                '27061_completes_pursuit_parent27060', '27080_completes_puppet_xp_lesson_and_duel',
                '27101_completes_pursuit_parent27100', '27065_clears_wangyou_valley',
                '27071_completes_warning_and_three_reports', '27090_flies_cliff_and_clears_qinglong_groups',
                '27127_defeats_leader_and_completes_suixing_hall',
                '27141_returns_to_school_and_completes_judgment',
                '27155_receives_departure_assets_and_hands_over_hangzhou'),
            2: ('1811_through_tiandao_camp_and_report', '1909_completes_diqiao_teaching_and_capture',
                '1911_completes_baihu_parent1915', '1941_completes_flying_blade_ambush',
                '1918_completes_fox_map_battle1919', '19401_completes_borrowed_horse_parent1940',
                '1920_completes_camp_reports_and_jiangfeng_capture',
                '1870_completes_trial_and_yangjia_sentries',
                '1864_clears_yangjia_grain_leader_and_watchtowers',
                '1872_wins_yangjia_assault_and_hands_over_hangzhou'),
        }[career]
        school_name = {4: 'tangmen', 2: 'shenwei'}[career]
        for route in routes:
            method = getattr(SchoolStageContinuationTests, f'test_{school_name}_checkpoint{route}')
            method(self)
        self.assertIs(play.session, self.initial_session)
        self.assertIs(play.store, self.initial_store)
        self.assertEqual((play.role['actor_id'], career, play.store.path), self.identity)
        self.assertEqual(play.session.npcs.map_id, 10010)
        path = SCHOOL_PATHS[career]
        self.assertEqual(self.all_completed, list(path[:path.index(5414)]))
        self.assertEqual({role['actor_id'] for role in play.session.roles.roles} - prefix['existing_actors'],
                         {play.role['actor_id']})
        powers = copy.deepcopy(play.store.state.powers)
        attributes = copy.deepcopy((play.session.profile['primary'], play.session.profile['fight']))
        SchoolStageContinuationTests.assert_cold_stop(self, 5414)
        self.assertEqual(play.store.state.powers, powers)
        self.assertEqual((play.session.profile['primary'], play.session.profile['fight']), attributes)
        self.assertEqual(PurchaseStore(play.store.path, play.store.actor, play.store.policies).state,
                         play.store.state)
        print(json.dumps(dict(career=career, source_kind=self.source_kind, quest=5414, bits=0,
            original_authority_unresolved=dict(map_id=10042, logic=10200, strict_stop=[2, 1]),
            actor=play.role['actor_id'], created_roles=1, state_reconstructions=0,
            completed=self.all_completed, defeated=sum(self.all_scene_kills) + self.all_public_kills,
            casts=self.casts, deaths=self.player_deaths, revives=self.revives,
            level=play.session.role['level'], experience=play.store.state.actor_experience,
            silver=play.store.state.wallets['bound_silver'], powers=powers,
            elapsed_seconds=time.perf_counter()-started, loaded_source_sha256=sources,
            current_source_sha256={name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                                   for name in source_names}, cold_store_session=True)), flush=True)

    def test_tangmen_fresh_continuous_role31_through_school_handoff5414(self):
        self.play_continuous_fresh(4)

    def test_shenwei_fresh_continuous_role31_through_school_handoff5414(self):
        self.play_continuous_fresh(2)


class SchoolCouncilResourceTests(unittest.TestCase):
    def test_all_original_qinchuan_routes_keep_level_and_seal_order(self):
        schools = json.loads((Path(__file__).parent/'story_school_openings.json').read_text('utf8'))
        paths = {int(career): school['jiangnan'] for career, school in schools.items() if 'jiangnan' in school}
        careers = {career for career, path in paths.items() if 18028 in path}
        self.assertEqual(careers, {0, 1, 2, 3, 4, 5, 7, 8, 9, 13})
        for career, path in paths.items():
            with self.subTest(career=career):
                if career in careers:
                    start = path.index(18028)
                    self.assertEqual(path[start:start + 4], [18028, 18399, 18355, 18029])
                    self.assertEqual(path.count(18399), 1)
                    self.assertEqual(path.count(18355), 1)
                else:
                    self.assertNotIn(18399, path)
                    self.assertNotIn(18355, path)

    def test_level_and_seal_definitions_preserve_original_metadata(self):
        root = Path(__file__).parent
        source = json.loads((root/'story_council_meditation_sources.json').read_text('utf8'))
        quests = json.loads((root/'story_jiangnan.json').read_text('utf8'))
        originals = {row['quest']: row for row in source['quests']}
        for qid, prerequisite, kind, target in ((18399, 18028, 'QRT_LEVEL_UP', 80),
                                               (18355, 18399, 'QRT_LIFT_LEVEL_SEAL', 6)):
            with self.subTest(quest=qid):
                original = originals[qid]
                frame = ET.fromstring(original['xml'].replace('[XlsProp]', 'XlsProp'))
                row = quests[str(qid)]
                self.assertEqual(row['name'], frame.attrib['szStepName'])
                self.assertEqual((row['chapter'], row['map_id'], row['children']), (603, 10009, []))
                self.assertEqual(row['metadata']['source'], 'static/story_council_meditation_sources.json')
                self.assertEqual(row['metadata']['offset'], original['offset'])
                self.assertEqual(row['metadata']['attributes'], frame.attrib)
                forward = [int(item.attrib['v']) for item in frame.find('dwForwardQuestsIdArray')]
                self.assertEqual(row['metadata']['prerequisites'], forward)
                self.assertEqual(forward, [prerequisite])
                request, = frame.find('request')
                self.assertEqual((request.attrib['enumGoal'], int(request.attrib['dwGoalParam1'])),
                                 (kind, target))
                self.assertEqual(row['targets'], [dict(index=0, kind=kind, target=target,
                                                       second=0, instance=0)])

    def test_sixth_seal_keeps_original_release_date_evidence(self):
        from datetime import datetime, timedelta, timezone

        quests = json.loads((Path(__file__).parent/'story_jiangnan.json').read_text('utf8'))
        seal = quests['18355']['metadata']['level_seal']
        self.assertEqual(seal['offset'], 95545239)
        self.assertEqual(seal['attributes'], dict(iStage='6', szStageName='天香传世',
            iSealLevel='81', bLoginSeal='FALSE', bAutoSealTime='TRUE', iSealSeconds='86400',
            iFixRelieveDate='2015;10;21;10;00'))
        parts = [int(part) for part in seal['attributes']['iFixRelieveDate'].split(';')]
        self.assertEqual(int(datetime(*parts, tzinfo=timezone(timedelta(hours=8))).timestamp()),
                         1445392800)


class SchoolMainHandoffTests(unittest.TestCase):
    def test_school_departures_preserve_original_hangzhou_branches(self):
        from story_opening import PAID, story_path, validate

        expected = {
            2: (1927, 1928, 1929, 5414, 5415, 5412, 5661),
            4: (27145, 27150, 27155, 27160, 5414, 5415, 5413, 5661),
        }
        for career, segment in expected.items():
            with self.subTest(career=career):
                path = SCHOOL_PATHS[career]
                start = path.index(segment[0])
                self.assertEqual(path[start:start + len(segment)], segment)
                progress = dict(quest=5661, route=career, bits=0, since=100,
                    receipt=[f"{'a'*32}.{qid:064x}"
                             for qid in path[:path.index(5661)] if qid in PAID])
                validate(progress)
                self.assertEqual(story_path(5661, career), path)
                _, finished = rows(progress, 100, 100)
                self.assertIn(segment[-2], finished)
                self.assertIn(SCHOOLS[career]['quest'], finished)
                other = 4 if career == 2 else 2
                self.assertNotIn(expected[other][-2], finished)
                self.assertNotIn(SCHOOLS[other]['quest'], finished)

    def assert_original_qinchuan_successor(self, career):
        from actor_experience_state import view
        from gm_online_level import OnlineLevel
        from native_travel_catalog import tables, transfer_location
        from static.test_story_opening import OpeningTests
        from story_opening import EVENT_END, LEVEL_SEAL_RELEASES

        play = OpeningTests()
        play.setUp()
        self.addCleanup(play.doCleanups)
        play.late_story_fixture(18028, career, 5047)
        play.late_story_load(10009)
        OnlineLevel(play.session)(play.session.active[2], play.session.role,
            dict(action='set_level', level=79), 'c'*32)
        quick = play.session.calendar.force_quick
        proposed = copy.deepcopy(play.store.state)
        proposed.story_opening['bits'] = EVENT_END[18028]
        play.store._commit(proposed)
        play.submit(18028)
        # 原qinchuangaoji3帧1786571183：18028→18399→18355→18029。
        self.assertEqual(play.store.state.story_opening['quest'], 18399)
        path = SCHOOL_PATHS[career]
        start = path.index(18028)
        self.assertEqual(path[start:start + 4], (18028, 18399, 18355, 18029))
        play.submit(18029, -1)
        play.session.travel.story_transfer(1031, transfer_location(tables()[1][1031]))
        play.late_story_load(transfer_location(tables()[1][1031])['map_id'])
        quick.story.poll()
        self.assertEqual(play.store.state.story_opening['bits'], 0)
        play.submit(18399, -1)
        OnlineLevel(play.session)(play.session.active[2], play.session.role,
            dict(action='set_level', level=80), 'd'*32)
        self.assertEqual(quick.role['level'], 80)
        clock = SimpleNamespace(now=1445392799)
        quick.clock = lambda: clock.now
        quick.story.poll()
        self.assertEqual(play.store.state.story_opening['bits'], 1)
        before = copy.deepcopy(play.store.state)
        play.submit(18399)
        self.assertEqual(play.store.state.story_opening['quest'], 18355)
        self.assertEqual(play.store.state.wallets['bound_silver'], before.wallets['bound_silver'] + 1000)
        self.assertEqual(play.store.state.wallets['xiuwei'], before.wallets.get('xiuwei', 0) + 992)
        self.assertEqual(view(play.store.state, quick.role), view(before, quick.role))
        self.assertEqual(LEVEL_SEAL_RELEASES[6], 1445392800)
        quick.story.poll()
        self.assertEqual(play.store.state.story_opening['bits'], 0)
        play.submit(18355, -1)
        play.submit(18029, -1)
        clock.now += 1
        quick.story.poll()
        self.assertEqual(play.store.state.story_opening['bits'], 1)
        before = copy.deepcopy(play.store.state)
        play.submit(18355)
        self.assertEqual(play.store.state.story_opening['quest'], 18029)
        self.assertEqual(play.store.state.wallets['bound_silver'], before.wallets['bound_silver'] + 1000)
        self.assertEqual(play.store.state.wallets['xiuwei'], before.wallets.get('xiuwei', 0) + 992)
        self.assertEqual(view(play.store.state, quick.role), view(before, quick.role))
        before = copy.deepcopy(play.store.state)
        play.submit(18399, -1)
        play.submit(18355, -1)
        self.assertEqual(play.store.state, before)

    def test_tangmen_council_keeps_original_level_and_seal_prerequisites(self):
        self.assert_original_qinchuan_successor(4)

    def test_shenwei_council_keeps_original_level_and_seal_prerequisites(self):
        self.assert_original_qinchuan_successor(2)


    def assert_original_meditation_branch(self, career, predecessor, branch_id, successor):
        from math import prod
        from static.test_story_opening import OpeningTests
        from story_opening import PAID, SCHOOL_RADICES

        play = OpeningTests()
        play.setUp()
        self.addCleanup(play.doCleanups)
        play.start(career)
        proposed = copy.deepcopy(play.store.state)
        path = SCHOOL_PATHS[career]
        proposed.story_opening.update(quest=predecessor,
            bits=prod(SCHOOL_RADICES[predecessor]) - 1,
            receipt=[f"{'a'*32}.{qid:064x}"
                     for qid in path[:path.index(predecessor)] if qid in PAID])
        play.store._commit(proposed)
        school = SCHOOLS[career]
        play.session.travel.story_transfer(school['transfer'], school['destination'])
        play.late_story_load(school['destination']['map_id'])
        with patch('native_force_quick.build_snapshot', wraps=quest.build_snapshot) as snapshot:
            play.submit(predecessor)
        self.assertEqual(play.store.state.story_opening['quest'], successor)
        # 原打坐教学表帧1664670667：修行支线与出门主线并行，不能替换主线后继。
        accepted = {row.quest_id for row in snapshot.call_args.kwargs['accepted']}
        self.assertIn(successor, accepted)
        self.assertNotIn(branch_id, snapshot.call_args.kwargs['committed'])
        self.assertIn(branch_id, accepted)

    def test_tangmen_departure_also_accepts_original_meditation_branch(self):
        self.assert_original_meditation_branch(4, 27155, 10741, 27160)

    def test_shenwei_departure_also_accepts_original_meditation_branch(self):
        self.assert_original_meditation_branch(2, 1928, 10743, 1929)


if __name__ == '__main__':
    unittest.main()
