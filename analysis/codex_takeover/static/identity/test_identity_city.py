"""Strict canonical city state and original-source boundary tests."""
from pathlib import Path
import sys,copy,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_city as c
class CityStateTests(unittest.TestCase):
    def state(self):return c.attributes(c.select(c.initial_state(),26000102,1000),26000102,[3,6,2,4],1000)
    def test_original_script_roles_scene_and_seven_valid_default_jobs(self):
        catalog=c.catalog();self.assertEqual(catalog.script['title'],'风起武林')
        self.assertEqual(catalog.plane['dwMapId'],'202618');self.assertEqual(catalog.plane['dwNormalMapId'],'10010')
        self.assertEqual([n for n in catalog.roles if catalog.roles[n].get('unlocked')=='1'],[26000102,26000101])
        valid=[]
        for wid in catalog.defaults:
            try:catalog.job(wid);valid.append(wid)
            except ValueError:pass
        self.assertEqual(valid,[277001,277003,277004,277005,277007,277008,277009])
    def test_canonical_integer_only_main_state_integration(self):
        import identity_state
        progress=identity_state.default_progress();progress['activities']['city']=self.state()
        identity_state.validate_progress(progress)
        bad=self.state();bad['roles'][c.key(26000102)]['recovery_at']=1000.0
        with self.assertRaises(ValueError):c.validate_state(bad)
        bad=self.state();bad['roles'][c.key(26000102)]['energy']=True
        with self.assertRaises(ValueError):c.validate_state(bad)
    def test_private_currency_external_item_and_excess_attr_not_accepted(self):
        for field,value in(('items',{'1000049':99}),('attributes',[6,10,4,8]),('energy',301)):
            bad=self.state();bad['roles'][c.key(26000102)][field]=value
            with self.assertRaises(ValueError):c.validate_state(bad)
    def test_selected_role_persisted_energy_idle_recovery_and_no_reset_farm(self):
        s=self.state();s['roles'][c.key(26000102)]['energy']=290
        out=c.select(s,26000101,1000);self.assertEqual(c.current(out)['energy'],300)
        out=c.select(out,26000102,1000);self.assertEqual(c.current(out)['energy'],290)
        self.assertEqual(c.current(c.advance(out,1005))['energy'],290)
        self.assertEqual(c.current(c.advance(out,1006))['energy'],291)
        self.assertEqual(c.current(s)['energy'],290)
    def test_minimum_work_and_earned_private_reward_are_pure_once(self):
        s=c.start(self.state(),277001,5,1000,owner=0x10000034fa033,scene='city',session='session',token='one')
        before=copy.deepcopy(s);s=c.accrue(s,'one',5,1300);self.assertEqual(c.current(before)['energy'],300)
        q=c.reward(s,277001,1300);self.assertEqual(q['private_currency'],dict(item_id=99001,count=10))
        self.assertEqual(c.current(q['state_after'])['energy'],295);self.assertEqual(q['skill_points'],5)
        with self.assertRaises(ValueError):c.reward(q['state_after'],277001,1300)
if __name__=='__main__':unittest.main()
