from pathlib import Path
import sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
from native_skill_facts import SkillFacts

class FactsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self):
        c=audit.RouteCase(decorate_profile(self.profiles[5]));self.addCleanup(c.close)
        scope=c.skills.entry_skills.authority('snapshot',dict(spell=1107005,flow=1,target=0))['scope']
        c.c.power4_scope=lambda:dict(actor=scope[0],map_id=scope[1],scene=scope[2],instance=scope[3])
        c.c.world_mobs=None
        facts=SkillFacts(c.c,c.f.terrain,c.emit,clock=c.clock);c.c.skill_facts=facts
        return c,facts,scope
    def answer(self,c,f,z=None):
        job=f.pending;c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**job['point'],ok=True,
            physical_z=c.f.terrain.point[2]if z is None else z)])
    def test_ground_query_before_native_readiness_not_xyz_assumption(self):
        c,f,scope=self.case();e=c.skills.entry_skills;disk=c.store.path.read_bytes()
        self.assertEqual(f.poll(),[]);self.assertFalse(f.grounded(scope,f.pending['sample']));self.assertIsNone(e.state)
        self.answer(c,f);self.assertEqual(f.poll(),[])
        self.assertTrue(e.members(e.state,e.actor,'ID',11007,c.clock()));self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertFalse(e.state['buffs'][str(e.actor)]['11007']['native'])
        self.assertTrue(f.grounded(scope,c.f.terrain.player_sample(*[scope[2],scope[0],scope[1]])))
        self.assertEqual(f.poll(),[])
    def test_mismatched_or_high_ground_never_grants(self):
        for mode in('height','scene','stale'):
            c,f,scope=self.case();f.poll();self.answer(c,f,z=c.f.terrain.point[2]+1000 if mode=='height'else None)
            if mode=='scene':c.f.terrain.results[f.pending['ticket']]['scene']='other'
            if mode=='stale':c.f.terrain.have_sample=False
            self.assertEqual(f.poll(),[]);self.assertIsNone(c.skills.entry_skills.state)
    def test_stop_clears_real_run_leases_and_no_resource_write(self):
        c,f,scope=self.case();f.poll();self.answer(c,f);f.poll();e=c.skills.entry_skills
        s=e.fresh_state(scope);e.add_buff(s,e.actor,11028,0,[],lifetime='scene');e.state=s
        disk=c.store.path.read_bytes();out=f.stop();self.assertTrue(out)
        self.assertFalse(e.members(e.state,e.actor,'ID',11028,c.clock()));self.assertEqual(c.store.path.read_bytes(),disk)

if __name__=='__main__':unittest.main()
