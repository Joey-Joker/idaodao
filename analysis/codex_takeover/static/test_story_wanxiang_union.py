"""18773原资源核验与隔离临时角色协议回放；使用正式磁盘接线。"""
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET

from compression import zstd
import story_wanxiang_union as union

ROOT = Path(__file__).resolve().parents[1]


class UnionSourceTests(unittest.TestCase):
    def test_original_quest_plane_entry_and_designer_points(self):
        data = union.DATA
        self.assertEqual((data['parent'],data['quest'],data['event'],data['map']),(9901,17259,18773,521744))
        quest = ET.fromstring(data['resources']['parent_quest']['xml'].replace('[XlsProp]','XlsProp'))
        bridge, = [n for n in quest.iter('vecQiaoduan') if n.get('nID')=='17259']
        self.assertEqual(bridge.get('szName'),'万象归一')
        target, = [n for n in quest.iter('request') if n.get('requestIndex')=='4' and n.get('enumGoal')]
        self.assertEqual((target.get('enumGoal'),target.get('dwGoalParam1')),('QRT_COMPLETE_EVENT','18773'))
        self.assertEqual(target.get('szTraceText'),'前往[PathArea,东君台,10097,300047]')
        self.assertEqual(data['resources']['plane']['attributes']['dwNormalMapId'],'10097')
        self.assertEqual(data['resources']['plane']['attributes']['dwRegionId'],'80042')
        self.assertEqual(union.STAGE['entry_region'],dict(shape='AREA_SHAPE_CIRCLE',x=150530,y=305706,z=79524,radius=300,layer=0))
        points = union.STAGE['scene_npcs']['npcs']
        designer = ET.fromstring(data['resources']['DesignerStats']['xml'])
        original = [(int(n.get('InstanceID')),int(n.get('NPCID')),int(n.get('PosX')),int(n.get('PosY')))
                    for n in designer if n.get('ObjectType')=='MonsterPoint']
        self.assertEqual([(n['instance_id'],n['template_id'],n['position']['x'],n['position']['y']) for n in points],original)
        self.assertEqual(len(points),56)
        self.assertEqual(data['combat'],[])
        self.assertTrue(all(n['attributes']['bFighting']=='FALSE' for n in data['npcs'].values()))
        self.assertEqual(union.STAGE['scene_done'],union.DONE)

    def test_menu_roots_reach_real_leaves_and_original_speech_times(self):
        data = union.DATA
        entries = {n['id']:n for n in json.loads((ROOT/'static/npc/npc_function_entries.json').read_text('utf8'))['rows']}
        menus = {int(n['attributes']['iId']):n for n in data['menus'] if n['attributes'].get('iEntryID')}
        for template,expected in ((10140641,union.CONTINUE),(10140648,union.THANK)):
            pending = [n for n in entries[template]['functions'] if n]
            found = set()
            while pending:
                identity = pending.pop()
                if identity in found:
                    continue
                found.add(identity)
                pending.extend(int(n['attributes']['v']) for n in menus[identity]['children']
                               if n['tag']=='child_idx' and int(n['attributes'].get('v',0)))
            self.assertIn(expected,found)
            self.assertEqual(menus[expected]['attributes']['iFunc_type'],'50')
        common = data['resources']['common']['xml']
        speech_count = 0
        for delay,code,slot in union.AFTERMATH_LINES:
            body = common.split(f'EventFunc_{code} = function',1)[1].split('\nend ',1)[0]
            talk = re.search(r'AddNpcTalkTime\(\d+, "[^"]*", 3, ([\d.]+),',body)
            if talk:
                speech_count += 1
                self.assertEqual(delay,float(talk[1]))
        self.assertEqual(speech_count,7)
        self.assertFalse(data['cinematic']['timeline_verified'])
        self.assertEqual(data['cinematic']['status'],'offline_wait_window')
        for callbacks in data['cinematic']['body_callbacks'].values():
            for code in callbacks:
                self.assertIn(f'EventFunc_{code}',common)

    def test_retained_table_and_archive_bytes_match_original(self):
        data = union.DATA
        rows = [data['resources'][k] for k in ('plane','transfer','event','parent_quest')]+list(data['npcs'].values())+data['menus']
        with open(data['source']['table'],'rb') as source:
            for row in rows:
                source.seek(row['offset'])
                raw = source.read(row['length'])
                self.assertEqual(raw.decode('utf8'),row['xml'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
        for archive_name,keys in (('cache',('DesignerStats','MonsterPointConfig','AreaCfg','SeqPathPoint','public_AreaCfg')),('common_archive',('common',))):
            with open(data['source'][archive_name],'rb') as archive:
                for key in keys:
                    resource = data['resources'][key]
                    archive.seek(resource['archive_offset'])
                    size, = struct.unpack('<I',archive.read(4))
                    raw = zstd.decompress(archive.read(size))
                    self.assertEqual(hashlib.sha256(raw).hexdigest(),resource['sha256'])
                    self.assertEqual(raw.decode('utf8'),resource['xml'])
                    if key!='public_AreaCfg':
                        filename = 'union_common_169777512.lua' if key=='common' else f'union_{key}.xml'
                        self.assertEqual((ROOT/'static/wanxiang_63'/filename).read_bytes(),raw)


class WanxiangUnionTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        import story_wanxiang_main as main
        import story_places as places

        spec = places.SchoolEvent(union.QUEST,union.MAP,union.EVENT,10097,union.MAP,80042,union.DONE)
        self.assertEqual(main.PARENTS[union.QUEST],9901)
        self.assertEqual(main.TASKS[union.QUEST],union.STAGE)
        self.assertEqual(places.SCENES[union.MAP],spec)
        self.assertEqual(places.BY_QUEST[union.QUEST],(union.MAP,spec))
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,6,1152)
        self.game.late_story_load(10097)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=union.QUEST,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
        self.wallets = state.wallets.copy()

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world,self.dungeon)

    def stand(self,area,layer_bias=0,offset=0):
        self.terrain.pos = area['x']+offset,area['y'],area['z'],area['layer']+layer_bias
        return self.poll()

    def saved(self):
        from native_purchase_store import PurchaseStore
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening,self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k!='wanxiang'},self.primary)
        self.assertEqual(state.wallets,self.wallets)
        self.assertTrue(self.game.store.path.is_relative_to(self.game.fixture.root))
        return state

    def enter(self,expected=union.GUIDE):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        self.stand(union.STAGE['entry_region'])
        packets = self.game.session.calendar.force_quick.story.wanxiang.poll()
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(scene['map_id'],union.MAP)
        self.game.late_story_load(union.MAP)
        self.assertIsInstance(self.event,union.WanxiangUnion)
        self.assertEqual(self.event.step,expected)
        self.terrain.pos = scene['x'],scene['y'],scene['z'],scene['layer']
        return packets

    def talk(self,slot):
        from npc_protocol import build_npc_talk_response
        point = self.world.points[str(slot)]
        self.stand(dict(point['position'],layer=point['layer']))
        actor = point['actor']
        packets = self.game.send(0xcdc,struct.pack('>Q',actor))
        self.assertIn(build_npc_talk_response(actor,(),npc_type=point['definition']['type']),packets)
        return actor

    def choose(self,actor,function,expected=-1,params=0):
        from npc_protocol import build_npc_function_response
        packets = self.game.send(0x151a,struct.pack('>QiI',actor,function,params)+bytes(4*params))
        self.assertIn(build_npc_function_response(actor,function,error=expected),packets)
        return packets

    def advance_to(self,step):
        packets = []
        for _ in range(240):
            packets += self.poll()
            if self.event.step==step:
                self.saved()
                return packets
            self.clock.now += 2
        self.fail((self.event.step,step,self.event.lines))

    def follow(self):
        actor = self.talk(4)
        self.choose(actor,union.CONTINUE,0)
        self.stand(union.STAGE['areas']['300004'])
        return self.advance_to(union.CINEMATIC)

    def resume(self,step):
        old,instance = self.event,self.dungeon.context['id']
        self.game.late_story_load(union.MAP)
        self.assertIs(self.event,old)
        self.dungeon.reset()
        self.game.late_story_load(union.MAP)
        self.assertIsNot(self.event,old)
        self.assertEqual(self.event.step,step)
        self.assertEqual(self.dungeon.context['id'],instance)
        self.assertEqual(self.event.next_line,0)
        event = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        for cue in (847140,847177,847186,847250,789308):
            self.assertIn(event.cue(cue),packets)
        if step==union.CINEMATIC:
            self.assertIn(event.cue(event.cinematic_callbacks()[2]),packets)
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],step)
        self.enter(step)

    def test_region_menu_validation_and_follow_reentry(self):
        self.stand(union.STAGE['entry_region'],layer_bias=1)
        self.assertEqual(self.game.session.calendar.force_quick.story.wanxiang.poll(),[])
        self.stand(union.STAGE['entry_region'],offset=301)
        self.assertEqual(self.game.session.calendar.force_quick.story.wanxiang.poll(),[])
        self.enter()
        self.game.submit(union.QUEST,-1)
        self.game.submit(9901,-1)
        self.stand(union.STAGE['areas']['300004'])
        self.assertEqual(self.event.step,union.GUIDE)
        actor = self.talk(4)
        self.choose(actor,union.THANK)
        self.choose(actor,union.CONTINUE,params=1)
        self.choose(actor,union.CONTINUE,0)
        self.choose(actor,union.CONTINUE)
        self.resume(union.FOLLOW)
        self.stand(union.STAGE['areas']['300004'],layer_bias=1)
        self.clock.now += 90
        self.poll()
        self.assertEqual(self.event.step,union.FOLLOW)
        self.stand(union.STAGE['areas']['300004'])
        self.assertEqual(self.event.step,union.CINEMATIC)
        self.saved()

    def test_cinematic_cleanup_wait_and_replay(self):
        self.enter()
        self.follow()
        prepare,play,finish = self.event.cinematic_callbacks()
        packets = [packet for _ in range(4) for packet in self.poll()]
        for cue in (847119,prepare,847140,play):
            self.assertIn(self.event.cue(cue),packets)
        deadline = self.event.next_line
        self.assertAlmostEqual(deadline-self.clock.now,union.DATA['cinematic']['duration'])
        self.clock.now = deadline-.001
        self.poll()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],union.CINEMATIC)
        self.resume(union.CINEMATIC)
        self.game.submit(union.QUEST,-1)
        packets = self.advance_to(union.AFTERMATH)
        for cue in (prepare,play,finish,847177,847186):
            self.assertIn(self.event.cue(cue),packets)
        self.assertEqual(self.event.lines,[])
        self.assertEqual(self.event.line_index,8)
        self.assertEqual(self.event.next_line,0)
        self.saved()

    def test_full_event_speeches_menu_and_delivery(self):
        from static.test_career_session_integration import op
        from native_purchase_store import PurchaseStore
        from native_power4 import inventory_powers
        from unittest.mock import patch

        self.enter()
        self.follow()
        self.advance_to(union.AFTERMATH)
        self.stand(union.STAGE['areas']['300004'])
        actor = self.talk(53)
        self.choose(actor,union.THANK)
        self.resume(union.AFTERMATH)
        packets = self.stand(union.STAGE['areas']['300004'])+self.advance_to(union.QUESTION)
        for delay,code,slot in union.AFTERMATH_LINES:
            actor = self.world.points[str(slot)]['actor'] if slot else 0
            self.assertTrue(self.event.cue(code,actor) in packets,f'缺少原回调{code}')
        self.game.submit(union.QUEST,-1)
        self.resume(union.QUESTION)
        actor = self.talk(53)
        self.choose(actor,union.CONTINUE)
        event = self.event
        before = copy.deepcopy(self.game.store.state)
        live_powers = copy.deepcopy(self.game.session.active[1].bag.effect_handler.powers)
        disk = self.game.store.path.read_bytes()
        deadline = event.next_line
        self.assertEqual((event.step,self.dungeon.context['phase']),(union.QUESTION,'active'))
        for _ in range(2):
            with patch('native_purchase_store.legacy.atomic_replace',
                       side_effect=OSError('union final step save failed')) as write:
                with self.assertRaisesRegex(OSError,'union final step save failed'):
                    self.choose(actor,union.THANK,0)
            write.assert_called_once()
            self.assertIs(self.event,event)
            self.assertEqual(event.next_line,deadline)
            self.assertEqual(self.world.talking,actor)
            self.assertEqual((event.step,self.dungeon.context['phase']),(union.QUESTION,'active'))
            self.assertEqual(self.game.store.state,before)
            self.assertEqual(self.game.store.path.read_bytes(),disk)
            self.assertEqual(PurchaseStore(self.game.store.path,self.game.store.actor,
                                           self.game.store.policies).state,before)
            self.assertEqual(self.game.session.active[1].bag.effect_handler.powers,live_powers)
            self.assertEqual(inventory_powers(live_powers),before.powers)
        self.choose(actor,union.THANK,0)
        self.assertEqual(self.event.step,union.DONE)
        self.assertEqual(self.dungeon.context['phase'],'complete')
        self.game.submit(union.QUEST,-1)
        self.assertIn(0x3fd,map(op,self.poll()))
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],union.DONE)
        self.stand(union.STAGE['entry_region'])
        packets = self.game.session.calendar.force_quick.story.wanxiang.poll()
        self.assertNotIn(0x3fd,map(op,packets))
        self.game.submit(union.QUEST)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'],9901)
        self.game.submit(union.QUEST,-1)
        self.saved()
