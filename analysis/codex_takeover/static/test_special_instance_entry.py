"""Captured507F raid entry, original codec validation and one-member roundtrip."""
import copy,struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
from static.dungeons.entry_protocol import decode_special_enter,special_enter_response
import test_career_session_integration as f
from native_role_store import save_roles
from career_session import create_career_handlers
from npc_terrain import TerrainBridge
from build_scene_probe import decode_scene
ACTOR=281475032260659
def req(body,actor=ACTOR):return struct.pack('>IIIIQI',28+len(body),0x507f,0,123,actor,0x507f)+body
class SpecialEntryTests(unittest.TestCase):
    def test_observed_request_and_original_reply_decoder(self):
        body=bytes.fromhex('0000287000000000000000000000000000')
        self.assertEqual(decode_special_enter(req(body),ACTOR),dict(map_id=10352,play_type=0,reserve=0,inviter=0))
        cpu=CPU(body);self.assertEqual(cpu.run(0x3c5b590),(0,17))
        self.assertEqual(cpu.read(OUTPUT,4),10352);self.assertEqual(cpu.read(OUTPUT+4,4),0)
        for error in (0,-1):
            reply=special_enter_response(10352,error)
            cpu=CPU(reply[12:]);self.assertEqual(cpu.run(0x38ff400),(0,12))
            self.assertEqual(cpu.read(OUTPUT+4,4),error&0xffffffff)
        for size in range(17):
            with self.assertRaises(ValueError):decode_special_enter(req(body[:size]),ACTOR)
        with self.assertRaises(ValueError):decode_special_enter(req(body,ACTOR+1),ACTOR)
    def test_original_raid_requests_require_own_group_then_enter_and_return(self):
        for map_id in (10352,10353):
            with self.subTest(map_id=map_id):
                c=f.CareerSessionTests();c.setUp()
                try:
                    (c.root/'instance_entry_probe.flag').write_text('scene QA',encoding='utf-8')
                    role=dict(c.session.roles.roles[0],career=5,level=130)
                    save_roles(c.root/'offline_roles.json',[role])
                    terrain=TerrainBridge();terrain.bind(lambda message:None)
                    session=create_career_handlers(f.CANDIDATE,lambda *a,**k:None,terrain=terrain)[0]
                    c.login(session);c.select(session,role)
                    session.npcs.scene_ready(10004);point=session.npcs.points['4469']
                    session.npcs.visible={point['actor']};session.npcs.position=(point['x'],point['y'],6027,0)
                    session.npcs.height_details={'4469':dict(physical_z=12054,z_factor=2)}
                    session.travel.location.update(map_id=10004,x=point['x'],y=point['y'],z=6027,layer=0)
                    origin=copy.deepcopy(session.travel.location);mall=session.active[2];before=copy.deepcopy(mall.store.state)
                    def request(mid,body,tick=100):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,role['actor_id'],mid)+body
                    raw=request(0x507f,struct.pack('>iiBQ',map_id,0,0,0))
                    rejected=session.handle_request(0x507f,raw)
                    self.assertEqual(struct.unpack_from('>iii',rejected[0],12),(map_id,-1,0))
                    session.handle_request(0x23bd,request(0x23bd,b'\x01'))
                    self.assertEqual(len(session.handle_request(0x507f,raw)),1)
                    session.handle_request(0x235f,request(0x235f,struct.pack('>i',2)))
                    team_id=session.team.team_id
                    for badmap,play,inviter in ((10940,0,0),(map_id,1,0),(map_id,0,123)):
                        rejected=session.handle_request(0x507f,request(0x507f,struct.pack('>iiBQ',badmap,play,0,inviter)))
                        self.assertEqual(struct.unpack_from('>i',rejected[0],16)[0],-1)
                    entered=session.handle_request(0x507f,raw)
                    self.assertEqual(struct.unpack_from('>iii',entered[0],12),(map_id,0,0))
                    self.assertEqual(decode_scene(next(p for p in entered if f.op(p)==0x3fd))['map_id'],map_id)
                    self.assertEqual(session.handle_request(0x507f,raw),[])
                    session.handle_request(0xd47,request(0xd47,struct.pack('>III',map_id,0,0),101))
                    returned=session.handle_request(0x5079,request(0x5079,b'\x80',102))
                    scene=decode_scene(next(p for p in returned if f.op(p)==0x3fd))
                    self.assertEqual((scene['map_id'],scene['x'],scene['y']),(10004,origin['x'],origin['y']))
                    self.assertEqual(session.team.team_id,team_id)
                    self.assertEqual((mall.store.state.items,mall.store.state.wallets,mall.store.state.cultivation),
                                     (before.items,before.wallets,before.cultivation))
                    self.assertEqual(mall.store.state.travel.get('entries',{}),{})
                finally:c.tearDown()
if __name__=='__main__':unittest.main()
