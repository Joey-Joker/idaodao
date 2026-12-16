"""金光云海原资源及临时隔离角色的正式接线回放，不替换生产注册。"""
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET

from compression import zstd
import entity_protocol as wire
import story_wanxiang_cloudsea as cloudsea

ROOT = Path(__file__).resolve().parents[1]


class CloudseaSourceTests(unittest.TestCase):
    def test_plane_entry_event_and_parent_goal(self):
        d = cloudsea.DATA
        self.assertEqual((d['quest'],d['parent'],d['event'],d['map']),(64016,41603,27005,260810))
        p = d['resources']['plane']['attributes']
        self.assertEqual((p['dwMapId'],p['dwNormalMapId'],p['dwRegionId'],p['dwEnterCheckIndex']),
                         ('260810','10007','80237','24197'))
        self.assertEqual(d['resources']['entercheck']['attributes']['Cond1Param1'],'64016')
        self.assertEqual(d['resources']['event']['attributes']['MapID'],'260810')
        self.assertEqual(cloudsea.STAGE['entry_region'],dict(shape='AREA_SHAPE_CIRCLE',
            x=231092,y=276931,z=82662,radius=200,layer=0))
        self.assertEqual(cloudsea.entry_location(0),dict(map_id=260810,x=231320,y=276891,z=82658,
            layer=0,direction=__import__('math').radians(72)))
        for step,area in ((cloudsea.TEMPLE,'300005'),(cloudsea.PROMISE,'300005'),
                          (cloudsea.PLATFORM,'300006'),(cloudsea.VISION,'300006')):
            self.assertEqual({k:cloudsea.entry_location(step)[k] for k in ('x','y','z','layer')},
                             {k:cloudsea.STAGE['areas'][area][k] for k in ('x','y','z','layer')})
        q = ET.fromstring(d['resources']['parent_quest']['xml'].replace('[XlsProp]','XlsProp'))
        requests = [n for n in q.iter('request') if n.get('enumGoal')]
        self.assertEqual([(n.get('enumGoal'),n.get('dwGoalParam1')) for n in requests],
                         [('QRT_COMPLETE_EVENT','27005'),('QRT_WAIT','1')])
        self.assertTrue(all(not n.get('finishEvent') for n in requests))
        self.assertEqual(cloudsea.STAGE['scene_done'],cloudsea.DONE)

    def test_exact_sfc_paths_and_all_retained_original_bytes(self):
        from static.dungeons.build_all_map_asset_bindings import original_path_hash
        resources = cloudsea.DATA['resources']
        with Path(cloudsea.DATA['source']['cache']).open('rb') as f:
            _,version,n = struct.unpack('<III',f.read(12))
            self.assertEqual(version,4)
            index = dict(struct.iter_unpack('<QI',f.read(n*12)))
            for name in ('DesignerStats','MonsterPointConfig','AreaCfg','SeqPathPoint','EntityPointConfig'):
                r = resources[name]
                self.assertEqual(index[original_path_hash(r['original_path'])],r['archive_offset'])
                self.assertIn('planes_260810',r['original_path'])
        for r in resources.values():
            if 'archive_offset' in r:
                with Path(r['archive']).open('rb') as f:
                    f.seek(r['archive_offset'])
                    size, = struct.unpack('<I',f.read(4))
                    raw = zstd.decompress(f.read(size))
                self.assertEqual(raw,r['xml'].encode('utf8'))
                self.assertEqual(hashlib.sha256(raw).hexdigest(),r['sha256'])
        rows = [r for r in resources.values() if 'offset' in r]
        rows += list(cloudsea.DATA['npcs'].values())+list(cloudsea.DATA['entities'].values())+cloudsea.DATA['menus']
        with Path(cloudsea.DATA['source']['table']).open('rb') as f:
            for r in rows:
                f.seek(r['offset'])
                raw = f.read(r['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),r['sha256'])
                self.assertEqual(raw.decode('utf8'),r['xml'])

    def test_designer_objects_skills_npcs_and_route(self):
        d,s = cloudsea.DATA,cloudsea.STAGE
        designer = ET.fromstring(d['resources']['DesignerStats']['xml'])
        objects = {int(p.get('InstanceID')):p for p in designer if p.get('ObjectType') == 'EntityPoint'}
        self.assertEqual([(o['instance'],o['template'],o['skill'],o['duration_ms'],o['radius']) for o in s['objects']],
                         [(40004,2450031,930263,1000,200),(40005,2450032,930262,1000,400)])
        for o in s['objects']:
            p = objects[o['instance']]
            self.assertEqual(int(p.get('NPCID')),o['template'])
            self.assertEqual((int(p.get('PosX')),int(p.get('PosY'))),tuple(o['position'][:2]))
            self.assertEqual(o['layer'],0)
        self.assertEqual([(p['instance_id'],p['template_id']) for p in s['scene_npcs']['npcs']],
                         [(5,10150119),(7,10150117),(8,10150120),(12,10150121),
                          (13,10150118),(14,10150131),(17,10150132)])
        self.assertTrue(all(r['attributes']['bFighting'] == 'FALSE' for r in d['npcs'].values()))
        self.assertEqual(s['tracks']['90004'],[[230801,278521,82699,0,150,0,False],
                                               [231017,278783,82693,0,150,0,False]])
        self.assertEqual((d['combat'],s['battle_waves']),([],[]))

    def test_original_dialogue_durations_actors_and_complete_callback_set(self):
        text = cloudsea.DATA['resources']['Common']['xml']
        templates = {p['instance_id']:p['template_id'] for p in cloudsea.STAGE['scene_npcs']['npcs']}
        emitted = {code for lines in cloudsea.LINES.values() for _,code,_ in lines}
        emitted.update((848502,848574,848402,848121,849436))
        original = set(map(int,re.findall(' = ClientFuncTable[.]xr_jgyh_27005_stage01_EventFunc_([0-9]+)',text)))
        self.assertEqual(len(original),52)
        self.assertEqual(emitted,original)
        for lines in cloudsea.LINES.values():
            for duration,code,slot in lines:
                start = text.index(f'ClientFuncTable.xr_jgyh_27005_stage01_EventFunc_{code} = function')
                body = text[start:].split(chr(10)+'end',1)[0]
                talk = re.search('AddNpcTalkTime[(]([0-9]+),.*?, 3, ([0-9.]+),',body)
                own = re.search('AddSelfTalkTime[(].*?, 3, ([0-9.]+),',body)
                if talk:
                    self.assertEqual(templates[slot],int(talk[1]))
                    self.assertEqual(duration,float(talk[2]))
                elif own:
                    self.assertEqual((slot,duration),(0,float(own[1])))
        self.assertIn('PlaySequenceEmotionAnim(param1, 5021',text)
        self.assertIn((0,848829,12),cloudsea.PROMISE_LINES)

    def test_original_menu_video_and_no_invented_kaifeng_transfer(self):
        menus = {int(r['attributes']['iId']):r for r in cloudsea.DATA['menus']}
        self.assertEqual([int(c['attributes']['v']) for c in menus[1015013100]['children']
                          if c['tag']=='child_idx' and int(c['attributes'].get('v',0))],[1015013101])
        self.assertEqual([int(c['attributes']['v']) for c in menus[1015013101]['children']
                          if c['tag']=='child_idx' and int(c['attributes'].get('v',0))],[cloudsea.CONTINUE])
        self.assertEqual(menus[cloudsea.CONTINUE]['attributes']['iFunc_type'],'50')
        self.assertEqual(menus[cloudsea.CONTINUE]['attributes']['iEvent_group_id'],'11')
        text = cloudsea.DATA['resources']['Common']['xml']
        self.assertIn('OpenFullScreenWebBrowserWithUrl(320, 27005, false)',text)
        apis = set(re.findall('qs[.]([A-Za-z_0-9]+)',text))
        self.assertFalse(any('transfer' in name.lower() or 'teleport' in name.lower() for name in apis))
        self.assertEqual(cloudsea.DATA['scheduling']['video']['status'],'original_browser_callback_with_offline_resume')


def continue_cloudsea(case, h, world, dungeon, terrain, clock):
    from build_scene_probe import decode_scene
    from native_power4 import inventory_powers
    from native_purchase_store import PurchaseStore
    from static.test_career_session_integration import op

    case.assertIs(world, h.session.npcs)
    case.assertIs(dungeon, h.session.dungeon)
    case.assertIs(h.store, h.session.active[2].store)
    case.assertEqual((h.store.state.story_opening['wanxiang']['quest'],
                      h.store.state.story_opening['wanxiang']['bits']), (64016, 0))
    case.assertEqual(world.map_id, cloudsea.MAP)
    case.assertTrue(h.session.scene_ready)
    case.assertIsInstance(dungeon.school_event, cloudsea.WanxiangCloudsea)
    case.assertEqual(dungeon.school_event.step, cloudsea.ARRIVE)
    case.assertIsNone(h.store.state.travel['pending'])
    owner, path, root = h.role['actor_id'], h.store.path, h.fixture.root
    primary = copy.deepcopy({k:v for k,v in h.store.state.story_opening.items() if k != 'wanxiang'})
    wallets, items = copy.deepcopy(h.store.state.wallets), copy.deepcopy(h.store.state.items)

    def saved():
        state = PurchaseStore(h.store.path, h.store.actor, h.store.policies).state
        case.assertEqual(state, h.store.state)
        case.assertEqual((h.role['actor_id'], h.store.actor, h.store.path, h.fixture.root),
                         (owner, owner, path, root))
        case.assertEqual(inventory_powers(h.session.active[1].bag.effect_handler.powers), state.powers)
        case.assertEqual({k:v for k,v in state.story_opening.items() if k != 'wanxiang'}, primary)
        case.assertEqual(state.wallets, wallets)
        case.assertEqual(state.items, items)
        return state

    def reject(qid):
        before, raw = copy.deepcopy(saved()), h.store.path.read_bytes()
        h.submit(qid, -1)
        case.assertEqual(h.store.state, before)
        case.assertEqual(h.store.path.read_bytes(), raw)
        saved()

    def poll():
        return h.late_story_poll(world,dungeon)

    def stand(p,layer_bias=0,offset=0):
        terrain.pos = p['x']+offset,p['y'],p['z'],p['layer']+layer_bias
        return poll()

    def advance_to(expected):
        packets = []
        for _ in range(120):
            packets += poll()
            if h.store.state.story_opening['wanxiang']['bits'] == expected:
                saved()
                return packets
            clock.now += 1
        case.fail((dungeon.school_event.step,expected,dungeon.school_event.lines))

    def activate(*selected):
        owner = h.store.actor
        return h.send(wire.ACTIVATE_REQ,struct.pack('>i',len(selected))+
                              struct.pack('>'+'Q'*len(selected),*selected)+struct.pack('>Q',owner))

    def spawn_object():
        poll()
        case.assertIsNotNone(dungeon.school_event.entity)
        return dungeon.school_event.entity,dungeon.school_event.collection_object

    def collect_object():
        entity,obj = spawn_object()
        terrain.pos = (*obj.position,obj.layer)
        poll()
        case.assertIn(wire.build_collect_phase(obj.skill,h.store.actor,entity.actor,2,obj.duration_ms),
                      activate(entity.actor))
        clock.now += obj.duration_ms/1000-.001
        before = dungeon.school_event.step
        poll()
        case.assertEqual(saved().story_opening['wanxiang']['bits'],before)
        clock.now += .002
        packets = poll()
        case.assertIn(wire.build_activate_notify(entity.actor,h.store.actor,0),packets)
        case.assertEqual(dungeon.school_event.step,before+1)
        saved()
        return packets

    def reach_temple():
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        stand(cloudsea.STAGE['areas']['300004'])
        advance_to(cloudsea.HEAL)
        collect_object()
        instance = dungeon.context['id']
        packets = advance_to(cloudsea.TEMPLE)
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        case.assertEqual(dungeon.context['id'],instance)
        case.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['z']),
                         (260810,162377,317288,94366))
        case.assertEqual(saved().travel['pending']['target']['map_id'],260810)
        h.late_story_load(cloudsea.MAP)
        terrain.pos = scene['x'],scene['y'],scene['z'],scene['layer']
        case.assertEqual(dungeon.school_event.step,cloudsea.TEMPLE)
        return packets

    def talk(slot=14):
        from npc_protocol import build_npc_talk_response
        p = world.points[str(slot)]
        stand(dict(p['position'],layer=p['layer']))
        actor = p['actor']
        packets = h.send(0xcdc,struct.pack('>Q',actor))
        case.assertIn(build_npc_talk_response(actor,(),npc_type=p['definition']['type']),packets)
        return actor

    def choose(actor,expected=-1,params=0):
        from npc_protocol import build_npc_function_response
        packets = h.send(0x151a,struct.pack('>QiI',actor,cloudsea.CONTINUE,params)+bytes(4*params))
        case.assertIn(build_npc_function_response(actor,cloudsea.CONTINUE,error=expected),packets)
        return packets

    def open_video():
        packets = []
        for _ in range(10):
            packets += poll()
            if dungeon.school_event.video_opened:
                break
        case.assertTrue(dungeon.school_event.video_opened)
        case.assertIn(dungeon.school_event.cue(849451),packets)
        return packets

    saved()
    reach_temple()
    stand(cloudsea.STAGE['areas']['300005'])
    advance_to(cloudsea.PLATFORM)
    stand(cloudsea.STAGE['areas']['300006'])
    advance_to(cloudsea.CERTIFY)
    actor = talk()
    choose(actor,params=1)
    choose(actor,expected=0)
    case.assertEqual(dungeon.school_event.step,cloudsea.TAKE)
    collect_object()
    open_video()
    clock.now += 3600
    poll()
    case.assertEqual(saved().story_opening['wanxiang']['bits'],cloudsea.VISION)
    reject(cloudsea.QUEST)
    actor = talk()
    choose(actor,expected=0)
    choose(actor)
    advance_to(cloudsea.DONE)
    case.assertEqual(saved().travel['instance']['phase'],'complete')
    reject(cloudsea.QUEST)
    case.assertIn(0x3fd,map(op,poll()))
    h.late_story_load(10007)
    case.assertEqual(saved().story_opening['wanxiang']['bits'],cloudsea.DONE)
    case.assertIsNone(saved().travel['instance'])
    h.submit(cloudsea.QUEST)
    case.assertEqual(saved().story_opening['wanxiang']['quest'],64017)
    reject(cloudsea.QUEST)
    case.assertEqual(world.map_id,10007)
    saved()
    since = saved().story_opening['wanxiang']['since']
    clock.now = since+1-.001
    reject(64017)
    cold_state = copy.deepcopy(saved())
    identity = tuple(h.role[key] for key in ('actor_id', 'career', 'level'))
    h.session.close(release_connection=False)
    h.session = h.fixture.session = h.fixture.fresh()
    case.addCleanup(h.session.close, release_connection=False)
    h.fixture.login(h.session)
    packets = h.fixture.select(h.session,h.role)
    scene = decode_scene(next(packet for packet in packets if op(packet) == 0x3fd))
    case.assertEqual((scene['actor'], scene['map_id']), (owner, 10007))
    h.store = h.session.active[2].store
    h.role = h.session.role
    world,dungeon = h.session.npcs,h.session.dungeon
    world.terrain = dungeon.terrain = terrain
    terrain.pos = tuple(scene[key] for key in ('x', 'y', 'z', 'layer'))
    dungeon.clock = clock
    story = h.session.calendar.force_quick.story
    story.quick.clock = clock
    packets.extend(h.late_story_load(10007))
    cold = saved()
    for field in ('story_opening', 'wallets', 'items', 'equipped', 'actor_experience', 'skill_books', 'powers'):
        case.assertEqual(getattr(cold, field), getattr(cold_state, field))
    case.assertEqual(tuple(h.role[key] for key in ('actor_id', 'career', 'level')), identity)
    case.assertIn(0x6c3,map(op,packets))
    case.assertEqual((saved().story_opening['wanxiang']['quest'],
                      saved().story_opening['wanxiang']['bits']),(64017,0))
    case.assertEqual(story.wanxiang.poll(),[])
    reject(64017)
    clock.now = since+1
    case.assertTrue(story.wanxiang.poll())
    case.assertEqual(saved().story_opening['wanxiang']['bits'],1)
    h.submit(64017)
    case.assertEqual(saved().story_opening['wanxiang']['quest'],41603)
    reject(64017)
    before_parent = copy.deepcopy(saved())
    h.submit(41603)
    for field in ('wallets', 'items', 'equipped', 'actor_experience', 'skill_books', 'powers'):
        case.assertEqual(getattr(h.store.state, field), getattr(before_parent, field))
    case.assertEqual(saved().story_opening['wanxiang']['quest'],64018)
    reject(41603)
    reject(41604)
    saved()
    case.assertEqual((h.store.state.story_opening['wanxiang']['quest'], h.store.state.story_opening['wanxiang']['bits']), (64018, 0))
    case.assertEqual(world.map_id, 10007)
    case.assertIsNone(h.store.state.travel['pending'])
    case.assertIsNone(h.store.state.travel['instance'])
    saved()
    return world, dungeon


