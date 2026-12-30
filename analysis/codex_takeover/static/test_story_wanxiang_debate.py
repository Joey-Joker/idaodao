"""18772原证据及临时角色协议回放；直接验证磁盘正式接线。"""
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET

from compression import zstd
from npc_protocol import build_npc_function_response, build_npc_talk_response
import story_wanxiang_debate as debate

ROOT = Path(__file__).resolve().parents[1]


class DebateSourceTests(unittest.TestCase):
    def test_original_event_plane_accepted_check_and_entry_group(self):
        import story_wanxiang_main as main
        from story_places import SCENES, SchoolEvent

        data = debate.DATA
        self.assertEqual((data['parent'], data['quest'], data['event'], data['map']), (9901, 17258, 18772, 521743))
        self.assertEqual(data['resources']['event']['attributes']['MapID'], '521743')
        plane = data['resources']['plane']['attributes']
        self.assertEqual((plane['dwNormalMapId'], plane['dwPlaneType'], plane['dwEnterCheckIndex']),
                         ('10012', 'E_PLANETYPE_SINGLE', '19249'))
        check = data['resources']['enter_check']['attributes']
        self.assertEqual((check['Cond1Type'], check['Cond1Param1']), ('E_ICT_QUEST_ACCEPTED', '17258'))
        menu, = data['menus']
        self.assertEqual((menu['attributes']['iId'], menu['attributes']['iEntryID'], menu['attributes']['iFunc_type'],
                          menu['attributes']['iEvent_group']), ('1014064300', '10140643', '50', '515'))
        group = ET.fromstring(data['resources']['entry_event_group']['xml'].replace('[XlsProp]', 'XlsProp'))
        event = next(e for e in group.iter('astEvent') if e.get('iType') == '3')
        self.assertEqual([e.get('v') for e in event.iter('param') if e.get('v')], ['521743', '0', '0', '0'])
        entries = json.loads((ROOT / 'static/npc/npc_function_entries.json').read_text('utf8'))['rows']
        self.assertIn(debate.ENTRY_FUNCTION, next(r['functions'] for r in entries if r['id'] == 10140643))
        self.assertEqual(debate.FUNCTIONS, (debate.ENTRY_FUNCTION,))
        self.assertEqual(SCENES[debate.MAP],
                         SchoolEvent(17258, 521743, 18772, 10012, 521743, 0, 6))
        for key, value in debate.STAGE.items():
            self.assertEqual(main.TASKS[debate.QUEST][key], value, key)
        self.assertNotIn('entry_region', main.TASKS[debate.QUEST])
        self.assertEqual(main.PARENTS[debate.QUEST], 9901)
        self.assertEqual(main.PATH[main.PATH.index(debate.QUEST) + 1], 17259)

    def test_original_layers_positions_track_and_noncombat(self):
        stage = debate.STAGE
        self.assertEqual(stage['guide']['instance'], 5762)
        self.assertEqual(stage['guide']['target'], 10140643)
        self.assertEqual(tuple(stage['guide'][k] for k in ('x', 'y', 'z', 'layer')), (271836, 97128, 3835, 0))
        self.assertEqual({a['layer'] for a in stage['areas'].values()}, {2})
        self.assertEqual([(n['instance_id'], n['layer']) for n in stage['scene_npcs']['npcs']
                          if n['template_id'] == 10140642], [(5, 1), (26, 2)])
        self.assertEqual([p[3] for p in stage['tracks']['90004']], [1, 2])
        self.assertEqual([p[4] for p in stage['tracks']['90004']], [130, 130])
        self.assertEqual(len(stage['scene_npcs']['npcs']), 21)
        self.assertEqual(data_combat := debate.DATA['combat'], [])
        self.assertEqual(stage['battle_waves'], data_combat)
        self.assertEqual(stage['scene_done'], debate.DONE)
        for r in debate.DATA['npcs'].values():
            self.assertEqual(r['attributes']['enumNpcType'], 'ET_NPC')
        self.assertIn('219812/238891/31478', debate.DATA['entry']['transfer_conflict'])

    def test_every_callback_text_duration_and_last_cleanup_are_original(self):
        common = (ROOT / debate.DATA['source']['common']).read_text('utf8')
        for delay, code, slot in (*debate.STAIRS_LINES, *debate.GREETING_LINES, *debate.DEBATE_LINES):
            body = common.split(f'EventFunc_{code} = function', 1)[1].split('\nend ', 1)[0]
            talk = re.search(r'Add(?:Self|Npc)TalkTime\([^\n]+?, 3, ([\d.]+)', body)
            chapter = re.search(r'ShowChapterTextUITime\([^\n]+?, ([\d.]+)\)', body)
            if talk or chapter:
                self.assertEqual(delay, float((talk or chapter)[1]), code)
            if slot:
                self.assertIn('AddNpcTalkTime(10140642,', body)
        self.assertEqual(debate.DEBATE_LINES[-1], (0, 847054, 0))
        self.assertIn('SceneCameraStopCurveOnly', common.split('EventFunc_847054 = function')[1])
        self.assertEqual(debate.DEBATE_LINES[-3], (5, 847050, 0))

    def test_retained_bytes_match_table_and_exact_archive_frames(self):
        data = debate.DATA
        table_rows = [data['resources'][k] for k in ('plane', 'transfer', 'event', 'enter_check',
                     'parent_quest', 'entry_event_group')] + list(data['npcs'].values()) + data['menus']
        with open(data['source']['table'], 'rb') as source:
            for row in table_rows:
                source.seek(row['offset'])
                raw = source.read(row['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                self.assertEqual(raw.decode('utf8'), row['xml'])
        for key, archive_name in [('DesignerStats', 'cache'), ('MonsterPointConfig', 'cache'),
                                  ('AreaCfg', 'cache'), ('SeqPathPoint', 'cache'),
                                  ('public_placement', 'cache'), ('common', 'common_archive')]:
            row = data['resources'][key]
            with open(data['source'][archive_name], 'rb') as archive:
                archive.seek(row['archive_offset'])
                size, = struct.unpack('<I', archive.read(4))
                raw = zstd.decompress(archive.read(size))
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
            if key != 'public_placement':
                self.assertEqual(raw.decode('utf8'), row['xml'])


class _DebateFixture(unittest.TestCase):
    def setUp(self):
        # 只复用临时角色、原地形采样和时钟设施；共享注册及路由全部使用正式实现。
        from static import test_story_opening as opening
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.world, self.dungeon, self.terrain, self.clock = self.game.late_story_fixture(17959, 6, 34)
        self.world.clock = self.clock
        self.game.late_story_load(10012)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=debate.QUEST, bits=0)
        self.game.store._commit(state)
        self.primary = {k: v for k, v in state.story_opening.items() if k != 'wanxiang'}
        self.wallets = state.wallets.copy()

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world, self.dungeon)

    def stand(self, point, offset=0, layer_bias=0, z_bias=0):
        self.terrain.pos = point['x'] + offset, point['y'], point['z'] + z_bias, point['layer'] + layer_bias
        return self.poll()

    def saved(self):
        from native_purchase_store import PurchaseStore
        state = PurchaseStore(self.game.store.path, self.game.store.actor, self.game.store.policies).state
        self.assertEqual(state.story_opening, self.game.store.state.story_opening)
        self.assertEqual({k: v for k, v in state.story_opening.items() if k != 'wanxiang'}, self.primary)
        self.assertEqual(state.wallets, self.wallets)
        self.assertTrue(self.game.store.path.is_relative_to(self.game.fixture.root))
        return state

    def choose(self, actor, expected=-1, params=0):
        packets = self.game.send(0x151a, struct.pack('>QiI', actor, debate.ENTRY_FUNCTION, params) + bytes(4 * params))
        self.assertIn(build_npc_function_response(actor, debate.ENTRY_FUNCTION, error=expected), packets)
        return packets

    def talk_entry(self):
        point = self.world.points['5762']
        self.stand(dict(point['position'], layer=point['layer']))
        actor = point['actor']
        packets = self.game.send(0xcdc, struct.pack('>Q', actor))
        # 原静态模板根从NpcFuncEntryTable读取，CE5无需重复附加。
        self.assertIn(build_npc_talk_response(actor, (), npc_type=1), packets)
        return actor

    def enter(self, expected=debate.ARRIVE):
        from build_scene_probe import decode_scene
        actor = self.talk_entry()
        packets = self.choose(actor, 0)
        scene = decode_scene(next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3fd))
        self.assertEqual(scene['map_id'], debate.MAP)
        self.terrain.pos = scene['x'], scene['y'], scene['z'], scene['layer']
        self.game.late_story_load(debate.MAP)
        self.assertEqual(self.event.step, expected)
        self.assertIsInstance(self.event, debate.WanxiangDebate)
        self.saved()
        return packets

    def advance_to(self, target):
        packets = []
        for _ in range(240):
            packets.extend(self.poll())
            if self.event.step == target:
                self.saved()
                return packets
            self.clock.now += 1
        self.fail((self.event.step, target, self.event.lines))

    def to_debate(self):
        self.enter()
        self.stand(debate.STAGE['areas']['300004'])
        self.advance_to(debate.GUEST)
        self.stand(debate.STAGE['areas']['300005'])
        self.advance_to(debate.SEAT)
        self.stand(debate.STAGE['areas']['300006'])
        self.assertEqual(self.event.step, debate.DEBATE)


