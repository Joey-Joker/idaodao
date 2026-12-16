"""疑云蔽月的错误请求与结构边界，不重复完整任务链回放。"""
import copy
import json
from pathlib import Path
import struct
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from native_world_npcs import WorldNpcs, npc_actor_id
from static import test_story_opening as opening_fixture
from npc_protocol import build_npc_function_response, build_npc_talk_response
from static.test_story_branch_boundaries import main_progress
from static.test_career_session_integration import op
from static.world_mobs.test_world_mob_runtime import Clock, Terrain
import quest_protocol as q
import story_opening as main
from story_places import SCENES
import story_wanxiang_inquiry as inquiry
import story_wanxiang_main as branch


class InquiryBoundaryTests(unittest.TestCase):
    def make_scene(self, step):
        self.clock = Clock()
        progress = main_progress(6, 3476, 2)
        progress['wanxiang'] = dict(quest=17194, since=1760000100, bits=step)
        context = dict(created=1760000100, phase='complete' if step == inquiry.DONE else 'active')
        self.store = NS(state=NS(story_opening=progress,
                                travel=dict(pending=None, instance=context), powers={0: (100, 100)}),
                        wall_clock=self.clock)

        def commit(state):
            main.validate(state.story_opening)
            self.store.state = state

        self.store._commit = Mock(side_effect=commit)
        stage = branch.TASKS[17194]
        points = {str(row['instance_id']): dict(copy.deepcopy(row), actor=npc_actor_id(inquiry.MAP, row['instance_id']),
                                              x=row['position']['x'], y=row['position']['y'])
                  for row in stage['scene_npcs']['npcs']}
        heights = {slot: dict(z_factor=2, physical_z=p['position']['z'], wire_z=round(p['position']['z']/2))
                   for slot, p in points.items()}
        self.world = NS(points=points, visible={p['actor'] for p in points.values()},
                        height_details=heights, heights={slot: h['wire_z'] for slot, h in heights.items()},
                        talking=None)
        self.world.interaction_point = Mock(side_effect=lambda actor:
            next((p for p in points.values() if p['actor'] == actor), None))
        instances = NS(designer_instance=None, designer_logic=None, _leave=Mock(return_value=[]))
        dungeon = NS(store=self.store, clock=self.clock, context=context, instance=55,
                     c=NS(npcs=self.world, instances=instances), mall=NS(actor=1))
        self.event = inquiry.WanxiangInquiry(dungeon, SCENES[inquiry.MAP])
        return self.event

    def request(self, function):
        _, slot, _ = inquiry.ANSWERS[function]
        actor = self.world.points[str(slot)]['actor']
        self.world.talking = actor
        return dict(npc=actor, function_id=function, params=())

    def test_scene_resource_registers_all_menu_and_speaker_slots(self):
        catalog = {}
        branch.add_npcs(catalog)
        manifest, functions = catalog[inquiry.MAP]
        world = WorldNpcs(dict(actor_id=1), Terrain(), lambda *a, **kw: None,
                          manifest=manifest, functions=functions)
        world.scene_ready(inquiry.MAP)
        self.assertEqual(set(world.points), {'4', '5', '6', '7'})
        inquiry.WanxiangInquiry(NS(c=NS(npcs=world)), SCENES[inquiry.MAP])
        for step, slot in ((inquiry.QUESTION, '7'), (inquiry.REQUEST, '6')):
            with self.subTest(step=step):
                world.wanxiang_progress = lambda: dict(quest=17194, bits=step)
                point = world.points[slot]
                actor = point['actor']
                position = point['x'], point['y'], point['position']['z'], point['layer']
                world.terrain.pos = position
                world.visible.add(actor)
                world.height_details[slot] = dict(z_factor=2, physical_z=position[2])
                self.assertIn(build_npc_talk_response(actor, npc_type=1),
                              world._talk_response(actor))
                for axis in range(3):
                    for offset in (-301, -300, -299, 299, 300, 301):
                        shifted = list(position)
                        shifted[axis] += offset
                        world.terrain.pos = tuple(shifted)
                        self.assertEqual(world.interaction_point(actor) is not None, abs(offset) < 300,
                                         (slot, axis, offset))
                world.terrain.pos = (*position[:3], position[3] + 1)
                self.assertIsNone(world.interaction_point(actor))

    def test_scene_points_and_news_tracks_match_original_resources(self):
        folder = Path(__file__).parent / 'wanxiang_61'
        stage = branch.TASKS[17194]
        original = ET.fromstring((folder / 'MonsterPointConfig.xml').read_text('utf8')
                                 .replace('[XlsProp]', 'XlsProp'))
        points = {int(row.attrib['InstanceID']): row.attrib for row in original.findall('./PointCfg/PointCfg')}
        self.assertEqual({row['instance_id'] for row in stage['scene_npcs']['npcs']}, set(points))
        for point in stage['scene_npcs']['npcs']:
            source = points[point['instance_id']]
            self.assertEqual((point['template_id'], *(point['position'][axis] for axis in ('x', 'y', 'z')),
                              point['layer'], point['direction']),
                             tuple(int(source[key]) for key in
                                   ('TypeId', 'PosX', 'PosY', 'PosZ', 'AlignedLayer', 'Direction')))
        original = ET.fromstring((folder / 'SeqPathPoint.xml').read_text('utf8')
                                 .replace('[XlsProp]', 'XlsProp'))
        tracks = {}
        for row in original.findall('./m_vecPoint/m_vecPoint'):
            source = row.attrib
            tracks.setdefault(source['FlockID'], []).append(
                [int(source[key]) for key in ('PosX', 'PosY', 'PosZ', 'AlignedLayer', 'WalkSpeed', 'StayTime')]
                + [source['MoveType'] == 'PATHPOINT_JUMP'])
        self.assertEqual(stage['tracks'], tracks)

    def test_native_static_menu_roots_reach_the_correct_event_leaves(self):
        folder = Path(__file__).parent / 'npc'
        entries = {row['id']: row for row in json.loads((folder / 'npc_function_entries.json').read_text('utf8'))['rows']}
        original = (folder / 'NpcFuncTreeCfgTable.xml').read_text('utf8')
        for template, root, leaf in ((10140400, 1014040000, 1014040005),
                                     (10140402, 1014040200, 1014040204)):
            with self.subTest(template=template):
                self.assertEqual([f for f in entries[template]['functions'] if f], [root])
                nodes = {}
                for block in original.split('<m_NPCFunctionVector ')[1:]:
                    if f'iEntryID="{template}"' not in block.split('>', 1)[0]:
                        continue
                    node = ET.fromstring(('<m_NPCFunctionVector ' + block.split('</m_NPCFunctionVector>', 1)[0]
                                          + '</m_NPCFunctionVector>').replace('[XlsProp]', 'XlsProp'))
                    nodes[int(node.attrib['iId'])] = node
                reachable, remaining = set(), [root]
                while remaining:
                    identity = remaining.pop()
                    if identity in reachable:
                        continue
                    reachable.add(identity)
                    remaining.extend(int(child.attrib['v']) for child in nodes[identity].findall('./child_idx/child_idx')
                                     if int(child.attrib['v']))
                self.assertIn(leaf, reachable)
                self.assertEqual(nodes[leaf].attrib['iFunc_type'], '50')

    def test_scene_done_and_parent_snapshot_do_not_rewrite_primary_terminal(self):
        self.assertEqual(branch.TASKS[17194]['scene_done'], inquiry.DONE)
        self.assertEqual(SCENES[inquiry.MAP].done, inquiry.DONE)
        for step in range(inquiry.DONE + 1):
            with self.subTest(step=step):
                event = self.make_scene(step)
                original = copy.deepcopy(self.store.state.story_opening)
                main.validate(original)
                held, done = main.rows(original, 200, 1760000200)
                accepted = {row.quest_id: row for row in held}
                self.assertEqual(set(accepted), {3494, 17194})
                self.assertEqual(accepted[3494].counters, (1, 1, 1, 1, 0, 0, 0, 0))
                self.assertEqual(accepted[17194].counters, (int(step == inquiry.DONE),) + (0,)*7)
                self.assertIn(3476, done)
                self.assertNotIn(3494, done)
                self.assertNotIn(17194, done)
                event.panel_packets()
                self.assertEqual(self.store.state.story_opening, original)
                forged = dict(original, quest=17194)
                with self.assertRaises(ValueError):
                    main.validate(forged)
        for bad in (-1, inquiry.DONE + 1, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                branch.validate(dict(quest=17194, since=1760000100, bits=bad))

    def test_generic_quest_status_knows_inquiry_accepted_and_committed_ids(self):
        for qid in (17194, 3494, 17195):
            with self.subTest(quest=qid):
                progress = main_progress(6, 3476, 2)
                progress['wanxiang'] = dict(quest=qid, since=1760000100, bits=0)
                status = main.quest_status(progress, 200, 1760000200)
                self.assertEqual((status['accepted'] | status['committed']) - status['known'], frozenset())

    def test_both_leaf_menus_reject_wrong_state_pending_death_and_payload(self):
        for function, (step, _, _) in inquiry.ANSWERS.items():
            for blocked in ('unheard', 'playing', 'params', 'pending', 'dead', 'not_talking', 'point', 'wrong_actor', 'wrong_step'):
                if blocked == 'unheard' and step != inquiry.QUESTION:
                    continue
                with self.subTest(function=function, blocked=blocked):
                    event = self.make_scene(step)
                    event.question_heard = True
                    req = self.request(function)
                    if blocked == 'unheard':
                        event.question_heard = False
                    elif blocked == 'playing':
                        event.next_line = self.clock.now + 5
                    elif blocked == 'params':
                        req['params'] = (1,)
                    elif blocked == 'pending':
                        self.store.state.travel['pending'] = dict(token='in-flight')
                    elif blocked == 'dead':
                        self.store.state.powers[0] = (0, 100)
                    elif blocked == 'not_talking':
                        self.world.talking = None
                    elif blocked == 'wrong_actor':
                        req['npc'] = self.world.points['4']['actor']
                        self.world.talking = req['npc']
                    elif blocked == 'point':
                        self.world.interaction_point.side_effect = None
                        self.world.interaction_point.return_value = None
                    else:
                        self.store.state.story_opening['wanxiang']['bits'] = inquiry.NEWS
                    before = copy.deepcopy(self.store.state)
                    self.assertEqual(event.choose(req), [build_npc_function_response(req['npc'], function, error=-1)])
                    self.assertEqual(self.store.state, before)
                    self.store._commit.assert_not_called()

    def test_each_leaf_menu_advances_only_once_and_only_the_branch(self):
        for function, (step, _, _) in inquiry.ANSWERS.items():
            with self.subTest(function=function):
                event = self.make_scene(step)
                event.question_heard = True
                req = self.request(function)
                primary = {k: v for k, v in self.store.state.story_opening.items() if k != 'wanxiang'}
                self.assertIn(build_npc_function_response(req['npc'], function, error=0), event.choose(req))
                self.assertEqual(event.step, step + 1)
                self.assertEqual(self.store.state.travel['instance']['phase'],
                                 'complete' if step + 1 == inquiry.DONE else 'active')
                self.assertEqual({k: v for k, v in self.store.state.story_opening.items() if k != 'wanxiang'}, primary)
                self.assertEqual(event.choose(req), [build_npc_function_response(req['npc'], function, error=-1)])
                self.store._commit.assert_called_once()

    def test_delayed_question_poll_does_not_skip_unheard_lines(self):
        event = self.make_scene(inquiry.QUESTION)
        req = self.request(1014040005)
        self.assertIn(event.cue(797995), event.poll())
        self.clock.now += 1000
        late = event.poll()
        self.assertIn(event.cue(798108, req['npc']), late)
        self.assertNotIn(event.cue(797765), late)
        self.assertFalse(event.question_heard)
        self.assertEqual(event.choose(req), [build_npc_function_response(req['npc'], req['function_id'], error=-1)])
        self.assertEqual(event.poll(), [])
        self.clock.now += 4.99
        self.assertEqual(event.poll(), [])
        self.clock.now += .02
        self.assertIn(event.cue(797765), event.poll())
        self.assertFalse(event.question_heard)
        event.poll()
        self.assertTrue(event.question_heard)
        self.assertEqual(event.step, inquiry.QUESTION)
        self.store._commit.assert_not_called()

    def test_every_question_and_news_line_can_restart_from_its_saved_segment(self):
        for step, sequence in ((inquiry.QUESTION, ((0, 797995, 0), (5, 798108, 7), (0, 797765, 0))),
                               (inquiry.NEWS, inquiry.NEWS_LINES)):
            for cut in range(1, len(sequence) + 1):
                with self.subTest(step=step, after_line=cut):
                    event = self.make_scene(step)
                    for _ in range(cut):
                        event.poll()
                        self.clock.now += 1000
                    self.assertEqual(event.line_index, cut)
                    self.assertEqual(event.step, step)
                    saved = copy.deepcopy(self.store.state)
                    resumed = self.make_scene(step)
                    self.store.state = saved
                    self.assertFalse(resumed.question_heard)
                    self.assertEqual(resumed.next_line, 0)
                    self.assertIn(resumed.cue(sequence[0][1]), resumed.poll())
                    replay = []
                    for _ in range(len(sequence) + 2):
                        self.clock.now += 1000
                        replay.extend(resumed.poll())
                        if resumed.question_heard or resumed.step != step:
                            break
                    for _, code, slot in sequence[1:]:
                        actor = self.world.points[str(slot)]['actor'] if slot else 0
                        self.assertIn(resumed.cue(code, actor), replay)
                    if step == inquiry.QUESTION:
                        self.assertTrue(resumed.question_heard)
                        self.assertEqual(resumed.step, inquiry.QUESTION)
                        self.store._commit.assert_not_called()
                    else:
                        self.assertEqual(resumed.step, inquiry.REQUEST)
                        self.store._commit.assert_called_once()
                    for _ in range(3):
                        self.assertEqual(resumed.poll(), [])
                    self.assertEqual(resumed.step, inquiry.QUESTION if step == inquiry.QUESTION else inquiry.REQUEST)

    def test_completed_scene_reload_does_not_replay_intro_or_request_hint(self):
        game = opening_fixture.OpeningTests()
        game.setUp()
        self.addCleanup(game.doCleanups)
        world, dungeon, terrain, _ = game.late_story_fixture(3476, 6, 1152)
        game.late_story_load(10097)
        state = copy.deepcopy(game.store.state)
        state.story_opening['bits'] = 2
        state.story_opening['wanxiang'].update(quest=17194, bits=inquiry.REQUEST)
        game.store._commit(state)
        area = branch.TASKS[17194]['entry_region']
        terrain.pos = area['x'], area['y'], area['z'], area['layer']
        game.late_story_poll(world, dungeon)
        story = game.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(op, story.poll()))
        game.late_story_load(inquiry.MAP)
        point = world.points['6']
        terrain.pos = point['x'], point['y'], point['position']['z'], point['layer']
        game.late_story_poll(world, dungeon)
        actor = point['actor']
        game.send(0xcdc, struct.pack('>Q', actor))
        packets = game.send(0x151a, struct.pack('>QiI', actor, 1014040204, 0))
        self.assertIn(build_npc_function_response(actor, 1014040204, error=0), packets)
        self.assertEqual(dungeon.school_event.step, inquiry.DONE)
        self.assertEqual(dungeon.context['phase'], 'complete')
        before = copy.deepcopy(game.store.state.story_opening)
        dungeon.reset()
        loaded = game.late_story_load(inquiry.MAP)
        self.assertEqual(dungeon.school_event.step, inquiry.DONE)
        self.assertEqual(game.store.state.story_opening, before)
        event = dungeon.school_event
        replay = dict(intro=[code for code in (797905, 797688) if event.cue(code) in loaded],
                      request_hint=any(packet in loaded for packet in event.hint()),
                      restart_packets=len(event.start()))
        self.assertEqual(replay, dict(intro=[], request_hint=False, restart_packets=0))

    def test_completed_scene_notifications_are_scoped_to_quest_and_accept_time(self):
        self.make_scene(inquiry.DONE)
        world = NS(map_id=10097)
        quick = NS(mall=NS(store=self.store), c=NS(scene_ready=True, npcs=world),
                   role=dict(level=200), clock=self.clock)
        service = branch.WanxiangMain(quick)
        self.store.state.travel['instance'] = None
        row = self.store.state.story_opening['wanxiang']
        for qid in (17188, 17194):
            row.update(quest=qid, bits=branch.TASKS[qid]['scene_done'])
            notice = q.build_events([(1, (qid, 0, 1, None))])
            world.map_id = 10010
            self.assertEqual(service.poll(), [])
            world.map_id = 10097
            self.store.state.travel['pending'] = dict(token='returning')
            self.assertEqual(service.poll(), [])
            self.store.state.travel['pending'] = None
            self.store.state.travel['instance'] = dict(phase='complete')
            self.assertEqual(service.poll(), [])
            self.store.state.travel['instance'] = None
            self.assertEqual(service.poll(), [notice])
            self.assertEqual(service.poll(), [])
        row['since'] += 1
        self.assertEqual(service.poll(), [q.build_events([(1, (17194, 0, 1, None))])])
        self.assertEqual(service.poll(), [])
        self.store._commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()
