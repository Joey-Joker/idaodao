"""只读原资源核验及内存中的独立角色，不打开真实存档或游戏。"""
import copy
import hashlib
import re
import struct
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import quest_protocol as quest
import story_cloud_trace as trace
from intro_protocol import build_generic_event
from static.dungeons.designer_event_protocol import actor_membership


ROOT = Path(__file__).resolve().parents[1]
ACTOR = 0x1000000004321


class CloudTraceSourcesTests(unittest.TestCase):
    def test_original_quest_and_definition_byte_identity(self):
        with open(trace.SOURCE['source_table'], 'rb') as source:
            for category in ('quests', 'definitions'):
                for name, row in trace.SOURCE[category].items():
                    with self.subTest(category=category, name=name):
                        source.seek(row['offset'])
                        raw = source.read(row['end_offset'] - row['offset'])
                        self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                        if category == 'definitions':
                            self.assertEqual(raw.decode('utf8'), row['raw_xml'])

    def test_exact_sfc_frames_and_exported_actions(self):
        from compression.zstd import decompress
        for name, row in trace.SOURCE['assets'].items():
            with self.subTest(asset=name):
                if 'frame' in row:
                    with open(row['archive'], 'rb') as archive:
                        archive.seek(row['frame'] - 4)
                        size, = struct.unpack('<I', archive.read(4))
                        raw = decompress(archive.read(size))
                else:
                    raw = (ROOT / row['path']).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                self.assertEqual(len(raw), row['bytes'])
                if 'footprint_template_matches' in row:
                    self.assertNotRegex(raw, rb'(?:TypeId|NPCID)="10150019"')
        for key in ('event_client', 'quest_client'):
            row = trace.SOURCE[key]
            with open(row['archive'], 'rb') as archive:
                archive.seek(row['frame'] - 4)
                size, = struct.unpack('<I', archive.read(4))
                raw = decompress(archive.read(size))
            self.assertEqual(raw, (ROOT / row['path']).read_bytes())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        raw = (ROOT / trace.SOURCE['event_client']['path']).read_bytes()
        for action, row in trace.SOURCE['actions'].items():
            with self.subTest(action=action):
                block = raw[row['offset']:row['end_offset']]
                self.assertEqual(block.decode('utf8'), row['raw_lua'])
                self.assertEqual(hashlib.sha256(block).hexdigest(), row['sha256'])
                self.assertIn(str(row['cue']).encode(), block)
        quest_client = (ROOT / trace.SOURCE['quest_client']['path']).read_text('utf8')
        body = re.search(r'function DgnEventCloudCityNewQuest\(questID\)(.*?)end', quest_client, re.S)[1]
        self.assertEqual(body.strip(), 'qs.CloudCitySetNewQuest(questID)')

    def test_phase_boundaries_and_missing_completion_are_explicit(self):
        rows = trace.SOURCE['quests']
        self.assertEqual(rows['2902']['conditions']['dwForwardQuestsIdArray'], [2901])
        self.assertEqual(rows['2903']['conditions']['dwForwardQuestsIdArray'], [2902])
        target, = rows['2902']['targets']
        self.assertEqual((target['enumGoal'], target['dwGoalParam1']), ('QRT_COMPLETE_EVENT', '18811'))
        self.assertEqual(target['szTraceText'],
                         '[CloudCityQuestTarget,跟随地面残留的足迹,10046,224479,119163,37183,5000,1]')
        self.assertEqual([(r['enumGoal'], r['dwGoalParam1']) for r in rows['2903']['targets']],
                         [('QRT_TRIG_ENTITY', '10150008'), ('QRT_FINISH_MECHANISM', '1180')])
        self.assertEqual(rows['2904']['targets'][1]['enumGoal'], 'QRT_KILL_MONSTER')
        self.assertEqual(rows['2904']['targets'][1]['dwGoalParam1'], '10171022')
        self.assertIsNone(trace.COMPLETE_BITS)
        self.assertFalse(trace.SOURCE['completion']['implemented'])
        self.assertFalse(trace.SOURCE['successor_contract']['terminal'])
        corpse = trace.SOURCE['definitions']['10150003']['attributes']
        self.assertEqual((corpse['bFInteract'], corpse['dwClickEvent']), ('FALSE', '0'))
        footprint = trace.SOURCE['definitions']['10150019']
        self.assertIn('mName="sBuffID" mType="EPT_Number" mValue="20210049"', footprint['raw_xml'])