class DebateProtocolTests(_DebateFixture):
    def test_native_menu_rejects_unopened_far_wrong_layer_and_duplicate_entry(self):
        point = self.world.points['5762']
        self.stand(dict(point['position'], layer=point['layer']))
        actor = point['actor']
        self.choose(actor)
        actor = self.talk_entry()
        self.choose(actor, params=1)
        for offset, layer, z in ((300, 0, 0), (0, 1, 0), (0, 0, 300)):
            self.stand(dict(point['position'], layer=point['layer']), offset, layer, z)
            self.choose(actor)
        self.stand(dict(point['position'], layer=point['layer']), offset=299)
        self.choose(actor, 0)
        instance = self.game.store.state.travel['instance']['id']
        self.choose(actor)
        self.assertEqual(self.game.store.state.travel['instance']['id'], instance)
        self.saved()

    def test_three_original_area_layers_and_approach_distances(self):
        self.enter()
        for area_id, before, after in (('300004', debate.ARRIVE, debate.STAIRS),
                                       ('300005', debate.GUEST, debate.GREETING),
                                       ('300006', debate.SEAT, debate.DEBATE)):
            area = debate.STAGE['areas'][area_id]
            self.stand(area, layer_bias=-1)
            self.assertEqual(self.event.step, before)
            self.stand(area, offset=area['radius'] + 1)
            self.assertEqual(self.event.step, before)
            self.stand(area)
            self.assertEqual(self.event.step, after)
            if after == debate.STAIRS:
                self.advance_to(debate.GUEST)
            elif after == debate.GREETING:
                packets = self.advance_to(debate.SEAT)
                self.assertIn(self.event.cue(799712, self.world.points['5']['actor']), packets)
                self.assertEqual(self.world.points['5']['layer'], 2)
                self.assertFalse(self.world._story_visible(self.world.points['5']))
                self.assertTrue(self.world._story_visible(self.world.points['26']))
        self.saved()

    def test_death_wrong_quest_and_done_cannot_enter(self):
        actor = self.talk_entry()
        for field, value in (('hp', 0), ('quest', 17208), ('bits', debate.DONE)):
            state = copy.deepcopy(self.game.store.state)
            if field == 'hp':
                state.powers[0] = value, state.powers[0][1]
            else:
                state.story_opening['wanxiang'][field] = value
            self.game.store._commit(state)
            self.choose(actor)
            state = copy.deepcopy(self.game.store.state)
            state.powers[0] = state.powers[0][1], state.powers[0][1]
            state.story_opening['wanxiang'].update(quest=debate.QUEST, bits=0)
            self.game.store._commit(state)
        self.saved()


