"""铁剑之死原资源、采集协议、独立检查点和退场续接回放。"""
import copy
import itertools
import json
from pathlib import Path
import struct
import unittest
import xml.etree.ElementTree as ET

from build_scene_probe import decode_scene
import entity_protocol as entity
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_function_response, build_npc_talk_response
import quest_protocol as q
from static import test_story_opening as opening
from static.test_career_session_integration import op
from story_wanxiang_main import TASKS
import story_wanxiang_murder as murder


ROOT = Path(__file__).resolve().parents[1]
SOURCE = json.loads((ROOT / 'static/wanxiang_61/murder_scene.json').read_text('utf8'))


class MurderSourceTests(unittest.TestCase):
    def test_original_clues_npcs_menu_and_boundary(self):
        stage = SOURCE['stage']
        self.assertEqual((SOURCE['quest'], SOURCE['event'], SOURCE['map']), (17197, 18752, 521724))
        self.assertEqual(stage['entry_region'], dict(x=212447, y=239620, z=32537, layer=0,
                                                   shape='AREA_SHAPE_CIRCLE', radius=1200))
        self.assertIn('AreaID="80016"', SOURCE['entry_source']['xml'])
        self.assertIn('InstanceID="300017"', SOURCE['entry_source']['xml'])
        self.assertIn('dwNormalMapId="10097"', SOURCE['resources']['plane']['xml'])
        self.assertIn('PosX="211224" PosY="240285" PosZ="32223"',
                      SOURCE['resources']['transfer']['xml'])
        expected = {10141067:(40006, 1, 799239, 5), 10141068:(40005, 2, 799230, 10),
                    10141069:(40004, 4, 798575, 8)}
        common = (ROOT / SOURCE['source']['common']).read_text('utf8')
        for clue in stage['clues']:
            obj = clue['object']
            self.assertEqual((obj['instance'], clue['mark'], clue['cue'], clue['duration']),
                             expected[obj['template']])
            self.assertEqual((obj['skill'], obj['duration_ms'], obj['radius'], obj['layer']),
                             (930251, 1000, 200, 0))
            raw = SOURCE['entity_properties'][str(obj['template'])][0]['xml']
            self.assertIn('m_nSkillsn="930251"', raw)
            self.assertIn('m_nCollectTime="1000"', raw)
            self.assertIn('m_nMaxOpDistance="200"', raw)
            self.assertIn(str(clue['cue']), common)
            cue_body = common.split(
                f"ClientFuncTable.wx_tjzs_18752_stage01_EventFunc_{clue['cue']} = function", 1
            )[1].split('\nend', 1)[0]
            self.assertRegex(cue_body, rf'AddSelfTalkTime\("[^"]+", 3, {clue["duration"]},')
        for template, definition in stage['scene_npcs']['definitions'].items():
            raw = SOURCE['npc_properties'][template]['xml']
            self.assertIn('enumNpcType="ET_NPC"', raw)
            self.assertIn('dwAttitude="3"', raw)
            self.assertEqual((definition['type'], definition['nature']), (1, 3))
        menus = [ET.fromstring(row['xml'].replace('[XlsProp]', 'XlsProp'))
                 for row in SOURCE['menus']]
        menus = {int(row.attrib['iId']): row for row in menus}
        entry = menus[10140404]
        self.assertEqual(entry.attrib['iDefaultDialog'], '2627')
        self.assertEqual([int(node.attrib['v']) for node in entry.findall('func/func')
                          if int(node.attrib['v'])], [1014040400])
        for function, text in zip(range(1014040400, 1014040404), ('2628', '2629', '2630', '0')):
            row = menus[function]
            self.assertEqual(row.attrib['iEntryID'], '10140404')
            self.assertEqual(row.attrib['bFirstLevel'], str(function == 1014040400))
            self.assertEqual(row.attrib['iText_idx'], text)
            children = [int(node.attrib['v']) for node in row.findall('child_idx/child_idx')
                        if int(node.attrib['v'])]
            self.assertEqual(children, [function + 1] if function < murder.CONTINUE else [])
            self.assertEqual([int(node.attrib['v']) for node in row.findall('cond_idx_lst/cond_idx_lst')],
                             [0] * 5)
            self.assertEqual([node.attrib for node in row.findall('questCond_lst/questCond_lst')],
                             [dict(iId='0', eIdType='0')] * 8)
        self.assertEqual(menus[murder.CONTINUE].attrib['iFunc_type'], '50')
        self.assertEqual(menus[murder.CONTINUE].attrib['iEvent_group'], '11')
        self.assertEqual(len(SOURCE['dialogues']), 4)


