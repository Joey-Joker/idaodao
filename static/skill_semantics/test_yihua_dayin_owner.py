"""Real paid image/ground/LocalServer sendall/ACK -> actual Tick damage."""
from pathlib import Path
import copy,socket,struct,unittest,math
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import test_career_area_owner as area_fixture
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
from native_career_image_owner import ImageOwner,POLICY as IMAGE_POLICY,NS
from native_local_server import LocalServer,ReplaySession,FrameReader,wire
from static.test_career_session_integration import CANDIDATE
import native_career_image_runtime as images
import native_career_tick_owner as tick
import native_yihua_dayin_owner as dayin

class DayinProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();area_fixture.ActualOwnerTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def start(self,*,public=False,form=0,heart=29400):
  p=copy.deepcopy(self.profiles[9]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[]if not form else[form];p['deco_ids']=[]if not form else expand_groups([form])
  from native_longzhu import catalog
  p['_longzhu_effects']=catalog().effects([dict(position=4,current=heart,exp=0)],9)
  if public:
   from native_dungeon_damage import TYPE_WIRES
   for i in(2,3,7,8):p['fight'][i]=20
   for i,_ in TYPE_WIRES.values():p['fight'][i]=0
  p=enhance_profile(p)
  if public:
   from static.combat import test_entry_world as world
   f=world.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);r=f.w;e=f.skills.entry_skills
   f.c.profile=p;f.skills.update_profile(p);e=f.skills.entry_skills;f.r=r;f.clock=f.f.clock;f.store=r.store
   draft=copy.deepcopy(r.store.state);maximum=e.profile['fight'][0];draft.powers[0]=(maximum,maximum);r.store._commit(draft)
   f.c.active[1].bag.effect_handler.powers[0]=(maximum,maximum)
   for i in(3,9,10):
    maximum=e.profile['fight'][62]if i==3 else e.profile['powers'][i]
    f.c.active[1].bag.effect_handler.powers[i]=(maximum,maximum)
   snap=__import__('native_entry_world').snapshot
  else:
   f=fixture.RouteCase(p);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills;snap=__import__('native_entry_runtime')._snapshot
  # Real Coordinator owns the native sendall receipt;SimpleNamespace fallback
  # sends a packet but cannot grant the actual image transport ACK.
  from static import test_career_session_integration as session_fixture
  h=session_fixture.CareerSessionTests();h.setUp();self.addCleanup(h.tearDown)
  c=h.session;c.__dict__.update(vars(f.c));f.c=c;f.f.c=c;r.c=c
  if public:
   # The older world fixture's 'scene-A' is not a valid original Shenbing
   # scope UUID.Replace only setup scene metadata before any role cast/image.
   scene='da710000000000000000000000000001';r.scene=scene;c.npcs.scene=scene;r.state['scene']=scene
   for node in r.state['mobs'].values():node['scene']=scene
  c.role=dict(actor_id=e.actor,career=9,model='00000000');c.session_nonce='dayin-public'if public else'dayin-private'
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05);c.connection=tx
  context=snap(r,dict(spell=0,flow=0,target=0,observe_only=True));b=images.attach(r,e,tx,context,local_mapping_policy=IMAGE_POLICY)
  targets=sorted(r.state['mobs'])if public else[r.boss['actor']]
  if public:
   origin=context['position']
   for i,actor in enumerate(targets):
    area_fixture.ActualOwnerTests.place(self,r,actor,origin,100+100*i,0)
    row=r.state['mobs'][actor];x,y,z,layer=row['wire_position']
    row['wire_position']=(round(x),round(y),round(z),layer)
  # The original spawn owner writes these from its actual encoded direction.
  node=r.state['mobs'][targets[0]]if public else r.boss
  self.assertTrue(node.get('owned_facing_verified'),'Original NPC spawn facing source must exist')
  return f,r,e,b,tx,rx,context,targets
 def request(self,f,r,e,public=False,flow=4100):
  from static.dungeons.test_dungeon_runtime import request
  target=sorted(r.state['mobs'])[0]if public else r.boss['actor'];raw=request(dayin.ROOT,flow,target)
  pre=r.preflight(0x172,raw);packets=pre if pre is not None else r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);return packets
 def active(self,*,public=False,form=0,heart=29400):
  f,r,e,b,tx,rx,context,targets=self.start(public=public,form=form,heart=heart);self.request(f,r,e,public)
  for g in b._jobs.values():r.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**q,ok=True,physical_z=g.origin[2],wire_z=round(g.target.wire[2]),z_factor=2)for q in g.points])
  p=tick.prepare(e);self.assertEqual(p.image.event,'poll');packets=tick.commit(p);packet=next(v for v in packets if b.owns_packet(v))
  # Real original single sendall path,not a synthetic 'transported' fact.
  session=ReplaySession(CANDIDATE,[f.c],connection=tx);server=LocalServer.__new__(LocalServer)
  server._send_response(tx,packet,session,FrameReader());self.assertEqual(rx.recv(16384),wire(packet))
  f.clock.now+=1.01;ack=tick.prepare(e);self.assertEqual(ack.image.event,'transport');self.assertFalse(ack.action.quotes);tick.commit(ack)
  self.assertTrue(b.augment(context)['image']['alive']);self.assertFalse(b.augment(context)['image']['client_observed'])
  f.clock.now+=.26;return f,r,e,b,tx,rx,context,targets
 def snapshot(self,r,e):return copy.deepcopy((e.state,e.scope,e.serial,e.generation,e.pending,e.issued,r.store.state,r.rng.getstate(),r.cooldowns,getattr(r,'boss',None),getattr(r,'state',None),getattr(e,'_career_tick_cursor',None)))
 def ground(self,r,pending,*,ok=True):
  for request in pending.job.requests:
   if request.ticket:r.terrain.results[request.ticket]=dict(scene=pending.job.authority.scope[2],points=[dict(**q,ok=ok,physical_z=request.target.physical[2],wire_z=math.trunc(request.target.physical[2]/2),z_factor=2)for q in request.points])
 def pending(self,r,e):
  import native_career_target_motion_bridge as bridge
  service=getattr(e,bridge.ATTR,{}).get(id(r))
  if service is None:return[]
  return[row['pending']for row in service.rows.values()if row['pending'].event_id.startswith('dayin-gather:')]
 def pulse(self,f,r,e):
  """Run actual fresh Tick twice around the original terrain reply."""
  p=tick.prepare(e)
  if p is not None:return p
  pending=self.pending(r,e);self.assertTrue(pending,'Only actual same-pulse ground wait may suspend this positive test')
  for job in pending:self.ground(r,job)
  f.clock.now+=.05;p=tick.prepare(e);self.assertIsNotNone(p)
  return p
 def test_private_image_delivered_ack_then_real_positive_damage_one_original_store(self):
  f,r,e,b,*_=self.active();before=self.snapshot(r,e);p=self.pulse(f,r,e);self.assertIsNotNone(p);self.assertEqual(self.snapshot(r,e),before)
  self.assertEqual(len(p.action.quotes),1,p.deferred);q=p.action.quotes[0]['damage_plan']
  self.assertGreater(q['damage'],0);self.assertEqual(q['source_career_root'],dayin.ROOT);self.assertEqual(q['hits'][0]['skill_id'],dayin.ROOT)
  self.assertEqual(q['hits'][0]['original_fields']['m_eLifeDamageType'],8);self.assertTrue(q['derived_event']);self.assertFalse(q['trigger_recursive'])
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:tick.commit(p);self.assertEqual(saves.call_count,1)
  self.assertEqual(r.boss['hp'],tuple(q['new_hp']));self.assertEqual(r.store.state.travel['instance']['hp'][str(r.boss['actor'])],list(q['new_hp']))
  self.assertEqual(e.state['status'][dayin.KEY]['index'],1);self.assertIsNone(tick.prepare(e))
 def test_pending_ground_or_unsent_spawn_has_no_damage_no_exists_and_no_backfill(self):
  f,r,e,b,tx,rx,c,_=self.start();self.request(f,r,e)
  p=tick.prepare(e);self.assertFalse(p.action.quotes);tick.commit(p);self.assertNotIn(dayin.KEY,e.state['status'])
  for g in b._jobs.values():r.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**q,ok=True,physical_z=g.origin[2],wire_z=round(g.target.wire[2]))for q in g.points])
  f.clock.now+=1.01;p=tick.prepare(e);self.assertFalse(p.action.quotes);packets=tick.commit(p)
  self.assertTrue(any(b.owns_packet(v)for v in packets));f.clock.now+=1.01;p=tick.prepare(e);self.assertFalse(p.action.quotes)
  self.assertNotIn(dayin.KEY,e.state['status']);self.assertIsNone(b.augment(c).get('image'))
 def test_periodic_store_io_preserves_hp_rng_budget_and_retry_exact_once(self):
  f,r,e,b,*_=self.active();p=self.pulse(f,r,e);before=self.snapshot(r,e);disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('Dayin actual Tick IO')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(self.snapshot(r,e),before);self.assertEqual(r.store.path.read_bytes(),disk)
  p2=self.pulse(f,r,e);self.assertEqual(p.action.quotes,p2.action.quotes);tick.commit(p2)
  self.assertEqual(e.state['status'][dayin.KEY]['index'],1)
 def test_public_two_actual_npc_circle_no_selected_extra_and_normal_template_lifetime(self):
  f,r,e,b,tx,rx,c,targets=self.active(public=True);p=self.pulse(f,r,e)
  self.assertEqual({q['target']for q in p.action.quotes},set(targets),p.deferred);self.assertEqual(len(p.action.quotes),2)
  before={a:r.state['mobs'][a]['hp'][0]for a in targets};tick.commit(p)
  self.assertTrue(all(r.state['mobs'][a]['hp'][0]<before[a]for a in targets));self.assertEqual(len(r.state['receipts']),2)
 def test_private_death_reward_one_original_journal_no_alias_or_duplicate_reward(self):
  f,r,e,b,*_=self.active();actor=r.boss['actor'];r.boss['hp']=(1,r.boss['hp'][1]);draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(actor)]=list(r.boss['hp']);r.store._commit(draft)
  with patch.object(r,'reward_provider',wraps=r.reward_provider)as reward:
   p=self.pulse(f,r,e);self.assertEqual(len(p.action.quotes),1);tick.commit(p);self.assertEqual(reward.call_count,1)
  self.assertEqual(r.boss['hp'][0],0);self.assertEqual(r.store.state.travel['instance']['dead'].count(actor),1)
  f.clock.now+=1.01;p=tick.prepare(e);self.assertFalse(p.action.quotes)
 def test_real_expiry_no_damage_after_original5s_no_hidden_phase_or_cooldown_restart(self):
  f,r,e,b,tx,rx,c,_=self.active();end=b.augment(c)['image']['until'];issued=copy.deepcopy(e.issued);cd=copy.deepcopy(r.cooldowns);count=0
  while f.clock()<end:
   p=self.pulse(f,r,e)if tick.can_poll(e)else None
   if p is not None:count+=len(p.action.quotes);tick.commit(p)
   f.clock.now+=.25
  self.assertGreater(count,1);self.assertLessEqual(count,5);self.assertEqual(e.issued,issued);self.assertEqual(r.cooldowns,cd)
  hp=r.boss['hp'];f.clock.now+=1;p=tick.prepare(e);self.assertFalse(p.action.quotes);tick.commit(p);self.assertEqual(r.boss['hp'],hp)
 def test_forged_source_image_pose_serial_lifetime_and_nonce_never_quote(self):
  f,r,e,b,tx,rx,c,_=self.active();p=self.pulse(f,r,e);_,requests=dayin.prepare_tick(e,e.state,p.context,p.action.registry);a=requests[0]
  with self.assertRaises(ValueError):dayin.coefficient(e,dict(a,yihua_dayin_source='invented'),p.context,dayin.ROOT)
  with self.assertRaises(ValueError):dayin.validate_actions(e,[a,a],p.context)
  with self.assertRaises(ValueError):dayin.coefficient(e,dict(a,image_center=[0,0,0,0]),p.context,dayin.ROOT)
  original=copy.deepcopy(e.state);pos=e.state[NS]['entities']['dayin']['physical'];e.state[NS]['entities']['dayin']['physical']=(pos[0]+1,*pos[1:])
  with self.assertRaises(ValueError):tick.validate(p)
  e.state=original;f.c.session_nonce='other-session'
  with self.assertRaises(ValueError):tick.validate(p)
 def test_qisha_first_positive_boss_reduces_once_not_geometric_nonboss_or_repeat(self):
  f,r,e,b,*_=self.active(form=dayin.QISHA);before=copy.deepcopy(r.cooldowns);p=self.pulse(f,r,e)
  self.assertEqual(len(p.action.quotes),1);self.assertGreater(p.action.quotes[0]['damage_plan']['damage'],0)
  changes=dict(p.action.primitive.cooldown_after);self.assertTrue(changes)
  self.assertEqual([(key,old-1)for key,old in before.items()if key in changes],list(changes.items()))
  self.assertTrue(p.action.state['status'][dayin.KEY]['cd_done']);tick.commit(p)
  after=copy.deepcopy(r.cooldowns);f.clock.now+=1.01;p=self.pulse(f,r,e);self.assertFalse(p.action.primitive.cooldown_after)
  tick.commit(p);self.assertEqual(r.cooldowns,after)
  f,r,e,b,tx,rx,c,targets=self.active(public=True,form=dayin.QISHA);before=copy.deepcopy(r.cooldowns);p=self.pulse(f,r,e)
  self.assertEqual(len(p.action.quotes),2);self.assertFalse(p.action.primitive.cooldown_after);tick.commit(p);self.assertEqual(r.cooldowns,before)
 def test_pojun_two_actual_positive_results_apply_only_after_triggering_quote_and_expire(self):
  values=[]
  for form in(0,dayin.POJUN):
   f,r,e,b,tx,rx,c,targets=self.active(public=True,form=form);r.rng.seed(19);p=self.pulse(f,r,e)
   values.append((p.action.rng_after,[(q['target'],q['damage_plan']['damage'],[(h['rolls'],h['critical'])for h in q['damage_plan']['hits']])for q in p.action.quotes]))
   leases=[v for v in p.action.state['status'].get('career_effect_leases',{}).values()if v.get('source')==dayin.ROOT and v.get('modifiers')=={'tenacity_multiplier':.8}]
   self.assertEqual(len(leases),2 if form else 0)
   if form:
    self.assertFalse([v for v in e.state['status'].get('career_effect_leases',{}).values()if v.get('source')==dayin.ROOT])
    before=self.snapshot(r,e)
    with patch.object(r.store,'_commit',side_effect=OSError('Dayin Pojun IO')):
     with self.assertRaises(OSError):tick.commit(p)
    self.assertEqual(self.snapshot(r,e),before);p=self.pulse(f,r,e)
    tick.commit(p)
    from native_career_effects import modify_combatant
    from native_dungeon_damage import Combatant,CombatStats
    node=r.state['mobs'][targets[0]]
    value=Combatant(actor_id=targets[0],kind='npc',hp=node['hp'][0],max_hp=node['hp'][1],stats=CombatStats(tenacity=.5),position=tuple(node['physical_position']))
    self.assertAlmostEqual(modify_combatant(e,value).stats.tenacity,.4)
    self.assertTrue(all(v['until']==p.context['now']+10 and v['generation']==r.state['mobs'][v['target']]['generation']for v in leases))
    # A respawn cannot inherit this target-generation-qualified lease.
    r.state['mobs'][targets[0]]['generation']+=1
    self.assertAlmostEqual(modify_combatant(e,value).stats.tenacity,.5)
    r.state['mobs'][targets[0]]['generation']-=1;f.clock.now=p.context['now']+10.01
    self.assertAlmostEqual(modify_combatant(e,value).stats.tenacity,.5)
  self.assertEqual(values[0],values[1],'Pojun must not change/reroll the pulse that first creates its debuff')
 def test_pojun_geometric_two_but_one_positive_or_no_targets_never_grants_debuff(self):
  f,r,e,b,tx,rx,c,targets=self.active(public=True,form=dayin.POJUN)
  # Real registry excludes a dead NPC;two nearby templates are not two hits.
  node=r.state['mobs'][targets[1]];node['hp']=(0,node['hp'][1]);node['alive']=False
  p=self.pulse(f,r,e);self.assertEqual(len(p.action.quotes),1)
  self.assertFalse([v for v in p.action.state['status'].get('career_effect_leases',{}).values()if v.get('source')==dayin.ROOT])
  tick.commit(p)
 def test_wuqu_original_ten_percent_dingli_once_preserves_hp_and_rolls(self):
  rows=[]
  for form in(0,dayin.WUQU):
   f,r,e,b,*_=self.active(form=form);r.rng.seed(19);p=self.pulse(f,r,e);d=p.action.quotes[0]['damage_plan']
   self.assertLess(d['dingli_damage'],d['expected_dingli'][0]);rows.append(d)
  self.assertEqual(rows[0]['damage'],rows[1]['damage']);self.assertEqual(rows[0]['hits'][0]['rolls'],rows[1]['hits'][0]['rolls'])
  self.assertAlmostEqual(rows[1]['dingli_damage'],rows[0]['dingli_damage']*1.1,delta=1)
 def test_longzhu_last_positive_pulse_gains_yuling_once_after_store_retry(self):
  f,r,e,b,tx,rx,c,_=self.active(heart=29401);effect=r.c.active[1].bag.effect_handler
  maximum=effect.powers[9][1];effect.powers[9]=(0,maximum)
  p=self.pulse(f,r,e);self.assertGreater(p.action.quotes[0]['damage_plan']['damage'],0)
  self.assertNotIn(9,p.changes);tick.commit(p)
  f.clock.now=b.augment(c)['image']['until']-.5;r.rng.seed(1)
  before=self.snapshot(r,e);p=self.pulse(f,r,e)
  self.assertEqual(self.snapshot(r,e),before);self.assertEqual(effect.powers[9],(0,maximum))
  self.assertEqual(p.action.state['status'][dayin.KEY]['index'],2)
  self.assertEqual(p.changes[9],(10,maximum))
  with patch.object(r.store,'_commit',side_effect=OSError('Dayin Longzhu Store failure')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(self.snapshot(r,e),before);self.assertEqual(effect.powers[9],(0,maximum))
  retry=self.pulse(f,r,e);self.assertEqual(retry.action.rng_after,p.action.rng_after)
  self.assertEqual(retry.action.quotes,p.action.quotes)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
   tick.commit(retry);self.assertEqual(saves.call_count,1)
   with self.assertRaises(ValueError):tick.commit(retry)
   self.assertEqual(saves.call_count,1)
  self.assertEqual(effect.powers[9],(10,maximum));self.assertEqual(r.rng.getstate(),p.action.rng_after)
 def test_longzhu_last_pulse_respects_activation_probability_and_actual_hit(self):
  import random
  outcomes={}
  for heart in(29400,29401):
   with self.subTest(heart=heart):
    f,r,e,b,tx,rx,c,_=self.active(heart=heart);effect=r.c.active[1].bag.effect_handler
    maximum=effect.powers[9][1];effect.powers[9]=(0,maximum)
    tick.commit(self.pulse(f,r,e))
    f.clock.now=b.augment(c)['image']['until']-.5;r.rng.seed(209);p=self.pulse(f,r,e)
    self.assertGreater(p.action.quotes[0]['damage_plan']['damage'],0)
    self.assertNotIn(9,p.changes);outcomes[heart]=(p.action.rng_after,p.action.quotes)
    if heart==29400:tick.commit(p)
    else:
     expected=random.Random();expected.setstate(outcomes[29400][0]);roll=expected.random()
     self.assertGreaterEqual(roll,.9)
     self.assertEqual(p.action.rng_after,expected.getstate())
     self.assertEqual([(q['damage_plan']['damage'],[h['rolls']for h in q['damage_plan']['hits']])for q in p.action.quotes],
      [(q['damage_plan']['damage'],[h['rolls']for h in q['damage_plan']['hits']])for q in outcomes[29400][1]])
     tick.commit(p);self.assertEqual(effect.powers[9],(0,maximum))
  f,r,e,b,tx,rx,c,_=self.active(heart=29401);effect=r.c.active[1].bag.effect_handler
  maximum=effect.powers[9][1];effect.powers[9]=(0,maximum);tick.commit(self.pulse(f,r,e))
  f.clock.now=b.augment(c)['image']['until']-.5;r.boss['row']['hp_floor']=r.boss['hp'][0];r.rng.seed(209)
  p=self.pulse(f,r,e);self.assertEqual(p.action.quotes[0]['damage_plan']['damage'],0)
  expected=random.Random(209)
  for h in p.action.quotes[0]['damage_plan']['hits']:
   for roll in h['rolls']:self.assertEqual(expected.random(),roll)
  self.assertEqual(p.action.rng_after,expected.getstate())
  self.assertNotIn(9,p.changes);tick.commit(p);self.assertEqual(effect.powers[9],(0,maximum))
 def test_actual_gather_pending_no_store_then_four_points_move_and_no_repeat(self):
  import native_career_target_motion_bridge as bridge
  f,r,e,b,tx,rx,c,targets=self.active(public=True);before=self.snapshot(r,e)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
   self.assertIsNone(tick.prepare(e));self.assertEqual(saves.call_count,0)
  self.assertEqual(self.snapshot(r,e),before);pending=self.pending(r,e);self.assertEqual(len(pending),1)
  self.assertEqual({v.target.actor for v in pending[0].job.requests},set(targets))
  self.ground(r,pending[0]);f.clock.now+=.05;p=tick.prepare(e)
  self.assertIsInstance(p.dayin_motion,bridge.Prepared);self.assertTrue(all(len(v.physical_path)==4 for v in p.dayin_motion.proposal.paths))
  center=tuple(e.state[NS]['entities']['dayin']['physical']);hp={a:r.state['mobs'][a]['hp'][0]for a in targets}
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:packets=tick.commit(p);self.assertEqual(saves.call_count,1)
  self.assertTrue(all(r.state['mobs'][a]['hp'][0]<hp[a]for a in targets));self.assertEqual(len(packets),len(set(packets)))
  self.assertTrue(all(bridge.blocks_ai(e,r,a)for a in targets));self.assertEqual(len(e.state['status'][dayin.KEY]['gathered']),2)
  f.clock.now+=max(v.duration for v in p.dayin_motion.proposal.paths)+.01;bridge.tick(e,owner=r)
  self.assertTrue(all(tuple(r.state['mobs'][a]['physical_position'])[:2]==center[:2]for a in targets))
  f.clock.now+=1.01;p=self.pulse(f,r,e);self.assertIsNone(p.dayin_motion);self.assertEqual(len(p.action.quotes),2)
 def test_actual_gather_ready_io_requote_private_same_store_and_failed_ground_damage(self):
  import native_career_target_motion_bridge as bridge
  f,r,e,b,*_=self.active();self.assertIsNone(tick.prepare(e));pending=self.pending(r,e)[0];self.ground(r,pending);f.clock.now+=.05;p=tick.prepare(e)
  self.assertIsInstance(p.dayin_motion,bridge.Prepared);before=self.snapshot(r,e)
  with patch.object(r.store,'_commit',side_effect=OSError('Dayin ground IO')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(self.snapshot(r,e),before);self.assertFalse(bridge.blocks_ai(e,r,r.boss['actor']))
  retry=self.pulse(f,r,e);self.assertIsNot(retry.action.token,p.action.token);self.assertEqual(retry.action.quotes,p.action.quotes)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:tick.commit(retry);self.assertEqual(saves.call_count,1)
  self.assertEqual(tuple(r.store.state.travel['instance']['hp'][str(r.boss['actor'])]),r.boss['hp'])
  f,r,e,b,*_=self.active();self.assertIsNone(tick.prepare(e));pending=self.pending(r,e)[0];self.ground(r,pending,ok=False);f.clock.now+=.05;p=tick.prepare(e)
  self.assertIsInstance(p.dayin_motion,bridge.Unexecuted);self.assertGreater(p.action.quotes[0]['damage_plan']['damage'],0)
  tick.commit(p);self.assertFalse(bridge.blocks_ai(e,r,r.boss['actor']))
 def test_expiry_cancels_only_own_unsent_geometry_never_backfills_or_moves(self):
  import native_career_target_motion_bridge as bridge
  f,r,e,b,tx,rx,c,targets=self.active(public=True);self.assertIsNone(tick.prepare(e));pending=self.pending(r,e)[0]
  f.clock.now=e.state[NS]['entities']['dayin']['until']+.01;hp={a:r.state['mobs'][a]['hp']for a in targets}
  p=tick.prepare(e);self.assertFalse(p.action.quotes);self.assertIsNone(p.dayin_motion);tick.commit(p)
  self.assertFalse(self.pending(r,e));self.assertEqual({a:r.state['mobs'][a]['hp']for a in targets},hp)
  self.assertTrue(all(not bridge.blocks_ai(e,r,a)for a in targets))
 def test_actual_shuyu_follow_while_pending_invalidates_old_pose_before_any_dayin_store(self):
  from static.dungeons.test_dungeon_runtime import request
  f,r,e,b,tx,rx,c,targets=self.active();self.assertIsNone(tick.prepare(e));old=self.pending(r,e)[0]
  old_until=e.state[NS]['entities']['dayin']['until'];old_image=e.state[NS]['entities']['dayin']['actor']
  from static.world_mobs.test_world_mob_runtime import request as directed_request
  raw=directed_request(20007001,4101,r.boss['actor'],actor=e.actor,direction=math.pi);pre=r.preflight(0x172,raw)
  r.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(20):
   r.accepted(f.skills.poll_replies())
   if e.state[NS]['entities']['dayin'].get('follow_source'):break
   f.clock.now+=.05
  row=e.state[NS]['entities']['dayin'];self.assertEqual(row['phase'],'ground');self.assertTrue(row['follow_source'])
  self.assertEqual(row['until'],old_until);self.assertEqual(row['actor'],old_image)
  f.clock.now+=.26
  p=tick.prepare(e)
  if p is not None:self.assertFalse(p.action.quotes);self.assertIsNone(p.dayin_motion)
  self.assertFalse(self.pending(r,e));self.assertNotIn(old.key,old.bridge.rows)

if __name__=='__main__':unittest.main(verbosity=2)