class DebateResumeTests(_DebateFixture):
    # 单独TestCase运行重进与最终演出，避免加载/执行整个OpeningTests模块。

    def test_final_line_wait_cleanup_return_and_duplicate_submission(self):
        self.to_debate()
        self.game.submit(debate.QUEST, -1)
        final = self.event.cue(847050)
        for _ in range(240):
            packets = self.poll()
            if final in packets:
                break
            self.clock.now += 1
        else:
            self.fail('原最终台词未播放')
        self.clock.now = self.event.next_line - .001
        self.poll()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], debate.DEBATE)
        self.assertEqual(self.dungeon.context['phase'], 'active')
        self.game.submit(debate.QUEST, -1)
        self.clock.now += .001
        packets = self.advance_to(debate.DONE)
        self.assertIn(self.event.cue(847054), packets)
        self.assertEqual(self.dungeon.context['phase'], 'complete')
        self.game.submit(debate.QUEST, -1)
        packets = self.poll()
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x3fd for p in packets))
        self.game.late_story_load(10012)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], debate.DONE)
        self.choose(self.talk_entry())
        self.game.submit(debate.QUEST)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'], 17259)
        self.game.submit(debate.QUEST, -1)
        self.saved()

    def test_final_scene_reload_and_exit_replay_checkpoint_without_credit(self):
        self.to_debate()
        self.advance_to(debate.DEBATE)
        for _ in range(9):
            self.poll()
            self.clock.now += 1
        old, instance = self.event, self.dungeon.context['id']
        self.game.late_story_load(debate.MAP)
        self.assertIs(self.event, old)
        self.dungeon.reset()
        self.game.late_story_load(debate.MAP)
        self.assertIsNot(self.event, old)
        self.assertEqual(self.event.step, debate.DEBATE)
        self.assertEqual(self.dungeon.context['id'], instance)
        self.assertEqual(self.event.next_line, 0)
        replayed = self.event
        packets = self.game.send(0x4e2f, struct.pack('>i', 0))
        for cue in (847012, 847001, 847032, 847054, 789308):
            self.assertIn(replayed.cue(cue), packets)
        self.game.late_story_load(10012)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], debate.DEBATE)
        self.enter(debate.DEBATE)
        self.assertNotEqual(self.dungeon.context['id'], instance)
        self.game.submit(debate.QUEST, -1)
        packets = self.advance_to(debate.DONE)
        for cue in (847023, 847026, 847061, 847035, 847038, 847041, 847044, 847047, 847050, 847054):
            self.assertTrue(any(p == self.event.cue(cue, self.world.points['26']['actor'] if cue in
                (847023, 847035, 847038, 847044, 847047) else 0) for p in packets), cue)
        self.saved()
