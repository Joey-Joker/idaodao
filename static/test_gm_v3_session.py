"""Real Coordinator + Skills + GM queue, using only temporary character files."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_career_session_integration as fixtures
from native_role_store import save_roles,load_roles
from build_scene_probe import decode_scene

class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.CareerSessionTests();self.case.setUp()
        role=dict(self.case.session.roles.roles[0],career=5,level=110)
        save_roles(self.case.root/'offline_roles.json',[role])
        self.c=self.case.fresh();self.case.login(self.c);self.case.select(self.c,role)
        self.c.scene_ready=True
    def tearDown(self):self.case.tearDown()
    def test_real_queue_integration_updates_future_growth_and_scene_without_rebuilding_handlers(self):
        c=self.c;mall=c.active[2];handlers=list(c.active)
        before=copy.deepcopy(mall.store.state)
        rid=c.gm.bus.submit(c.role['actor_id'],dict(action='set_level',level=130))
        packets=c.gm.poll()
        self.assertEqual(c.gm.bus.get(rid)['state'],'applied')
        self.assertEqual(c.role['level'],130);self.assertEqual(c.profile['level'],130)
        self.assertEqual(c.active,handlers)
        self.assertEqual(c.active[0].entry_skills.profile['level'],130)
        self.assertEqual(c.active[1].profile['level'],130)
        self.assertEqual(mall.store.state.items,before.items)
        self.assertEqual(mall.store.state.equipped,before.equipped)
        self.assertEqual(mall.store.state.cultivation,before.cultivation)
        grown,powers=c.prepare_cultivation_profile(mall.store.state.cultivation)
        self.assertEqual(grown['level'],130);self.assertEqual(grown['fight'],c.profile['fight'])
        roles=self.case.login(c)['roles'];self.assertEqual(roles[0]['level'],130)
        scene_packets=self.case.select(c,c.role)
        scene=decode_scene(next(p for p in scene_packets if fixtures.op(p)==0x3fd))
        self.assertEqual(scene['level'],130)
        self.assertEqual(load_roles(self.case.root/'offline_roles.json')[0]['level'],130)
        self.assertEqual(fixtures.op(packets[0]),0x551)
        self.assertNotIn(0x343,[fixtures.op(p)for p in packets])

if __name__=='__main__':unittest.main()
