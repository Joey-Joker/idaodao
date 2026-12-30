"""Synthetic normal public-entry routes, isolated candidate adapter and tempStore."""
from pathlib import Path
import copy,importlib.util,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat.test_entry_world import WorldEntryTests,fixture
from static.combat.build_wudu_xp_world_candidate import build
import native_entry_world as live

class WuduXPWorldCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        WorldEntryTests.setUpClass()
        p,_=build();s=importlib.util.spec_from_file_location('wudu_world_candidate',p)
        cls.adapter=importlib.util.module_from_spec(s);s.loader.exec_module(cls.adapter)
    def setUp(self):
        self.f=WorldEntryTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.skills=self.f.skills;self.clock=self.f.f.clock
        self.store=self.f.f.store;self.events=self.f.events
        self.patches=[patch.object(live,n,getattr(self.adapter,n))for n in('snapshot','accept')]
        for p in self.patches:p.start();self.addCleanup(p.stop)
        proposed=copy.deepcopy(self.store.state);proposed.powers[4]=(1000,1000);self.store._commit(proposed)
        self.f.effect.powers[4]=(1000,1000)
        self.skills.entry_skills.authority=lambda a,p:self.adapter.authority(self.w,a,p)
    def route(self,flow=90,target=0):
        raw=fixture.request(17120001,flow,target)
        pre=self.w.preflight(0x172,raw)
        return pre if pre is not None else self.w.accepted(self.skills.handle_request(0x172,raw)or[])
    def drain(self):return self.f.drain(8)
    def hits(self):return [v for k,v in self.events if k=='world_mob_hit']
    def test_unselected_normal_route_damages_two_nearby_mobs_once_without_recharge(self):
        before=copy.deepcopy(self.w.state);self.route();self.assertEqual(self.store.state.powers[4],(500,1000))
        self.drain();hits=self.hits();self.assertEqual(len(hits),2)
        self.assertEqual({h['resolved']for h in hits},{17120201})
        self.assertTrue(all(h['damage']>0 and h['hp'][0]==0 for h in hits))
        after=copy.deepcopy(self.w.state);disk=self.store.path.read_bytes()
        self.assertEqual(self.route(),[]);self.assertEqual(self.w.state,after)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.store.state.powers[4],(500,1000))
        self.assertNotEqual(before['mobs'],after['mobs'])
    def test_selected_service_does_not_change_area_or_cancel_after_first_death(self):
        self.route(target=fixture.SERVICE);self.assertTrue(self.skills.entry_skills.last_result['accepted'])
        self.drain();self.assertEqual(len(self.hits()),2)
        phases=[v for k,v in self.events if k=='career_world_entry_phase_committed']
        self.assertEqual([x['skill']for x in phases],list(range(17120101,17120901,100)))
        self.assertTrue(all(x['reason']is None for x in phases))
    def test_six_original_damage_leaves_commit_individually_with_surviving_targets(self):
        # Synthetic large HP fixture only; no true NPC definitions or saves touched.
        for mob in self.w.state['mobs'].values():
            mob['original_definition']['attributes']['nMAX_HP']='1000000'
            mob['hp']=(1000000,1000000);self.w.entries[mob['point_id']]['hp']=mob['hp']
        self.route();self.drain();hits=self.hits()
        self.assertEqual(len(hits),12)
        self.assertEqual({h['resolved']for h in hits},{17120201,17120301,17120401,17120501,17120601,17120801})
        self.assertTrue(all(h['damage']>0 for h in hits))
        self.assertEqual(self.store.state.powers[4],(500,1000))
    def test_no_fresh_position_rejects_before_resource_cost(self):
        self.f.f.terrain.have_sample=False;disk=self.store.path.read_bytes();self.route()
        self.assertFalse(self.skills.entry_skills.last_result['accepted'])
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertFalse(self.hits())
    def test_generation_change_during_sequence_never_hits_replacement(self):
        self.route()
        for mob in self.w.state['mobs'].values():mob['generation']+=1
        self.drain();self.assertFalse(self.hits())
        self.assertEqual(self.store.state.powers[4],(500,1000))
    def test_cancel_by_new_skill_revokes_pending_damage(self):
        self.route();self.skills.entry_skills.cancel('new_accepted_skill')
        self.drain();self.assertFalse(self.hits())
    def test_selected_enemy_death_does_not_cancel_other_area_targets(self):
        actors=sorted(self.w.visible);survivor=self.w.state['mobs'][actors[1]]
        survivor['original_definition']=copy.deepcopy(survivor['original_definition'])
        survivor['original_definition']['attributes']['nMAX_HP']='1000000'
        survivor['hp']=(1000000,1000000);self.w.entries[survivor['point_id']]['hp']=survivor['hp']
        self.route(target=actors[0]);self.drain()
        self.assertEqual(len([h for h in self.hits()if h['actor']==actors[0]]),1)
        self.assertEqual(len([h for h in self.hits()if h['actor']==actors[1]]),6)
    def test_insufficient_xp_rejects_without_charging_or_hitting(self):
        state=copy.deepcopy(self.store.state);state.powers[4]=(499,1000);self.store._commit(state)
        self.f.effect.powers[4]=(499,1000);disk=self.store.path.read_bytes();self.route()
        self.assertFalse(self.skills.entry_skills.last_result['accepted'])
        self.drain();self.assertFalse(self.hits());self.assertEqual(self.store.path.read_bytes(),disk)

if __name__=='__main__':unittest.main()
