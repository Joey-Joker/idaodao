"""Actual selected Blood primary Store ->two .5s original numeric explosions."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
from native_career_mechanic_state import profile_fingerprint
import native_career_tianxiang_explosions as explosions

class ExplosionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,group=explosions.GROUP,first=True):
  p=dict(copy.deepcopy(self.profiles[7]),_description_semantics_enabled=True,_knack_deco_groups=[]if group is None else[group],deco_ids=[]if group is None else expand_groups([group]))
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;b=f.f.terrain.point;f.r.boss['physical']=(b[0]+500,*b[1:]);f.r.boss['wire']=(b[0]+500,b[1],500,b[3]);f.route(explosions.ROOT,1510);self.assertTrue(e.last_result['accepted'],e.last_result)
  if first:f.r.accepted(f.skills.poll_replies())
  return f,e
 def step(self,f,seconds):f.clock.advance(seconds);return f.r.accepted(f.skills.poll_replies())
 def records(self,e):return e.state.get('status',{}).get(explosions.KEY,{})
 def test_real_first_source_and_exact_half_second_two_positive_pulses_no_child_or_fee(self):
  f,e=self.ready();profile=copy.deepcopy(e.profile);powers=copy.deepcopy(f.effect.powers);cd=copy.deepcopy(f.r.cooldowns);hp=f.r.boss['hp'][0];self.assertEqual(len(self.records(e)),1)
  self.assertAlmostEqual(e._career_tick_cursor['next_at'],100.5);self.step(f,.49);self.assertEqual(f.r.boss['hp'][0],hp)
  self.step(f,.01001);first=f.r.boss['hp'][0];self.assertLess(first,hp);self.assertAlmostEqual(e._career_tick_cursor['next_at'],101.00001)
  self.step(f,.50001);self.assertLess(f.r.boss['hp'][0],first);hp=f.r.boss['hp'];self.step(f,.50001);self.assertEqual(f.r.boss['hp'],hp)
  ticks=[v for k,v in f.events if k=='career_description_tick_committed'];self.assertEqual(sum(v['quotes']for v in ticks),2);self.assertFalse([a for v in ticks for a in v['unexecuted']if a.get('kind')=='periodic_area_damage'])
  self.assertEqual(e.profile,profile);self.assertEqual(f.r.cooldowns,cd);self.assertEqual(f.effect.powers,powers);self.assertNotIn(explosions.LEAF,e.profile['skills'])
 def test_original_normal_and_other_forms_have_no_pojun_explosion(self):
  for group in(None,12104201,12104301):
   with self.subTest(group=group):
    f,e=self.ready(group);hp=f.r.boss['hp'];self.step(f,.51);self.step(f,.51);self.assertEqual(f.r.boss['hp'],hp);self.assertFalse(self.records(e))
 def test_failed_primary_store_never_arms_cap_then_exact_original_retry(self):
  f,e=self.ready(first=False);raw=f.skills.poll_replies();before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual explosion primary source')):f.r.accepted(raw)
  self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(explosions._tables(e)[1])
  f.clock.advance(.31);raw=f.skills.poll_replies();f.r.accepted(raw);self.assertTrue(explosions._tables(e)[1]);hp=f.r.boss['hp'];self.step(f,.50001);self.assertLess(f.r.boss['hp'][0],hp[0])
 def test_failed_pulse_store_retains_budget_hp_rng_then_single_due_retry(self):
  f,e=self.ready();before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual explosion pulse')):self.step(f,.50001)
  self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertEqual(next(iter(self.records(e).values()))['remaining'],2);self.step(f,.01);self.assertEqual(next(iter(self.records(e).values()))['remaining'],1);self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
 def test_expiry_nonce_scope_respawn_new_cast_prevent_late_damage_and_backlog(self):
  for mode in('expiry','nonce','scope','respawn','newcast'):
   with self.subTest(mode=mode):
    f,e=self.ready();hp=f.r.boss['hp']
    if mode=='expiry':f.clock.advance(2)
    elif mode=='nonce':f.r.c.session_nonce='newsession'
    elif mode=='scope':f.r.c.npcs.scene='b'*32
    elif mode=='respawn':f.r.boss=copy.deepcopy(f.r.boss)
    elif mode=='newcast':
     f.clock.advance(.81);f.route(12109001,1511);self.assertTrue(e.last_result['accepted'],e.last_result);hp=f.r.boss['hp']
    self.step(f,.51);self.assertEqual(f.r.boss['hp'],hp)
 def public(self):
  from static.skill_semantics.test_career_bound_selectors import BoundSelectorTests
  BoundSelectorTests.setUpClass();t=BoundSelectorTests();self.addCleanup(t.doCleanups);f,w,e=t.public(7,group=explosions.GROUP);f.route(explosions.ROOT,1520);self.assertTrue(e.last_result['accepted']);w.accepted(f.skills.poll_replies());return t,f,w,e
 def test_public_actual_target_center_round350_two_targets_and_atomic_pulse_store(self):
  t,f,w,e=self.public();actors=sorted(w.state['mobs']);hp={a:n['hp']for a,n in w.state['mobs'].items()};f.f.clock.now+=.50001
  before=copy.deepcopy((w.state,e.state,e.serial,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('actual350round publicpulse')):w.accepted(f.skills.poll_replies())
  self.assertEqual((w.state,e.state,e.serial,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  w.accepted(f.skills.poll_replies());self.assertTrue(all(w.state['mobs'][a]['hp'][0]<hp[a][0]for a in actors));f.f.clock.now+=.50001;w.accepted(f.skills.poll_replies())
  ticks=[v for k,v in f.events if k=='career_description_tick_committed'];self.assertEqual(sum(v['quotes']for v in ticks),4)
 def test_public_unselected_respawn_is_not_added_to_original_cast_generation_map(self):
  t,f,w,e=self.public();other=next(a for a in w.state['mobs']if a!=f.f.target());node=w.state['mobs'][other];hp=node['hp'];node['generation']+=1;w.entries[node['point_id']]['generation']=node['generation']
  f.f.clock.now+=.50001;w.accepted(f.skills.poll_replies());f.f.clock.now+=.50001;w.accepted(f.skills.poll_replies());self.assertEqual(w.state['mobs'][other]['hp'],hp)
  self.assertEqual(sum(v['quotes']for k,v in f.events if k=='career_description_tick_committed'),2)
 def test_preStore_expiry_rechecks_cap_and_original_explosion_leaf_numeric(self):
  import struct
  from native_career_tick_owner import prepare,commit
  f,e=self.ready();f.clock.advance(.50001);p=prepare(e);self.assertEqual(len(p.action.quotes),1);q=p.action.quotes[0]['damage_plan'];fields=q['hits'][0]['original_fields'];words=e.stage_row(explosions.ROOT,explosions.LEAF)['words']
  self.assertEqual(fields['m_eLifeDamageType'],words[24]);self.assertEqual(fields['m_nLifeDamageValue'],words[25]);self.assertEqual(fields['m_fLifeDamageFactor'],struct.unpack('<f',struct.pack('<I',words[26]))[0]);self.assertEqual(fields['m_fLifeDamageParam'],struct.unpack('<f',struct.pack('<I',words[27]))[0])
  before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes();f.clock.advance(2)
  with self.assertRaises(ValueError):commit(p)
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
 def test_same_actual_source_pulse_cannot_quote_same_target_twice_and_fake_cap_denied(self):
  import native_career_action_owner as actions
  from native_career_tick_owner import _facts
  from native_entry_runtime import _snapshot
  from native_career_target_registry import bind
  f,e=self.ready();f.clock.advance(.50001);context=_snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True));facts,registry=_facts(f.r,e,context);after,quoted=explosions.prepare_tick(e,e.state,facts,registry);self.assertEqual(len(quoted),1)
  draft=copy.deepcopy(f.store.state);facts=dict(facts,store_draft=draft);before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate()))
  p=actions.prepare_actions(f.r,e,quoted+quoted,after,facts,registry=registry,cooldowns=f.r.cooldowns)
  with self.assertRaises(ValueError):actions.validate(p,cooldowns=f.r.cooldowns)
  fake=dict(quoted[0],tx_explosion_cap='fake')
  with self.assertRaises(ValueError):actions.prepare_actions(f.r,e,[fake],after,facts,registry=registry,cooldowns=f.r.cooldowns)
  for field,value in(('multiplier',10),('counter_receipt','fake-receipt'),('coefficient_policy','fake-policy')):
   with self.assertRaises(ValueError):actions.prepare_actions(f.r,e,[dict(quoted[0],**{field:value})],after,facts,registry=registry,cooldowns=f.r.cooldowns)
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate()),before)

if __name__=='__main__':unittest.main()
