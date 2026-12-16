"""江湖醉喷酒的实际目标、代次和存档提交边界。"""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
from native_knack_effects import expand_groups
from native_career_mechanic_facts import augment
from native_entry_runtime import _snapshot
import native_gaibang_jianghu as spray
import native_career_periodic_owner as periodic

class DrunkSourceBoundaryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profile=audit.load_profiles(130)[3]
 def ready(self,*groups):
  p=copy.deepcopy(self.profile);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[13108300,*groups];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  f.effect.powers[9]=(100,100);f.effect.powers[10]=(100,100)
  from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
  TargetBridgeTests().facing(f.r);x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l);f.r.rng.seed(1)
  return f,f.r,e
 def lease(self,r,e):return (e.state or{}).get('status',{}).get('career_effect_leases',{}).get(f'{r.boss["actor"]}:13112001:{spray.DRUNK_FEATURE}')
 def facts(self,r,e):
  c=_snapshot(r,dict(spell=13108001,flow=900,target=r.boss['actor']))
  return augment(r,e,c,root=13108001,flow=900,generation=e.generation)
 def pump(self,f):
  e=f.skills.entry_skills
  if e.pending:f.clock.now=max(f.clock(),e.pending['next_at'])+.00001
  raw=f.skills.poll_replies();f.r.accepted(raw);return raw
 def first_drink(self,f):
  f.route(13112001,980);self.assertTrue(f.skills.entry_skills.last_result['accepted']);f.drain()
 def start_spray(self,f):
  self.first_drink(f);f.route(13112001,981);e=f.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(6):
   f.clock.now=max(f.clock(),e.pending['next_at'])+.00001
   raw=f.skills.poll_replies()
   if any((p:=e.authorize(v))and p['kind']=='default'for v in raw):return raw
   f.r.accepted(raw)
  self.fail('actual Jianghu DEFAULT not reached')
 def sprayed(self,*groups):
  f,r,e=self.ready(*groups);r.accepted(self.start_spray(f));self.assertIsNotNone(self.lease(r,e))
  return f,r,e
 def test_self_drink_and_jianghu_first_input_do_not_mark_enemy(self):
  f,r,e=self.ready();f.route(13110001,979);f.drain();self.first_drink(f)
  self.assertFalse(self.facts(r,e)['target_drunk']);self.assertIsNone(self.lease(r,e))
  f.route(13108001,983);f.drain()
  self.assertTrue(any(k=='dungeon_player_hit'and v['spell']==13108001 and v['damage']>0 for k,v in f.events))
  self.assertFalse(e.state.get('status',{}).get(periodic.KEY))
 def test_spray_lease_and_hit_reduction_share_three_second_boundary(self):
  for group,seconds in((None,3),(13112300,3)):
   with self.subTest(group=group):
    f,r,e=self.sprayed(*([group]if group else[]));lease=self.lease(r,e)
    self.assertAlmostEqual(lease['until']-f.clock(),seconds)
    self.assertEqual(lease['modifiers']['hit_rate_add'],-.15)
    self.assertTrue(self.facts(r,e)['target_drunk']);self.assertIn('LOCAL',self.facts(r,e)['fact_origins']['target_drunk'])
    hit=r._npc().stats.hit_rate;f.clock.now=lease['until']-.00001
    self.assertTrue(self.facts(r,e)['target_drunk']);self.assertEqual(r._npc().stats.hit_rate,hit)
    f.clock.now=lease['until'];self.assertFalse(self.facts(r,e)['target_drunk'])
    self.assertAlmostEqual(r._npc().stats.hit_rate,hit+.15)
 def test_real_spray_then_nusao_hits_without_creating_periodic_source(self):
  f,r,e=self.sprayed();hp=r.boss['hp'][0]
  f.route(13108001,983);f.drain()
  self.assertLess(r.boss['hp'][0],hp)
  self.assertFalse(e.state['status'].get(periodic.KEY));self.assertFalse(periodic.committed(e))
 def test_spray_store_failure_keeps_enemy_clean_and_exact_retry_installs_once(self):
  f,r,e=self.ready();raw=self.start_spray(f);before=copy.deepcopy((e.state,r.boss,r.rng.getstate(),r.store.state));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('spray Store failure')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((e.state,r.boss,r.rng.getstate(),r.store.state),before);self.assertEqual(r.store.path.read_bytes(),disk)
  self.assertFalse(self.facts(r,e)['target_drunk']);self.assertIsNone(self.lease(r,e))
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry)
  self.assertTrue(self.facts(r,e)['target_drunk']);lease=copy.deepcopy(self.lease(r,e));dp=r.boss['dingli']
  r.accepted(raw);self.assertEqual(self.lease(r,e),lease);self.assertEqual(r.boss['dingli'],dp)
 def test_spray_target_range_facing_and_layer_cannot_apply_drunk(self):
  for change in('outside','behind','layer'):
   with self.subTest(change=change):
    f,r,e=self.ready();raw=self.start_spray(f);x,y,z,l=f.f.terrain.point
    position=(x+501,y,z,l)if change=='outside'else(x-100,y,z,l)if change=='behind'else(x+100,y,z,l+1)
    r.boss['physical']=position;r.boss['wire']=(position[0],position[1],10,position[3]);r.accepted(raw)
    self.assertIsNone(self.lease(r,e));self.assertFalse(e.state.get('status',{}).get(periodic.KEY))
 def test_expired_or_replaced_target_has_no_nusao_burn(self):
  for change in('expiry','replacement'):
   with self.subTest(change=change):
    f,r,e=self.sprayed()
    if change=='expiry':f.clock.now=self.lease(r,e)['until']
    else:r.boss=copy.deepcopy(r.boss)
    self.assertFalse(self.facts(r,e)['target_drunk']);f.route(13108001,983);f.drain()
    self.assertFalse(e.state.get('status',{}).get(periodic.KEY))
 def test_scene_and_form_replacement_clear_drunk_source(self):
  for change in('scene','profile'):
   with self.subTest(change=change):
    f,r,e=self.sprayed()
    if change=='scene':
     e.reset();self.assertIsNone(self.lease(r,e));self.assertIsNone(e.scope)
    else:
     p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[13108100];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
     f.skills.update_profile(p);f.c.profile=f.skills.profile
     self.assertIsNone(self.lease(r,e))
 def test_old_nusao_periodic_record_is_retired_without_damage(self):
  f,r,e=self.sprayed()
  state=copy.deepcopy(e.state)
  state['status'][periodic.KEY]={'old':dict(root=13108001,kind='gaibang_nusao_burn')}
  cleaned,actions=periodic.prepare_tick(e,state,self.facts(r,e),None)
  self.assertNotIn(periodic.KEY,cleaned['status']);self.assertFalse(actions)
  self.assertIn(periodic.KEY,state['status'])

if __name__=='__main__':unittest.main(verbosity=2)
