"""Eligibility never comes from a client-selected RID or a similarly named buff."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_wudu_tracking import StatusRegistry,TargetView,select_feique_target

class TrackingTests(unittest.TestCase):
    def setUp(self):self.now=[100.];self.s=StatusRegistry('instance:1',clock=lambda:self.now[0])
    def target(self,rid=2,**kw):
        data=dict(actor_id=rid,hp=100,hostile=True,physical_position=(100,0,10,0),scene_token='instance:1');data.update(kw)
        return TargetView(**data)
    def mark(self,target=2,source=1,buff=171405):
        # This is a nominated test status only; production mark binding awaits
        # original callback proof, not a guessed buff-name equivalence.
        self.s.apply(buff,source,target,expires_at=110,scene_token='instance:1')
    def choose(self,targets,**kw):
        args=dict(caster_id=1,caster_position=(0,0,0,0),scene_token='instance:1',candidates=targets,statuses=self.s,required_buff_id=171405)
        args.update(kw);return select_feique_target(**args)
    def test_selected_unmarked_or_other_owner_has_no_eligibility(self):
        self.assertIsNone(self.choose([self.target()],selected_target_id=2))
        self.mark(source=3);self.assertIsNone(self.choose([self.target()],selected_target_id=2))
        self.mark(buff=171101);self.assertIsNone(self.choose([self.target()],selected_target_id=2))
        self.mark();self.assertEqual(self.choose([self.target()]).target.actor_id,2)
    def test_dead_friendly_self_cross_scene_and_layer_rejected(self):
        self.mark();self.mark(target=1)
        for target in (self.target(hp=0),self.target(hostile=False),self.target(rid=1),self.target(scene_token='instance:2'),self.target(physical_position=(0,0,0,1))):
            self.assertIsNone(self.choose([target]))
    def test_original_radius_boundary_and_explicit_legacy_enhancement(self):
        self.mark()
        self.assertIsNotNone(self.choose([self.target(physical_position=(3000,0,0,0))]))
        self.assertIsNone(self.choose([self.target(physical_position=(3001,0,0,0))]))
        self.assertIsNotNone(self.choose([self.target(physical_position=(3800,0,0,0))],enhanced_radius=True))
        self.assertIsNone(self.choose([self.target(physical_position=(3801,0,0,0))],enhanced_radius=True))
    def test_status_expires_at_exact_boundary_and_scene_reset_clears(self):
        self.mark();self.now[0]=109.999;self.assertIsNotNone(self.choose([self.target()]))
        self.now[0]=110;self.assertIsNone(self.choose([self.target()]))
        self.now[0]=100;self.mark();self.s.reset('instance:2')
        self.assertIsNone(self.choose([self.target()]))
    def test_actual_selected_eligible_then_nearest_policy(self):
        for rid in(2,3,4):self.mark(target=rid)
        targets=[self.target(2,physical_position=(1000,0,0,0)),self.target(3),self.target(4)]
        self.assertEqual(self.choose(targets).target.actor_id,3)
        self.assertEqual(self.choose(targets,selected_target_id=2).target.actor_id,2)
        self.assertEqual(self.choose(targets,selected_target_id=99).target.actor_id,3)
    def test_actor_death_or_departure_removes_both_status_directions(self):
        self.mark();self.s.remove_actor(2);self.assertIsNone(self.choose([self.target()]))
        self.mark();self.s.remove_actor(1);self.assertIsNone(self.choose([self.target()]))
    def test_invalid_data_and_duplicate_actor_snapshot_rejected(self):
        with self.assertRaises(ValueError):self.target(hostile=1)
        with self.assertRaises(ValueError):self.choose([self.target(),self.target()])
        with self.assertRaises(ValueError):self.s.apply(171405,1,2,expires_at=float('nan'),scene_token='instance:1')
        with self.assertRaises(ValueError):self.s.apply(171405,1,2,expires_at=99,scene_token='instance:1')
    def test_proven_soul_family_is_distinct_from_parasite_and_needs_no_parasite_prerequisite(self):
        self.s=StatusRegistry('instance:1',clock=lambda:self.now[0],buff_groups={171405:171401,171101:171101})
        self.mark(buff=171101)
        self.assertIsNone(self.choose([self.target()],required_buff_id=None,required_group_id=171401))
        self.mark(buff=171405)
        selected=self.choose([self.target()],required_buff_id=None,required_group_id=171401)
        self.assertEqual(selected.target.actor_id,2)
        self.assertEqual(selected.status_group_id,171401)
        self.s.remove(171101,1,2)
        self.assertIsNotNone(self.choose([self.target()],required_buff_id=None,required_group_id=171401))

if __name__=='__main__':unittest.main()
