"""Actual original poll owners, candidate due state and temporary one-Store IO."""
from pathlib import Path
import copy,json,sys,unittest
from dataclasses import replace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.skill_semantics import test_career_area_owner as fixtures
from native_career_mechanic_state import Draft,NAMESPACE
from native_career_target_registry import bind as bind_targets
from native_knack_effects import expand_groups
from native_career_enhancements import enhance_profile
from native_entry_runtime import _snapshot
from native_entry_world import snapshot
import native_career_tick_owner as tick

ROOT=17105001
class TickTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixtures.ActualOwnerTests.setUpClass();cls.profiles=fixtures.ActualOwnerTests.profiles
 def world(self,career=5):return fixtures.ActualOwnerTests.world(self,career)
 def dungeon(self,career=5):return fixtures.ActualOwnerTests.dungeon(self,career)
 def issue(self,*a,**kw):
  # Tests below explicitly quote the first due tick. Keep setup's phase
  # scheduler from settling it through the now-installed production hook.
  with patch('native_career_tick_owner.poll',return_value=[]):
   return fixtures.ActualOwnerTests.issue(self,*a,**kw)
 def bind(self,career=5,private=False):
  f,w,e=self.dungeon(career)if private else self.world(career);tick.bind(w,e);return f,w,e
 def clock(self,f):return f.clock if hasattr(f,'clock')else f.f.clock
 def state(self,w,e):return copy.deepcopy((e.state,e.scope,e.serial,e.generation,e.pending,e.issued,w.store.state,w.rng.getstate(),w.cooldowns,getattr(e,'_career_tick_cursor',None),getattr(w,'boss',None),getattr(w,'state',None)))
 def synthetic(self,w,e,items=(),change=None):
  target=w.boss['actor']if getattr(w,'context',None)else sorted(w.visible)[0]
  class Adapter:
   def evaluate(self,event,profile,state,context):
    d=Draft(event,profile,state,context)
    if change:
     for i,n in change.items():d.change(i,n)
    for a in items:d.action(**dict(a,target=a.get('target',target)))
    return d.finish()
  class FixtureBuilder(tick.Builder):
   def __init__(self,*a,**kw):super().__init__(*a,**kw);self.adapter=Adapter()
  return patch('native_career_tick_owner.Builder',FixtureBuilder)

 def test_default_gate_off_zero_snapshot_and_no_owner_binding(self):
  f,w,e=self.world();e.profile['_description_semantics_enabled']=False
  with patch.object(w,'_sample',side_effect=AssertionError('No gated read')):
   self.assertFalse(tick.bind(w,e));self.assertFalse(tick.can_poll(e));self.assertIsNone(tick.prepare(e));self.assertEqual(tick.poll(e),[])
 def test_actual_fourteen_modules_first_tick_or_explicit_sister_unknown(self):
  for career in range(14):
   with self.subTest(career=career):
    f,w,e=self.bind(career);before=self.state(w,e);p=tick.prepare(e)
    self.assertEqual(self.state(w,e),before);self.assertIsNotNone(p)
    if career==11:self.assertTrue(any('sister'in a['reason']for a in p.deferred))
    with patch.object(w.store,'_commit',wraps=w.store._commit)as writer:tick.commit(p);self.assertEqual(writer.call_count,1)
    self.assertEqual(e.scope,p.context['scope']);self.assertFalse(tick.can_poll(e))
 def test_no_due_tick_creates_no_second_store_or_timer(self):
  f,w,e=self.bind();tick.commit(tick.prepare(e))
  with patch.object(w.store,'_commit',side_effect=AssertionError('No due write')):
   self.assertIsNone(tick.prepare(e));self.assertEqual(tick.poll(e),[])
  self.assertFalse(hasattr(tick,'thread'));self.assertFalse(hasattr(tick,'timer'))
 def test_next_due_preserves_exact_deadline_inside_poll_minimum(self):
  state={NAMESPACE:{'12':{'statuses':{'core_pending':{'until':10.05}}}}}
  self.assertEqual(tick._next_due(10,state,12),10.05)
 def test_zhenwu_tick_cannot_commit_a_combat_period_after_public_lease_expires(self):
  from native_career_public_combat import NS,renewed
  f,w,e=self.bind(0);tick.commit(tick.prepare(e))
  clock=self.clock(f);clock.now+=1.1
  until=clock.now+.2
  e.state['status'][NS]=renewed(e.state['status'][NS],e.scope,until-10,source_root=18108001)
  p=tick.prepare(e)
  self.assertIs(p.context['in_combat'],True)
  self.assertAlmostEqual(tick._next_due(clock.now,e.state,0),until)
  clock.now+=.21
  with patch.object(w.store,'_commit',wraps=w.store._commit)as writer:
   with self.assertRaisesRegex(ValueError,'combat'):tick.commit(p)
   writer.assert_not_called()
  replacement=tick.prepare(e)
  self.assertIs(replacement.context['in_combat'],False)
  tick.commit(replacement)
 def test_all_careers_due_tick_uses_one_position_during_movement(self):
  for career in range(14):
   with self.subTest(career=career):
    f,w,e=self.bind(career,private=True);original=f.f.terrain.player_sample;reads=[]
    def moving_sample(*args):
     value=original(*args);offset=len(reads)+1;reads.append(value)
     x,y,z=value['physical_position']
     return dict(value,physical_position=(x+offset,y,z),position=(value['position'][0]+offset,*value['position'][1:]))
    with patch.object(f.f.terrain,'player_sample',side_effect=moving_sample):tick.poll(e)
    self.assertIsNotNone(getattr(e,'_career_tick_cursor',None),f.events[-3:])
    self.assertEqual(len(reads),1);self.assertIsNone(w._wudu_entry_pose)
 def test_private_tick_commits_during_npc_walk_and_rejects_changed_path(self):
  f,w,e=self.bind(0,private=True)
  anchor=f.clock();node=w.boss
  x,y,z,layer=node['physical'];wx,wy,wz,wire_layer=node['wire']
  node['step']=dict(start=node['physical'],end=(x+450,y,z,layer),wire_start=node['wire'],
                    wire_end=(wx+450,wy,wz,wire_layer),begin=anchor-.1,end_at=anchor+3.)
  readings=iter(anchor+i*.002 for i in range(1000))
  with patch.object(w,'clock',side_effect=lambda:next(readings)),patch.object(w,'_commit',wraps=w._commit)as writer:
   tick.poll(e)
   self.assertEqual(writer.call_count,1)
   self.assertFalse([v for k,v in f.events if k=='career_description_tick_rejected'])
   f.clock.advance(1.01)
   proposal=tick._prepare(e,npc_position_at=anchor)
   node['step']['end']=(x+600,y,z,layer)
   with self.assertRaisesRegex(ValueError,'snapshot/position'):
    tick.commit(proposal,npc_position_at=anchor)
   self.assertEqual(writer.call_count,1)
 def test_prepare_has_no_native_resource_rng_pending_cooldown_store_mutation(self):
  f,w,e=self.bind(12);before=self.state(w,e);disk=w.store.path.read_bytes();p=tick.prepare(e)
  self.assertEqual(self.state(w,e),before);self.assertEqual(w.store.path.read_bytes(),disk);tick.validate(p)
 def test_install_without_exact_original_store_commit_is_rejected(self):
  f,w,e=self.bind();p=tick.prepare(e)
  with self.assertRaisesRegex(ValueError,'not committed'):tick.installed(p)
 def test_store_failure_keeps_all_gameplay_and_cursor_then_retry_once(self):
  f,w,e=self.bind();before=self.state(w,e);disk=w.store.path.read_bytes();p=tick.prepare(e)
  with patch.object(w.store,'_commit',side_effect=OSError('isolated disk unavailable')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(self.state(w,e),before);self.assertEqual(w.store.path.read_bytes(),disk)
  tick.commit(p)
  with self.assertRaisesRegex(ValueError,'cursor'):tick.installed(p)
 def test_poll_failed_writer_returns_no_packets_and_retries_without_advancing_cursor(self):
  f,w,e=self.bind();before=self.state(w,e)
  with patch.object(w.store,'_commit',side_effect=OSError('fixture fail')):self.assertEqual(tick.poll(e),[])
  self.assertEqual(self.state(w,e),before);tick.poll(e)
  self.assertIsNotNone(getattr(e,'_career_tick_cursor',None))
 def test_cursor_clock_backwards_fails_and_scope_change_requires_lifecycle(self):
  f,w,e=self.bind();tick.commit(tick.prepare(e));self.clock(f).now-=1
  with self.assertRaisesRegex(ValueError,'backwards'):tick.can_poll(e)
  self.clock(f).now+=2;e.scope=(e.actor,999,'other',0)
  with self.assertRaises(ValueError):tick.prepare(e)
 def test_dead_loading_and_foreign_owner_never_tick(self):
  f,w,e=self.bind();w.store.state.powers[0]=(0,w.store.state.powers[0][1]);self.assertFalse(tick.can_poll(e))
  w.store.state.powers[0]=(1,w.store.state.powers[0][1]);w.c.scene_ready=False;self.assertFalse(tick.can_poll(e))
  w.c.scene_ready=True;w.mall.actor+=1;self.assertFalse(tick.can_poll(e))
 def test_target_pose_HP_store_and_fresh_powers_CAS(self):
  f,w,e=self.bind();p=tick.prepare(e);self.clock(f).now+=.01
  effect=w.c.active[1].bag.effect_handler;old=effect.powers[9];effect.powers[9]=(old[0]-1,old[1])
  with self.assertRaisesRegex(ValueError,'powers'):tick.validate(p)
  effect.powers[9]=old;f.f.terrain.have_sample=False
  with self.assertRaises(ValueError):tick.validate(p)
 def test_real_shendao_due_charge_consumes_one_tick_single_store(self):
  f,w,e=self.world(8);w.state['mobs'][sorted(w.state['mobs'])[0]]['aggro']=True
  effect=w.c.active[1].bag.effect_handler;effect.powers[9]=(0,100)
  self.issue(f,w,e,19030001,19030001);tick.bind(w,e)
  self.clock(f).now+=.001
  before=effect.powers[9][0];p=tick.prepare(e);self.assertGreater(p.changes.get(9,(before,100))[0],before)
  with patch.object(w.store,'_commit',wraps=w.store._commit)as writer:tick.commit(p);self.assertEqual(writer.call_count,1)
  self.assertGreater(effect.powers[9][0],before);self.assertIn('canghai',e.state[NAMESPACE]['8']['statuses'])
 def test_real_shaolin_paid_array_has_positive_quote_original_hp_and_one_store(self):
  f,w,e=self.world(6)
  # This original World fixture starts Wudu. A true Shaolin profile also
  # needs its own saved/effect maximum HP;never weaken quote HP validation.
  draft=copy.deepcopy(w.store.state);maximum=e.profile['fight'][0];draft.powers[0]=(maximum,maximum)
  w.store._commit(draft);w.c.active[1].bag.effect_handler.powers[0]=(maximum,maximum)
  self.issue(f,w,e,11001800,11001800);tick.bind(w,e);self.clock(f).now+=1.1
  hp=copy.deepcopy({a:r['hp']for a,r in w.state['mobs'].items()});p=tick.prepare(e)
  self.assertTrue(p.action.quotes);self.assertTrue(any(q['damage_plan']['damage']>0 for q in p.action.quotes))
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:tick.commit(p);self.assertEqual(saves.call_count,1)
  self.assertTrue(any(w.state['mobs'][a]['hp'][0]<pair[0]for a,pair in hp.items()))
 def test_shaolin_manual_namespace_without_paid_field_cannot_create_array_damage(self):
  import native_shaolin_array_owner as array
  f,w,e=self.bind(6);context=tick._snapshot(w,e);facts,registry=tick._facts(w,e,context);e.state=e.fresh_state(context['scope']);e.scope=context['scope']
  d=Draft('cast',e.profile,e.state,dict(facts,root=array.ROOT,flow=91,generation=e.generation,event_id='unpaid-fixture'))
  d.own['scope']=list(context['scope'])
  d.set_status('array',6,next_tick=facts['now'],origin=facts['position'],form=0)
  e.state=d.finish().install(e.state)
  p=tick.prepare(e);request=next(a for a in p.batch.actions if a.get('source_root')==array.ROOT)
  self.assertFalse(array.claim(e,request,facts));self.assertFalse(p.action.quotes)
  self.assertTrue(any(a.get('executed')is False and a.get('reason')for a in p.deferred))
  hp=copy.deepcopy({a:r['hp']for a,r in w.state['mobs'].items()});tick.commit(p)
  self.assertEqual({a:r['hp']for a,r in w.state['mobs'].items()},hp)
 def test_real_delayed_tianxiang_cd_set_is_typed_and_only_committed_after_write(self):
  f,w,e=self.bind(7);p=tick.prepare(e);tick.commit(p);own=e.state[NAMESPACE]['7']['counters']
  own.update(shun_cd_pending=True,shun_until=self.clock(f).now-.1);self.clock(f).now+=1
  p=tick.prepare(e);self.assertTrue(any(a['kind']=='set_cooldown'for a in p.action.applied))
  before=dict(w.cooldowns);self.assertEqual(w.cooldowns,before);tick.commit(p)
  from native_skill_cooldowns import binding
  self.assertAlmostEqual(w.cooldowns[binding(12110001)['cd_id']],own['shun_until']+12)
 def test_actual_tangmen_existing_local25_per2s_recovers_once_without_backlog(self):
  f,w,e=self.bind(4);effect=w.c.active[1].bag.effect_handler;effect.powers[9]=(0,100)
  tick.commit(tick.prepare(e));self.clock(f).now+=100;p=tick.prepare(e)
  self.assertEqual(p.changes[9],(25,100));self.assertEqual(len(p.batch.events),1)
  self.assertIn('LOCAL',p.context['fact_origins']['jiqiao_restore_owner']);tick.commit(p)
  self.assertEqual(effect.powers[9],(25,100))
 def test_synthetic_known_periodic_uses_real_original_public_quote_rng_and_install(self):
  f,w,e=self.bind();a=dict(kind='owned_periodic_damage',source_root=ROOT,coefficient_from_root=ROOT,multiplier=.0001)
  with self.synthetic(w,e,[a]):p=tick.prepare(e)
  self.assertEqual(len(p.action.quotes),1);q=p.action.quotes[0];self.assertTrue(q['derived_event']);before=w.rng.getstate()
  self.assertEqual(w.rng.getstate(),before);tick.commit(p)
  self.assertEqual(w.state['mobs'][q['target']]['hp'],q['damage_plan']['new_hp']);self.assertEqual(len(w.state['receipts']),1)
 def test_same_tick_synthetic_periodic_never_reapplies_or_catches_up_multiple_events(self):
  f,w,e=self.bind();a=dict(kind='owned_periodic_damage',source_root=ROOT,coefficient_from_root=ROOT,multiplier=.0001)
  with self.synthetic(w,e,[a]):p=tick.prepare(e);tick.commit(p);self.assertIsNone(tick.prepare(e))
  self.clock(f).now+=100
  with self.synthetic(w,e,[a]):p=tick.prepare(e)
  self.assertEqual(len(p.batch.events),1);self.assertEqual(len(p.action.quotes),1)
 def test_absolute_unknown_periodic_hidden_child_and_unknown_source_stay_unexecuted(self):
  f,w,e=self.bind();items=[dict(kind='periodic_damage',source_root=ROOT,amount=999999),
   dict(kind='periodic_area_damage',source_root=ROOT,coefficient_from_root=17105101,target=sorted(w.visible)[0]),
   dict(kind='delegate_mechanic',source_root=0,feature='missing')]
  with self.synthetic(w,e,items):p=tick.prepare(e)
  self.assertFalse(p.action.quotes);self.assertEqual(len(p.deferred),3);self.assertTrue(all(a['executed']is False for a in p.deferred))
 def test_bound_periodic_cannot_hit_respawn_generation(self):
  f,w,e=self.bind();a=dict(kind='owned_periodic_damage',source_root=ROOT,coefficient_from_root=ROOT,target_generation=999,multiplier=1)
  with self.synthetic(w,e,[a]):p=tick.prepare(e)
  self.assertFalse(p.action.quotes);self.assertTrue(any('generation'in d['reason']for d in p.deferred))
 def test_real_periodic_area_alias_uses_owned_roster_once_each_no_selected_extra(self):
  f,w,e=self.bind();origin=tuple(f.f.terrain.pos)
  a=dict(kind='periodic_area_damage',source_root=ROOT,coefficient_from_root=ROOT,origin=origin,radius_cm=500,multiplier=.0001,trigger_recursive=False)
  with self.synthetic(w,e,[a]):p=tick.prepare(e)
  self.assertEqual(len(p.action.quotes),2);self.assertEqual(len({q['target']for q in p.action.quotes}),2)
 def test_periodic_private_death_original_journal_rewards_one_store_no_second_cost(self):
  f,w,e=self.bind(private=True);boss=w.boss;boss['hp']=(1,boss['hp'][1]);draft=copy.deepcopy(w.store.state)
  draft.travel['instance']['hp'][str(boss['actor'])]=list(boss['hp']);w.store._commit(draft)
  a=dict(kind='owned_periodic_damage',source_root=ROOT,coefficient_from_root=ROOT,multiplier=1000)
  before=self.state(w,e);disk=w.store.path.read_bytes()
  with self.synthetic(w,e,[a]):p=tick.prepare(e)
  self.assertEqual(self.state(w,e),before);self.assertTrue(p.death_receipts);self.assertIn(boss['actor'],p.store.travel['instance']['dead'])
  with patch.object(w.store,'_commit',wraps=w.store._commit)as writer:tick.commit(p);self.assertEqual(writer.call_count,1)
  self.assertEqual(boss['hp'][0],0);self.assertGreater(w.next_stage,w.clock());self.assertNotEqual(w.store.path.read_bytes(),disk)
 def test_private_death_io_failure_keeps_reward_rng_hp_and_next_stage(self):
  f,w,e=self.bind(private=True);boss=w.boss;boss['hp']=(1,boss['hp'][1]);draft=copy.deepcopy(w.store.state)
  draft.travel['instance']['hp'][str(boss['actor'])]=list(boss['hp']);w.store._commit(draft)
  with self.synthetic(w,e,[dict(kind='owned_periodic_damage',source_root=ROOT,coefficient_from_root=ROOT,multiplier=1000)]):p=tick.prepare(e)
  before=self.state(w,e);next_stage=w.next_stage
  with patch.object(w.store,'_commit',side_effect=OSError('fixture private failure')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual(self.state(w,e),before);self.assertEqual(w.next_stage,next_stage)
 def test_stat_expiry_and_control_ledger_cleanup_share_same_owner_tick(self):
  f,w,e=self.bind();tick.commit(tick.prepare(e));s=e.state['status'];now=self.clock(f).now
  s['career_effect_leases']={'x':dict(until=now-.1)};s['career_controls']={'999':dict(until=now-.1)}
  self.clock(f).now+=1;p=tick.prepare(e);self.assertTrue(e.state['status']['career_effect_leases']);tick.commit(p)
  self.assertEqual(e.state['status']['career_effect_leases'],{});self.assertEqual(e.state['status']['career_controls'],{})
 def test_actual_recast_window_expiry_restores_ui_remaining_without_restarting_cd(self):
  f,w,e=self.world(1);profile=copy.deepcopy(e.profile)
  profile.update(_knack_deco_groups=[16122100],deco_ids=expand_groups([16122100]))
  profile=enhance_profile(profile);w.c.profile=profile;e.update_profile(profile)
  clock=self.clock(f);started=clock.now
  self.issue(f,w,e,16102001,16102001);self.assertIn(16102001,e._career_recast_views)
  expires=e._career_recast_views[16102001]['until'];self.assertEqual(expires,started+20)
  tick.bind(w,e);server_cd=dict(w.cooldowns);clock.now=expires-.01
  active=tick.prepare(e)
  self.assertIn(16102001,active.views.after);self.assertFalse(active.views.packets)
  clock.now=expires;p=tick.prepare(e)
  self.assertTrue(p.views.packets);self.assertNotIn(16102001,p.views.after);self.assertIn(16102001,e._career_recast_views)
  tick.commit(p);self.assertNotIn(16102001,e._career_recast_views);self.assertEqual(w.cooldowns,server_cd)
  self.assertIs(e._career_cooldown_owner,w.cooldowns)
 def test_real_changsheng_core_due_initializes_buff_and_views_in_same_tick(self):
  f,w,e=self.world(12);self.issue(f,w,e,11151101,11151101);tick.bind(w,e)
  self.clock(f).now+=.01;p=tick.prepare(e)
  self.assertIn('fengling',p.action.state[NAMESPACE]['12']['statuses']);self.assertTrue(p.views.packets)
  old=w.c.active[1].bag.effect_handler.powers[9];self.assertGreater(old[0],0)
  tick.commit(p);self.assertEqual(w.c.active[1].bag.effect_handler.powers[9][0],0)
  self.assertIn('260002',e.state['buffs'][str(e.actor)]);self.assertIn(11151101,e._career_recast_views)
 def test_current_pending_issued_generation_and_cooldown_unchanged_by_tick(self):
  f,w,e=self.world();self.issue(f,w,e,17120001,17120101,target=0);tick.bind(w,e)
  before=copy.deepcopy((e.pending,e.issued,e.generation,w.cooldowns));p=tick.prepare(e);tick.commit(p)
  self.assertEqual((e.pending,e.issued,e.generation,w.cooldowns),before)
 def test_changed_observed_roster_combat_and_quote_deadline_reject_before_write(self):
  f,w,e=self.bind(private=True);p=tick.prepare(e);old=w.boss['aggro'];w.boss['aggro']=not old
  with self.assertRaisesRegex(ValueError,'combat'):tick.validate(p)
  w.boss['aggro']=old;p=tick.prepare(e);self.clock(f).now+=1.1
  with self.assertRaisesRegex(ValueError,'deadline'):tick.validate(p)
 def test_context_resource_and_state_page_change_CAS_do_not_restore_old_branch(self):
  f,w,e=self.bind();p=tick.prepare(e);e.profile['deco_ids']=[999]
  with self.assertRaises(ValueError):tick.commit(p)
  self.assertIsNone(e.state);self.assertIsNone(getattr(e,'_career_tick_cursor',None))
 def test_actual_entry_poll_validates_and_commits_one_due_tick(self):
  f,w,e=self.bind()
  with (patch.object(tick,'validate',wraps=tick.validate)as validator,
        patch.object(w.store,'_commit',wraps=w.store._commit)as writer):
   e.poll();e.poll()
  self.assertEqual(validator.call_count,1)
  self.assertEqual(writer.call_count,1)
  self.assertIsNotNone(e.state);self.assertIsNotNone(getattr(e,'_career_tick_cursor',None))
 def test_original_public_spawn_lifetime_is_checked_before_store_installation(self):
  f,w,e=self.bind();a=dict(kind='owned_periodic_damage',source_root=ROOT,coefficient_from_root=ROOT,multiplier=.0001)
  with self.synthetic(w,e,[a]):p=tick.prepare(e)
  target=p.action.quotes[0]['target'];node=w.state['mobs'][target];entry=w.entries[node['point_id']]
  entry['generation']+=1
  with self.assertRaisesRegex(ValueError,'spawn/respawn'):tick.commit(p)
 def test_original_poll_rejects_backward_clock_without_breaking_owner_loop(self):
  f,w,e=self.bind();tick.commit(tick.prepare(e));self.clock(f).now-=1
  self.assertEqual(tick.poll(e),[])
 def test_payload_mutation_and_repeat_after_success_fail_before_any_store(self):
  f,w,e=self.bind();p=tick.prepare(e)
  with self.assertRaises(ValueError):tick.validate(replace(p,seal=object()))
  p.store.powers[0]=(1,p.store.powers[0][1])
  with self.assertRaises(ValueError):tick.commit(p)
 def test_reordered_mappings_keep_the_canonical_tick_and_action_seals(self):
  f,w,e=self.bind();p=tick.prepare(e)
  for mapping in (p.context,p.action.state):
   entries=tuple(mapping.items());mapping.clear();mapping.update(reversed(entries))
  tick.validate(p)

if __name__=='__main__':unittest.main()
