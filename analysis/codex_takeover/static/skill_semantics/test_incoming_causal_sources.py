"""Narrow causal metadata repair, without changing any gameplay arithmetic."""
from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_career_mechanic_state import Draft
from native_career_incoming_sources import finish,DERIVED

class CausalSourceTests(unittest.TestCase):
 def draft(self,career,skills,event='incoming',root=70001):
  return Draft(event,dict(id=career,skills=skills),{},dict(scope=(101,10011,'a'*32,0),
   now=10,root=root,flow=7,generation=4,powers={0:(900,1000),9:(5,100)}))
 def test_all_proven_feature_prefixes_preserve_actual_trigger(self):
  rows=[(0,'shangshan.counter_control',18110001),(0,'liyuan.ward',18106001),
   (4,'baoyu.wuqu_suppress',14103001),(4,'substitute.immunity',14111001),
   (9,'guiqu.guard',20006001),(9,'huajian.counter',20012001),(9,'tiandi.superarmor',20009001),
   (11,'cleanse.motion_guard',11141076),(11,'weiman.channel_armor',11141022),(11,'guard.block',11141032)]
  for career,feature,root in rows:
   with self.subTest(feature=feature):
    d=self.draft(career,[root]);d.action('control',feature=feature,target=202,seconds=2)
    p=finish(d);a=p.actions[0];self.assertEqual(a['source_root'],root);self.assertEqual(a['trigger_root'],70001)
    self.assertEqual(p.power_changes(),{});self.assertEqual((a['target'],a['seconds']),(202,2))
 def test_cause_skill_survives_concurrent_enhancement_and_wrong_learned_event_root(self):
  d=self.draft(0,[18110001,18109501],root=18109501);d.set_status('shouzhong_array',3)
  d.action('prevent_damage',feature='shangshan.guard',target=101)
  a=finish(d).actions[0];self.assertEqual(a['source_root'],18110001);self.assertEqual(a['trigger_root'],18109501)
 def test_unknown_feature_cannot_borrow_other_active_skill_permission(self):
  d=self.draft(0,[18110001]);d.set_status('shangshan_guard',3)
  d.action('control',feature='unproved.family',target=202,seconds=2)
  a=finish(d).actions[0];self.assertEqual(a['source_root'],70001);self.assertNotIn('trigger_root',a)
 def test_unlearned_causal_root_not_minted(self):
  d=self.draft(4,[14101001]);d.action('control',feature='baoyu.wuqu_suppress',seconds=2)
  self.assertEqual(finish(d).actions[0]['source_root'],70001)
 def test_derived_statuses_preserve_every_non_source_field(self):
  for career,rows in DERIVED.items():
   for tag,root in rows.items():
    with self.subTest(career=career,tag=tag):
     d=self.draft(career,list(rows.values()));d.set_status(tag,3,stacks=2,owner_cast='original')
     before=copy.deepcopy(d.own['statuses'][tag]);p=finish(d)
     after=json.loads(p.after_namespace)[str(career)]['statuses'][tag]
     self.assertEqual(after,dict(before,source=root));self.assertEqual(p.power_changes(),{})
 def test_core_activation_on_tick_uses_core_for_actions_and_cd_not_guard(self):
  d=self.draft(12,[11151101,11151301,11150101,11150401],event='tick',root=0)
  d.set_status('guard',2);d.set_status('fengling',5)
  d.action('buff_lease_request',buff_id=260002,milliseconds=5000)
  d.action('stat_lease',tag='fengling_sword_flight',modifiers={'speed_walk_add':100},seconds=5)
  d.action('control',target='nearby',control='airborne',seconds=1)
  d.cooldown(11150101,delta_ms=-7000)
  d.action('cooldown_alias',root=11150401,original_alias=11150501,delta_ms=-7000)
  p=finish(d)
  self.assertEqual({a['source_root']for a in p.actions},{11151101})
  self.assertEqual({a['trigger_root']for a in p.actions},{0})
  self.assertEqual([a['delta_ms']for a in p.actions if 'delta_ms'in a],[-7000,-7000])
 def test_end_immunity_uses_exact_cast_key_not_concurrent_parry(self):
  d=self.draft(8,[19130001,19191001]);d.set_status('parry',3)
  d.action('end_sequence_control_immunity',cast_key='19130001:7:4',reason='expired_fenghuo')
  self.assertEqual(finish(d).actions[0]['source_root'],19130001)
 def test_changsheng_expired_channel_does_not_borrow_live_guard_source(self):
  d=self.draft(12,[11151301,11151601,11150401,11151101,11152001]);d.set_status('guard',3)
  d.action('end_sequence_control_immunity',reason='expired_high_channel')
  d.action('end_sequence_control_immunity',reason='expired_burst_armor')
  d.action('end_stance',stance='fengling',buff_id=260002)
  d.action('shadow_remove',reason='actual_expiry')
  self.assertEqual([a['source_root']for a in finish(d).actions],[11151601,11150401,11151101,11152001])
 def test_duplicate_event_cannot_gain_repaired_effects_or_status_mutation(self):
  d=self.draft(0,[18110001]);d.duplicate=True;d.action('control',feature='shangshan.counter_control')
  p=finish(d);self.assertEqual(p.actions,[]);self.assertEqual(p.after_namespace,p.before_namespace)

if __name__=='__main__':unittest.main(verbosity=2)
