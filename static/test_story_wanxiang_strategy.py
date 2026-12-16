"""月下定策原资源及隔离角色生产链路验证；不替换生产路由。"""
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET

from compression import zstd
import story_wanxiang_strategy as strategy

ROOT = Path(__file__).resolve().parents[1]


class StrategySourceTests(unittest.TestCase):
    def test_plane_transfer_public_and_local_regions(self):
        data,stage = strategy.DATA,strategy.STAGE
        self.assertEqual((data['quest'],data['parent'],data['event'],data['map']),
                         (17256,9901,18771,521742))
        plane = data['resources']['plane']['attributes']
        self.assertEqual((plane['dwNormalMapId'],plane['dwRegionId']),('10097','80041'))
        self.assertEqual(stage['entry_region'],dict(shape='AREA_SHAPE_CIRCLE',x=219812,y=238891,
                                                   z=31478,radius=300,layer=0))
        self.assertEqual(data['resources']['transfer']['attributes']['Direction'],'180')
        self.assertEqual(stage['targets'],[dict(index=1,kind='QRT_COMPLETE_EVENT',target=18771,
                                                second=0,instance=300046)])
        self.assertEqual((stage['scene_map'],stage['scene_done']),(strategy.MAP,strategy.DONE))
        self.assertNotIn('guide',stage)
        self.assertEqual({a['layer'] for a in stage['areas'].values()},{1})

    def test_original_npcs_designer_slots_and_noncombat_contract(self):
        data,stage = strategy.DATA,strategy.STAGE
        self.assertEqual([(p['instance_id'],p['template_id']) for p in stage['scene_npcs']['npcs']],
            [(4,10140636),(5,10140634),(6,10140635),(7,10140633),
             (8,10140633),(9,10140637),(10,10140638),(11,10140640)])
        designer = ET.fromstring(data['resources']['DesignerStats']['xml'])
        points = {int(p.get('InstanceID')):p for p in designer if p.get('ObjectType') == 'MonsterPoint'}
        for p in stage['scene_npcs']['npcs']:
            original = points[p['instance_id']]
            self.assertEqual((p['position']['x'],p['position']['y']),
                             (int(original.get('PosX')),int(original.get('PosY'))))
        for r in data['npcs'].values():
            self.assertEqual((r['attributes']['enumNpcType'],r['attributes']['bFighting']),('ET_NPC','FALSE'))
        self.assertEqual(stage['scene_npcs']['definitions']['10140634']['avatar_id'],770001262)
        self.assertEqual((data['combat'],stage['battle_waves']),([],[]))
        self.assertEqual(stage['tracks']['90004'][1],[221791,241498,31914,1,130,0,False])

    def test_original_menu_roots_and_all_five_functions(self):
        menus = {int(m['attributes']['iId']):m for m in strategy.DATA['menus']}
        entries = {r['id']:r for r in json.loads((ROOT/'static/npc/npc_function_entries.json').read_text('utf8'))['rows']}
        for template,leaf,group in ((10140636,strategy.CONTINUE,11),(10140637,strategy.TANG,63),
                (10140638,strategy.SHEN,70),(10140640,strategy.GIVE_COURT,71),(10140640,strategy.KEEP_MAP,71)):
            remaining = [f for f in entries[template]['functions'] if f]
            reachable = set()
            while remaining:
                current = remaining.pop()
                if current in reachable:
                    continue
                reachable.add(current)
                remaining.extend(int(c['attributes']['v']) for c in menus[current]['children']
                                 if c['tag'] == 'child_idx' and int(c['attributes'].get('v',0)))
            self.assertIn(leaf,reachable)
            self.assertEqual((menus[leaf]['attributes']['iFunc_type'],menus[leaf]['attributes']['iEvent_group']),
                             ('50',str(group)))
        self.assertEqual(len(strategy.FUNCTIONS),5)

    def test_original_dialogue_delays_and_every_callback_retained(self):
        common = (ROOT/strategy.DATA['source']['common']).read_text('utf8')
        lines = (*strategy.GREETING_LINES,*strategy.BACKGROUND_LINES,*strategy.DEBATE_LINES,*strategy.FINALE_LINES)
        for delay,code,slot in lines:
            body = common.split(f'EventFunc_{code} = function',1)[1].split('end ',1)[0]
            talk = re.search(r'Add(?:Self|Npc)TalkTime\([^\n]+, 3, ([\d.]+),',body)
            if talk:
                self.assertEqual(delay,float(talk[1]),code)
        callbacks = {int(x) for x in re.findall(r'^ClientFuncTable\.[^ \n]*EventFunc_(\d+) = function',common,re.M)}
        used = {code for _,code,_ in lines}|{789235,847082,789240,797697,799702,793005,799762,847001,847053,789308}
        self.assertEqual(callbacks,used)
        self.assertIn('OpenFullScreenWebBrowserWithUrl(325, 18771, false)',common)
        video = strategy.DATA['scheduling']['video']
        self.assertEqual(video['status'],'original_browser_callback')
        self.assertNotIn('duration',video)

    def test_original_table_and_sfc_frame_digests(self):
        data = strategy.DATA
        rows = [data['resources'][k] for k in ('plane','transfer','event')]+list(data['npcs'].values())+data['menus']
        with open(data['source']['table'],'rb') as source:
            for r in rows:
                source.seek(r['offset'])
                raw = source.read(r['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),r['sha256'])
                self.assertEqual(raw.decode('utf8'),r['xml'])
        for name in ('DesignerStats','MonsterPointConfig','AreaCfg','SeqPathPoint','public_AreaCfg','Common'):
            r = data['resources'][name]
            archive = ROOT.parents[1]/'SFC/Common.sfc' if name == 'Common' else Path(data['source']['cache'])
            with archive.open('rb') as source:
                source.seek(r['archive_offset'])
                size, = struct.unpack('<I',source.read(4))
                raw = zstd.decompress(source.read(size))
            self.assertEqual(hashlib.sha256(raw).hexdigest(),r['sha256'])
            self.assertEqual(raw.decode('utf8'),r['xml'])


class WanxiangStrategyTests(unittest.TestCase):
    def setUp(self):
        from story_places import SCENES
        from story_wanxiang_main import TASKS
        self.assertTrue(strategy.MAP in SCENES,'父级尚未挂接story_places.SCENES，不能声称已集成')
        self.assertEqual(TASKS[strategy.QUEST],strategy.STAGE)
        from static import test_story_opening as opening
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,6,1152)
        self.game.late_story_load(10097)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=strategy.QUEST,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k != 'wanxiang'}
        self.wallets = state.wallets.copy()

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world,self.dungeon)

    def stand(self,point,layer_bias=0,offset=0):
        self.terrain.pos = point['x']+offset,point['y'],point['z'],point['layer']+layer_bias
        return self.poll()

    def saved(self):
        from native_purchase_store import PurchaseStore
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening,self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k != 'wanxiang'},self.primary)
        self.assertEqual(state.wallets,self.wallets)
        return state

    def enter(self,expected=0):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        self.stand(strategy.STAGE['entry_region'])
        packets = self.game.session.calendar.force_quick.story.wanxiang.poll()
        scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.assertEqual(scene['map_id'],strategy.MAP)
        self.game.late_story_load(strategy.MAP)
        self.assertIsInstance(self.event,strategy.WanxiangStrategy)
        self.assertEqual(self.event.step,expected)
        self.terrain.pos = scene['x'],scene['y'],scene['z'],scene['layer']
        return packets

    def talk(self,slot):
        from npc_protocol import build_npc_talk_response
        p = self.world.points[str(slot)]
        self.stand(dict(p['position'],layer=p['layer']))
        actor = p['actor']
        packets = self.game.send(0xcdc,struct.pack('>Q',actor))
        self.assertIn(build_npc_talk_response(actor,(),npc_type=p['definition']['type']),packets)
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
            if self.event.step == step:
                self.saved()
                return packets
            self.clock.now += 2
        self.fail((self.event.step,step,self.event.lines))

    def video(self):
        self.enter()
        self.stand(strategy.STAGE['areas']['300004'])
        self.advance_to(strategy.ASSEMBLE)
        self.stand(strategy.STAGE['areas']['300005'])
        return self.advance_to(strategy.VIDEO)

    def resume(self,step):
        old,instance = self.event,self.dungeon.context['id']
        self.dungeon.reset()
        self.game.late_story_load(strategy.MAP)
        self.assertIsNot(self.event,old)
        self.assertEqual((self.event.step,self.dungeon.context['id']),(step,instance))
        self.assertEqual(self.event.next_line,0)
        cleanup = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(cleanup.cue(789308),packets)
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],step)
        self.enter(step)

    def test_regions_layer_and_interrupted_dialogue_replays(self):
        area = strategy.STAGE['entry_region']
        self.stand(area,layer_bias=1)
        self.assertEqual(self.game.session.calendar.force_quick.story.wanxiang.poll(),[])
        self.stand(area,offset=301)
        self.assertEqual(self.game.session.calendar.force_quick.story.wanxiang.poll(),[])
        self.enter()
        self.stand(strategy.STAGE['areas']['300004'],layer_bias=-1)
        self.assertEqual(self.event.step,strategy.ARRIVE)
        self.stand(strategy.STAGE['areas']['300004'])
        self.assertEqual(self.event.step,strategy.GREETING)
        packets = []
        for _ in range(3):
            packets += self.poll()
        self.assertIn(self.event.cue(799657),packets)
        self.clock.now = self.event.next_line-.001
        self.poll()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],strategy.GREETING)
        self.resume(strategy.GREETING)
        self.stand(strategy.STAGE['areas']['300004'])
        self.advance_to(strategy.ASSEMBLE)

    def test_video_waits_for_original_menu_and_replays_after_interruption(self):
        self.video()
        packets = self.poll()
        self.assertIn(self.event.cue(799702),packets)
        self.assertTrue(self.event.video_opened)
        self.game.submit(strategy.QUEST,-1)
        self.game.submit(9901,-1)
        for _ in range(4):
            self.clock.now += 3600
            self.poll()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],strategy.VIDEO)
        self.resume(strategy.VIDEO)
        self.assertFalse(self.event.video_opened)
        self.assertIn(self.event.cue(799702),self.poll())
        self.choose(self.world.points['4']['actor'],strategy.CONTINUE)
        self.choose(self.talk(5),strategy.CONTINUE)
        actor = self.talk(4)
        point = dict(self.world.points['4']['position'],layer=1)
        self.stand(point,layer_bias=-1)
        self.choose(actor,strategy.CONTINUE)
        self.stand(point,offset=301)
        self.choose(actor,strategy.CONTINUE)
        self.stand(point)
        self.choose(actor,strategy.CONTINUE,params=1)
        self.choose(actor,strategy.TANG)
        self.choose(actor,strategy.CONTINUE,0)
        self.choose(actor,strategy.CONTINUE)
        self.advance_to(strategy.DISCUSS)

    def complete(self,first,decision):
        self.video()
        self.poll()
        self.choose(self.talk(4),strategy.CONTINUE,0)
        self.advance_to(strategy.DISCUSS)
        functions = ((9,strategy.TANG),(10,strategy.SHEN))
        slot,function = functions[first]
        actor = self.talk(slot)
        self.choose(actor,function,0)
        partial = strategy.DISCUSS+(1 if first == 0 else 2)
        self.assertEqual(self.event.step,partial)
        self.choose(actor,function)
        self.resume(partial)
        slot,function = functions[1-first]
        self.choose(self.talk(slot),function,0)
        self.assertEqual(self.event.step,strategy.BOTH)
        self.advance_to(strategy.DECISION)
        actor = self.talk(11)
        self.choose(actor,strategy.CONTINUE)
        self.choose(actor,decision,0)
        self.choose(actor,decision)
        self.assertEqual(self.event.step,strategy.FINALE)
        self.resume(strategy.FINALE)
        self.stand(dict(self.world.points['11']['position'],layer=1))
        packets = self.advance_to(strategy.DONE)
        self.assertIn(self.event.cue(847071),packets)
        self.assertEqual(self.saved().travel['instance']['phase'],'complete')
        self.game.submit(strategy.QUEST,-1)
        from static.test_career_session_integration import op
        self.assertIn(0x3fd,[op(p) for p in self.poll()])
        self.game.late_story_load(10097)
        self.assertIsNone(self.saved().travel['instance'])
        self.game.submit(strategy.QUEST)
        self.assertEqual(self.game.store.state.story_opening['wanxiang']['quest'],17257)
        self.game.submit(strategy.QUEST,-1)

    def test_tang_then_shen_and_court_choice(self):
        self.complete(0,strategy.GIVE_COURT)

    def test_shen_then_tang_and_keep_choice(self):
        self.complete(1,strategy.KEEP_MAP)


if __name__ == '__main__':
    unittest.main()
