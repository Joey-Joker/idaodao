"""原字节核对、组件协议回放及正式CareerSession集成；仅操作临时角色。"""
from copy import deepcopy
import gc
import hashlib
import json
from math import radians
from pathlib import Path
import re
import struct
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from compression import zstd
from native_world_npcs import WorldNpcs
from static.world_mobs.test_world_mob_runtime import Clock, Terrain
import story_modern_shuangyue as scene

ROOT = Path(__file__).resolve().parents[1]
NOW = 1795550400


class ShuangyueSourceTests(unittest.TestCase):
    def test_original_table_rows_and_menu_absence(self):
        source = scene.SOURCE
        rows = [source['resources'][k] for k in ('quest','event','plane','transfer','npc')]
        rows += list(source['chats'].values())
        with Path(source['source']['table']).open('rb') as stream:
            for row in rows:
                stream.seek(row['offset'])
                raw = stream.read(row['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                self.assertEqual(raw.decode('utf8'), row['xml'])
            menu = source['menu_source']
            stream.seek(menu['source_offset'])
            raw = stream.read(menu['source_bytes'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), menu['source_sha256'])
            self.assertNotIn(b'iId="10116292"', raw)
        self.assertEqual((source['menus'],scene.FUNCTIONS),([],()))

    def test_original_sfc_frames_and_public_geometry(self):
        source = scene.SOURCE
        for key in ('DesignerStats','MonsterPointConfig','AreaCfg','SeqPathPoint','Common'):
            row = source['resources'][key]
            archive = source['source']['common_archive' if key == 'Common' else 'cache']
            with open(archive,'rb') as stream:
                stream.seek(row['archive_offset'])
                size, = struct.unpack('<I',stream.read(4))
                raw = zstd.decompress(stream.read(size))
            self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
            self.assertEqual(raw,(ROOT/'static/modern_shuangyue'/(
                'Common_68082537.lua' if key == 'Common' else key+'.xml')).read_bytes())
        public = source['resources']['public_area']
        self.assertEqual(hashlib.sha256((ROOT/public['file']).read_bytes()).hexdigest(),public['sha256'])
        catalog = json.loads((ROOT/'static/identity/fishing_geometry_catalog.json').read_text('utf8'))
        row, = [r for r in catalog['maps']['10005']['rows'] if r['instance_id'] == 300694]
        for key in ('shape','x','y','z','half_x','half_y','layer'):
            self.assertEqual(scene.STAGE['entry_region'][key],
                             int(row['raw']['AlignedLayer']) if key == 'layer' else row[key])

    def test_exact_plane_transfer_npc_and_routes(self):
        source,stage = scene.SOURCE,scene.STAGE
        self.assertEqual((scene.MAP,scene.PLANE,scene.QUEST,scene.EVENT),(12314,515314,27203,12011))
        self.assertEqual(source['resources']['plane']['attributes']['dwNormalMapId'],'10005')
        self.assertEqual(source['resources']['plane']['attributes']['dwPlaneType'],'E_PLANETYPE_TEAM')
        transfer = source['resources']['transfer']['attributes']
        self.assertEqual((transfer['PosX'],transfer['PosY']),('257819','236633'))
        self.assertNotIn('PosZ',transfer)
        self.assertNotIn('z',scene.reentry(0))
        npc = source['resources']['npc']['attributes']
        self.assertEqual((npc['Situation'],npc['bFighting']),('非战斗NPC','TRUE'))
        self.assertEqual(stage['battle_waves'],[])
        point, = stage['scene_npcs']['npcs']
        self.assertEqual((point['instance_id'],point['template_id'],point['layer']),(2515,10116292,1))
        self.assertEqual(stage['tracks']['90003'][4],[236612,236534,9028,1,2239,0.0,True])
        self.assertEqual(scene.DATA['original_tracks']['90003'][-1]['MessageID'],'1')
        self.assertEqual(scene.DATA['original_tracks']['90004'][-1]['DisappearProb'],'100')
        for path,rows in scene.DATA['original_tracks'].items():
            for index,row in enumerate(rows):
                track = stage['tracks'][path][index]
                self.assertEqual(track[:4],[int(row[k]) for k in ('PosX','PosY','PosZ','AlignedLayer')])
                self.assertEqual(track[4],int(row['JumpSpeed']) if track[6] else int(npc['nPatrolSpeed']))

    def test_all_callbacks_original_seconds_and_chat_audio(self):
        common = scene.SOURCE['resources']['Common']['xml']
        callbacks = set(map(int,re.findall(r'^ClientFuncTable\.[^ ]*EventFunc_(\d+) = function',common,re.M)))
        lines = ((5,13114,0),*scene.GREETING_LINES,*scene.ESCORT_LINES,*scene.FAREWELL_LINES,(4,187163,0))
        self.assertEqual(callbacks,{code for _,code,_ in lines}|{13123})
        for delay,code,slot in lines:
            body = common.split(f'EventFunc_{code} = function',1)[1].split('\nend ',1)[0]
            own = re.search(r'AddSelfTalkTime\([^\n]+, 3, ([\d.]+),',body)
            if own:
                self.assertEqual(delay,float(own[1]))
            chat = re.search(r'NPCQuestYell\(param1, (\d+)\)',body)
            if chat:
                row = scene.SOURCE['chats'][chat[1]]['attributes']
                self.assertEqual((slot,delay),(2515,float(row['PopTime'])))
                self.assertEqual(float(row['PopTime'])*1000,int(row['iTime']))
                self.assertEqual(row['iNpcId'],'10116292')
                self.assertTrue(row['szContents'])
                self.assertTrue(row['iAudio'])

    def test_completion_is_explicitly_unrecovered(self):
        source = scene.SOURCE
        quest = source['resources']['quest']
        event = source['resources']['event']
        request, = [row['attributes'] for row in quest['children']
                    if row['tag'] == 'request' and row['attributes'].get('requestIndex') == '0']
        self.assertEqual((request['enumGoal'],request['dwGoalParam1']),('QRT_COMPLETE_EVENT','12011'))
        self.assertEqual(request['finishEvent'],'')
        prerequisite, = [row['attributes']['v'] for row in quest['children']
                          if row['tag'] == 'dwForwardQuestsIdArray' and 'v' in row['attributes']]
        self.assertEqual(prerequisite,'27202')
        self.assertEqual((event['attributes']['EventID'],event['attributes']['MapID']),('12011','12314'))
        self.assertEqual(event['children'],[])
        self.assertEqual(event['attributes']['EEventLoopType'],'eELT_SINGLE')
        self.assertEqual(event['attributes']['IsSingleton'],'TRUE')
        self.assertFalse(scene.STAGE['completion_verified'])
        self.assertEqual(scene.STAGE['scene_max'],scene.AWAIT_SOURCE)
        self.assertEqual(scene.STAGE['scene_done'],scene.DONE)
        self.assertGreater(scene.DONE,scene.AWAIT_SOURCE)
        common = source['resources']['Common']['xml']
        self.assertIn('DgnEventCountdown(4)',common)
        self.assertNotRegex(common, r'(?i)(complete|finish|success|quest).*12011|12011.*(complete|finish|success|quest)')
        self.assertEqual(scene.DATA['original_tracks']['90003'][-1]['MessageID'],'1')
        self.assertEqual(scene.DATA['original_tracks']['90004'][-1]['DisappearProb'],'100')
        self.assertEqual(source['coverage']['server_transition_graph'],'not_recovered')
        audit = json.loads((ROOT/'static/story_modern_12011_audit.json').read_text('utf8'))
        self.assertEqual(audit['implementation_decision'],'keep_completion_locked')
        self.assertEqual(audit['target']['event'],scene.EVENT)
        self.assertEqual(audit['original_conditions']['event_success_trigger']['status'],'not_recovered')


class ShuangyuePlaybackTests(unittest.TestCase):
    """真实WorldNpcs/协议组件，JSON隔离存储桩；不宣称PurchaseStore集成。"""
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix='modern_shuangyue_',dir=ROOT/'tmp')
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)/'component-only.json'
        self.clock = Clock()
        self.clock.now = 100.0
        self.terrain = Terrain()
        self.state = NS(story_opening=dict(quest=2240,bits=17,receipt=['primary'],
            modern=dict(quest=27203,since=NOW,bits=0,receipt=['modern-before'])),
            powers={0:[100,100]},wallets=dict(bound_silver=1234,xiuwei=5678),
            travel=dict(pending=None,instance=dict(id=99,created=NOW,map_id=12314,plane_id=515314,phase='active')))
        self.store = NS(state=self.state,wall_clock=lambda:NOW)

        def commit(state):
            self.commit_count += 1
            self.path.write_text(json.dumps(state.__dict__),encoding='utf8')
            self.store.state = deepcopy(state)

        self.commit_count = 0
        self.store._commit = commit
        commit(self.state)
        self.baseline = deepcopy(self.state.story_opening)
        self.wallets = deepcopy(self.state.wallets)
        self.spawn()

    def spawn(self):
        self.terrain.pos = 257819,236633,8399,0
        manifest = dict(map_id=scene.MAP,definitions=deepcopy(scene.STAGE['scene_npcs']['definitions']),
            npcs=[dict(deepcopy(point),heading=radians(point['direction']))
                  for point in scene.STAGE['scene_npcs']['npcs']])
        self.world = WorldNpcs(dict(actor_id=123,career=4,level=70),self.terrain,lambda *a,**k:None,
                              manifest=manifest,functions=dict(npcs={}),clock=self.clock)
        self.world.scene_ready(scene.MAP)
        self.d = NS(c=NS(npcs=self.world,instances=NS(designer_instance=None,designer_logic=None)),
                    store=self.store,mall=NS(actor=123),clock=self.clock,instance=99,
                    context=self.store.state.travel['instance'],active=lambda:True)
        self.d._sample = lambda:(self.terrain.pos,None) if self.terrain.have_sample else None
        self.spec = NS(quest=scene.QUEST,event=scene.EVENT,plane=scene.PLANE,done=scene.DONE)
        self.event = scene.ModernShuangyue(self.d,self.spec)
        self.prime()

    def prime(self):
        self.world._refresh_native_position()
        for key,point in self.world.points.items():
            z = point['position']['z']
            self.world.heights[key] = round(z/2)
            self.world.height_details[key] = dict(z_factor=2,physical_z=z,wire_z=round(z/2))
            self.world.visible.add(point['actor'])

    def poll(self):
        self.prime()
        return self.event.poll()

    def stand(self,point):
        self.terrain.pos = point['x'],point['y'],point['z'],point['layer']

    def follow(self):
        point = self.world.points.get(str(scene.SLOT))
        if point:
            self.stand(dict(point['position'],layer=point['layer']))

    def run_to(self,step):
        packets = []
        for _ in range(2000):
            if self.event.step == step:
                return packets
            if self.event.step == scene.MEET:
                self.stand(scene.STAGE['areas']['300004'])
            else:
                self.follow()
            packets += self.poll()
            self.clock.now += 1
        self.fail((self.event.step,step,self.event.segment))

    def set_step(self,step):
        state = deepcopy(self.store.state)
        state.story_opening['modern']['bits'] = step
        self.store._commit(state)
        self.spawn()

    def saved(self):
        saved = json.loads(self.path.read_text('utf8'))
        self.assertEqual(saved['story_opening'],self.store.state.story_opening)
        self.assertEqual(saved['wallets'],self.wallets)
        self.assertEqual({k:v for k,v in saved['story_opening'].items() if k != 'modern'},
                         {k:v for k,v in self.baseline.items() if k != 'modern'})
        self.assertEqual(saved['story_opening']['modern']['receipt'],self.baseline['modern']['receipt'])
        return saved

    def test_full_playback_original_packets_and_no_reward_or_completion(self):
        packets = [*self.event.start(),*self.run_to(scene.AWAIT_SOURCE)]
        from native_world_npcs import npc_actor_id
        actor = npc_actor_id(scene.MAP,scene.SLOT)
        for _,code,slot in ((5,13114,0),*scene.GREETING_LINES,*scene.ESCORT_LINES,*scene.FAREWELL_LINES,(4,187163,0)):
            self.assertIn(self.event.cue(code,actor if slot else 0),packets)
        self.assertNotIn(str(scene.SLOT),self.world.points)
        self.assertTrue(any(int.from_bytes(packet[4:8],'big') == 7 for packet in packets),
                        '应实际发出BC_MOVE7移动协议')
        self.assertEqual(self.saved()['travel']['instance']['phase'],'active')
        self.clock.now += 10000
        self.assertEqual(self.poll(),[])
        self.assertEqual(self.event.step,scene.AWAIT_SOURCE)
        with self.assertRaisesRegex(ValueError,'原完成条件'):
            self.event.advance()

    def test_locked_completion_retries_are_write_free_and_survive_relogin(self):
        self.run_to(scene.AWAIT_SOURCE)
        before = self.path.read_bytes()
        commits = self.commit_count
        for _ in range(2):
            with self.assertRaisesRegex(ValueError,'原完成条件'):
                self.event.advance()
            self.clock.now += 10000
            self.assertEqual(self.poll(),[])
            self.assertEqual(self.path.read_bytes(),before)
            self.assertEqual(self.commit_count,commits)

        saved = json.loads(before)
        saved['powers'] = {int(k):v for k,v in saved['powers'].items()}
        self.store.state = NS(**saved)
        self.spawn()
        self.assertEqual(self.event.step,scene.AWAIT_SOURCE)
        for _ in range(2):
            self.assertEqual(self.poll(),[])
            with self.assertRaisesRegex(ValueError,'原完成条件'):
                self.event.advance()
            self.assertEqual(self.path.read_bytes(),before)
            self.assertEqual(self.commit_count,commits)
        self.assertEqual(self.saved()['story_opening']['modern']['bits'],scene.AWAIT_SOURCE)

    def test_meeting_rejects_wrong_layer_and_outside_circle(self):
        self.run_to(scene.MEET)
        area = scene.STAGE['areas']['300004']
        self.stand(dict(area,layer=0))
        self.poll()
        self.assertEqual(self.event.step,scene.MEET)
        self.stand(dict(area,x=area['x']+area['radius']))
        self.poll()
        self.assertEqual(self.event.step,scene.MEET)
        self.stand(area)
        self.poll()
        self.assertEqual(self.event.step,scene.APPROACH)
        self.saved()

    def test_escort_waits_for_player_and_all_dialogue(self):
        self.set_step(scene.ESCORT)
        self.follow()
        self.poll()
        self.terrain.pos = 270000,270000,0,0
        self.clock.now += 1000
        self.poll()
        for _ in range(5):
            self.clock.now += 1000
            self.poll()
        self.assertEqual(self.event.step,scene.ESCORT)
        self.assertFalse(self.event.escort_spoken)
        self.run_to(scene.AWAIT_SOURCE)
        self.saved()

    def test_interrupted_escort_replays_checkpoint_and_camera_cleanup(self):
        self.set_step(scene.ESCORT)
        self.follow()
        first = self.poll()
        self.clock.now += 4
        self.follow()
        self.poll()
        self.assertEqual(self.event.leave(),[self.event.cue(13123)])
        saved = self.saved()
        self.assertEqual(saved['story_opening']['modern']['bits'],scene.ESCORT)
        saved['powers'] = {int(k):v for k,v in saved['powers'].items()}
        self.store.state = NS(**saved)
        self.spawn()
        self.assertEqual(self.event.step,scene.ESCORT)
        self.follow()
        self.assertEqual(self.poll()[0],first[0])
        self.run_to(scene.AWAIT_SOURCE)
        self.saved()

    def test_original_yell_delay_and_invalid_runtime_guards(self):
        self.set_step(scene.GREETING)
        self.poll()  # 镜头0秒
        self.poll()  # 玩家2.1秒
        self.clock.now += 2.1
        packets = self.poll()
        self.assertIn(self.event.cue(13140,self.world.points['2515']['actor']),packets)
        self.clock.now += scene.yell(18238)-0.001
        self.assertEqual(self.poll(),[])
        self.clock.now += 0.0011
        self.assertIn(self.event.cue(13143),self.poll())
        for field,value in (('map_id',10005),('plane_id',12314)):
            previous = self.d.context[field]
            self.d.context[field] = value
            self.clock.now += 100
            self.assertEqual(self.poll(),[])
            self.d.context[field] = previous
        self.store.state.travel['pending'] = dict(test='isolated')
        self.assertEqual(self.poll(),[])
        self.store.state.travel['pending'] = None
        self.store.state.powers[0][0] = 0
        self.assertEqual(self.poll(),[])


