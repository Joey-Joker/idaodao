"""Real paid guard C2S -> original NPC quote -> one Store and owned counter."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
import native_wanxiang_guard_counter as wx

class GuardProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def guard(self,*,form=None,points=0,behind=False,hp=None):
  p=copy.deepcopy(self.profiles[13]);p['_description_semantics_enabled']=True
  if form:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p['_knack_deco_groups']=[form];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([form])));p=enhance_profile(p)
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  from static.skill_semantics import test_career_target_motion_bridge as motion
  motion.TargetBridgeTests().facing(f.r)
  x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x+(100 if behind else-100),y,z,layer)
  f.effect.powers[10]=(points,4);f.r.rng.seed(1)
  if hp is not None:
   maximum=f.r.boss['hp'][1];f.r.boss['hp']=(hp,maximum)
   draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[hp,maximum];f.store._commit(draft)
  f.route(wx.ROOT,920);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertIn(wx.STAMP,e.state['career_semantics']['13']['statuses']['guard'])
  return f,e
 def test_real_cast_front_guard_blocks_and_original_single_input_hits_once(self):
  f,e=self.guard();hp=f.store.state.powers[0];npc=f.r.boss['hp'];dp=f.r.boss['dingli']
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertTrue(out);self.assertEqual(f.store.state.powers[0],hp);self.assertLess(f.r.boss['hp'][0],npc[0]);self.assertLess(f.r.boss['dingli'][0],dp[0])
  self.assertEqual(f.effect.powers[10],(1,4));guard=e.state['career_semantics']['13']['statuses']['guard']
  self.assertEqual(guard['stage'],2);self.assertEqual(guard['source'],wx.ROOT);self.assertEqual(guard[wx.STAMP]['flow'],920)
  self.assertIn('liuyun_second',e.state['career_semantics']['13']['statuses']);self.assertTrue(any(v['installed']for v in e._career_incoming_receipts.values()))
 def test_real_guard_does_not_block_behind_expired_or_actual_miss(self):
  for invalid in('behind','expired','miss'):
   with self.subTest(invalid=invalid):
    f,e=self.guard(behind=invalid=='behind');npc=f.r.boss['hp'];hp=f.store.state.powers[0]
    if invalid=='expired':f.clock.advance(3.01)
    if invalid=='miss':f.r.rng.seed(15) # Original current96% hit;first roll .965242 is a real miss.
    f.r._attack(f.f.terrain.point)
    self.assertEqual(f.r.boss['hp'],npc);self.assertEqual(f.effect.powers[10],(0,4))
    if invalid!='miss':self.assertLess(f.store.state.powers[0][0],hp[0])
 def test_real_store_io_preserves_hp_guard_resources_rng_and_raw_retry_once(self):
  f,e=self.guard();before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.effect.powers,f.r.flow));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('actual Wx counter Store')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((f.store.state,e.state,f.r.boss,f.effect.powers,f.r.flow),before);self.assertEqual(f.r.rng.getstate(),rng)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.effect.powers[10],(1,4))
 def test_actual_four_blocks_have_one_auto_fifth_and_finite_manual_window(self):
  f,e=self.guard();first=f.r.boss['hp'][0]
  for index in range(4):
   if index:f.clock.advance(2.51) # Actual original basic NPC attack readiness, within continued3s guard.
   f.r.rng.seed(1)
   with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
   self.assertEqual(f.effect.powers[10],(index+1,4))
  statuses=e.state['career_semantics']['13']['statuses'];self.assertNotIn('guard',statuses);self.assertIn('guizhen_manual',statuses)
  self.assertEqual(statuses['guizhen_manual']['until'],f.clock()+3);self.assertLess(f.r.boss['hp'][0],first)
 def test_actual_wuqu_mark_only_real_damage_and_same_spawn_ten_seconds(self):
  f,e=self.guard(form=wx.WUQU);f.r._attack(f.f.terrain.point)
  from native_entry_runtime import _snapshot
  c=_snapshot(f.r,dict(spell=wx.GUAN,flow=921,target=f.r.boss['actor'],observe_only=True));c['root']=wx.GUAN
  self.assertEqual(wx.ranmo_range_bonus(f.r,e,c),600)
  saved=f.r.boss;f.r.boss=copy.deepcopy(saved)
  self.assertEqual(wx.ranmo_range_bonus(f.r,e,c),0);f.r.boss=saved
  f.clock.advance(10.01);self.assertEqual(wx.ranmo_range_bonus(f.r,e,c),0)
 def test_actual_wuqu_failed_store_never_grants_mark(self):
  f,e=self.guard(form=wx.WUQU)
  with patch.object(f.store,'_commit',side_effect=OSError('mark Store')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertFalse(any(k.startswith(wx.RANMO)for k in e.state['career_semantics']['13']['statuses']))
 def test_actual_pojun_counter_uses_real_area_roster_never_invents_players(self):
  f,e=self.guard(form=wx.PJ,points=3);hp=f.r.boss['hp'][0];f.r._attack(f.f.terrain.point)
  self.assertLess(f.r.boss['hp'][0],hp);self.assertEqual(f.effect.powers[10],(4,4));self.assertEqual(len(f.store.state.travel['instance']['hp']),1)
  self.assertNotIn('guard',e.state['career_semantics']['13']['statuses'])
  control=e.state['status']['career_controls'][str(f.r.boss['actor'])];self.assertAlmostEqual(control['until'],f.clock()+1)
  self.assertFalse(any('player_bonus'in k for k in e.state['career_semantics']['13']['statuses']))
 def test_actual_counter_kill_original_death_reward_once(self):
  f,e=self.guard(hp=1);actor=f.r.boss['actor']
  with patch.object(f.r,'reward_provider',wraps=f.r.reward_provider)as rewards:f.r._attack(f.f.terrain.point);self.assertEqual(rewards.call_count,1)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(f.store.state.travel['instance']['dead'].count(actor),1)
 def test_real_wuqu_mark_extends_actual_guan_stage_and_grounded_damage_beyond_base(self):
  f,e=self.guard(form=wx.WUQU);f.r._attack(f.f.terrain.point)
  x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x-1100,y,z,layer);before=f.r.boss['hp'][0]
  f.route(wx.GUAN,921);self.assertTrue(e.last_result['accepted'],e.last_result)
  row=e.pending['plan']['stages'][0]['row'];self.assertEqual(row['selection']['distanceMax'],1300)
  self.assertEqual(row['_owned_guard_ranmo_range']['original_selection']['distanceMax'],700)
  f.clock.advance(.1);packets=f.skills.poll_replies();raw=next(p for p in packets if(e.authorize(p)or{}).get('kind')=='default')
  self.assertEqual(f.r.accepted([raw]),[]);self.assertEqual(f.r.boss['hp'][0],before)
  bridge=e._career_motion_bridge;job=next(iter(bridge.rows.values()))['pending'].job
  self.assertEqual(len(job.points),4)
  f.f.terrain.results[job.ticket]=dict(scene=job.authority.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
  self.assertTrue(out);self.assertLess(f.r.boss['hp'][0],before);self.assertTrue(e.authorize(raw)['done'])
  self.assertNotIn('guard',e.state['career_semantics']['13']['statuses'])
  self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])
 def test_real_new_cast_revokes_old_guard_only_on_successful_store(self):
  f,e=self.guard();old=copy.deepcopy(e.state)
  with patch.object(f.store,'_commit',side_effect=OSError('next Cast Store')):
   f.route(wx.GUAN,921);self.assertFalse(e.last_result['accepted'])
  self.assertEqual(e.state,old)
  f.route(wx.GUAN,921);self.assertTrue(e.last_result['accepted']);self.assertNotIn('guard',e.state['career_semantics']['13']['statuses'])
 def test_original_first_input_strong_counter_is_one_and_half_once_then_normal(self):
  f,e=self.guard();hp=f.r.boss['hp'][0];dp=f.r.boss['dingli'][0]
  with patch.object(wx,'quote_attack',wraps=wx.quote_attack)as quotes:f.r._attack(f.f.terrain.point)
  self.assertEqual(quotes.call_count,1);kw=quotes.call_args.kwargs
  self.assertEqual(kw['career_modifiers'].damage_factor,1.5);self.assertEqual(kw['career_modifiers'].dingli_factor,1.5)
  self.assertEqual(kw['catalog_data']['nodes'][str(wx.ROOT)]['declared_subskills'],[])
  strong_hp=hp-f.r.boss['hp'][0];strong_dp=dp-f.r.boss['dingli'][0]
  f.clock.advance(2.51);f.r.rng.seed(1);hp=f.r.boss['hp'][0];dp=f.r.boss['dingli'][0]
  with patch.object(wx,'quote_attack',wraps=wx.quote_attack)as quotes:f.r._attack(f.f.terrain.point)
  self.assertEqual(quotes.call_count,1);kw=quotes.call_args.kwargs
  self.assertEqual(kw['career_modifiers'].damage_factor,1);self.assertEqual(kw['career_modifiers'].dingli_factor,1)
  self.assertAlmostEqual(strong_hp,(hp-f.r.boss['hp'][0])*1.5,delta=1)
  # The original second NPC attack also changes actual player Dingli; no
  # fabricated identical defender snapshot for an extra raw numeric ratio.
  self.assertGreater(strong_dp,dp-f.r.boss['dingli'][0])
 def test_actual_manual_fifth_reuses_cd_once_and_failure_keeps_window(self):
  from native_skill_cooldowns import binding
  for form in(None,wx.PJ):
   with self.subTest(form=form):
    f,e=self.guard(form=form,points=3);f.r._attack(f.f.terrain.point)
    # Real NPC scheduling/counter Store created the actual bounded manual lease.
    key=(binding(wx.ROOT)or{}).get('cd_id',wx.ROOT);cd=copy.deepcopy(f.r.cooldowns)
    before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate()
    with patch.object(f.store,'_commit',side_effect=OSError('manual fifth Store')):f.route(wx.ROOT,921)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((f.store.state,e.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
    with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.route(wx.ROOT,921);self.assertEqual(saves.call_count,1)
    self.assertTrue(e.last_result['accepted']);self.assertNotIn('guizhen_manual',e.state['career_semantics']['13']['statuses'])
    self.assertEqual(f.r.cooldowns[key],cd[key]);self.assertEqual(f.effect.powers[10],(4,4))
    self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
    control=e.state['status']['career_controls'][str(f.r.boss['actor'])];self.assertAlmostEqual(control['until'],f.clock()+(1 if form else 2))
    hp=f.r.boss['hp'];generation=e.generation;f.route(wx.ROOT,922)
    self.assertEqual(e.generation,generation);self.assertEqual(f.r.boss['hp'],hp)
 def test_actual_expired_manual_window_and_profile_or_scope_never_grant_lease(self):
  f,e=self.guard(form=wx.WUQU);f.r._attack(f.f.terrain.point)
  from native_entry_runtime import _snapshot
  c=_snapshot(f.r,dict(spell=wx.GUAN,flow=921,target=f.r.boss['actor'],observe_only=True));c['root']=wx.GUAN
  entry=next(iter(e._career_incoming_receipts.values()));entry['installed']=False
  with self.assertRaises(ValueError):wx.ranmo_range_bonus(f.r,e,c)
  entry['installed']=True
  level=e.profile['level'];e.profile['level']-=1;self.assertEqual(wx.ranmo_range_bonus(f.r,e,c),0);e.profile['level']=level
  f,e=self.guard(points=3);f.r._attack(f.f.terrain.point);f.clock.advance(3.01)
  before=f.r.boss['hp'];generation=e.generation;f.route(wx.ROOT,921)
  self.assertEqual(e.generation,generation);self.assertEqual(f.r.boss['hp'],before)

if __name__=='__main__':unittest.main(verbosity=2)