class CloudTraceComponentTests(unittest.TestCase):
    def setUp(self):
        self.state = NS(story_opening=dict(quest=2902, bits=0, since=100),
                        travel=dict(instance=None, pending=None), powers={0: (1000, 1000)})
        self.world = NS(scene='isolated-cloud-trace', map_id=10046,
                        physical_position=(224479, 119163, 37183), layer=0)
        self.quick = NS(c=NS(npcs=self.world, scene_ready=True,
                             travel=NS(location=dict(map_id=10046))),
                        mall=NS(actor=ACTOR, store=NS(state=self.state)), clock=lambda: 100)
        self.event = trace.CloudTrace(self.quick)

    def test_navigation_and_all_callback_replays_cannot_complete_quest(self):
        original = copy.deepcopy(self.state)
        complete = quest.build_events([(1, (2902, 0, 1, None))])
        packets = []
        # 导航中心、附近两个区域、原尸体点均不构成服务端完成证据。
        for position in ((224479, 119163, 37183), (225053, 119280, 37183), (222671, 118596, 37300)):
            self.world.physical_position = position
            packets.extend(self.event.poll(self.state.story_opening))
        self.assertEqual(packets, [])
        for action in trace.ACTIONS:
            replies = self.event.replay(action)
            self.assertIn(build_generic_event(0, 18811, trace.ACTIONS[action]), replies)
            packets.extend(replies)
        self.assertNotIn(complete, packets)
        self.assertEqual(self.state, original)
        for bits in (0, 1, 52, 255):
            with self.subTest(bits=bits), self.assertRaisesRegex(ValueError, '完成回调未恢复'):
                trace.require_complete(dict(quest=2902, bits=bits))
        self.assertEqual(self.state, original)

    def test_only_original_callbacks_can_be_replayed(self):
        with self.assertRaises(KeyError):
            self.event.replay('complete')
        self.assertIsNone(self.event.scene)
        first = self.event.replay('camera_start')
        self.assertIn(actor_membership(ACTOR, 18811), first)
        self.assertTrue(self.event.camera)
        self.assertNotIn(actor_membership(ACTOR, 18811), self.event.replay('corpse_seen'))
        self.assertEqual(self.state.story_opening['bits'], 0)
        self.event.replay('camera_stop')
        self.assertFalse(self.event.camera)

    def test_scene_lifetime_cleanup_is_once_and_never_progresses(self):
        for change in ('scene', 'map', 'pending', 'instance', 'dead', 'not_ready', 'successor'):
            with self.subTest(change=change):
                self.setUp()
                self.event.replay('camera_start')
                if change == 'scene':
                    self.world.scene = 'new-isolated-scene'
                elif change == 'map':
                    self.world.map_id = 10039
                elif change in ('pending', 'instance'):
                    self.state.travel[change] = dict(map_id=521520)
                elif change == 'dead':
                    self.state.powers[0] = (0, 1000)
                elif change == 'not_ready':
                    self.quick.c.scene_ready = False
                else:
                    self.state.story_opening['quest'] = 2903
                packets = self.event.poll(self.state.story_opening)
                self.assertEqual(packets, [build_generic_event(0, 18811, 760349),
                                           actor_membership(ACTOR, 18811, leave=True)])
                self.assertEqual(self.event.poll(self.state.story_opening), [])
                self.assertEqual(self.state.story_opening['bits'], 0)
                self.assertIsNone(self.event.scene)

    def test_wrong_context_cannot_start_original_event(self):
        for qid in (2901, 2903, 2904, 2905):
            with self.subTest(quest=qid):
                self.state.story_opening['quest'] = qid
                self.assertEqual(self.event.replay('trail_end'), [])
                self.assertIsNone(self.event.scene)
        self.state.story_opening['quest'] = 2902
        self.state.travel['instance'] = dict(map_id=521520)
        self.assertEqual(self.event.replay('camera_start'), [])
        with self.assertRaisesRegex(ValueError, '交付任务不符'):
            trace.require_complete(dict(quest=2903, bits=0))

    def test_fixed_corpse_keeps_original_placement_without_invented_footprints(self):
        catalog = {}
        trace.add_npcs(catalog)
        trace.add_npcs(catalog)
        manifest, functions = catalog[10046]
        point, = manifest['npcs']
        self.assertEqual((point['instance_id'], point['template_id'], point['layer']), (1107, 10150003, 0))
        self.assertEqual(point['position'], dict(x=222671, y=118596, z=37300))
        self.assertEqual(manifest['definitions']['10150003']['selectable'], 0)
        self.assertEqual(functions['npcs']['10150003']['unconditional_roots'], [])
        self.assertNotIn('10150019', manifest['definitions'])
        point['template_id'] = 10171022
        with self.assertRaisesRegex(ValueError, '1107冲突'):
            trace.add_npcs(catalog)


if __name__ == '__main__':
    unittest.main()