class ShuangyueProductionContractTests(unittest.TestCase):
    """校验共享注册与生产存档的完成锁。"""
    def test_disk_scene_and_modern_stage_registration(self):
        from story_places import SCENES
        from story_modern_entry import TASKS
        self.assertTrue(scene.MAP in SCENES,'尚未正式注册12314；组件回放不等于已集成')
        spec = SCENES[scene.MAP]
        self.assertEqual((spec.quest,spec.plane,spec.event),(scene.QUEST,scene.PLANE,scene.EVENT))
        self.assertEqual((spec.world,spec.done),(10005,scene.DONE))
        self.assertEqual(tuple(TASKS[scene.QUEST][key] for key in
                              ('scene_map','scene_plane','scene_max','scene_done')),
                         (12314,515314,8,9))
        self.assertTrue(TASKS[scene.QUEST]['blocked'],'原成功条件未恢复，必须继续锁定提交发奖')

    def test_modern_task_metadata_keeps_completion_blocked(self):
        from story_modern_entry import TASKS
        task = TASKS[scene.QUEST]
        self.assertEqual(task['targets'],[dict(index=0,kind='QRT_COMPLETE_EVENT',target=scene.EVENT,
                                               trace='[PathArea,双月桥,10005,300694]')])
        self.assertTrue(task['blocked'],'原成功条件未恢复，必须继续锁定提交发奖')
        self.assertFalse(scene.STAGE['completion_verified'])

    def test_purchase_store_saves_all_checkpoints_and_rejects_done_atomically(self):
        from native_purchase_store import PurchaseError, PurchaseStore
        from static.test_story_modern_entry import primary
        from story_modern_entry import PATH, PAID, snapshot
        with tempfile.TemporaryDirectory(prefix='modern_shuangyue_production_',dir=ROOT/'tmp') as directory:
            path = Path(directory)/'isolated_actor123.json'
            store = PurchaseStore(path,123,{},wall_clock=lambda:NOW)
            state = deepcopy(store.state)
            state.story_opening = primary(4,2240)
            state.story_opening['modern'] = dict(quest=scene.QUEST,since=NOW,bits=0,
                receipt=[f"{'a'*32}.{qid:064x}" for qid in PATH[:PATH.index(scene.QUEST)] if qid in PAID])
            store._commit(state)
            baseline = deepcopy(store.state)
            for step in range(scene.AWAIT_SOURCE+1):
                with self.subTest(checkpoint=step):
                    state = deepcopy(store.state)
                    state.story_opening['modern']['bits'] = step
                    store._commit(state)
                    loaded = PurchaseStore(path,123,{},wall_clock=lambda:NOW)
                    self.assertEqual(loaded.state,store.state)
                    row = loaded.state.story_opening['modern']
                    self.assertEqual((row['quest'],row['bits']),(scene.QUEST,step))
                    held,done = snapshot(row,70)
                    self.assertEqual([q.quest_id for q in held],[scene.QUEST])
                    self.assertEqual(held[0].counters,(0,)*8)
                    self.assertNotIn(scene.QUEST,done)
                    restored = deepcopy(loaded.state)
                    restored.story_opening['modern']['bits'] = 0
                    self.assertEqual(restored,baseline)
            before = path.read_bytes()
            for _ in range(2):
                state = deepcopy(store.state)
                state.story_opening['modern']['bits'] = scene.DONE
                with self.assertRaises(PurchaseError):
                    store._commit(state)
                self.assertEqual(store.state.story_opening['modern']['bits'],scene.AWAIT_SOURCE)
                self.assertEqual(path.read_bytes(),before)
            loaded = PurchaseStore(path,123,{},wall_clock=lambda:NOW)
            self.assertEqual(loaded.state.story_opening['modern']['quest'],scene.QUEST)
            self.assertEqual(loaded.state.story_opening['modern']['bits'],scene.AWAIT_SOURCE)