class WanxiangMurderTests(unittest.TestCase):
    def setUp(self):
        self.game = opening.OpeningTests()
        self.game.setUp()
        self.addCleanup(self.game.doCleanups)
        self.world, self.dungeon, self.terrain, self.clock = self.game.late_story_fixture(17959, 6, 1152)
        self.game.late_story_load(10097)
        self.story = self.game.session.calendar.force_quick.story
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=17197, bits=0)
        self.game.store._commit(state)
        self.stage = TASKS[17197]
        for key, value in SOURCE['stage'].items():
            self.assertEqual(self.stage[key], value)
        self.original_main = {k:v for k,v in self.game.store.state.story_opening.items() if k != 'wanxiang'}

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world, self.dungeon)

    def stand(self, place, layer_bias=0, offset=0):
        self.terrain.pos = place['x'] + offset, place['y'], place['z'], place['layer'] + layer_bias
        return self.poll()

    def enter(self):
        self.stand(self.stage['entry_region'])
        packets = self.story.poll()
        self.assertIn(0x3fd, map(op, packets))
        scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.assertEqual((scene['map_id'], scene['x'], scene['y'], scene['layer']),
                         (murder.MAP, 211224, 240285, 0))
        opened = self.game.late_story_load(murder.MAP)
        self.assertIsInstance(self.event, murder.WanxiangMurder)
        self.assertEqual(self.dungeon.context['plane_id'], murder.MAP)
        self.poll()
        return opened

    def saved(self):
        saved = PurchaseStore(self.game.store.path, self.game.store.actor, self.game.store.policies).state
        self.assertEqual(saved.story_opening, self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in saved.story_opening.items() if k != 'wanxiang'}, self.original_main)
        return saved

    def resume(self, expected):
        event = self.event
        packets = self.game.send(0x4e2f, struct.pack('>i', 0))
        self.assertIn(event.cue(652744), packets)
        self.assertIn(0x3fd, map(op, packets))
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], expected)
        self.enter()
        self.assertEqual(self.event.step, expected)
        self.assertFalse(self.event.next_line)
        self.assertIsNone(self.event.finish_at)
        expected_templates = {row['object']['template'] for row in self.stage['clues']
                              if expected < murder.CLUES and not expected & row['mark']}
        self.assertEqual({self.event.clues[rid][1].template for rid in self.event.visible}, expected_templates)

    def clue(self, mark):
        return next((rid, row, obj, ent) for rid, (row, obj, ent) in self.event.clues.items()
                    if row['mark'] == mark)

    def activate(self, *rids):
        body = struct.pack('>i', len(rids)) + struct.pack('>' + 'Q' * len(rids), *rids)
        return self.game.send(entity.ACTIVATE_REQ, body + struct.pack('>Q', self.game.store.actor))

    def at_clue(self, mark, **kwargs):
        _, _, obj, _ = self.clue(mark)
        return self.stand(dict(zip(('x','y','z','layer'), (*obj.position, obj.layer))), **kwargs)

    def finish_clue(self, mark):
        self.at_clue(mark)
        event = self.event
        rid, row, obj, _ = self.clue(mark)
        old = event.step
        self.assertIn(entity.build_collect_phase(obj.skill, self.game.store.actor, rid, 2, 1000),
                      self.activate(rid))
        self.clock.now += .999
        self.assertNotIn(entity.build_activate_notify(rid, self.game.store.actor, 0), self.poll())
        self.assertEqual(event.step, old)
        self.clock.now += .002
        self.assertIn(entity.build_activate_notify(rid, self.game.store.actor, 0), self.poll())
        self.assertEqual(event.step, old)
        heard = self.poll()
        self.assertIn(event.cue(row['cue']), heard)
        self.clock.now += row['duration'] - .001
        self.poll()
        self.assertEqual(event.step, old)
        self.clock.now += .002
        packets = []
        for _ in range(3):
            packets.extend(self.poll())
        self.assertEqual(event.step, old | mark)
        self.assertNotIn(rid, event.visible)
        self.saved()
        return packets

    def talk(self, slot=7):
        point = self.world.points[str(slot)]
        self.stand(dict(point['position'], layer=point['layer']))
        actor = point['actor']
        packets = self.game.send(0xcdc, struct.pack('>Q', actor))
        return actor, packets

    def choose(self, actor, expected=-1, params=()):
        body = struct.pack('>QiI', actor, murder.CONTINUE, len(params))
        body += struct.pack('>' + 'i' * len(params), *params)
        packets = self.game.send(0x151a, body)
        self.assertIn(build_npc_function_response(actor, murder.CONTINUE, error=expected), packets)
        return packets

    def test_all_orders_save_distinct_clues_and_resume_each_mask(self):
        seen = set()
        for order in itertools.permutations((1, 2, 4)):
            with self.subTest(order=order):
                state = copy.deepcopy(self.game.store.state)
                state.story_opening['wanxiang']['bits'] = 0
                self.game.store._commit(state)
                self.enter()
                self.resume(0)
                for mark in order:
                    self.finish_clue(mark)
                    mask = self.event.step
                    seen.add(mask)
                    rid, _, _, _ = self.clue(mark)
                    self.assertIn(entity.build_activate_notify(rid, self.game.store.actor, -1),
                                  self.activate(rid))
                    self.resume(mask)
                self.game.submit(17197, -1)
                self.game.send(0x4e2f, struct.pack('>i', 0))
                self.game.late_story_load(10097)
        self.assertEqual(seen, set(range(1, 8)))

    def test_collect_rejects_wrong_distance_layer_movement_and_cancels(self):
        self.stand(self.stage['entry_region'], 1)
        self.assertNotIn(0x3fd, map(op, self.story.poll()))
        self.enter()
        event = self.event
        rid, row, obj, _ = self.clue(1)
        other = self.clue(2)[0]
        for kwargs in (dict(layer_bias=1), dict(offset=obj.radius+1)):
            self.at_clue(1, **kwargs)
            self.assertIn(entity.build_activate_notify(rid, self.game.store.actor, -1), self.activate(rid))
            self.assertIsNone(event.finish_at)
        self.at_clue(1)
        self.game.session.movement.moving = True
        self.assertIn(entity.build_activate_notify(rid, self.game.store.actor, -1), self.activate(rid))
        self.game.session.movement.moving = False
        self.assertIn(entity.build_activate_notify(rid, self.game.store.actor, -1), self.activate(rid, other))
        self.activate(rid)
        self.assertIn(entity.build_activate_notify(other, self.game.store.actor, -1), self.activate(other))
        self.at_clue(1, layer_bias=1)
        self.assertIsNone(event.finish_at)
        self.assertEqual(event.step, 0)
        self.at_clue(1)
        self.activate(rid)
        canceled = self.game.send(0x17c, bytes((0,)))
        self.assertIn(entity.build_collect_phase(930251, self.game.store.actor, rid, 0x200), canceled)
        self.assertEqual(event.step, 0)
        self.resume(0)
        self.at_clue(1)
        rid = self.clue(1)[0]
        self.activate(rid)
        self.clock.now += 1.01
        self.poll()
        self.poll()
        self.assertTrue(self.event.next_line)
        self.assertEqual(self.event.step, 0)
        self.assertIn(entity.build_activate_notify(self.clue(2)[0], self.game.store.actor, -1),
                      self.activate(self.clue(2)[0]))
        self.resume(0)
        self.finish_clue(1)

    def test_disconnect_during_observation_recreates_session_at_saved_checkpoint(self):
        self.enter()
        self.finish_clue(1)
        self.at_clue(2)
        rid = self.clue(2)[0]
        self.activate(rid)
        self.clock.now += 1.01
        self.poll()
        self.poll()
        self.assertTrue(self.event.next_line)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], 1)
        self.game.session = self.game.fixture.session = self.game.fixture.fresh()
        self.game.fixture.login(self.game.session)
        packets = self.game.fixture.select(self.game.session, self.game.role)
        scene = decode_scene(next(packet for packet in packets if op(packet) == 0x3fd))
        self.assertEqual(scene['map_id'], 10097)
        self.game.store = self.game.session.active[2].store
        self.world, self.dungeon = self.game.session.npcs, self.game.session.dungeon
        self.world.terrain = self.dungeon.terrain = self.terrain
        self.dungeon.clock = self.clock
        self.game.late_story_load(10097)
        self.story = self.game.session.calendar.force_quick.story
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'], 1)
        self.enter()
        self.assertEqual(self.event.step, 1)
        self.assertFalse(self.event.next_line)
        self.assertEqual({self.event.clues[rid][0]['mark'] for rid in self.event.visible}, {2, 4})
        self.finish_clue(2)
        self.assertEqual(self.event.step, 3)

    def test_question_preserves_open_menu_after_original_five_second_cue(self):
        self.enter()
        for mark in (1, 2, 4):
            self.finish_clue(mark)
        actor, packets = self.talk()
        self.assertIn(build_npc_talk_response(actor, [], npc_type=1), packets)
        self.assertTrue(self.event.next_line)
        self.choose(actor)
        self.assertEqual(self.world.talking, actor)
        self.clock.now += 4.999
        self.poll()
        self.assertEqual(self.event.step, murder.CLUES)
        self.choose(actor)
        self.clock.now += .002
        self.poll()
        self.assertEqual(self.event.step, murder.QUESTION)
        self.assertEqual(self.world.talking, actor)
        self.choose(actor, 0)
        self.assertEqual(self.event.step, murder.DONE)
        self.assertIsNone(self.world.talking)

    def test_parent_children_entry_panels_and_final_delivery(self):
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=17195, bits=0)
        self.game.store._commit(state)
        self.game.submit(3495, -1)
        self.stand(self.stage['entry_region'])
        self.assertNotIn(0x3fd, map(op, self.story.poll()))
        area = TASKS[17195]['targets'][0]['region']
        self.stand(area, layer_bias=1)
        self.story.poll()
        self.game.submit(17195, -1)
        self.stand(area)
        self.story.poll()
        self.game.submit(17195)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'], 17196)
        target = TASKS[17196]['targets'][0]
        self.stand(target)
        point = self.world.points[str(target['instance'])]
        actor = point['actor']
        self.game.send(0xcdc, struct.pack('>Q', actor))
        self.game.send(q.NPC_TALK_REQ, struct.pack('>IQi', 17196, actor, target['index']))
        self.game.submit(17196)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'], 17197)
        self.game.submit(3495, -1)
        self.enter()
        for number, mark in enumerate((2, 4, 1), 1):
            packets = self.finish_clue(mark)
            panel = next(packet for packet in packets if op(packet) == 0x138b)
            self.assertEqual(struct.unpack_from('>2i', panel, 24), (number, 0))
            sections = [struct.unpack_from('>i', packet, 12)[0]
                        for packet in packets if op(packet) == 0x139f]
            self.assertEqual(sections, [2] if number == 3 else [])
            self.game.submit(17197, -1)
        actor, _ = self.talk()
        self.clock.now += 5.001
        self.poll()
        completed = self.choose(actor, 0)
        panel = next(packet for packet in completed if op(packet) == 0x138b)
        self.assertEqual(struct.unpack_from('>2i', panel, 24), (3, 1))
        self.game.submit(17197, -1)
        self.assertIn(0x3fd, map(op, self.poll()))
        returned = self.game.late_story_load(10097)
        notice = q.build_events([(1, (17197, 0, 1, None))])
        self.assertIn(notice, [*returned, *self.story.poll()])
        self.game.submit(17197)
        before = copy.deepcopy(self.saved().wallets)
        self.game.submit(3495)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'], 17198)
        self.game.submit(17197, -1)
        self.game.submit(3495, -1)
        after = self.saved().wallets
        self.assertEqual(after['bound_silver'], before.get('bound_silver', 0) + 2000000)
        self.assertEqual(after['xiuwei'], before.get('xiuwei', 0) + 200000)

    def test_original_question_gate_menu_return_and_single_parent_reward(self):
        self.enter()
        actor = self.world.points['8']['actor']
        self.choose(actor)
        for mark in (1, 2, 4):
            self.finish_clue(mark)
        self.assertEqual(self.event.step, murder.CLUES)
        self.game.submit(17197, -1)
        event = self.event
        actor, _ = self.talk()
        self.choose(actor)
        self.assertTrue(event.next_line)
        self.clock.now += 4.999
        self.poll()
        self.assertEqual(event.step, murder.CLUES)
        self.resume(murder.CLUES)
        actor, _ = self.talk()
        self.clock.now += 5.001
        self.poll()
        self.assertEqual(self.event.step, murder.QUESTION)
        self.resume(murder.QUESTION)
        actor = self.world.points['7']['actor']
        self.choose(actor)
        actor, packets = self.talk()
        # 原1D1BE2D在空CE5时仍构建静态根；2468530随后追加CE5且不去重。
        self.assertIn(build_npc_talk_response(actor, [], npc_type=1), packets)
        self.choose(actor, params=(1,))
        self.stand(dict(self.world.points['7']['position'], layer=1))
        self.choose(actor)
        actor, _ = self.talk()
        self.choose(actor, 0)
        self.assertEqual(self.event.step, murder.DONE)
        self.assertEqual(self.dungeon.context['phase'], 'complete')
        self.choose(actor)
        self.game.submit(17197, -1)
        self.dungeon.reset()
        self.game.late_story_load(murder.MAP)
        self.assertEqual(self.event.step, murder.DONE)
        self.assertEqual(self.event.start(), [])
        event = self.event
        leaving = self.poll()
        self.assertIn(0x3fd, map(op, leaving))
        self.assertEqual(event.poll(), [])
        returned = self.game.late_story_load(10097)
        notice = q.build_events([(1, (17197, 0, 1, None))])
        self.assertIn(notice, [*returned, *self.story.poll()])
        self.assertNotIn(notice, self.story.poll())
        self.saved()
        self.game.submit(17197)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'], 3495)
        before = copy.deepcopy(self.game.store.state.wallets)
        self.game.submit(3495)
        self.game.submit(3495, -1)
        after = self.saved().wallets
        self.assertEqual(after['bound_silver'], before.get('bound_silver', 0) + 2000000)
        self.assertEqual(after['xiuwei'], before.get('xiuwei', 0) + 200000)


if __name__ == '__main__':
    unittest.main()
