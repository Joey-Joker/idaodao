"""Actual authenticated source DEFAULT -> installed cap -> original Tick Store."""
import copy,random,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_career_periodic_owner as periodic
import native_career_tick_owner as tick

class PeriodicOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def ready(self,career=2,group=15305300):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  if career==5:
   x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,layer)
  # Actual deterministic original RNG rolls,not a fabricated critical fact.
  for n in range(10000):
   r=random.Random(n);rolls=[r.random()for _ in range(3)]
   if rolls[0]<.5 and rolls[1]>.8 and rolls[2]<.01:f.r.rng.seed(n);break
  return f,f.r,e
 def source(self,f,root=15305001,flow=901):
  f.route(root,flow);self.assertTrue(f.skills.entry_skills.last_result['accepted'],f.skills.entry_skills.last_result)
  f.r.accepted(f.skills.poll_replies())
  if not f.skills.entry_skills.state.get('status',{}).get(periodic.KEY)and f.skills.entry_skills.pending:
   f.clock.advance(max(0,f.skills.entry_skills.pending['next_at']-f.clock())+.00001)
   f.r.accepted(f.skills.poll_replies())
  records=f.skills.entry_skills.state.get('status',{}).get(periodic.KEY,{})
  self.assertTrue(records,f.events[-5:]);return next(iter(records.values()))
 def due(self,f,seconds=1.00001):f.clock.advance(seconds);return tick.prepare(f.skills.entry_skills)
 def public(self):
  from static.skill_semantics.test_career_area_owner import ActualOwnerTests
  ActualOwnerTests.setUpClass();f,w,e=ActualOwnerTests.world(self,2)
  target=f.f.target()
  for actor,node in w.state['mobs'].items():
   if actor!=target:
    x,y,z,layer=node['physical_position'];node['physical_position']=(x,y+2000,z,layer)
    x,y,z,layer=node['wire_position'];node['wire_position']=(x,y+2000,z,layer)
  p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[15305300];p['deco_ids']=expand_groups([15305300])
  from native_dungeon_damage import TYPE_WIRES
  # Low attack is an explicit fixture character;all original skill fields and
  # original112HP NPC definitions remain intact,unlike fabricating maxHP.
  for index in(2,3,7,8,49,91,*[pair[0]for pair in TYPE_WIRES.values()]):p['fight'][index]=0
  f.c.profile=p;f.skills.update_profile(p)
  draft=copy.deepcopy(w.store.state);draft.powers[0]=(p['fight'][0],p['fight'][0])
  w.store._commit(draft);f.effect.powers.update(draft.powers)
  f.skills.movement.position=tuple(w._sample()['position']);f.skills.movement.sampled=True
  w.rng.seed(3);f.route(15305001,910);self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(30):
   w.accepted(f.skills.poll_replies())
   if e.state.get('status',{}).get(periodic.KEY):break
   f.f.clock.now+=.1
  self.assertTrue(e.state.get('status',{}).get(periodic.KEY),f.events[-5:])
  return f,w,e
 def test_wudu_black_legacy_records_clear_without_periodic_damage(self):
  f,r,e=self.ready(5,19001200);f.route(17105001,901);f.drain()
  self.assertTrue(any(k=='dungeon_player_hit' and row['damage']>0 for k,row in f.events))
  self.assertFalse(periodic.committed(e));self.assertFalse(e.state['status'].get(periodic.KEY))
  actor=r.boss['actor'];now=f.clock()
  old=dict(until=now+5,next=now,amount=12)
  e.state[NAMESPACE]['5']['counters']['bleeds']={str(actor):dict(old)}
  e.state['status'][periodic.KEY]={'wudu_black_bleed:'+str(actor):dict(old,root=17105001,target=actor,
    kind='wudu_black_bleed',cap='previous-session',remaining=None,interval=1)}
  hp=r.boss['hp'];rng=r.rng.getstate()
  proposed=self.due(f);self.assertEqual(proposed.action.quotes,());tick.commit(proposed)
  self.assertNotIn('bleeds',e.state[NAMESPACE]['5']['counters']);self.assertNotIn(periodic.KEY,e.state['status'])
  self.assertEqual((r.boss['hp'],r.rng.getstate()),(hp,rng))
 def test_shenwei_actual_critical_primary_status_stack_is_only_historical_damage_source(self):
  f,r,e=self.ready(2,15305300);record=self.source(f,15305001,902)
  cap=periodic.committed(e)[record['cap']][0]
  self.assertTrue(any(h['critical']for h in cap.primary['hits']));self.assertEqual(record['amount'],max(1,int(cap.primary['damage']*.1))*cap.effect['stacks'])
  p=self.due(f);self.assertEqual(len(p.action.quotes),1);before=r.boss['hp'][0];tick.commit(p)
  self.assertEqual(r.boss['hp'][0],before-record['amount'])
 def test_failed_source_default_store_never_promotes_cap_or_ticks_and_exact_raw_retry_can_promote(self):
  f,r,e=self.ready();f.route(15305001,903);raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,r.boss,r.rng.getstate()));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('actual source primary Store failed')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((e.state,r.boss,r.rng.getstate()),before);self.assertEqual(r.store.path.read_bytes(),disk)
  self.assertFalse(periodic.committed(e))
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry)
  self.assertTrue(periodic.committed(e))
 def test_failed_periodic_store_keeps_source_next_cursor_hp_rng_and_retries_once(self):
  f,r,e=self.ready();record=self.source(f);p=self.due(f);before=copy.deepcopy((e.state,r.boss,r.rng.getstate(),getattr(e,'_career_tick_cursor',None)));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('actual periodic Tick Store failed')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual((e.state,r.boss,r.rng.getstate(),getattr(e,'_career_tick_cursor',None)),before);self.assertEqual(r.store.path.read_bytes(),disk)
  tick.commit(p);hp=r.boss['hp'];self.assertIsNone(tick.prepare(e));self.assertEqual(r.boss['hp'],hp)
 def test_target_replacement_cannot_reuse_old_historical_damage(self):
  f,r,e=self.ready();self.source(f);old=r.boss;r.boss=copy.deepcopy(old)
  p=self.due(f);self.assertEqual(p.action.quotes,());tick.commit(p);self.assertEqual(r.boss['hp'],old['hp'])
  self.assertEqual(e.state['status'][periodic.KEY],{})
 def test_expired_source_does_not_catch_up_multiple_missed_ticks(self):
  f,r,e=self.ready();self.source(f);before=r.boss['hp'];p=self.due(f,8)
  self.assertEqual(p.action.quotes,());tick.commit(p);self.assertEqual(r.boss['hp'],before)
 def test_amount_only_or_forged_source_key_cannot_quote(self):
  f,r,e=self.ready();record=self.source(f);p=self.due(f)
  from native_career_target_registry import bind,selected
  target=selected(bind(r,e,p.context),r.boss['actor'])
  action=dict(kind=periodic.KIND,source_root=15305001,target=target.actor,target_generation=target.generation,
    periodic_slot=next(iter(e.state['status'][periodic.KEY])),periodic_cap='forged',amount=record['amount'],trigger_recursive=False)
  with self.assertRaisesRegex(ValueError,'owned source record'):periodic.quote(e,r,action,p.context,target,target.before)
 def test_private_periodic_death_uses_original_single_journal_reward_store(self):
  probe,pr,pe=self.ready();record=self.source(probe);damage=periodic.committed(pe)[record['cap']][0].primary['damage']
  f,r,e=self.ready();actor=r.boss['actor'];r.boss['hp']=(damage+1,r.boss['hp'][1])
  draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(actor)]=list(r.boss['hp']);r._commit(draft)
  self.source(f,flow=911);self.assertEqual(r.boss['hp'][0],1)
  p=self.due(f);self.assertEqual(len(p.death_receipts),1);self.assertTrue(p.action.quotes[0]['damage_plan']['killed'])
  tick.commit(p);self.assertEqual(r.boss['hp'][0],0);self.assertEqual(r.context['dead'].count(actor),1)
  self.assertIsNone(tick.prepare(e));self.assertEqual(r.context['dead'].count(actor),1)
 def test_public_actual_source_and_tick_damage_original_same_generation_mob_without_rng(self):
  f,w,e=self.public();actor=next(iter(e.state['status'][periodic.KEY].values()))['target'];before=w.state['mobs'][actor]['hp'];rng=w.rng.getstate()
  f.f.clock.now+=1.00001;p=tick.prepare(e);self.assertEqual(len(p.action.quotes),1)
  tick.commit(p);self.assertEqual(w.state['mobs'][actor]['hp'][0],before[0]-1);self.assertEqual(w.rng.getstate(),rng)
 def test_public_respawn_generation_and_new_session_nonce_invalidate_source(self):
  f,w,e=self.public();r=next(iter(e.state['status'][periodic.KEY].values()));actor=r['target']
  w.state['mobs'][actor]['generation']+=1;f.f.clock.now+=1.00001;p=tick.prepare(e)
  self.assertEqual(p.action.quotes,());tick.commit(p);self.assertEqual(e.state['status'][periodic.KEY],{})
  f2,r2,e2=self.ready();self.source(f2);f2.c.session_nonce='new-real-session'
  p2=self.due(f2);self.assertEqual(p2.action.quotes,());tick.commit(p2);self.assertEqual(e2.state['status'][periodic.KEY],{})
 def test_gaibang_real_nusao_never_treats_caster_drunk_as_target_drunk_or_invents_burn(self):
  f,r,e=self.ready(3,13108300)
  f.route(13110001,912);r.accepted(f.skills.poll_replies())
  # Actual first drinking input produces the real caster's six stacks. That
  # must not fabricate a drunk flag on the current original NPC enemy.
  f.clock.advance(.81);f.route(13108001,913);self.assertTrue(e.last_result['accepted'],e.last_result)
  f.drain();self.assertTrue(any(k=='dungeon_player_hit'and v['spell']==13108001 for k,v in f.events))
  self.assertFalse(e.state.get('status',{}).get(periodic.KEY))
  self.assertFalse(any(p[0].kind=='gaibang_nusao_burn'for p in periodic.committed(e).values()))
 def test_sparse_poll_settles_one_due_event_without_backlog_and_never_replays_same_tick(self):
  f,r,e=self.ready();record=self.source(f);before=r.boss['hp'][0];p=self.due(f,3.2)
  self.assertEqual(len(p.action.quotes),1);tick.commit(p);self.assertEqual(r.boss['hp'][0],before-record['amount'])
  self.assertIsNone(tick.prepare(e));self.assertAlmostEqual(next(iter(e.state['status'][periodic.KEY].values()))['next'],f.clock()+1)
 def test_prepared_tick_cannot_cross_actual_source_expiry_before_store(self):
  f,r,e=self.ready();record=self.source(f);p=self.due(f,record['until']-f.clock()-.2);self.assertEqual(len(p.action.quotes),1)
  disk=r.store.path.read_bytes();before=copy.deepcopy((e.state,r.boss,r.rng.getstate()));f.clock.advance(.3)
  with self.assertRaisesRegex(ValueError,'lifetime changed'):tick.commit(p)
  self.assertEqual(r.store.path.read_bytes(),disk);self.assertEqual((e.state,r.boss,r.rng.getstate()),before)

if __name__=='__main__':unittest.main()
