"""Actual Coordinator all65 scene lifecycle, using only temporary role stores.

Level200 is a test admission fixture. NPC attributes remain the original data.
The native terrain bridge gets synthetic physical1000/wire500 responses; no
game process, HTTP server, production save, or native invocation is touched.
"""
from pathlib import Path
import copy,json,struct,sys,unittest,uuid
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(CORE));sys.path.insert(0,str(CORE/'static'))
import test_career_session_integration as f
from career_session import create_career_handlers
from native_role_store import save_roles
from native_dungeon_content import content as legacy_content
from native_all_dungeon_content import content,supported_maps
from native_dungeon_damage import POLICY
from native_dungeon_portal import Portal
from native_dungeon_entry_npcs import ENTRY_TEMPLATES
from npc_terrain import TerrainBridge
from build_scene_probe import decode_scene
from native_yanwu import MAP as YANWU_MAP

class AllDungeonSessionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.f=f.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        config=dict(enabled=True,version=2,content='all65',policy=POLICY,maps=sorted(supported_maps()))
        (self.f.root/'offline_dungeon_rules.json').write_text(json.dumps(config),encoding='utf8')
        self.role=dict(self.f.session.roles.roles[0],level=200,career=5)
        save_roles(self.f.root/'offline_roles.json',[self.role])
        self.terrain=TerrainBridge();self.messages=[];self.events=[]
        def send(message):
            self.messages.append(copy.deepcopy(message))
            if message['type']=='npc_height_query':
                q=message['payload']
                self.assertTrue(self.terrain.receive(dict(kind='npc_height_result',
                    request_id=q['request_id'],scene=q['scene'],actor=q['actor'],map_id=q['map_id'],
                    points=[dict(p,ok=True,wire_z=500,physical_z=1000,z_factor=2) for p in q['points']])))
        self.terrain.bind(send)
        factory=lambda *a,**kw:Portal(*a,**dict(kw,start_http=False))
        with patch('native_dungeon_portal.Portal',side_effect=factory):
            self.c=create_career_handlers(f.CANDIDATE,lambda *a,**kw:self.events.append((a,kw)),terrain=self.terrain)[0]
            self.f.login(self.c);self.f.select(self.c,self.role)
        self.addCleanup(self.c.close)
        self.tick=1000
    def req(self,mid,body):
        self.tick+=1
        return struct.pack('>IIIIQI',28+len(body),mid,0,self.tick,self.role['actor_id'],mid)+body
    def loaded(self,mid):
        return self.c.handle_request(0xd47,self.req(0xd47,struct.pack('>III',mid,0,0)))
    def sample(self,x,y,mid):
        self.assertTrue(self.terrain.receive(dict(kind='npc_player_sample',scene=self.c.npcs.scene,
            actor=str(self.role['actor_id']),map_id=mid,position=[x,y,500,0],
            physical_position=[x,y,1000],z_factor=2)))
    def enter_check(self,mid,packets):
        scene=decode_scene(next(p for p in packets if f.op(p)==0x3fd))
        self.assertEqual(scene['map_id'],mid);self.assertGreater(scene['instance'],0)
        self.assertEqual(scene['level'],200)
        self.assertIsNone(self.c.dungeon.boss)
        packets=self.loaded(mid)
        self.assertTrue(any('打开离线话本导航.cmd'.encode('utf-8') in packet for packet in packets))
        self.assertTrue(any('退出当前话本'.encode('utf-8') in packet for packet in packets))
        first=content(mid)['bosses'][0]['position']
        self.assertTrue(any(str(round(first['x']/100)).encode('ascii') in packet and
                            str(round(first['y']/100)).encode('ascii') in packet for packet in packets))
        self.assertEqual(self.c.instances.context['phase'],'active')
        self.assertIsNone(self.c.active[2].store.state.travel['pending'])
        self.assertEqual(self.c.dungeon.rows,content(mid)['bosses'])
        if mid==11611:
            self.assertFalse({0x138b,0x1391}&{f.op(p) for p in packets})
            self.assertIsNone(self.c.instances.designer_instance)
        self.c.dungeon.poll_replies();self.assertIsNone(self.c.dungeon.boss)
        p=content(mid)['bosses'][0]['position'];self.sample(p['x']+2000,p['y'],mid)
        self.c.dungeon.poll_replies();self.c.dungeon.poll_replies()
        boss=self.c.dungeon.boss;self.assertIsNotNone(boss)
        self.assertEqual(boss['row']['template_id'],content(mid)['bosses'][0]['template_id'])
        self.assertEqual(boss['hp'],(content(mid)['bosses'][0]['max_hp'],)*2)
        self.assertEqual((boss['wire'][2],boss['physical'][2]),(500,1000))
    def leave_check(self,origin):
        packets=self.c.instances.leave_offline(uuid.uuid4().hex)
        scene=decode_scene(next(p for p in packets if f.op(p)==0x3fd))
        self.assertEqual(scene['map_id'],origin['map_id']);self.assertEqual(scene['instance'],0)
        self.loaded(origin['map_id'])
        self.assertIsNone(self.c.instances.context);self.assertIsNone(self.c.dungeon.boss)
        self.assertIsNone(self.c.active[2].store.state.travel['pending'])
        self.assertEqual((self.c.travel.location['x'],self.c.travel.location['y']),(origin['x'],origin['y']))
    def test_all65_actual_coordinator_navigation_original_hp_and_return(self):
        c=self.c
        self.assertTrue(c.expanded);self.assertEqual(c.dungeon.maps,supported_maps()|{YANWU_MAP,43001})
        self.assertEqual(set(c.portal.maps),supported_maps());self.assertIsNone(c.portal.http)
        self.assertEqual(c.dungeon.content_provider.__module__,'native_all_dungeon_content')
        self.assertEqual(c.dungeon.attack_provider.__name__,'native_all_dungeon_attacks')
        initial=copy.deepcopy(c.active[2].store.state)
        for mid in sorted(supported_maps()):
            with self.subTest(map_id=mid):
                origin=copy.deepcopy(c.travel.location)
                self.enter_check(mid,c.instances.enter_offline(mid,uuid.uuid4().hex))
                self.leave_check(origin)
        after=c.active[2].store.state
        self.assertEqual((after.items,after.wallets,after.cultivation),(initial.items,initial.wallets,initial.cultivation))
        self.assertEqual(after.travel.get('entries',{}),{})
        self.assertEqual(len(supported_maps()),65)
    def test_wudu_first_attack_rebinds_motion_after_entering_dungeon(self):
        from native_career_motion_bridge import _get as motion_bridge
        from native_career_wudu_tracking import ATTR, _token
        from native_entry_world import snapshot
        from native_world_mob_runtime import WorldMobRuntime
        from native_wudu_dungeon import WuduDungeonTracking
        from test_dungeon_runtime import request as cast_request
        c=self.c
        entry=c.active[0].entry_skills
        world=c.world_mobs=WorldMobRuntime(c,self.terrain,entry.emit)
        origin=copy.deepcopy(c.travel.location)
        self.loaded(origin['map_id'])
        self.sample(origin['x'],origin['y'],origin['map_id'])
        context=snapshot(world,dict(spell=0,flow=0,observe_only=True))
        entry.scope=context['scope']
        entry.state=entry.fresh_state(entry.scope)
        # A prior landed Wudu skill creates this scene-owned tracking ledger.
        tracker=WuduDungeonTracking(world)
        tracker.scene=_token(context)
        setattr(world,ATTR,tracker)
        old_bridge=motion_bridge(world,entry)
        self.enter_check(10940,c.instances.enter_offline(10940,uuid.uuid4().hex))
        self.assertIsNone(entry._career_motion_bridge)
        boss=c.dungeon.boss
        x,y,*_=boss['physical']
        self.sample(x+100,y,10940)
        raw=cast_request(17100001,91,boss['actor'],actor=self.role['actor_id'])
        c.handle_request(0x172,raw)
        self.assertTrue(entry.last_result['accepted'],entry.last_result)
        packets=c.poll_replies()
        self.assertTrue(any(f.op(p)==0x15f and int.from_bytes(p[12:16],'big')==17100101 for p in packets))
        self.assertIs(entry._career_motion_bridge.owner,c.dungeon)
        self.assertIsNot(entry._career_motion_bridge,old_bridge)
    def prepare_npc(self,world,template):
        c=self.c;c.npcs.scene_ready(world)
        p=next(p for p in c.npcs.points.values() if p['template_id']==template)
        c.travel.location.update(map_id=world,x=p['x'],y=p['y'],z=500,layer=0)
        self.terrain.activate(c.npcs.scene,self.role['actor_id'],world);self.sample(p['x'],p['y'],world)
        c.npcs.visible={p['actor']};c.npcs.position=(p['x'],p['y'],500,0)
        c.npcs.height_details={str(p['instance_id']):dict(physical_z=1000,z_factor=2)}
        return p
    def test_original151a_single_team_challenge_and507f_raids(self):
        for mid,function in ((10940,1010554305),(10906,1010554308),(10924,1010554311)):
            with self.subTest(native='151a',map_id=mid):
                p=self.prepare_npc(10011,10105543);origin=copy.deepcopy(self.c.travel.location)
                raw=self.req(0x151a,struct.pack('>QiI',p['actor'],function,0))
                packets=self.c.handle_request(0x151a,raw)
                self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
                self.enter_check(mid,packets);self.leave_check(origin)
        self.c.handle_request(0x23bd,self.req(0x23bd,b'\1'))
        self.c.handle_request(0x235f,self.req(0x235f,struct.pack('>i',2)))
        for mid in (10352,10353):
            with self.subTest(native='507f',map_id=mid):
                self.prepare_npc(10004,20110039);origin=copy.deepcopy(self.c.travel.location)
                packets=self.c.handle_request(0x507f,self.req(0x507f,struct.pack('>iiBQ',mid,0,0,0)))
                self.assertEqual(struct.unpack_from('>iii',packets[0],12),(mid,0,0))
                self.enter_check(mid,packets);self.leave_check(origin)
    def test24_entrances_and_existing_services_retained(self):
        c=self.c;found=set()
        for mid in c.npcs.catalog:
            c.npcs._select_resource(mid)
            found.update((mid,p['instance_id'],p['template_id']) for p in c.npcs.points.values() if p['template_id'] in ENTRY_TEMPLATES)
        self.assertEqual(len(found),24)
        for mid,ref in ((10001,'static/npc/jiuhua_world_npcs.json'),
                        (10011,'static/dungeons/jiangnan_entry_world_npcs.json'),
                        (10004,'static/dungeons/yanyun_entry_world_npcs.json')):
            before=json.loads((CORE/ref).read_text(encoding='utf8'))
            rows={p['instance_id']:p for p in c.npcs.catalog[mid][0]['npcs']}
            for p in before['npcs']:
                self.assertEqual(rows[p['instance_id']]['template_id'],p['template_id'])
                self.assertEqual(rows[p['instance_id']]['position'],p['position'])
        self.assertIsNotNone(c.market);self.assertIsNotNone(c.npc_shops)
        self.assertIsNotNone(c.gifts);self.assertIsNotNone(c.shenbing);self.assertIsNotNone(c.cultivation)

if __name__=='__main__':unittest.main()
