"""Full original scene reload preserves own role, bag and saved cultivation."""
import copy,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_career_session_integration as fixtures
from build_scene_probe import decode_scene
from native_role_store import save_roles
from native_map_exploration import initial as map_exploration_initial

class TravelSessionTests(unittest.TestCase):
    def test_cross_map_d47_inventory_and_relogin(self):
        c=fixtures.CareerSessionTests();c.setUp()
        try:
            role=c.session.roles.roles[0];c.select(c.session,role);mall=c.session.active[2]
            first_map=c.session.travel.location['map_id']
            first_load=struct.pack('>IIIIQIIII',40,0xd47,0,1000,role['actor_id'],0xd47,first_map,0,0)
            initialized=c.session.handle_request(0xd47,first_load)
            self.assertEqual(tuple(p for p in initialized if fixtures.op(p) in (0x4722,0x7532)),map_exploration_initial())
            state=copy.deepcopy(mall.store.state);state.wallets['bound_silver']=1000
            state.cultivation['jingmai']['point']=100
            mall.store._commit(state);mall._restore()
            items=copy.deepcopy(mall.store.state.items);growth=copy.deepcopy(mall.store.state.cultivation)
            req=struct.pack('>IIIIQIii',36,0x4e25,0,1001,role['actor_id'],0x4e25,39,0)
            packets=c.session.handle_request(0x4e25,req)
            self.assertEqual(fixtures.op(packets[0]),0x4e26)
            self.assertFalse(c.session.scene_ready)
            scene=decode_scene(next(p for p in packets if fixtures.op(p)==0x3fd))
            self.assertEqual((scene['map_id'],scene['x'],scene['y'],scene['actor']),(10002,308359,132737,role['actor_id']))
            stale=struct.pack('>IIIIQIIII',40,0xd47,0,1002,role['actor_id'],0xd47,10001,0,0)
            self.assertEqual(c.session.handle_request(0xd47,stale),[])
            loaded=struct.pack('>IIIIQIIII',40,0xd47,0,1003,role['actor_id'],0xd47,10002,0,0)
            packets=c.session.handle_request(0xd47,loaded)
            self.assertTrue(c.session.scene_ready);self.assertTrue(any(fixtures.op(p)==0x3e82 for p in packets))
            self.assertEqual(tuple(p for p in packets if fixtures.op(p) in (0x4722,0x7532)),map_exploration_initial())
            self.assertEqual(mall.store.state.items,items);self.assertEqual(mall.store.state.cultivation,growth)
            self.assertEqual(mall.store.state.wallets['bound_silver'],925)
            self.assertIsNone(mall.store.state.travel['pending'])
            save_roles(c.root/'offline_roles.json',[role]);fresh=c.fresh();c.login(fresh)
            rejoin=decode_scene(next(p for p in c.select(fresh,role) if fixtures.op(p)==0x3fd))
            self.assertEqual((rejoin['map_id'],rejoin['x'],rejoin['y']),(10002,308359,132737))
            self.assertEqual(fresh.active[2].store.state.cultivation,growth)
            reloaded=fresh.handle_request(0xd47,loaded)
            self.assertEqual(tuple(p for p in reloaded if fixtures.op(p) in (0x4722,0x7532)),map_exploration_initial())
        finally:c.tearDown()

if __name__=='__main__':unittest.main()
