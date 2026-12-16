"""Original observed151A action leads to private3FD and a safe native return."""
import copy,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_career_session_integration as fixtures
from native_role_store import save_roles
from build_scene_probe import decode_scene
from npc_terrain import TerrainBridge
from career_session import create_career_handlers

class InstanceSceneFlowTests(unittest.TestCase):
    def test_all_audited_maps_keep_original_event_and_safe_solo_return(self):
        for plane,map_id,event in ((504342,10940,13200),(504306,10906,11001),(504307,10924,13005),(501398,10353,13100),(501399,10352,13009)):
            with self.subTest(plane=plane):
                c=fixtures.CareerSessionTests();c.setUp()
                try:
                    (c.root/'instance_entry_probe.flag').write_text('scene only',encoding='utf-8')
                    role=dict(c.session.roles.roles[0],career=5,level=130)
                    save_roles(c.root/'offline_roles.json',[role])
                    terrain=TerrainBridge();terrain.bind(lambda message:None)
                    session=create_career_handlers(fixtures.CANDIDATE,lambda *a,**kw:None,terrain=terrain)[0]
                    c.login(session);c.select(session,role)
                    mall=session.active[2];before=copy.deepcopy(mall.store.state)
                    origin=copy.deepcopy(session.travel.location)
                    def req(mid,body,tick):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,role['actor_id'],mid)+body
                    created=session.handle_request(0x23bd,req(0x23bd,b'\x01',90))
                    self.assertEqual([fixtures.op(p) for p in created],[0x233b,0x23be])
                    team_id=session.team.team_id
                    if plane in (501398,501399):
                        session.handle_request(0x235f,req(0x235f,struct.pack('>i',2),91))
                    entered=session.handle_request(0x3f4,req(0x3f4,struct.pack('>i',plane),100))
                    scene=decode_scene(next(p for p in entered if fixtures.op(p)==0x3fd))
                    self.assertEqual(scene['map_id'],map_id)
                    loaded=session.handle_request(0xd47,req(0xd47,struct.pack('>III',map_id,0,0),101))
                    joined=next(p for p in loaded if fixtures.op(p)==0x1391)
                    self.assertEqual(struct.unpack_from('>Qi',joined,12),(role['actor_id'],event))
                    self.assertEqual(terrain.instance_ui_context['logic_id'],event)
                    self.assertEqual(terrain.instance_ui_context['map_id'],map_id)
                    team_packet=next(p for p in loaded if fixtures.op(p)==0x233b)
                    self.assertEqual(int.from_bytes(team_packet[12:20],'big'),team_id)
                    self.assertEqual(int.from_bytes(team_packet[49:53],'big'),map_id)
                    returned=session.handle_request(0x5079,req(0x5079,b'\x80',102))
                    self.assertEqual(struct.unpack_from('>Qi',returned[0],12),(role['actor_id'],event))
                    self.assertIsNone(terrain.instance_ui_context)
                    session.handle_request(0xd47,req(0xd47,struct.pack('>III',origin['map_id'],0,0),103))
                    self.assertIsNone(session.instances.context)
                    self.assertEqual(session.team.team_id,team_id)
                    self.assertEqual(mall.store.state.travel.get('entries',{}),{})
                    self.assertEqual((mall.store.state.items,mall.store.state.wallets,mall.store.state.cultivation),
                                     (before.items,before.wallets,before.cultivation))
                finally:c.tearDown()
    def test_inspection151a_own_identity_inventory_no_quota_then_return(self):
        c=fixtures.CareerSessionTests();c.setUp()
        try:
            (c.root/'instance_entry_probe.flag').write_text('scene only',encoding='utf-8')
            role=dict(c.session.roles.roles[0],career=5,level=130)
            save_roles(c.root/'offline_roles.json',[role])
            terrain=TerrainBridge();ui_messages=[];terrain.bind(ui_messages.append)
            session=create_career_handlers(fixtures.CANDIDATE,lambda *a,**kw:None,terrain=terrain)[0]
            c.login(session);c.select(session,role)
            mall=session.active[2];before=copy.deepcopy(mall.store.state)
            session.npcs.scene_ready(10011);point=session.npcs.points['959'];npc=point['actor']
            session.npcs.visible={npc};session.npcs.position=(point['x'],point['y'],0,0)
            session.npcs.height_details={'959':dict(physical_z=0,z_factor=2)}
            terrain.receive(dict(kind='npc_player_sample',scene=session.npcs.scene,actor=str(role['actor_id']),
                map_id=10011,position=[point['x'],point['y'],0,0],
                physical_position=[point['x'],point['y'],0],z_factor=2))
            session.travel.location.update(map_id=10011,x=point['x'],y=point['y'],z=0,layer=0)
            def req(mid,body,tick):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,role['actor_id'],mid)+body
            request=req(0x151a,struct.pack('>QiI',npc,1010554305,0),10)
            packets=session.handle_request(0x151a,request)
            self.assertEqual(fixtures.op(packets[0]),0x1519);self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
            scene=decode_scene(next(p for p in packets if fixtures.op(p)==0x3fd))
            self.assertEqual((scene['map_id'],scene['career'],scene['level'],scene['actor']),(10940,5,130,role['actor_id']))
            self.assertGreater(scene['instance'],0)
            loaded=session.handle_request(0xd47,req(0xd47,struct.pack('>III',10940,0,0),11))
            event=[p for p in loaded if fixtures.op(p) in (0x138b,0x1391)]
            self.assertEqual([fixtures.op(p) for p in event],[0x138b,0x1391])
            self.assertEqual(struct.unpack_from('>Qi',event[1],12),(role['actor_id'],13200))
            self.assertEqual([p for p in session.instances.scene_loaded(10940) if fixtures.op(p)==0x138b],[])
            self.assertEqual(mall.store.state.travel['instance']['phase'],'active')
            self.assertEqual(terrain.instance_ui_context['instance'],str(scene['instance']))
            self.assertEqual(terrain.instance_ui_context['actor'],str(role['actor_id']))
            self.assertEqual(terrain.instance_ui_context['map_id'],10940)
            self.assertEqual(mall.store.state.travel.get('entries',{}),{})
            self.assertEqual((mall.store.state.items,mall.store.state.wallets,mall.store.state.cultivation),
                (before.items,before.wallets,before.cultivation))
            packets=session.handle_request(0x5079,req(0x5079,b'\x00',12))
            self.assertEqual(fixtures.op(packets[0]),0x1392)
            self.assertIsNone(terrain.instance_ui_context)
            returned=decode_scene(next(p for p in packets if fixtures.op(p)==0x3fd))
            self.assertEqual((returned['map_id'],returned['instance'],returned['x'],returned['y']),(10011,0,point['x'],point['y']))
            session.handle_request(0xd47,req(0xd47,struct.pack('>III',10011,0,0),13))
            self.assertIsNone(mall.store.state.travel['instance'])
        finally:c.tearDown()

if __name__=='__main__':unittest.main()
