"""真假难辨原资源、状态边界与真实会话集成回放。"""
import copy
import json
from pathlib import Path
import re
import struct
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from native_world_npcs import WorldNpcs
from npc_protocol import build_npc_function_response
from static.test_story_branch_boundaries import main_progress
from static.world_mobs.test_world_mob_runtime import Clock, Terrain
import story_wanxiang_trial as trial


ROOT = Path(__file__).resolve().parents[1]


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = Path(self.tmp.name) / 'trial.json'
        self.clock = Clock()
        self.clock.now = 100.
        self.terrain = Terrain()

    def make_scene(self, step=trial.APPROACH, *, reload=False):
        if reload:
            raw = json.loads(self.saved.read_text('utf8'))
            state = NS(**raw)
            state.powers = {int(k): tuple(v) for k, v in state.powers.items()}
        else:
            primary = main_progress(6, 3476, 2)
            primary['wanxiang'] = dict(quest=trial.QUEST, since=1760000100, bits=step)
            state = NS(story_opening=primary, powers={0: (100, 100)},
                       travel=dict(pending=None, instance=dict(
                           created=1760000100, phase='complete' if step == trial.DONE else 'active')),
                       wallets=dict(bound_silver=123, xiuwei=456))
        self.store = NS(state=state, wall_clock=self.clock)

        def commit(updated):
            self.saved.write_text(json.dumps(vars(updated)), encoding='utf8')
            self.store.state = updated

        self.store._commit = Mock(side_effect=commit)
        manifest = copy.deepcopy(trial.STAGE['scene_npcs'])
        manifest['map_id'] = trial.MAP
        self.world = WorldNpcs(dict(actor_id=1), self.terrain, lambda *a, **kw: None,
                              manifest=manifest, functions=dict(npcs={}), clock=self.clock)
        self.world.scene_ready(trial.MAP)
        for slot, point in self.world.points.items():
            z = point['position']['z']
            self.world.height_details[slot] = dict(z_factor=2, physical_z=z, wire_z=round(z / 2))
            self.world.heights[slot] = round(z / 2)
        self.world.visible.update(self.world.by_actor)
        self.instances = NS(designer_instance=None, designer_logic=None, _leave=Mock(return_value=[]))
        self.dungeon = NS(store=self.store, clock=self.clock, context=state.travel['instance'],
                          instance=55, active=Mock(return_value=True), mall=NS(actor=1),
                          c=NS(npcs=self.world, instances=self.instances),
                          _sample=Mock(side_effect=lambda: (self.terrain.pos, 2)))
        spec = NS(quest=trial.QUEST, event=trial.EVENT, done=trial.DONE)
        self.event = trial.WanxiangTrial(self.dungeon, spec)
        return self.event

    def stand(self, slot=4, layer_bias=0):
        point = self.world.points[str(slot)]
        self.terrain.pos = point['x'], point['y'], point['position']['z'], point['layer'] + layer_bias
        self.world.talking = point['actor']
        return dict(npc=point['actor'], function_id=trial.CONTINUE, params=())

    def finish_lines(self):
        packets = []
        step = self.event.step
        for _ in range(100):
            packets.extend(self.event.poll())
            if self.event.step != step:
                return packets
            self.clock.now += 20
        self.fail('逐句演出未完成')

    def test_original_resources_match_exact_private_directory_and_designer(self):
        data = trial.DATA
        self.assertEqual((data['quest'], data['parent'], data['event'], data['map']),
                         (17203, 3498, 18754, 521726))
        self.assertEqual(trial.STAGE['scene_done'], trial.DONE)
        self.assertEqual(data['resources']['DesignerStats.xml']['xml'],
                         (ROOT / data['source']['designer']).read_text('utf8'))
        for name, source in data['resources'].items():
            hashed = 0x1712e27f4d2960db
            for value in source['path'].upper().encode('ascii'):
                hashed = (hashed * 0x43 + value) & ((1 << 64) - 1)
            self.assertEqual(hashed, int(source['key']))
            self.assertEqual(source['frame'], source['offset'] + 4)
        points = ET.fromstring(data['resources']['MonsterPointConfig.xml']['xml'].replace('[XlsProp]', 'XlsProp'))
        by_slot = {int(row.get('InstanceID')): row.attrib for row in points.iter('PointCfg') if row.get('InstanceID')}
        self.assertEqual(set(by_slot), {4, 5, 6, 7})
        for row in trial.STAGE['scene_npcs']['npcs']:
            original = by_slot[row['instance_id']]
            self.assertEqual(tuple(row['position'][k] for k in ('x', 'y', 'z')),
                             tuple(int(original['Pos' + k.upper()]) for k in ('x', 'y', 'z')))
            self.assertEqual(row['layer'], int(original['AlignedLayer']))
        self.assertEqual(trial.STAGE['tracks']['90006'][0][3], 1)
        self.assertEqual(trial.STAGE['tracks']['90006'][-1][3], 0)

    def test_original_menu_chain_and_lua_durations_are_preserved(self):
        menus = {row['id']: ET.fromstring(row['xml'].replace('[XlsProp]', 'XlsProp'))
                 for row in trial.DATA['menus']}
        root = menus[10140428]
        self.assertEqual(root.find('func/func').get('v'), '1014042800')
        for ident in range(1014042800, trial.CONTINUE):
            self.assertEqual(menus[ident].find('child_idx/child_idx').get('v'), str(ident + 1))
            self.assertEqual(menus[ident].get('iFunc_type'), '0')
        for ident in range(1014042800, trial.CONTINUE + 1):
            self.assertTrue(all(row.get('v') == '0'
                                for row in menus[ident].findall('cond_idx_lst/cond_idx_lst')))
            self.assertTrue(all(row.get('iId') == '0'
                                for row in menus[ident].findall('questCond_lst/questCond_lst')))
        self.assertEqual(menus[trial.CONTINUE].get('iFunc_type'), '50')
        lua = (ROOT / trial.DATA['source']['common']).read_text('utf8')
        chunks = re.split('ClientFuncTable[.]wx_cxsl_18754_stage01_EventFunc_([0-9]+) = function', lua)
        durations = {}
        for index in range(1, len(chunks), 2):
            found = re.search('Add(?:Self|Npc)TalkTime[(].*?, 3, ([0-9]+),', chunks[index + 1])
            if found:
                durations[int(chunks[index])] = int(found[1])
        source_order = [int(chunks[index]) for index in range(1, len(chunks), 2)]
        council_codes = [code for _, code, _ in trial.COUNCIL_LINES]
        self.assertEqual(council_codes, [code for code in source_order if code in set(council_codes)])
        bodies = {int(chunks[index]): chunks[index + 1] for index in range(1, len(chunks), 2)}
        names = {row['id']: ET.fromstring(row['xml'][:-1] + '/>').get('szName')
                 for row in trial.DATA['speaker_properties']}
        scene_people = {row['instance_id']: trial.STAGE['scene_npcs']['definitions'][str(row['template_id'])]['name']
                        for row in trial.STAGE['scene_npcs']['npcs']}
        speaker = None
        for _, code, slot in trial.COUNCIL_LINES:
            if slot:
                speaker = scene_people[slot]
            spoken = re.search('AddNpcTalkTime[(]([0-9]+),', bodies[code])
            if spoken:
                self.assertEqual(speaker, names[int(spoken[1])], code)
        first = next(row for row in trial.DATA['chats'] if row['id'] == 37111)
        self.assertEqual(ET.fromstring(first['xml']).get('PopTime'), '8')
        self.assertEqual(trial.GREETING_LINES[0], (8, 693779, 4))
        for duration, code, _ in (*trial.GREETING_LINES, *trial.COUNCIL_LINES):
            if code in durations:
                self.assertEqual(duration, durations[code], code)

    def test_approach_requires_original_area_layer_and_finishes_four_tracks(self):
        event = self.make_scene()
        area = trial.STAGE['areas']['300004']
        for position in ((area['x'], area['y'], area['z'], 1),
                         (area['x'] + 1000, area['y'], area['z'], 0)):
            self.terrain.pos = position
            self.assertEqual(event.poll(), [])
            self.assertIsNone(event.approach)
        self.terrain.pos = tuple(area[k] for k in ('x', 'y', 'z', 'layer'))
        self.assertTrue(event.poll())
        self.assertEqual(event.step, trial.APPROACH)
        snapshot = copy.deepcopy(self.store.state)
        self.saved.write_text(json.dumps(vars(snapshot)), encoding='utf8')
        event = self.make_scene(reload=True)
        self.assertEqual(event.step, trial.APPROACH)
        self.assertIsNone(event.approach)
        self.assertTrue(event.poll())
        self.clock.now += 1000
        event.poll()
        self.assertEqual(event.step, trial.GREETING)
        for slot, route in trial.ROUTES.items():
            point = self.world.points[str(slot)]
            end = trial.STAGE['tracks'][str(route)][-1]
            self.assertEqual((point['x'], point['y'], point['position']['z'], point['layer']), tuple(end[:4]))
        self.store._commit.assert_called_once()

    def test_greeting_waits_eight_then_six_seconds_from_actual_emission(self):
        event = self.make_scene(trial.GREETING)
        actor = self.world.points['4']['actor']
        self.assertIn(event.cue(693779, actor), event.poll())
        self.clock.now += 7.999
        self.assertEqual(event.poll(), [])
        self.clock.now += 1000
        self.assertIn(event.cue(789322), event.poll())
        self.assertEqual(event.step, trial.GREETING)
        self.clock.now += 5.999
        self.assertEqual(event.poll(), [])
        self.clock.now += .002
        event.poll()
        self.assertEqual(event.step, trial.QUESTION)

    def test_leaf_rejects_wrong_checkpoint_actor_layer_and_other_invalid_requests(self):
        for blocked in ('early', 'done', 'playing', 'payload', 'pending', 'dead',
                        'talking', 'wrong_actor', 'layer', 'distance', 'inactive', 'quest', 'prefix'):
            with self.subTest(blocked=blocked):
                event = self.make_scene(trial.QUESTION)
                req = self.stand()
                if blocked == 'early':
                    self.store.state.story_opening['wanxiang']['bits'] = trial.GREETING
                elif blocked == 'done':
                    self.store.state.story_opening['wanxiang']['bits'] = trial.DONE
                elif blocked == 'playing':
                    event.next_line = self.clock() + 8
                elif blocked == 'payload':
                    req['params'] = (1,)
                elif blocked == 'pending':
                    self.store.state.travel['pending'] = dict(token='pending')
                elif blocked == 'dead':
                    self.store.state.powers[0] = (0, 100)
                elif blocked == 'talking':
                    self.world.talking = None
                elif blocked == 'wrong_actor':
                    req = self.stand(6)
                elif blocked == 'layer':
                    req = self.stand(layer_bias=1)
                elif blocked == 'distance':
                    x, y, z, layer = self.terrain.pos
                    self.terrain.pos = x + 301, y, z, layer
                elif blocked == 'inactive':
                    self.dungeon.active.return_value = False
                elif blocked == 'quest':
                    self.store.state.story_opening['wanxiang']['quest'] = 17194
                elif blocked == 'prefix':
                    req['function_id'] = 1014042803
                before = copy.deepcopy(self.store.state)
                self.assertEqual(event.choose(req), [build_npc_function_response(
                    req['npc'], req['function_id'], error=-1)])
                self.assertEqual(self.store.state, before)
                self.store._commit.assert_not_called()

    def test_leaf_starts_council_once_and_never_completes_quest_early(self):
        event = self.make_scene(trial.QUESTION)
        req = self.stand()
        before = copy.deepcopy(self.store.state)
        self.assertIn(build_npc_function_response(req['npc'], trial.CONTINUE, error=0), event.choose(req))
        self.assertEqual(event.step, trial.COUNCIL)
        self.assertEqual(self.store.state.travel['instance']['phase'], 'active')
        self.assertEqual(event.choose(req), [build_npc_function_response(req['npc'], trial.CONTINUE, error=-1)])
        self.store._commit.assert_called_once()
        self.assertEqual(self.store.state.wallets, before.wallets)
        for key, value in before.story_opening.items():
            if key != 'wanxiang':
                self.assertEqual(self.store.state.story_opening[key], value)

    def test_council_sends_every_cue_in_order_before_done_and_exit(self):
        event = self.make_scene(trial.COUNCIL)
        self.assertEqual(event.start()[-1:], event.hint())
        expected = [event.cue(code, self.world.points[str(slot)]['actor'] if slot else 0)
                    for _, code, slot in trial.COUNCIL_LINES]
        packets = self.finish_lines()
        self.assertEqual([p for p in packets if p in set(expected)], expected)
        self.assertEqual(event.step, trial.DONE)
        self.assertEqual(self.store.state.travel['instance']['phase'], 'complete')
        self.instances._leave.assert_not_called()
        self.assertEqual(event.start(), [])
        event.poll()
        self.instances._leave.assert_called_once_with(b'wanxiang-trial:55')

    def test_exit_and_reload_preserve_each_checkpoint_and_original_endpoints(self):
        for step in range(trial.DONE + 1):
            with self.subTest(step=step):
                event = self.make_scene(step)
                if step in (trial.GREETING, trial.COUNCIL):
                    event.poll()
                    self.assertTrue(event.next_line)
                before = copy.deepcopy(self.store.state)
                self.assertEqual(event.leave(), [event.cue(799317), event.cue(652744)])
                self.assertEqual(self.store.state, before)
                self.saved.write_text(json.dumps(vars(before)), encoding='utf8')
                restored = self.make_scene(reload=True)
                self.assertEqual(restored.step, step)
                self.assertEqual(self.store.state.story_opening, before.story_opening)
                self.assertEqual(self.store.state.wallets, before.wallets)
                self.assertEqual(restored.next_line, 0)
                if step >= trial.GREETING:
                    for slot, route in trial.ROUTES.items():
                        p = self.world.points[str(slot)]
                        end = trial.STAGE['tracks'][str(route)][-1]
                        self.assertEqual((p['x'], p['y'], p['position']['z'], p['layer']), tuple(end[:4]))
                if step == trial.DONE:
                    self.assertEqual(restored.start(), [])
                elif step in (trial.GREETING, trial.COUNCIL):
                    sequence = trial.GREETING_LINES if step == trial.GREETING else trial.COUNCIL_LINES
                    _, code, slot = sequence[0]
                    self.assertIn(restored.cue(code, self.world.points[str(slot)]['actor'] if slot else 0), restored.poll())

    def test_controller_runs_area_menu_and_council_with_native_npc_visibility(self):
        event = self.make_scene()
        primary = copy.deepcopy(self.store.state.story_opening)
        area = trial.STAGE['areas']['300004']
        self.terrain.pos = tuple(area[k] for k in ('x', 'y', 'z', 'layer'))
        self.world.poll_replies()
        event.poll()
        self.clock.now += 100
        event.poll()
        self.assertEqual(event.step, trial.GREETING)
        for _ in range(5):
            self.world.poll_replies()
            event.poll()
            if event.step == trial.QUESTION:
                break
            self.clock.now += 20
        self.assertEqual(event.step, trial.QUESTION)
        req = self.stand()
        self.assertIsNotNone(self.world.interaction_point(req['npc']))
        self.assertIn(build_npc_function_response(req['npc'], trial.CONTINUE, error=0), event.choose(req))
        for _ in range(40):
            self.world.poll_replies()
            event.poll()
            if event.step == trial.DONE:
                break
            self.clock.now += 20
        self.assertEqual(event.step, trial.DONE)
        self.assertEqual(self.store.state.travel['instance']['phase'], 'complete')
        primary['wanxiang']['bits'] = trial.DONE
        self.assertEqual(self.store.state.story_opening, primary)
        self.assertEqual(self.store.state.wallets, dict(bound_silver=123, xiuwei=456))

    def test_pending_dead_and_inactive_poll_do_not_emit_or_save(self):
        for step in (trial.APPROACH, trial.GREETING, trial.COUNCIL):
            for block in ('pending', 'dead', 'inactive'):
                with self.subTest(step=step, block=block):
                    event = self.make_scene(step)
                    if block == 'pending':
                        self.store.state.travel['pending'] = dict(token='pending')
                    elif block == 'dead':
                        self.store.state.powers[0] = (0, 100)
                    else:
                        self.dungeon.active.return_value = False
                    self.assertEqual(event.poll(), [])
                    self.store._commit.assert_not_called()


