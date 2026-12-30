"""大千画境原资源、NPC菜单、对白时长与生产链路验证。"""
import copy
import hashlib
import json
import re
import struct
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from compression import zstd

from build_scene_probe import decode_scene
from native_purchase_store import PurchaseStore
from npc_protocol import build_npc_function_response, build_npc_talk_response
from static import test_story_opening as opening
from static.test_career_session_integration import op
import story_wanxiang_daqian as daqian

ROOT = Path(__file__).resolve().parents[1]


class DaqianSourceTests(unittest.TestCase):
    def test_original_quest_plane_region_and_five_noncombat_entities(self):
        data = daqian.DATA
        self.assertEqual((data['parent'],data['quest'],data['event'],data['map']),(9203,17208,18758,521730))
        quest = ET.fromstring(data['resources']['parent_quest']['xml'].replace('[XlsProp]','XlsProp'))
        targets = [r.attrib for r in quest.iter('request') if 'enumGoal' in r.attrib]
        self.assertEqual(len(targets),1)
        self.assertEqual((targets[0]['enumGoal'],targets[0]['dwGoalParam1']),('QRT_COMPLETE_EVENT','18758'))
        self.assertEqual(targets[0]['szTraceText'],'[PathArea,东君台,10097,300043]')
        self.assertEqual((quest.attrib['nMoneyReward'],quest.attrib['nXiuweiReward']),('1000000','100000'))
        self.assertEqual([(r.attrib['dwItemReward'],r.attrib['nItemRewardCount'],r.attrib['bBinding'])
                          for r in quest.iter('regularItemReward') if r.get('dwItemReward')!='0' and r.get('dwItemReward')],
                         [('8109784','1','true')])
        self.assertIn('dwNormalMapId="10097"',data['resources']['plane']['xml'])
        self.assertEqual(daqian.STAGE['entry_region'],dict(shape='AREA_SHAPE_CIRCLE',x=150562,y=301370,z=79813,radius=300,layer=0))
        self.assertEqual([(n['instance_id'],n['template_id']) for n in daqian.STAGE['scene_npcs']['npcs']],
                         [(4,10140456),(5,10140458),(6,10140457),(7,10140459),(8,10140456)])
        for resource in data['npcs'].values():
            self.assertEqual((resource['attributes']['enumNpcType'],resource['attributes']['bFighting']),('ET_NPC','FALSE'))
        self.assertEqual(data['combat'],[])
        self.assertEqual(daqian.STAGE['scene_done'],daqian.DONE)

    def test_original_menus_and_dialogue_duration(self):
        menus = {int(r['attributes']['iId']):r for r in daqian.DATA['menus'] if 'iEntryID' in r['attributes']}
        for root,child in ((1014045600,daqian.ENTER_WORLD),(1014045602,1014045603),(1014045900,daqian.CONTINUE)):
            self.assertIn({'tag':'child_idx','attributes':{'v':str(child)}},menus[root]['children'])
        self.assertEqual(menus[1014045603]['attributes']['iFunc_type'],'0')
        self.assertEqual({menus[f]['attributes']['iFunc_type'] for f in daqian.FUNCTIONS},{'50'})
        common = (ROOT/daqian.DATA['source']['common']).read_text('utf8')
        for delay,code,slot in (*daqian.BRIEFING_LINES,*daqian.ADDRESS_LINES):
            self.assertIn(f'EventFunc_{code}',common)
            if slot:
                # 以每个函数体单独定位，避免跨函数匹配把相机回调当成对白。
                body = common.split(f'EventFunc_{code} = function',1)[1].split('\nend ',1)[0]
                chat = re.search(r'NPCQuestYell\(param1, (\d+)\)',body)
                self.assertIsNotNone(chat)
                attrs = daqian.DATA['yells'][chat[1]]['attributes']
                self.assertEqual(delay,float(attrs['PopTime']))
            else:
                body = common.split(f'EventFunc_{code} = function',1)[1].split('\nend ',1)[0]
                self_talk = re.search(r'AddSelfTalkTime\([^\n]*?, 3, ([\d.]+),',body)
                if self_talk:
                    self.assertEqual(delay,float(self_talk[1]))

    def test_original_template_static_roots_reach_both_function_leaves(self):
        entries = {row['id']:row for row in json.loads(
            (ROOT/'static/npc/npc_function_entries.json').read_text('utf8'))['rows']}
        menus = {int(row['attributes']['iId']):row for row in daqian.DATA['menus'] if 'iEntryID' in row['attributes']}
        for template,roots,leaf in ((10140456,(1014045600,1014045602),daqian.ENTER_WORLD),
                                    (10140459,(1014045900,),daqian.CONTINUE)):
            self.assertEqual(tuple(f for f in entries[template]['functions'] if f),roots)
            reachable,remaining = set(),list(roots)
            while remaining:
                identity = remaining.pop()
                if identity in reachable:
                    continue
                reachable.add(identity)
                remaining.extend(int(c['attributes']['v']) for c in menus[identity]['children']
                                 if c['tag']=='child_idx' and int(c['attributes'].get('v',0)))
            self.assertIn(leaf,reachable)
            for identity in reachable:
                for child in menus[identity]['children']:
                    if child['tag']=='cond_idx_lst' and 'v' in child['attributes']:
                        self.assertEqual(child['attributes']['v'],'0')
                    if child['tag']=='questCond_lst' and 'iId' in child['attributes']:
                        self.assertEqual(child['attributes']['iId'],'0')

    def test_offline_cinematic_window_retains_original_action_duration_evidence(self):
        movie = daqian.DATA['cinematic']
        self.assertEqual(movie['status'],'offline_action_envelope')
        self.assertFalse(movie['timeline_verified'])
        self.assertEqual(movie['subtitle_ids'],[])
        self.assertEqual(len(movie['actions']),12)
        with open(daqian.DATA['source']['cache'],'rb') as archive:
            for action in movie['actions']:
                archive.seek(action['archive_offset'])
                size, = struct.unpack('<I',archive.read(4))
                raw = zstd.decompress(archive.read(size))
                self.assertEqual(hashlib.sha256(raw).hexdigest(),action['sha256'])
                self.assertEqual(struct.unpack_from('<f',raw,action['duration_offset'])[0],action['duration'])
                self.assertIn(action['name'].encode(),raw)
        self.assertEqual(movie['duration'],round(sum(a['duration'] for a in movie['actions']),1))
        common = (ROOT/daqian.DATA['source']['common']).read_text('utf8')
        for callbacks in movie['body_callbacks'].values():
            for code in callbacks:
                self.assertIn(f'EventFunc_{code}',common)

    def test_retained_source_digests_match_original_table(self):
        data = daqian.DATA
        resources = [data['resources'][k] for k in ('plane','transfer','event','parent_quest')]+list(data['npcs'].values())+list(data['yells'].values())
        with open(data['source']['table'],'rb') as source:
            for r in resources:
                source.seek(r['offset'])
                raw = source.read(r['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),r['sha256'])
                self.assertEqual(raw.decode('utf8'),r['xml'])


class WanxiangDaqianTests(unittest.TestCase):
    def setUp(self):
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,6,1152)
        self.game.late_story_load(10097)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=daqian.QUEST,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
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
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening,self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k!='wanxiang'},self.primary)
        self.assertEqual(state.wallets,self.wallets)
        return state

    def enter(self,expected=0):
        self.stand(daqian.STAGE['entry_region'])
        packets = self.game.session.calendar.force_quick.story.wanxiang.poll()
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(scene['map_id'],daqian.MAP)
        self.game.late_story_load(daqian.MAP)
        self.assertIsInstance(self.event,daqian.WanxiangDaqian)
        self.assertEqual(self.event.step,expected)
        self.terrain.pos = scene['x'],scene['y'],scene['z'],scene['layer']
        return packets

    def talk(self,slot):
        point = self.world.points[str(slot)]
        self.stand(dict(point['position'],layer=point['layer']))
        actor = point['actor']
        packets = self.game.send(0xcdc,struct.pack('>Q',actor))
        self.assertIn(build_npc_talk_response(actor,(),npc_type=point['definition']['type']),packets)
        return actor,packets

    def choose(self,actor,function,expected=-1,params=0):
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

    def reload(self,expected):
        old,instance = self.event,self.dungeon.context['id']
        self.game.late_story_load(daqian.MAP)
        self.assertIs(self.event,old)
        self.dungeon.reset()
        self.game.late_story_load(daqian.MAP)
        self.assertIsNot(self.event,old)
        self.assertEqual(self.event.step,expected)
        self.assertEqual(self.dungeon.context['id'],instance)
        self.assertEqual(self.event.next_line,0)
        self.saved()

    def resume(self,expected):
        self.reload(expected)
        old = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(old.cue(789308),packets)
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],expected)
        self.enter(expected)

    def test_original_region_briefing_choice_and_restart(self):
        self.enter()
        self.stand(daqian.STAGE['areas']['300004'],layer_bias=1)
        self.assertEqual(self.event.step,daqian.ARRIVE)
        self.stand(daqian.STAGE['areas']['300004'])
        self.assertEqual(self.event.step,daqian.BRIEFING)
        self.resume(daqian.BRIEFING)
        self.stand(daqian.STAGE['areas']['300004'])
        self.advance_to(daqian.CHOICE)
        self.game.submit(daqian.QUEST,-1)
        self.game.submit(9203,-1)
        actor,_ = self.talk(8)
        self.choose(actor,daqian.CONTINUE)
        self.choose(actor,daqian.ENTER_WORLD,params=1)
        self.choose(actor,daqian.ENTER_WORLD,0)
        self.choose(actor,daqian.ENTER_WORLD)
        self.assertEqual(self.event.step,daqian.CINEMATIC)
        self.saved()

    def test_cinematic_wait_cleanup_and_reentry_replay_from_checkpoint(self):
        self.enter()
        self.stand(daqian.STAGE['areas']['300004'])
        self.advance_to(daqian.CHOICE)
        actor,_ = self.talk(8)
        self.choose(actor,daqian.ENTER_WORLD,0)
        prepare,play,finish = self.event.cinematic_callbacks()
        packets = [packet for _ in range(8) for packet in self.poll()]
        for cue in (762687,prepare,762609,play):
            self.assertIn(self.event.cue(cue),packets)
        deadline = self.event.next_line
        self.assertAlmostEqual(deadline-self.clock.now,daqian.DATA['cinematic']['duration'])
        self.clock.now = deadline-.001
        self.poll()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],daqian.CINEMATIC)
        movie = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        for cue in (finish,762640,762655,763091,789308):
            self.assertIn(movie.cue(cue),packets)
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],daqian.CINEMATIC)
        self.enter(daqian.CINEMATIC)
        self.reload(daqian.CINEMATIC)
        self.game.submit(daqian.QUEST,-1)
        self.game.submit(9203,-1)
        packets = self.advance_to(daqian.AFTERMATH)
        for cue in (prepare,play,finish,762640,762655,763091):
            self.assertIn(self.event.cue(cue),packets)

    def test_full_event_completes_and_returns_to_public_map(self):
        self.enter()
        self.stand(daqian.STAGE['areas']['300004'])
        self.advance_to(daqian.CHOICE)
        actor,_ = self.talk(8)
        self.choose(actor,daqian.ENTER_WORLD,0)
        self.advance_to(daqian.AFTERMATH)
        self.stand(daqian.STAGE['areas']['300005'])
        self.advance_to(daqian.QUESTION)
        actor,_ = self.talk(7)
        self.choose(actor,daqian.CONTINUE,0)
        self.advance_to(daqian.DONE)
        self.game.submit(daqian.QUEST,-1)
        self.game.submit(9203,-1)
        self.assertIn(0x3fd,map(op,self.poll()))
        self.game.late_story_load(10097)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],daqian.DONE)
        self.game.submit(daqian.QUEST)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'],9203)
        self.game.submit(daqian.QUEST,-1)
        self.game.submit(9203)
        self.wallets.update(bound_silver=self.wallets.get('bound_silver',0)+1000000,
                            xiuwei=self.wallets.get('xiuwei',0)+100000)
        self.assertEqual(self.saved().story_opening['wanxiang']['quest'],9204)
        self.game.submit(daqian.QUEST,-1)
        self.game.submit(9203,-1)
        self.saved()
