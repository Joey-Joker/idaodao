"""Real paid ARRAY -> existing Tick/ActionOwner temporary Store production."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_area_owner as fx
import native_career_tick_owner as tick
import native_shaolin_array_owner as array

class ArrayProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fx.ActualOwnerTests.setUpClass();cls.profiles=fx.ActualOwnerTests.profiles
 world=fx.ActualOwnerTests.world
 dungeon=fx.ActualOwnerTests.dungeon
 place=fx.ActualOwnerTests.place
 def ready(self,form=0,private=False):
  f,w,e=self.dungeon(6)if private else self.world(6)
  if form==array.QISHA and not private:
   w.scene=w.c.npcs.scene=w.state['scene']='d'*32
   for node in w.state['mobs'].values():node['scene']=w.scene
  if form:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[form];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([form])))
   e.update_profile(enhance_profile(p));w.c.profile=e.profile
  if not private:
   # Level130 damage would kill the retained112HP/128HP original fixtures
   # before six pulses. Use a real lower-attack profile,not inflated mob HP.
   p=copy.deepcopy(e.profile)
   for i in(2,3,7,8):p['fight'][i]=20
   e.update_profile(p);w.c.profile=e.profile
  # Public fixture starts Wudu. Its isolated Shaolin role must also own the
  # Shaolin real maximum HP/DP,not retain the prior career's saved pool.
  if not private:
   draft=copy.deepcopy(w.store.state)
   maximum=e.profile['fight'][0];draft.powers[0]=(maximum,maximum)
   w.c.active[1].bag.effect_handler.powers[0]=(maximum,maximum)
   maximum=e.profile['fight'][62];w.c.active[1].bag.effect_handler.powers[3]=(maximum,maximum)
   w.store._commit(draft)
  with patch('native_career_tick_owner.poll',return_value=[]):fx.ActualOwnerTests.issue(self,f,w,e,array.ROOT,array.ROOT,flow=1830)
  tick.bind(w,e);s=getattr(e,array.ATTR,None);self.assertIsNotNone(s,'Main actual Cast hook must own field')
  cap=s['caps'][s['current']];self.assertEqual(cap.form,form)
  if private:
   x,y,z,l=w.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
   # Keep original native cast anchor; move NPC into it using its actual fields.
   w.boss['physical']=(cap.origin[0]+100,cap.origin[1],cap.origin[2],cap.origin[3]);w.boss['wire']=(cap.origin[0]+100,cap.origin[1],cap.origin[2]/2,cap.origin[3])
   f.f.terrain.point=cap.origin
  else:
   for i,a in enumerate(sorted(w.state['mobs'])):self.place(w,a,cap.origin,100+i*100,0)
  clock=f.clock if private else f.f.clock;return f,w,e,cap,clock
 def due(self,clock,cap,n=1):clock.now=cap.start+n+.01
 def state(self,w,e):return copy.deepcopy((e.state,e.serial,e.generation,e.pending,e.issued,w.store.state,w.rng.getstate(),w.cooldowns,getattr(e,'_career_tick_cursor',None),getattr(w,'boss',None),getattr(w,'state',None)))
 def test_real_paid_field_positive_numeric_only_two_targets_single_store(self):
  f,w,e,c,clock=self.ready();self.due(clock,c);before=self.state(w,e);p=tick.prepare(e)
  self.assertEqual(self.state(w,e),before);self.assertEqual(len(p.action.quotes),2)
  self.assertTrue(all(q['damage_plan']['damage']>0 for q in p.action.quotes));self.assertFalse(any('coefficient'in r.get('reason','')for r in p.deferred))
  self.assertTrue(all(q['damage_plan']['source_career_root']==array.ROOT and q['damage_plan']['coefficient_policy']==array.POLICY for q in p.action.quotes))
  self.assertEqual(c.row['words'][24:29],c.numeric_source['projected_words24_29'])
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:tick.commit(p);self.assertEqual(saves.call_count,1)
  self.assertEqual(e.state['status'][array.KEY]['index'],1);self.assertIsNone(tick.prepare(e))
 def test_qisha_only_array_multiplier_not_basic_selected_knack(self):
  vals=[]
  for form in(0,array.QISHA):
   f,w,e,c,clock=self.ready(form);self.due(clock,c);w.rng.seed(19);p=tick.prepare(e)
   self.assertEqual(len(p.action.quotes),2);vals.append([q['damage_plan']['damage']for q in p.action.quotes])
   actions=[a for a in p.action.applied if a.get('kind')=='owned_periodic_damage']
   self.assertTrue(all(q['damage_plan']['coefficient_policy']==array.POLICY for q in p.action.quotes))
  for ordinary,qisha in zip(*vals):self.assertAlmostEqual(qisha,ordinary*1.5,delta=2)
  f,w,e,c,clock=self.ready(array.POJUN);self.due(clock,c);self.assertFalse(tick.prepare(e).action.quotes)
  self.assertEqual(c.until-c.start,3)
 def test_qisha_ten_meter_damage_and_pull_to_current_facing(self):
  import native_career_target_motion_bridge as bridge
  from native_facing_fact import POLICY as facing_policy
  f,w,e,c,clock=self.ready(array.QISHA);a,b=sorted(w.state['mobs'])
  self.place(w,a,c.origin,1000,0);self.place(w,b,c.origin,1001,0)
  sample=w.terrain.player_sample
  def facing(scene,actor,mid):
   return dict(sample(scene,actor,mid),scene=scene,actor=str(actor),map_id=mid,
    native_facing=dict(known=True,policy=facing_policy,getter=0x1a91640,component_getter=0x182d6f0,
     direction_mode=2,vector=[0.,1.],unit=[0.,1.],physical_vector=[0.,1.]))
  w.terrain.player_sample=facing
  self.due(clock,c);hp={k:v['hp'][0]for k,v in w.state['mobs'].items()}
  self.assertIsNone(tick.prepare(e))
  pending=next(iter(getattr(e,bridge.ATTR)[id(w)].rows.values()))['pending']
  self.assertEqual([r.target.actor for r in pending.job.requests],[a])
  self.terrain(w,pending);clock.now+=.05
  proposal=tick.prepare(e);self.assertIsInstance(proposal.array_motion,bridge.Prepared)
  self.assertEqual([q['target']for q in proposal.action.quotes],[a])
  path,=proposal.array_motion.proposal.paths
  self.assertAlmostEqual(path.physical_path[-1][0],c.origin[0])
  self.assertAlmostEqual(path.physical_path[-1][1],c.origin[1]+150)
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:tick.commit(proposal);self.assertEqual(saves.call_count,1)
  self.assertLess(w.state['mobs'][a]['hp'][0],hp[a]);self.assertEqual(w.state['mobs'][b]['hp'][0],hp[b])
  self.assertTrue(bridge.blocks_ai(e,w,a))
 def test_tick_io_failure_no_hp_rng_budget_or_resource_then_retry_once(self):
  f,w,e,c,clock=self.ready();self.due(clock,c);p=tick.prepare(e);before=self.state(w,e);disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('actual array IO')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(self.state(w,e),before);self.assertEqual(w.store.path.read_bytes(),disk)
  tick.commit(p);after=self.state(w,e)
  with self.assertRaises(ValueError):tick.commit(p)
  self.assertEqual(self.state(w,e),after)
 def test_six_due_pulses_expiry_no_backlog_and_no_hidden_issue(self):
  f,w,e,c,clock=self.ready();issued=copy.deepcopy(e.issued);beforepowers=copy.deepcopy(w.store.state.powers)
  for n in range(1,7):
   clock.now=c.start+n+.01;p=tick.prepare(e);self.assertEqual(len(p.action.quotes),2);tick.commit(p)
  self.assertEqual(e.state['status'][array.KEY]['index'],6);self.assertEqual(e.issued,issued)
  clock.now=c.until+1.26;p=tick.prepare(e);self.assertEqual(len(p.action.quotes),0);tick.commit(p)
  self.assertEqual(w.store.state.powers[0],beforepowers[0])
  f,w,e,c,clock=self.ready();clock.now=c.start+3.1;p=tick.prepare(e);self.assertEqual(len(p.action.quotes),2);tick.commit(p)
  self.assertEqual(e.state['status'][array.KEY]['index'],1)
  clock.now=c.until+1;p=tick.prepare(e);self.assertFalse(p.action.quotes)
 def test_actual_circle_layer_empty_and_target_cas_reject(self):
  f,w,e,c,clock=self.ready();a,b=sorted(w.state['mobs']);self.place(w,a,c.origin,501,0);self.place(w,b,c.origin,100,0,layer=(c.origin[3]+1)%128)
  self.due(clock,c);p=tick.prepare(e);self.assertFalse(p.action.quotes);tick.commit(p)
  clock.now=c.start+2.01;self.place(w,a,c.origin,100,0);p=tick.prepare(e);self.assertEqual(len(p.action.quotes),1)
  self.place(w,a,c.origin,101,0)
  with self.assertRaises(ValueError):tick.validate(p)
 def test_unknown_cap_profile_nonce_scope_and_unpaid_cannot_damage(self):
  f,w,e,c,clock=self.ready();self.due(clock,c);p=tick.prepare(e)
  # Applied diagnostic rows need not preserve every request; use real producer.
  _,requests=array.prepare_tick(e,e.state,p.context,p.action.registry);a=requests[0]
  with self.assertRaises(ValueError):array.coefficient(e,dict(a,shaolin_array_source='fake'),p.context,array.ROOT)
  with self.assertRaises(ValueError):array.validate_actions(e,[a,a],p.context)
  nonce=getattr(w.c,'session_nonce',None);w.c.session_nonce='new-nonce'
  with self.assertRaises(ValueError):array.coefficient(e,a,p.context,array.ROOT)
  w.c.session_nonce=nonce;e.profile['level']+=1
  with self.assertRaises(ValueError):array.coefficient(e,a,p.context,array.ROOT)
 def test_private_positive_tick_original_hp_and_single_death_reward(self):
  f,w,e,c,clock=self.ready(private=True);self.due(clock,c)
  actor=w.boss['actor'];w.boss['hp']=(1,w.boss['hp'][1]);draft=copy.deepcopy(w.store.state);draft.travel['instance']['hp'][str(actor)]=list(w.boss['hp']);w.store._commit(draft)
  with patch.object(w,'reward_provider',wraps=w.reward_provider)as reward:
   p=tick.prepare(e);self.assertEqual(len(p.action.quotes),1);tick.commit(p);self.assertEqual(reward.call_count,1)
  self.assertEqual(w.boss['hp'][0],0);self.assertEqual(w.store.state.travel['instance']['dead'].count(actor),1)
 def pending_solo(self):
  import native_career_target_motion_bridge as bridge
  f,w,e,c,clock=self.ready(array.WUQU);a,b=sorted(w.state['mobs']);self.place(w,b,c.origin,900,0);self.due(clock,c)
  before=self.state(w,e)
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:self.assertEqual(tick.poll(e),[]);self.assertEqual(saves.call_count,0)
  self.assertEqual(self.state(w,e),before)
  service=getattr(e,bridge.ATTR)[id(w)];self.assertEqual(len(service.rows),1);pending=next(iter(service.rows.values()))['pending']
  self.assertEqual(pending.job.requests[0].target.actor,a);return f,w,e,c,clock,pending,a
 def terrain(self,w,pending):
  import math
  for r in pending.job.requests:
   if r.ticket:w.terrain.results[r.ticket]=dict(scene=pending.job.authority.scope[2],points=[dict(**q,ok=True,physical_z=r.target.physical[2],wire_z=math.trunc(r.target.physical[2]/2),z_factor=2)for q in r.points])
 def test_wuqu_solo_real_four_ground_samples_one_store_move_and_no_repeat(self):
  import native_career_target_motion_bridge as bridge
  f,w,e,c,clock,pending,actor=self.pending_solo();self.terrain(w,pending);clock.now+=.05
  before=self.state(w,e);p=tick.prepare(e);self.assertIsNotNone(p);self.assertIsInstance(p.array_motion,bridge.Prepared)
  self.assertEqual(self.state(w,e),before);self.assertEqual(len(p.action.quotes),1)
  self.assertEqual(len(p.array_motion.proposal.paths),1);self.assertEqual(len(p.array_motion.proposal.paths[0].physical_path),4)
  oldhp=w.state['mobs'][actor]['hp'][0]
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:packets=tick.commit(p);self.assertEqual(saves.call_count,1)
  self.assertLess(w.state['mobs'][actor]['hp'][0],oldhp);self.assertEqual(e.state['status'][array.KEY]['index'],1)
  self.assertTrue(bridge.blocks_ai(e,w,actor));self.assertEqual(len(packets),len(set(packets)))
  self.assertTrue(w.state['mobs'][actor]['owned_facing_verified']);self.assertIsNone(tick.prepare(e))
  clock.now+=p.array_motion.proposal.paths[0].duration+.01;bridge.tick(e,owner=w);self.assertAlmostEqual(w.state['mobs'][actor]['physical_position'][0],c.origin[0]+400)
 def test_wuqu_ready_ground_io_failure_no_damage_motion_or_pulse_then_fresh_requote(self):
  import native_career_target_motion_bridge as bridge
  f,w,e,c,clock,pending,actor=self.pending_solo();self.terrain(w,pending);clock.now+=.05;p=tick.prepare(e);before=self.state(w,e)
  with patch.object(w.store,'_commit',side_effect=OSError('array ground IO')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(self.state(w,e),before);self.assertFalse(bridge.blocks_ai(e,w,actor))
  p2=tick.prepare(e);self.assertIsNotNone(p2);self.assertIsNot(p2.action.token,p.action.token)
  self.assertEqual(p.action.quotes,p2.action.quotes);tick.commit(p2);self.assertEqual(e.state['status'][array.KEY]['index'],1)
  self.assertTrue(bridge.blocks_ai(e,w,actor))
 def test_wuqu_multiple_targets_no_push_and_failed_ground_keeps_original_damage(self):
  import native_career_target_motion_bridge as bridge
  f,w,e,c,clock=self.ready(array.WUQU);self.due(clock,c);p=tick.prepare(e)
  self.assertEqual(len(p.action.quotes),2);self.assertIsNone(p.array_motion)
  f,w,e,c,clock,pending,actor=self.pending_solo();clock.now+=.05
  for r in pending.job.requests:
   w.terrain.results[r.ticket]=dict(scene=pending.job.authority.scope[2],points=[dict(**q,ok=False)for q in r.points])
  # An actual refused ground query remains explicit;damage is independently
  # valid and may settle,with no invented Move/native arrival.
  p=tick.prepare(e);self.assertIsInstance(p.array_motion,bridge.Unexecuted);self.assertEqual(len(p.action.quotes),1)
  tick.commit(p);self.assertFalse(bridge.blocks_ai(e,w,actor))
 def test_form_scalar_bounded_count_and_old_manual_namespace_not_field_authority(self):
  self.assertEqual(array.form_multiplier(array.POJUN,6),0);self.assertEqual(array.form_multiplier(array.POJUN,255),0)
  with self.assertRaises(ValueError):array.form_multiplier(array.POJUN,True)
  f,w,e=self.world(6)
  a=dict(kind='periodic_area_damage',source_root=array.ROOT,coefficient_from_root=array.ROOT,radius_cm=500,interval_seconds=1,origin=[1,2,3,0],form_snapshot=0,trigger_recursive=False,require_trusted_registry=True,require_scene_position_revalidation=True)
  self.assertFalse(array.claim(e,a,dict(scope=e.scope)));self.assertFalse(getattr(e,array.ATTR)['caps'])
 def test_expired_field_discards_only_own_pending_geometry_without_a_hit(self):
  import native_career_target_motion_bridge as bridge
  f,w,e,c,clock,pending,actor=self.pending_solo();clock.now=c.until+1
  hp=w.state['mobs'][actor]['hp'];p=tick.prepare(e);self.assertFalse(p.action.quotes);tick.commit(p)
  self.assertEqual(w.state['mobs'][actor]['hp'],hp);self.assertFalse(getattr(e,bridge.ATTR)[id(w)].rows)
 def test_private_wuqu_real_ground_install_keeps_single_original_hp_store(self):
  import native_career_target_motion_bridge as bridge
  f,w,e,c,clock=self.ready(array.WUQU,private=True);self.due(clock,c);hp=w.boss['hp'];before=self.state(w,e)
  self.assertIsNone(tick.prepare(e));self.assertEqual(self.state(w,e),before)
  pending=next(iter(getattr(e,bridge.ATTR)[id(w)].rows.values()))['pending'];self.terrain(w,pending);clock.now+=.05
  p=tick.prepare(e);self.assertIsInstance(p.array_motion,bridge.Prepared)
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:tick.commit(p);self.assertEqual(saves.call_count,1)
  self.assertLess(w.boss['hp'][0],hp[0]);self.assertEqual(tuple(w.store.state.travel['instance']['hp'][str(w.boss['actor'])]),w.boss['hp'])
  self.assertTrue(bridge.blocks_ai(e,w,w.boss['actor']))

if __name__=='__main__':unittest.main(verbosity=2)