class WanxiangCloudseaTests(unittest.TestCase):
    def setUp(self):
        from story_places import SCENES
        from story_wanxiang_main import TASKS
        self.assertIn(cloudsea.MAP,SCENES,'需要父级正式SCENES注册')
        self.assertEqual(TASKS[cloudsea.QUEST],cloudsea.STAGE)
        from static import test_story_opening as opening
        self.game = opening.OpeningTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.world,self.dungeon,self.terrain,self.clock = self.game.late_story_fixture(17959,6,260808)
        self.game.late_story_load(10007)
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'].update(quest=cloudsea.QUEST,bits=0)
        self.game.store._commit(state)
        self.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
        self.wallets = state.wallets.copy()

    @property
    def event(self):
        return self.dungeon.school_event

    def poll(self):
        return self.game.late_story_poll(self.world,self.dungeon)

    def saved(self):
        from native_purchase_store import PurchaseStore
        state = PurchaseStore(self.game.store.path,self.game.store.actor,self.game.store.policies).state
        self.assertEqual(state.story_opening,self.game.store.state.story_opening)
        self.assertEqual({k:v for k,v in state.story_opening.items() if k!='wanxiang'},self.primary)
        self.assertEqual(state.wallets,self.wallets)
        return state

    def stand(self,p,layer_bias=0,offset=0):
        self.terrain.pos = p['x']+offset,p['y'],p['z'],p['layer']+layer_bias
        return self.poll()

    def enter(self,expected=0):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        self.stand(cloudsea.STAGE['entry_region'])
        packets = self.game.session.calendar.force_quick.story.wanxiang.poll()
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(scene['map_id'],cloudsea.MAP)
        target = cloudsea.entry_location(expected)
        self.assertEqual(tuple(scene[k] for k in ('x','y','z','layer')),
                         tuple(target[k] for k in ('x','y','z','layer')))
        self.game.late_story_load(cloudsea.MAP)
        self.assertTrue(self.world.ready,'私图NPC目录未注册')
        self.assertIsInstance(self.event,cloudsea.WanxiangCloudsea)
        self.assertIs(self.dungeon.scene_collection,self.event)
        self.assertEqual(self.event.step,expected)
        self.terrain.pos = scene['x'],scene['y'],scene['z'],scene['layer']
        return packets

    def advance_to(self,expected):
        packets = []
        for _ in range(120):
            packets += self.poll()
            if self.game.store.state.story_opening['wanxiang']['bits'] == expected:
                self.saved()
                return packets
            self.clock.now += 1
        self.fail((self.event.step,expected,self.event.lines))

    def activate(self,*selected):
        owner = self.game.store.actor
        return self.game.send(wire.ACTIVATE_REQ,struct.pack('>i',len(selected))+
                              struct.pack('>'+'Q'*len(selected),*selected)+struct.pack('>Q',owner))

    def spawn_object(self):
        self.poll()
        self.assertIsNotNone(self.event.entity)
        return self.event.entity,self.event.collection_object

    def collect_object(self):
        entity,obj = self.spawn_object()
        self.terrain.pos = (*obj.position,obj.layer)
        self.poll()
        self.assertIn(wire.build_collect_phase(obj.skill,self.game.store.actor,entity.actor,2,obj.duration_ms),
                      self.activate(entity.actor))
        self.clock.now += obj.duration_ms/1000-.001
        before = self.event.step
        self.poll()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],before)
        self.clock.now += .002
        packets = self.poll()
        self.assertIn(wire.build_activate_notify(entity.actor,self.game.store.actor,0),packets)
        self.assertEqual(self.event.step,before+1)
        self.saved()
        return packets

    def reach_temple(self):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        self.enter()
        self.stand(cloudsea.STAGE['areas']['300004'])
        self.advance_to(cloudsea.HEAL)
        self.collect_object()
        instance = self.dungeon.context['id']
        packets = self.advance_to(cloudsea.TEMPLE)
        scene = decode_scene(next(p for p in packets if op(p)==0x3fd))
        self.assertEqual(self.dungeon.context['id'],instance)
        self.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['z']),
                         (260810,162377,317288,94366))
        self.assertEqual(self.saved().travel['pending']['target']['map_id'],260810)
        self.game.late_story_load(cloudsea.MAP)
        self.terrain.pos = scene['x'],scene['y'],scene['z'],scene['layer']
        self.assertEqual(self.event.step,cloudsea.TEMPLE)
        return packets

    def talk(self,slot=14):
        from npc_protocol import build_npc_talk_response
        p = self.world.points[str(slot)]
        self.stand(dict(p['position'],layer=p['layer']))
        actor = p['actor']
        packets = self.game.send(0xcdc,struct.pack('>Q',actor))
        self.assertIn(build_npc_talk_response(actor,(),npc_type=p['definition']['type']),packets)
        return actor

    def choose(self,actor,expected=-1,params=0):
        from npc_protocol import build_npc_function_response
        packets = self.game.send(0x151a,struct.pack('>QiI',actor,cloudsea.CONTINUE,params)+bytes(4*params))
        self.assertIn(build_npc_function_response(actor,cloudsea.CONTINUE,error=expected),packets)
        return packets

    def resume(self,expected):
        old = self.event
        packets = self.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(old.cue(848502),packets)
        self.game.late_story_load(10007)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],expected)
        self.enter(expected)

    def open_video(self):
        packets = []
        for _ in range(10):
            packets += self.poll()
            if self.event.video_opened:
                break
        self.assertTrue(self.event.video_opened)
        self.assertIn(self.event.cue(849451),packets)
        return packets

    def test_actual_temple_exit_and_public_region_reentry(self):
        self.reach_temple()
        self.resume(cloudsea.TEMPLE)
        self.stand(cloudsea.STAGE['areas']['300005'])
        self.advance_to(cloudsea.PLATFORM)
        self.resume(cloudsea.PLATFORM)
        self.stand(cloudsea.STAGE['areas']['300006'])
        self.advance_to(cloudsea.CERTIFY)
        actor = self.talk()
        self.choose(actor,expected=0)
        self.collect_object()
        self.open_video()
        self.resume(cloudsea.VISION)
        self.open_video()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],cloudsea.VISION)

    def test_finished_recovery_dialogue_retries_failed_transfer_without_losing_scene(self):
        from unittest.mock import patch
        from build_scene_probe import decode_scene
        from native_purchase_store import PurchaseStore
        from static.test_career_session_integration import op

        self.enter()
        self.stand(cloudsea.STAGE['areas']['300004'])
        self.advance_to(cloudsea.HEAL)
        self.collect_object()
        self.assertEqual(self.event.step,cloudsea.RECOVER)
        self.poll()
        event=self.event
        while event.lines:
            self.clock.now=event.next_line
            self.poll()
        self.clock.now=deadline=event.next_line
        before=copy.deepcopy(self.game.store.state)
        saved=self.game.store.path.read_bytes()
        cue=event.cue(848502)
        for _ in range(2):
            with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('temple transfer save failed')) as write:
                with self.assertRaisesRegex(OSError,'temple transfer save failed'):
                    self.poll()
            write.assert_called_once()
            self.assertIs(self.event,event)
            self.assertEqual(event.next_line,deadline)
            self.assertFalse(event.lines)
            self.assertEqual(self.game.store.state,before)
            self.assertEqual(self.game.store.path.read_bytes(),saved)
            self.assertEqual(PurchaseStore(self.game.store.path,self.game.store.actor,
                                           self.game.store.policies).state,before)
        packets=self.poll()
        scene=decode_scene(next(packet for packet in packets if op(packet)==0x3fd))
        self.assertIn(cue,packets)
        self.assertLess(packets.index(cue),next(i for i,packet in enumerate(packets) if op(packet)==0x3fd))
        self.assertEqual(event.next_line,0)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],cloudsea.TEMPLE)
        self.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['z']),
                         (cloudsea.MAP,162377,317288,94366))
        self.game.late_story_load(cloudsea.MAP)
        self.assertEqual(self.event.step,cloudsea.TEMPLE)
        self.assertIsNone(self.saved().travel['pending'])

    def test_region_dialogue_collection_rejections_and_interruption(self):
        area = cloudsea.STAGE['entry_region']
        self.stand(area,layer_bias=1)
        self.assertEqual(self.game.session.calendar.force_quick.story.wanxiang.poll(),[])
        self.stand(area,offset=201)
        self.assertEqual(self.game.session.calendar.force_quick.story.wanxiang.poll(),[])
        self.enter()
        self.stand(cloudsea.STAGE['areas']['300004'],layer_bias=1)
        self.assertEqual(self.event.step,cloudsea.ARRIVE)
        self.stand(cloudsea.STAGE['areas']['300004'])
        self.poll()
        self.resume(cloudsea.GREETING)
        self.stand(cloudsea.STAGE['areas']['300004'])
        self.advance_to(cloudsea.HEAL)
        entity,obj = self.spawn_object()
        owner = self.game.store.actor
        self.assertIsNone(self.event.activate((40004,)))
        self.terrain.pos = (obj.position[0]+obj.radius+1,*obj.position[1:],obj.layer)
        self.poll()
        self.assertIn(wire.build_activate_notify(entity.actor,owner,-1),self.activate(entity.actor))
        self.terrain.pos = (*obj.position,obj.layer+1)
        self.poll()
        self.assertIn(wire.build_activate_notify(entity.actor,owner,-1),self.activate(entity.actor))
        self.terrain.pos = (*obj.position,obj.layer)
        self.poll()
        self.assertIn(wire.build_activate_notify(entity.actor,owner,-1),self.activate(entity.actor,entity.actor))
        self.activate(entity.actor)
        self.terrain.pos = (obj.position[0]+obj.radius+1,*obj.position[1:],obj.layer)
        packets = self.poll()
        self.assertIn(wire.build_collect_phase(obj.skill,owner,entity.actor,0x200),packets)
        self.assertEqual(self.event.step,cloudsea.HEAL)
        self.resume(cloudsea.HEAL)
        entity,obj = self.spawn_object()
        self.terrain.pos = (*obj.position,obj.layer)
        self.poll()
        self.activate(entity.actor)
        packets = self.game.send(0x17c,bytes(1))
        self.assertIn(wire.build_collect_phase(obj.skill,owner,entity.actor,0x200),packets)
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],cloudsea.HEAL)
        self.activate(entity.actor)
        state = copy.deepcopy(self.game.store.state)
        state.powers[0] = (0,state.powers[0][1])
        self.game.store._commit(state)
        packets = self.poll()
        self.assertIn(wire.build_collect_phase(obj.skill,owner,entity.actor,0x200),packets)
        self.assertIn(self.event.cue(848502),packets)
        self.clock.now += 2
        self.poll()
        self.assertEqual(self.saved().story_opening['wanxiang']['bits'],cloudsea.HEAL)
        self.game.submit(cloudsea.QUEST,-1)
        self.saved()

    def test_complete_event_requires_actual_objects_and_explicit_video_resume(self):
        from static.test_career_session_integration import op
        from story_opening import REWARDS

        # 此方法从64016检查点起步；补齐已有任务2收据对应的原45碎银供正式旅行。
        state = copy.deepcopy(self.game.store.state)
        self.assertTrue(any(int(token.rsplit('.',1)[1],16)==2 for token in state.story_opening['receipt']))
        self.assertEqual(REWARDS[2]['silver'],45)
        state.wallets['bound_silver'] = state.wallets.get('bound_silver',0)+REWARDS[2]['silver']
        self.game.store._commit(state)
        self.wallets = state.wallets.copy()
        self.enter()
        self.world, self.dungeon = continue_cloudsea(
            self, self.game, self.world, self.dungeon, self.terrain, self.clock)

        # 沿当前角色、当前Store用原地图按钮到开封，不重建公共任务检查点。
        from build_scene_probe import decode_scene
        from native_travel_catalog import route
        from static.test_story_wanxiang_public41604 import continue_public41604
        from static.travel.travel_protocol import MAP_TELEPORT_REQ, teleport_response

        h = self.game
        actor,path,root = h.role['actor_id'],h.store.path,h.fixture.root
        before = copy.deepcopy(h.store.state)
        destination = route(63)
        self.assertEqual((destination['transfer_id'],destination['location']['map_id'],
                          destination['cost'],destination['skip_cd_cost']),(6030,10012,25,20000))
        self.assertIsNone(before.travel['pending'])
        self.assertIsNone(before.travel['instance'])
        packets = h.send(MAP_TELEPORT_REQ,struct.pack('>Ii',destination['teleport_id'],0))
        self.assertIn(teleport_response(63),packets)
        scene = decode_scene(next(packet for packet in packets if op(packet)==0x3fd))
        self.assertEqual(scene['actor'],actor)
        self.assertEqual({key:scene[key] for key in ('map_id','x','y','z','layer')},
                         {key:destination['location'][key] for key in ('map_id','x','y','z','layer')})
        self.assertFalse(h.session.scene_ready)
        wallets = before.wallets.copy()
        wallets['bound_silver'] -= destination['cost']
        costs = {'bound_silver':destination['cost']}
        self.assertEqual(h.store.state.wallets,wallets)
        self.assertEqual(h.store.state.travel['pending']['costs'],costs)
        self.assertEqual(h.store.state.travel['pending']['target'],destination['location'])
        self.terrain.pos = scene['x'],scene['y'],scene['z'],scene['layer']
        h.late_story_load(10012)
        self.assertTrue(h.session.scene_ready)
        self.assertEqual(h.session.npcs.map_id,10012)
        self.assertEqual((h.role['actor_id'],h.store.actor,h.store.path,h.fixture.root),
                         (actor,actor,path,root))
        self.assertIsNone(h.store.state.travel['pending'])
        self.assertIsNone(h.store.state.travel['instance'])
        self.assertEqual(h.store.state.travel['location'],destination['location'])
        self.assertEqual(h.store.state.wallets,wallets)
        self.assertEqual({key:value for key,value in vars(h.store.state).items() if key not in ('wallets','travel')},
                         {key:value for key,value in vars(before).items() if key not in ('wallets','travel')})
        continue_public41604(self,h,h.session.npcs,h.session.dungeon,self.terrain,self.clock)