class ShuangyueCareerSessionTests(unittest.TestCase):
    """真实会话、Store与TerrainBridge；模拟原生payload，不代表实机验证。"""
    def setUp(self):
        from npc_terrain import TerrainBridge
        from static.test_career_session_integration import CareerSessionTests
        from static.test_story_modern_entry import primary
        from story_modern_entry import PATH, PAID
        from native_travel_catalog import tables, transfer_location

        self.fixture = CareerSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.addCleanup(self.release_session)
        self.clock = Clock()
        self.bridge_messages = []
        self.terrain = TerrainBridge(clock=self.clock)
        self.terrain.bind(self.bridge_messages.append)
        self.session = self.fixture.session = self.fresh_session()
        self.fixture.login(self.session)
        self.role = self.fixture.create(4)
        self.fixture.select(self.session,self.role)
        self.load(self.session.travel.location['map_id'])
        state = deepcopy(self.store.state)
        state.story_opening = primary(4,2240)
        state.story_opening['modern'] = dict(quest=scene.QUEST,since=NOW,bits=0,
            receipt=[f"{'a'*32}.{qid:064x}" for qid in PATH[:PATH.index(scene.QUEST)] if qid in PAID])
        self.store._commit(state)
        self.session.travel.story_transfer(1027,transfer_location(tables()[1][1027]))
        self.load(10005)
        self.baseline = self.unchanged_progress()

    def release_session(self):
        self.session.close()
        self.fixture.session = None
        del self.session
        gc.collect()

    def fresh_session(self):
        from career_session import create_career_handlers
        from static.test_career_session_integration import CANDIDATE, partner_record_projection
        return create_career_handlers(CANDIDATE,lambda *a,**kw:self.fixture.events.append((a,kw)),
            terrain=self.terrain,partner_record_projection=partner_record_projection)[0]

    @property
    def store(self):
        return self.session.active[2].store

    @property
    def story(self):
        return self.session.calendar.force_quick.story

    def send(self,mid,body):
        from static.test_career_session_integration import partner_request
        return self.session.handle_request(mid,partner_request(mid,self.role['actor_id'],body))

    def load(self,mid):
        packets = self.send(0xd47,struct.pack('>III',mid,0,0))
        self.assertTrue(self.session.scene_ready)
        self.assertEqual(self.session.npcs.map_id,mid)
        self.assertEqual(self.session.travel.scene,self.session.npcs.scene)
        self.assertIs(self.session.travel.terrain,self.terrain)
        self.assertIs(self.session.npcs.terrain,self.terrain)
        self.assertIs(self.session.dungeon.terrain,self.terrain)
        self.session.dungeon.clock = self.clock
        self.session.npcs.clock = self.clock
        self.session.travel.clock = self.clock
        return packets

    def sample(self,x,y,z,layer=0):
        payload = dict(self.terrain.context,kind='npc_player_sample',
            position=[x,y,int(z/2),layer],physical_position=[x,y,z],z_factor=2)
        self.assertTrue(self.terrain.receive(payload))
        world = self.session.npcs
        self.assertEqual(self.terrain.player_sample_record(world.scene,world.owner,world.map_id)['sample'],payload)
        self.assertEqual(self.terrain.player_sample(world.scene,world.owner,world.map_id),payload)

    def set_checkpoint(self,step):
        state = deepcopy(self.store.state)
        state.story_opening['modern']['bits'] = step
        self.store._commit(state)

    def unchanged_progress(self):
        state = self.store.state
        return deepcopy((
            {k:v for k,v in state.story_opening.items() if k != 'modern'},
            state.story_opening['modern']['receipt'],state.wallets,state.items,state.actor_experience))

    def enter(self,step):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        self.set_checkpoint(step)
        area = scene.STAGE['entry_region']
        self.sample(area['x'],area['y'],area['z'])
        packets = self.story.poll()
        landing = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        point = scene.reentry(step)
        self.assertEqual(tuple(landing[k] for k in ('map_id','x','y','layer','z')),
                         (scene.MAP,point['x'],point['y'],point['layer'],0))
        context = self.store.state.travel['instance']
        self.assertEqual((context['plane_id'],context['map_id'],context['phase']),
                         (scene.PLANE,scene.MAP,'loading'))
        self.assertEqual(self.store.state.travel['pending']['target']['z'],0)
        self.assertEqual(self.store.state.travel['pending']['target'],context['location'])
        self.assertEqual(self.story.modern.poll(),[])
        self.load(scene.MAP)
        self.assertTrue(self.session.travel.ground_pending)
        self.assertEqual(self.store.state.travel['instance']['phase'],'active')
        self.assertIsNone(self.store.state.travel['pending'])
        event = self.session.dungeon.school_event
        self.assertIsInstance(event,scene.ModernShuangyue)
        self.assertEqual(event.step,step)
        return event

    def leave(self):
        from static.test_career_session_integration import op
        packets = self.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(0x3fd,map(op,packets))
        self.assertEqual(self.session.instances.exited_tour_area,scene.QUEST)
        self.load(10005)
        self.assertIsNone(self.store.state.travel['instance'])

    def test_entry_requires_original_rectangle_live_player_and_layer_zero(self):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op
        area = scene.STAGE['entry_region']
        before = self.store.path.read_bytes()
        self.assertEqual(self.story.modern.poll(),[])  # 当前场景尚无物理样本。
        for x,y in ((area['x']+area['half_x']+1,area['y']),
                    (area['x'],area['y']-area['half_y']-1)):
            self.sample(x,y,area['z'])
            self.assertEqual(self.story.modern.poll(),[])
            self.assertEqual(self.store.path.read_bytes(),before)
        world = self.session.npcs
        for layer in (1,255):
            self.sample(area['x'],area['y'],area['z'],layer)
            self.assertEqual(self.story.modern.poll(),[])
            self.assertEqual(world.position[3],layer)
            self.assertEqual(self.store.path.read_bytes(),before)
        self.assertIs(world.terrain,self.terrain)
        self.sample(area['x'],area['y'],area['z'])
        with patch.object(self.session,'scene_ready',False):
            self.assertEqual(self.story.modern.poll(),[])
        state = deepcopy(self.store.state)
        hp = state.powers[0]
        state.powers[0] = (0,hp[1])
        self.store._commit(state)
        dead = self.store.path.read_bytes()
        self.assertEqual(self.story.modern.poll(),[])
        self.assertEqual(self.store.path.read_bytes(),dead)
        state = deepcopy(self.store.state)
        state.powers[0] = hp
        self.store._commit(state)
        # 原矩形边角也可入场，不能把资源中的radius=300误当入口圆。
        self.sample(area['x']+area['half_x'],area['y']+area['half_y'],area['z'])
        packets = self.story.poll()
        self.assertEqual(decode_scene(next(p for p in packets if op(p)==0x3fd))['map_id'],scene.MAP)
        self.assertEqual(self.store.state.travel['instance']['plane_id'],scene.PLANE)
        self.assertEqual(self.unchanged_progress(),self.baseline)

    def test_main_story_plane_refuses_direct_instance_entry_atomically(self):
        before = self.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'主线.*双月桥|主线任务'):
            self.session.instances._enter(scene.PLANE,b'shuangyue-direct-entry',())
        self.assertEqual(self.store.path.read_bytes(),before)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending'])

    def test_every_checkpoint_restores_original_xy_layer_and_loads_with_z_sentinel(self):
        from native_purchase_store import PurchaseStore
        from story_modern_entry import snapshot
        area = scene.STAGE['entry_region']
        for step in range(scene.AWAIT_SOURCE+1):
            with self.subTest(checkpoint=step):
                event = self.enter(step)
                self.assertEqual(self.session.dungeon.scene_loaded(scene.MAP),[])
                self.assertIs(self.session.dungeon.school_event,event)
                self.assertEqual(event.step,step)
                if step >= scene.COUNTDOWN:
                    self.assertNotIn(str(scene.SLOT),self.session.npcs.points)
                else:
                    point = self.session.npcs.points[str(scene.SLOT)]
                    self.assertEqual(point['modern_stages'],[scene.QUEST])
                    if step >= scene.APPROACH:
                        p = scene.reentry(step)
                        self.assertEqual((point['x'],point['y'],point['layer']),(p['x'],p['y'],p['layer']))
                loaded = PurchaseStore(self.store.path,self.store.actor,self.store.policies).state
                self.assertEqual(loaded.story_opening,self.store.state.story_opening)
                self.assertEqual(loaded.story_opening['modern']['bits'],step)
                held,done = snapshot(loaded.story_opening['modern'],self.role['level'])
                self.assertEqual(held[0].counters,(0,)*8)
                self.assertNotIn(scene.QUEST,done)
                self.leave()
                self.sample(area['x']+area['half_x']+1,area['y'],area['z'])
                self.assertEqual(self.story.modern.poll(),[])
                self.assertIsNone(self.session.instances.exited_tour_area)
                self.assertEqual(self.unchanged_progress(),self.baseline)

    def test_loaded_grounding_uses_real_bridge_sample_and_preserves_wire_z(self):
        self.enter(scene.INTRO)
        travel = self.session.travel
        point = scene.reentry(scene.INTRO)
        self.assertEqual(travel.location['z'],0)
        self.assertEqual(travel.poll_replies(),[])
        self.assertTrue(travel.ground_pending)
        self.assertIsNone(travel.height_request)
        self.sample(point['x'],point['y'],8200)
        travel.poll_replies()
        ticket = travel.height_request
        self.assertIsNotNone(ticket)
        query = next(m['payload'] for m in self.bridge_messages
                     if m['type']=='npc_height_query' and m['payload']['request_id']==ticket)
        self.assertEqual(query['seed_z'],4100)
        self.assertTrue(self.terrain.receive(dict(query,kind='npc_height_result',points=[dict(
            key='travel-ground',x=point['x'],y=point['y'],ok=True,
            physical_z=8400,wire_z=4200,z_factor=2)])))
        travel.poll_replies()
        self.assertTrue(travel.ground_pending,'物理样本尚未到查询地面，不能提前保存落地')
        self.assertEqual(travel.location['z'],0)
        self.sample(point['x'],point['y'],8400)
        travel.poll_replies()
        self.assertFalse(travel.ground_pending)
        self.assertEqual(travel.location['z'],4200)
        self.assertEqual(self.store.state.travel['instance']['location']['z'],4200)
        self.assertEqual(self.unchanged_progress(),self.baseline)

    def test_manual_exit_latches_until_leaving_rectangle_or_wrong_layer(self):
        area = scene.STAGE['entry_region']
        for reset in ('outside','wrong_layer'):
            with self.subTest(reset=reset):
                self.enter(scene.ESCORT)
                self.leave()
                self.sample(area['x'],area['y'],area['z'])
                before = self.store.path.read_bytes()
                for _ in range(2):
                    self.assertEqual(self.story.modern.poll(),[])
                    self.assertEqual(self.session.instances.exited_tour_area,scene.QUEST)
                    self.assertEqual(self.store.path.read_bytes(),before)
                if reset == 'outside':
                    self.sample(area['x']-area['half_x']-1,area['y'],area['z'])
                else:
                    self.sample(area['x'],area['y'],area['z'],1)
                self.assertEqual(self.story.modern.poll(),[])
                self.assertIsNone(self.session.instances.exited_tour_area)
                self.assertEqual(self.story.modern.poll(),[])
                self.assertIsNone(self.store.state.travel['instance'])
                self.assertIsNone(self.store.state.travel['pending'])
                self.assertEqual(self.store.path.read_bytes(),before)
        self.enter(scene.ESCORT)
        self.assertEqual(self.unchanged_progress(),self.baseline)

    def test_npc_2515_visibility_follows_bound_modern_branch(self):
        from npc_protocol import build_npc_leave
        from story_modern_entry import PATH, PAID
        self.enter(scene.INTRO)
        world = self.session.npcs
        point = world.points[str(scene.SLOT)]
        self.assertEqual((point['template_id'],point['modern_stages']),(10116292,[scene.QUEST]))
        self.sample(point['x'],point['y'],point['position']['z'])
        world.poll_replies()
        self.assertIn(point['actor'],world.visible)
        baseline = deepcopy(self.store.state.story_opening)
        for qid in (27202,None):
            with self.subTest(modern_quest=qid):
                state = deepcopy(self.store.state)
                state.story_opening = deepcopy(baseline)
                if qid is None:
                    state.story_opening.pop('modern')
                else:
                    state.story_opening['modern'].update(quest=qid,bits=0,receipt=[
                        f"{'a'*32}.{paid:064x}" for paid in PATH[:PATH.index(qid)] if paid in PAID])
                self.store._commit(state)
                self.assertFalse(world._story_visible(point))
                self.assertIn(build_npc_leave(point['actor']),world.poll_replies())
                self.assertNotIn(point['actor'],world.visible)
                self.assertNotIn(str(scene.SLOT),dict(world._nearby()))
                state = deepcopy(self.store.state)
                state.story_opening = deepcopy(baseline)
                self.store._commit(state)
                world.poll_replies()
                self.assertTrue(world._story_visible(point))
                self.assertIn(point['actor'],world.visible)
        self.assertEqual(self.unchanged_progress(),self.baseline)

    def test_full_playback_from_zero_resumes_checkpoint_four_after_fresh_login(self):
        """模拟原生含层payload，经正式TerrainBridge完成0→8回放；非实机验证。"""
        from math import dist
        from build_scene_probe import decode_scene
        from native_purchase_store import PurchaseStore
        from native_world_npcs import npc_actor_id
        from static.test_career_session_integration import op
        from static.dungeons.designer_event_protocol import full_data
        from story_modern_entry import snapshot
        import quest_protocol as q

        initial_story = deepcopy(self.store.state.story_opening)
        self.assertEqual(initial_story['modern']['bits'],scene.INTRO)
        cues = ((5,13114,0),*scene.GREETING_LINES,*scene.ESCORT_LINES,
                *scene.FAREWELL_LINES,(4,187163,0))
        actor = npc_actor_id(scene.MAP,scene.SLOT)
        seen_steps = [scene.INTRO]
        dialogue = []
        packets = []
        legs = {}
        snapshot_body = None
        checked_bridge_layer = False
        print('回放边界：模拟原生payload经正式TerrainBridge接收并保留原层号；无取样层桩，非实机验证。')

        def assert_progress(step):
            nonlocal snapshot_body
            expected = deepcopy(initial_story)
            expected['modern']['bits'] = step
            loaded = PurchaseStore(self.store.path,self.store.actor,self.store.policies).state
            self.assertEqual(loaded.story_opening,expected)
            self.assertEqual(self.store.state.story_opening,expected)
            self.assertEqual(self.unchanged_progress(),self.baseline)
            held,done = snapshot(loaded.story_opening['modern'],self.role['level'])
            self.assertEqual([row.quest_id for row in held],[scene.QUEST])
            self.assertEqual(held[0].counters,(0,)*8)
            self.assertNotIn(scene.QUEST,done)
            wire = self.session.calendar.force_quick.snapshot(self.store.state)
            self.assertEqual(op(wire),q.SNAPSHOT)
            # 完整6C3仅忽略包中服务器时刻；主线、现代目标及完成掩码均应保持。
            stable = wire[:20]+bytes(4)+wire[24:]
            if snapshot_body is None:
                snapshot_body = stable
            self.assertEqual(stable,snapshot_body)
            return wire

        def feed(point):
            x,y,z,layer = (point[k] for k in ('x','y','z','layer'))
            self.sample(x,y,z,layer)

        def enter_saved_checkpoint(step):
            # 只走真实入口；不调用会写入checkpoint的enter/set_checkpoint夹具。
            self.assertEqual(self.store.state.story_opening['modern']['bits'],step)
            feed(scene.STAGE['entry_region'])
            entering = self.story.poll()
            landing = decode_scene(next(p for p in entering if op(p)==0x3fd))
            point = scene.reentry(step)
            self.assertEqual(tuple(landing[k] for k in ('map_id','x','y','z','layer')),
                             (scene.MAP,point['x'],point['y'],0,point['layer']))
            self.assertEqual(self.store.state.travel['instance']['plane_id'],scene.PLANE)
            opened = self.load(scene.MAP)
            assert_progress(step)
            self.assertTrue(any(p[:20]+bytes(4)+p[24:]==snapshot_body
                                for p in opened if op(p)==q.SNAPSHOT))
            event = self.session.dungeon.school_event
            self.assertIsInstance(event,scene.ModernShuangyue)
            self.assertEqual(event.step,step)
            travel = self.session.travel
            self.assertTrue(travel.ground_pending)
            self.assertIs(travel.terrain,self.terrain)
            # 首次传送无原Z；8400仅为离线客户端测试样本，非资源高度。
            ground_z = point['z'] if 'z' in point else 8400
            feed(dict(point,z=ground_z))
            travel.poll_replies()
            ticket = travel.height_request
            self.assertIsNotNone(ticket)
            query = next(m['payload'] for m in self.bridge_messages
                         if m['type']=='npc_height_query' and m['payload']['request_id']==ticket)
            self.assertTrue(self.terrain.receive(dict(query,kind='npc_height_result',points=[dict(
                key='travel-ground',x=point['x'],y=point['y'],ok=True,
                physical_z=ground_z,wire_z=int(ground_z/2),z_factor=2)])))
            travel.poll_replies()
            self.assertFalse(travel.ground_pending)
            self.assertEqual(travel.location['z'],int(ground_z/2))
            packets.extend([*entering,*opened])
            return event

        def play_to(target):
            nonlocal checked_bridge_layer
            event = self.session.dungeon.school_event
            cue_ids = {event.cue(code,actor if slot else 0):code for _,code,slot in cues}
            for _ in range(2000):
                if event.step == target:
                    return
                step,segment,track = event.step,event.segment,event.track
                world = self.session.npcs
                point = world.points.get(str(scene.SLOT))
                if step == scene.MEET:
                    position = scene.STAGE['areas']['300004']
                elif point is not None and step >= scene.APPROACH:
                    position = dict(point['position'],x=point['x'],y=point['y'],layer=point['layer'])
                else:
                    position = dict(scene.reentry(step),z=8400)
                if step == scene.MEET and not checked_bridge_layer:
                    # 桥接接受layer0；会面业务必须拒绝同XYZ的错层，且不写进度。
                    feed(dict(position,layer=0))
                    world.poll_replies()
                    self.assertEqual(world.position[3],0)
                    self.assertEqual(self.session.dungeon._sample()[0][3],0)
                    before = self.store.path.read_bytes()
                    self.assertEqual(self.session.dungeon.poll_replies(),[])
                    self.assertEqual(event.step,scene.MEET)
                    self.assertEqual(self.store.path.read_bytes(),before)
                    checked_bridge_layer = True
                feed(position)
                world.poll_replies()  # 可见集和fixed_height换算也由正式NPC组件生成。
                self.assertEqual(world.position[3],position['layer'])
                self.assertEqual(self.session.dungeon._sample()[0][3],position['layer'])
                batch = self.session.dungeon.poll_replies()
                packets.extend(batch)
                dialogue.extend((cue_ids[p],self.clock.now) for p in batch if p in cue_ids)
                if step in (scene.APPROACH,scene.ESCORT,scene.DEPART):
                    route = {scene.APPROACH:'90002',scene.ESCORT:'90003',scene.DEPART:'90004'}[step]
                    key = route,segment
                    if track is None and event.track is not None:
                        self.assertNotIn(key,legs)
                        legs[key] = [self.clock.now]
                    if track is not None and event.track is None:
                        a,b = scene.STAGE['tracks'][route][segment:segment+2]
                        elapsed = self.clock.now-legs[key][0]
                        duration = a[5]+dist(a[:3],b[:3])/b[4]
                        self.assertGreaterEqual(elapsed,duration)
                        self.assertLess(elapsed,duration+1.000001)
                        legs[key].append(self.clock.now)
                        if event.step != scene.COUNTDOWN:
                            point = world.points[str(scene.SLOT)]
                            self.assertEqual((point['x'],point['y'],point['position']['z'],point['layer']),tuple(b[:4]))
                if event.step != step:
                    self.assertEqual(event.step,step+1)
                    seen_steps.append(event.step)
                    assert_progress(event.step)
                self.clock.now += 1
            self.fail((event.step,target,event.segment))

        assert_progress(scene.INTRO)
        enter_saved_checkpoint(scene.INTRO)
        play_to(scene.ESCORT)
        self.assertEqual(seen_steps,list(range(scene.ESCORT+1)))
        saved = deepcopy(self.store.state.story_opening)
        old_session = self.session
        old_session.close()
        self.session = self.fixture.session = self.fresh_session()
        self.assertIsNot(self.session,old_session)
        self.fixture.login(self.session)
        self.fixture.select(self.session,self.role)
        self.assertEqual(self.session.travel.location['map_id'],10005)
        self.load(10005)
        self.assertEqual(self.store.state.story_opening,saved)
        assert_progress(scene.ESCORT)
        area = scene.STAGE['entry_region']
        self.assertEqual(self.session.instances.exited_tour_area,scene.QUEST)
        feed(area)
        before = self.store.path.read_bytes()
        for _ in range(2):
            self.assertEqual(self.story.modern.poll(),[])
            self.assertEqual(self.session.instances.exited_tour_area,scene.QUEST)
            self.assertIsNone(self.store.state.travel['instance'])
            self.assertIsNone(self.store.state.travel['pending'])
            self.assertEqual(self.store.path.read_bytes(),before)
        feed(dict(area,x=area['x']+area['half_x']+1))
        self.assertEqual(self.story.modern.poll(),[])
        self.assertIsNone(self.session.instances.exited_tour_area)
        self.assertEqual(self.store.path.read_bytes(),before)
        event = enter_saved_checkpoint(scene.ESCORT)
        play_to(scene.AWAIT_SOURCE)
        self.assertTrue(checked_bridge_layer)
        self.assertEqual(seen_steps,list(range(scene.AWAIT_SOURCE+1)))
        self.assertEqual([code for code,_ in dialogue],[code for _,code,_ in cues])
        emitted = dict(dialogue)
        for sequence in (((5,13114,0),),scene.GREETING_LINES,scene.ESCORT_LINES,
                         scene.FAREWELL_LINES,((4,187163,0),)):
            for (delay,code,_),(_,next_code,_) in zip(sequence,sequence[1:]):
                elapsed = emitted[next_code]-emitted[code]
                self.assertGreaterEqual(elapsed+1e-9,delay)
                self.assertLess(elapsed,delay+1.000001)
        self.assertEqual(set(legs),{(route,index) for route in ('90002','90003','90004')
                                   for index in range(len(scene.STAGE['tracks'][route])-1)})
        self.assertTrue(all(len(times)==2 for times in legs.values()))
        self.assertTrue(any(op(p)==7 for p in packets),'真实路径应发出BC_MOVE7')
        context = self.store.state.travel['instance']
        self.assertIn(full_data(scene.EVENT,context['created'],event_ints=[1,1]+[0]*30),packets)
        self.assertNotIn(str(scene.SLOT),self.session.npcs.points)
        self.assertEqual(context['phase'],'active')
        self.assertGreaterEqual(self.clock.now-emitted[187163],4)
        before = self.store.path.read_bytes()
        for _ in range(2):
            self.clock.now += 100
            self.assertEqual(self.session.dungeon.poll_replies(),[])
            with self.assertRaisesRegex(ValueError,'原完成条件'):
                event.advance()
            rejected = self.send(q.COMMIT_REQ,struct.pack('>IBI',scene.QUEST,0,0))
            self.assertIn(q.build_result(q.COMMIT_RSP,scene.QUEST,-1),rejected)
            self.assertTrue(any(p[:20]+bytes(4)+p[24:]==snapshot_body
                                for p in rejected if op(p)==q.SNAPSHOT))
            self.assertEqual(self.store.path.read_bytes(),before)
            assert_progress(scene.AWAIT_SOURCE)

    def test_terminal_eight_stays_locked_without_reward_across_retry_and_relogin(self):
        import quest_protocol as q
        from native_purchase_store import PurchaseStore
        from story_modern_entry import snapshot
        event = self.enter(scene.COUNTDOWN)
        self.session.dungeon.poll_replies()
        self.clock.now += 4
        self.session.dungeon.poll_replies()
        self.assertEqual(event.step,scene.AWAIT_SOURCE)
        for relogin in (False,True):
            with self.subTest(relogin=relogin):
                if relogin:
                    self.session.close()
                    self.session = self.fixture.session = self.fresh_session()
                    self.fixture.login(self.session)
                    self.fixture.select(self.session,self.role)
                    self.assertEqual(self.session.travel.location['map_id'],10005)
                    self.load(10005)
                    self.assertEqual(self.session.instances.exited_tour_area,scene.QUEST)
                    area = scene.STAGE['entry_region']
                    self.sample(area['x']+area['half_x']+1,area['y'],area['z'])
                    self.assertEqual(self.story.modern.poll(),[])
                    self.assertIsNone(self.session.instances.exited_tour_area)
                    event = self.enter(scene.AWAIT_SOURCE)
                before = self.store.path.read_bytes()
                with patch.object(self.store,'_commit',wraps=self.store._commit) as commit:
                    for _ in range(2):
                        self.clock.now += 100
                        self.assertEqual(self.session.dungeon.poll_replies(),[])
                        with self.assertRaisesRegex(ValueError,'原完成条件'):
                            event.advance()
                        packets = self.send(q.COMMIT_REQ,struct.pack('>IBI',scene.QUEST,0,0))
                        self.assertIn(q.build_result(q.COMMIT_RSP,scene.QUEST,-1),packets)
                        self.assertEqual(self.store.path.read_bytes(),before)
                    commit.assert_not_called()
                loaded = PurchaseStore(self.store.path,self.store.actor,self.store.policies).state
                self.assertEqual(loaded.story_opening['modern']['bits'],scene.AWAIT_SOURCE)
                held,done = snapshot(loaded.story_opening['modern'],self.role['level'])
                self.assertEqual(held[0].counters,(0,)*8)
                self.assertNotIn(scene.QUEST,done)
                self.assertEqual(self.store.state.travel['instance']['phase'],'active')
                self.assertEqual(self.unchanged_progress(),self.baseline)


if __name__ == '__main__':
    unittest.main()