class TrialIntegrationTests(unittest.TestCase):
    def replay(self, career, expanded):
        from build_scene_probe import decode_scene
        from gm_online_level import OnlineLevel
        from native_purchase_store import PurchaseStore
        from npc_protocol import build_npc_talk_response
        import quest_protocol as q
        from static import test_story_opening as opening
        from static.test_career_session_integration import op
        from story_wanxiang_main import TASKS

        flow = opening.OpeningTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        if expanded:
            flow.use_expanded_dungeon_rules()
        world, dungeon, terrain, clock = flow.late_story_fixture(17959, career, 1152)
        flow.late_story_load(10097)
        story = flow.session.calendar.force_quick.story
        state = copy.deepcopy(flow.store.state)
        state.story_opening['wanxiang'].update(quest=trial.QUEST, bits=0)
        flow.store._commit(state)
        primary = {k:v for k,v in state.story_opening.items() if k != 'wanxiang'}
        wallets = copy.deepcopy(state.wallets)
        for key, value in trial.STAGE.items():
            self.assertEqual(TASKS[trial.QUEST][key], value)

        def saved():
            loaded = PurchaseStore(flow.store.path, flow.store.actor, flow.store.policies).state
            self.assertEqual(loaded.story_opening, flow.store.state.story_opening)
            self.assertEqual(loaded.wallets, flow.store.state.wallets)
            self.assertEqual({k:v for k,v in loaded.story_opening.items() if k != 'wanxiang'}, primary)
            return loaded

        def poll():
            return flow.late_story_poll(world, dungeon)

        def stand(point, layer_bias=0):
            terrain.pos = point['x'], point['y'], point['z'], point['layer'] + layer_bias
            return poll()

        def talk(slot=4):
            point = world.points[str(slot)]
            stand(dict(point['position'], layer=point['layer']))
            packets = flow.send(0xcdc, struct.pack('>Q', point['actor']))
            # 原2468530先读静态根再追加CE5，空补充项保留2800→2804且避免重复。
            self.assertIn(build_npc_talk_response(point['actor'], [], npc_type=1), packets)
            return point['actor']

        def choose(actor, expected=-1, params=()):
            body = struct.pack('>QiI', actor, trial.CONTINUE, len(params))
            body += struct.pack('>' + 'i' * len(params), *params)
            packets = flow.send(0x151a, body)
            self.assertIn(build_npc_function_response(actor, trial.CONTINUE, error=expected), packets)
            return packets

        def enter(expected):
            stand(TASKS[trial.QUEST]['entry_region'])
            packets = story.poll()
            self.assertIn(0x3fd, map(op, packets))
            location = decode_scene(next(p for p in packets if op(p) == 0x3fd))
            self.assertEqual((location['map_id'], location['x'], location['y'], location['layer']),
                             (trial.MAP, 150536, 301560, 0))
            opened = flow.late_story_load(trial.MAP)
            event = dungeon.school_event
            self.assertIsInstance(event, trial.WanxiangTrial)
            self.assertEqual((dungeon.context['plane_id'], event.step), (trial.MAP, expected))
            self.assertIn(event.cue(797688), opened)
            self.assertFalse(event.next_line)
            return event

        def resume(expected):
            event = dungeon.school_event
            packets = flow.send(0x4e2f, struct.pack('>i', 0))
            self.assertIn(event.cue(799317), packets)
            self.assertIn(event.cue(652744), packets)
            self.assertIn(0x3fd, map(op, packets))
            flow.late_story_load(10097)
            self.assertEqual(saved().story_opening['wanxiang']['bits'], expected)
            self.assertEqual(saved().wallets, wallets)
            return enter(expected)

        def reconnect(expected_quest, expected_bits):
            nonlocal world, dungeon, story
            before = saved()
            flow.session = flow.fixture.session = flow.fixture.fresh()
            flow.fixture.login(flow.session)
            packets = flow.fixture.select(flow.session, flow.role)
            location = decode_scene(next(p for p in packets if op(p) == 0x3fd))
            self.assertEqual(location['map_id'], 10097)
            flow.store = flow.session.active[2].store
            world, dungeon = flow.session.npcs, flow.session.dungeon
            world.terrain = dungeon.terrain = terrain
            dungeon.clock = clock
            flow.late_story_load(10097)
            story = flow.session.calendar.force_quick.story
            loaded = saved()
            self.assertEqual(loaded.story_opening, before.story_opening)
            self.assertEqual(loaded.wallets, before.wallets)
            self.assertEqual((loaded.story_opening['wanxiang']['quest'],
                              loaded.story_opening['wanxiang']['bits']),
                             (expected_quest, expected_bits))

        def finish_sequence(sequence, expected_step):
            event = dungeon.school_event
            expected_cues = [event.cue(code, world.points[str(slot)]['actor'] if slot else 0)
                             for _, code, slot in sequence]
            packets = poll()
            for index, (duration, _, _) in enumerate(sequence):
                with self.subTest(step=expected_step, line=index, duration=duration):
                    self.assertEqual([p for p in packets if p in expected_cues], [expected_cues[index]])
                    deadline = clock.now + duration
                    self.assertEqual(event.next_line, deadline)
                    self.assertEqual(event.step, expected_step)
                    if duration:
                        clock.now = deadline - .001
                        self.assertEqual(poll(), [])
                        self.assertEqual(event.step, expected_step)
                    clock.now = deadline
                    packets = poll()
            self.assertEqual(event.step, expected_step + 1)

        flow.submit(trial.QUEST, -1)
        flow.submit(3498, -1)
        flow.submit(3499, -1)
        stand(TASKS[trial.QUEST]['entry_region'], 1)
        self.assertNotIn(0x3fd, map(op, story.poll()))
        event = enter(trial.APPROACH)
        choose(talk())
        area = trial.STAGE['areas']['300004']
        stand(area, 1)
        self.assertIsNone(event.approach)
        stand(area)
        self.assertIsNotNone(event.approach)
        clock.now += 1
        poll()
        event = resume(trial.APPROACH)
        stand(area)
        longest = max(times[-1] for times in event.approach.times.values())
        clock.now = event.approach_started + longest - .001
        poll()
        self.assertEqual(event.step, trial.APPROACH)
        clock.now = event.approach_started + longest + .001
        poll()
        self.assertEqual(event.step, trial.GREETING)
        for slot, route in trial.ROUTES.items():
            point = world.points[str(slot)]
            end = trial.STAGE['tracks'][str(route)][-1]
            self.assertEqual(tuple(point['position'][k] for k in ('x','y','z')) + (point['layer'],),
                             tuple(end[:4]))
        self.assertIn(event.cue(693779, world.points['4']['actor']), poll())
        clock.now += 7.999
        self.assertEqual(poll(), [])
        event = resume(trial.GREETING)
        terrain.pos = tuple(area[k] for k in ('x', 'y', 'z', 'layer'))
        finish_sequence(trial.GREETING_LINES, trial.GREETING)
        event = resume(trial.QUESTION)
        before = saved()
        flow.late_story_load(trial.MAP)
        event = dungeon.school_event
        self.assertEqual(saved().story_opening, before.story_opening)
        self.assertEqual(saved().wallets, before.wallets)
        self.assertEqual(event.step, trial.QUESTION)
        self.assertEqual(event.next_line, 0)
        for slot, route in trial.ROUTES.items():
            point = world.points[str(slot)]
            end = trial.STAGE['tracks'][str(route)][-1]
            self.assertEqual(tuple(point['position'][k] for k in ('x', 'y', 'z'))
                             + (point['layer'],), tuple(end[:4]))
        choose(world.points['4']['actor'])
        choose(talk(6))
        actor = talk()
        stand(dict(world.points['4']['position'], layer=world.points['4']['layer']), 1)
        choose(actor)
        actor = talk()
        choose(actor, params=(1,))
        flow.submit(trial.QUEST, -1)
        flow.submit(3498, -1)
        choose(actor, 0)
        self.assertEqual(event.step, trial.COUNCIL)
        choose(actor)
        self.assertIn(event.cue(799244, world.points['6']['actor']), poll())
        self.assertIn(event.cue(799343), poll())
        clock.now += 4
        self.assertEqual(poll(), [])
        reconnect(trial.QUEST, trial.COUNCIL)
        event = enter(trial.COUNCIL)
        terrain.pos = tuple(area[k] for k in ('x', 'y', 'z', 'layer'))
        finish_sequence(trial.COUNCIL_LINES, trial.COUNCIL)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertEqual(saved().wallets, wallets)
        flow.submit(trial.QUEST, -1)
        flow.submit(3498, -1)
        dungeon.reset()
        flow.late_story_load(trial.MAP)
        event = dungeon.school_event
        self.assertEqual(event.step, trial.DONE)
        self.assertEqual(event.start(), [])
        self.assertIn(0x3fd, map(op, poll()))
        self.assertEqual(event.poll(), [])
        returned = flow.late_story_load(10097)
        notice = q.build_events([(1, (trial.QUEST, 0, 1, None))])
        self.assertEqual([*returned, *story.poll()].count(notice), 1)
        self.assertNotIn(notice, story.poll())
        flow.submit(trial.QUEST)
        flow.submit(trial.QUEST, -1)
        flow.submit(3499, -1)
        flow.submit(3498)
        rewarded = saved().wallets
        self.assertEqual(rewarded['bound_silver'], wallets.get('bound_silver', 0) + 1000000)
        self.assertEqual(rewarded['xiuwei'], wallets.get('xiuwei', 0) + 100000)
        flow.submit(3498, -1)
        self.assertEqual(saved().wallets, rewarded)
        reconnect(3499, 0)
        flow.submit(trial.QUEST, -1)
        flow.submit(3498, -1)
        choose(actor)
        self.assertEqual(saved().wallets, rewarded)
        level = OnlineLevel(flow.session)
        level(flow.session.active[2], flow.session.role, dict(action='set_level', level=154), '71' * 16)
        self.assertNotIn(q.EVENT_NOTIFY, map(op, story.wanxiang.poll()))
        flow.submit(3499, -1)
        level(flow.session.active[2], flow.session.role, dict(action='set_level', level=155), '72' * 16)
        self.assertIn(q.EVENT_NOTIFY, map(op, story.wanxiang.poll()))
        self.assertNotIn(q.EVENT_NOTIFY, map(op, story.wanxiang.poll()))
        flow.submit(3499)
        flow.submit(3499, -1)
        self.assertEqual(saved().story_opening['wanxiang']['quest'], 3500)
        self.assertEqual(saved().wallets, rewarded)

    def test_shaolin(self):
        self.replay(6, False)

    def test_conglong(self):
        self.replay(10, False)

    def test_changsheng(self):
        self.replay(12, False)

    def test_shaolin_expanded(self):
        self.replay(6, True)

    def test_conglong_expanded(self):
        self.replay(10, True)

    def test_changsheng_expanded(self):
        self.replay(12, True)


if __name__ == '__main__':
    unittest.main()
