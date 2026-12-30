"""Actual WorldEntry owner/registry, original calculator and temp Store boundary.

Accepted cast ledgers are seeded through the real Builder for isolated incoming
tests; this does not claim the production cast renderer has been integrated.
"""
from pathlib import Path
from dataclasses import replace
import copy,sys,unittest,math
import random
from native_knack_effects import expand_groups
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import test_entry_world as fixture
from static.skill_semantics.test_incoming_pre_hp_damage import node
from career_profiles import load_profiles
from native_entry_world import snapshot
from native_career_mechanic_dispatch import Builder
from native_dungeon_damage import Combatant,CombatStats,POLICY,quote_npc_attack
from native_combat_effect_pipeline import quote,validate,committed
from native_wudu_bianfu import BianfuShield,ENTRY
import native_career_incoming as inc

class CareerIncomingTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.WorldEntryTests.setUpClass();cls.profiles=load_profiles(130)
 def setUp(self):
  self.f=fixture.WorldEntryTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
  self.w=self.f.w;self.e=self.f.skills.entry_skills;self.effect=self.f.effect
  self.actor=next(iter(self.w.state['mobs']));self.role(7)
 def role(self,career):
  p=copy.deepcopy(self.profiles[career]);self.e.profile=p;self.w.c.profile=p;self.f.skills.profile=p
  p['fight'][0]=1000;p['powers'][0]=1000
  self.e.state=None;self.e.scope=None;self.e.generation+=1
  self.effect.powers={i:(v,v)for i,v in enumerate(p['powers'])}
  self.effect.powers.update({0:(1000,1000),1:(100,100),3:(100,100),4:(500,1000)})
  proposed=copy.deepcopy(self.w.store.state);proposed.powers[0]=(1000,1000);proposed.powers[1]=(100,100)
  self.w.store._commit(proposed);self.e._refresh_resources()
 def context(self):return snapshot(self.w,dict(spell=0,flow=0,target=0,observe_only=True))
 def seed(self,root,*,event='cast',**facts):
  c=self.context();c.update(root=root,phase=root,flow=100,generation=1,ordinal=1,event_id='seed',now=self.e.clock(),accepted=True,battle=False)
  c.update(facts);b=Builder(self.e.profile,self.e.fresh_state(c['scope']),c);b.add(event);batch=b.finish()
  self.e.state=batch.apply_to_state(self.e.fresh_state(c['scope']));self.e.scope=c['scope'];self.effect.powers.update(batch.power_changes())
  return batch
 def prepare(self,damage=100,*,actor=None,facing=None,action_owner=None,strict=True,facts=None):
  c=self.context();c.update(facts or{});kwargs=dict(attacker=self.actor if actor is None else actor,skill=70001,flow=5,
   strict_deferred=strict,action_owner=action_owner)
  if facing is not None:kwargs.update(defender_facing=facing,facing_origin='actual_current_owned_pose')
  ctrl=inc.bind(self.w,self.e,c,**kwargs)
  p=c['powers'][0];defender=Combatant(self.e.actor,'player',*p,level=130,position=c['position'],stats=CombatStats())
  defender=ctrl.pre_quote_stats(defender)
  attacker=Combatant(ctrl.attacker.actor,'npc',*ctrl.attacker.before['hp'],level=130,position=ctrl.attacker.physical)
  n=node(damage);n['selection']['distanceMax']=2**30;n['selection']['range']=2**30
  plan=quote_npc_attack(70001,attacker,defender,policy=POLICY,rng=lambda:.5,catalog_data=dict(nodes={'70001':n}),incoming=True,**ctrl.quote_arguments())
  ctrl.attach_npc_quote(plan);return ctrl,plan,c
 def pipeline(self,ctrl,plan,c,*others,event='owned-npc:5'):
  return quote(c['scope'],event,plan['incoming_damage'],c['powers'],(ctrl,*others))
 def store_then_install(self,ctrl,plan,c,after_bianfu=None):
  validate(plan,c['scope'],c['powers']);proposed=copy.deepcopy(self.w.store.state)
  for i,pair in plan.power_changes().items():
   if i in(0,1,4):proposed.powers[i]=pair
  proposed=ctrl.merge_store_proposal(plan.stages[0].transition,proposed)
  self.w.store._commit(proposed);committed(plan)
  if after_bianfu:after_bianfu()
  ctrl.install_after_store(plan.stages[0].transition)
  self.effect.powers.update(plan.power_changes())
 def test_real_immune_stage_prevents_shield_resource_debit(self):
  self.seed(12109001);ctrl,p,c=self.prepare(900)
  sh=BianfuShield(self.e.actor,clock=self.e.clock)
  opened=sh.quote_open(c['scope'],1,dict(id=5,skills=[ENTRY]),c['powers']);sh.commit(opened,c['powers'])
  before=sh.state;plan=self.pipeline(ctrl,p,c,sh)
  self.assertEqual(plan.damage_remaining,0);self.assertEqual(plan.hp_after,(1000,1000));self.assertNotIn(9,plan.power_changes())
  self.assertEqual(sh.state,before);self.store_then_install(ctrl,plan,c)
  self.assertEqual(replace(sh.state,revision=before.revision),before)
 def test_wanxiang_final_override_not_multiplied_twice(self):
  self.role(13);self.seed(11161501,native_healing_stance=True,party_authorized=True,party_id='test-owner',
   trusted_party=[dict(actor=self.e.actor,hp=(1000,1000),scope=self.context()['scope'],alive=True,is_party=True,generation=1,distance_cm=0)])
  ctrl,p,c=self.prepare(600);plan=self.pipeline(ctrl,p,c)
  # NPC50%=>300, self initial shield200=>100, not50.
  self.assertEqual(plan.damage_remaining,100);self.assertEqual(plan.hp_after,(900,1000))
  self.store_then_install(ctrl,plan,c)
 def test_io_failure_no_shield_capacity_namespace_or_receipt_change(self):
  self.role(13);c=self.context();self.seed(11161501,native_healing_stance=True,party_authorized=True,party_id='p',
   trusted_party=[dict(actor=self.e.actor,hp=(1000,1000),scope=c['scope'],alive=True,is_party=True,generation=1,distance_cm=0)])
  ctrl,p,c=self.prepare(600);plan=self.pipeline(ctrl,p,c);before=copy.deepcopy(self.e.state);raw=self.w.store.path.read_bytes()
  self.assertEqual(plan.hp_after,(900,1000))
  with patch('native_purchase_store.os.replace',side_effect=OSError('full')) as replace:
   with self.assertRaises(OSError):self.store_then_install(ctrl,plan,c)
  replace.assert_called_once()
  self.assertEqual(self.e.state,before);self.assertEqual(self.w.store.path.read_bytes(),raw)
  self.assertEqual(self.w.store.state.powers[0],(1000,1000))
  self.assertFalse(getattr(self.e,'_career_incoming_receipts',{}))
  self.store_then_install(ctrl,plan,c);self.assertNotEqual(self.e.state,before)
  self.assertEqual(self.w.store.state.powers[0],(900,1000))
 def test_commit_receipt_does_not_install_before_aux_bridge(self):
  self.seed(12109001);ctrl,p,c=self.prepare();plan=self.pipeline(ctrl,p,c);before=copy.deepcopy(self.e.state)
  proposed=copy.deepcopy(self.w.store.state);self.w.store._commit(proposed);committed(plan)
  self.assertEqual(self.e.state,before)
  # Simulates a separately validated same-Store Bianfu auxiliary patch.
  self.e.state.setdefault('buffs',{}).setdefault(str(self.e.actor),{})['171091']={'source':self.e.actor,'native':False,'tag':'disjoint-aux'}
  ctrl.install_after_store(plan.stages[0].transition)
  self.assertEqual(self.e.state['buffs'][str(self.e.actor)]['171091']['tag'],'disjoint-aux')
 def test_aux_removed_buff_never_resurrected_by_career_install(self):
  self.seed(12109001);self.e.state.setdefault('buffs',{}).setdefault(str(self.e.actor),{})['171091']={'source':self.e.actor,'native':False}
  ctrl,p,c=self.prepare();plan=self.pipeline(ctrl,p,c)
  def remove():self.e.state['buffs'][str(self.e.actor)].pop('171091')
  self.store_then_install(ctrl,plan,c,remove)
  self.assertNotIn('171091',self.e.state['buffs'][str(self.e.actor)])
 def test_pre_stats_actual_defense_and_tenacity_before_original_quote(self):
  self.role(6);self.seed(11015001);c=self.context()
  ctrl=inc.bind(self.w,self.e,c,attacker=self.actor,skill=70001,flow=1)
  a=Combatant(self.e.actor,'player',1000,1000,level=130,position=c['position'],stats=CombatStats(external_defense=100,tenacity=.2))
  projected=ctrl.pre_quote_stats(a)
  self.assertEqual(projected.stats.external_defense,105);self.assertAlmostEqual(projected.stats.tenacity,.21)
  self.assertEqual(a.stats.external_defense,100)
 def test_real_qls_follows_career_then_shield_with_stage_old_powers(self):
  from native_shenbing_advanced_qls import QlsController,PROPOSED_LOCAL_POLICY
  from shenbing_state import default_progress
  progress=default_progress();progress['rows'][15]=dict(level=8,zhiliao={},zhuhun=0);progress['qls_enabled']=1
  self.role(6);ctrl,p,c=self.prepare(5000)
  sh=BianfuShield(self.e.actor,clock=self.e.clock);sh.commit(sh.quote_open(c['scope'],1,dict(id=5,skills=[ENTRY]),c['powers']),c['powers'])
  god=QlsController(self.e.actor,lambda:progress,policy=PROPOSED_LOCAL_POLICY,clock=self.e.clock)
  plan=self.pipeline(ctrl,p,c,sh,god)
  self.assertEqual(plan.hp_after,(250,1000));self.assertEqual(dict((i,(v,m))for i,v,m in plan.stages[1].before)[9],c['powers'][9])
  self.assertEqual(dict((i,(v,m))for i,v,m in plan.stages[2].before)[9],(0,c['powers'][9][1]))
  self.store_then_install(ctrl,plan,c);self.assertFalse(sh.can_cancel(c['scope']))
 def test_no_dead_actor_resurrection_before_quote(self):
  proposed=copy.deepcopy(self.w.store.state);proposed.powers[0]=(0,1000);self.w.store._commit(proposed)
  with self.assertRaises(ValueError):self.prepare()
 def test_stale_attacker_generation_position_service_or_scene_rejected(self):
  ctrl,p,c=self.prepare();self.w.state['mobs'][self.actor]['generation']+=1
  with self.assertRaises(ValueError):self.pipeline(ctrl,p,c)
  self.w.state['mobs'][self.actor]['generation']-=1;ctrl,p,c=self.prepare()
  self.w.c.npcs.scene='changed'
  with self.assertRaises(ValueError):self.pipeline(ctrl,p,c)
 def test_only_complete_actual_original_quote_accepted(self):
  ctrl,p,c=self.prepare()
  with self.assertRaises(ValueError):ctrl.attach_npc_quote(dict(p,incoming_quote_mode=False))
  with self.assertRaises(ValueError):ctrl.attach_npc_quote(dict(p,incoming_damage=p['incoming_damage']+1))
  with self.assertRaises(ValueError):ctrl.attach_npc_quote(dict(p,caster=self.e.actor))
 def test_current_facing_requires_origin_and_unknown_is_not_front(self):
  c=self.context()
  with self.assertRaises(ValueError):inc.bind(self.w,self.e,c,attacker=self.actor,skill=70001,flow=1,defender_facing=0)
  ctrl,p,c=self.prepare();self.assertIsNone(ctrl._facts(c['powers'],100,'x')['incoming_front'])
 def test_duplicate_same_spawn_event_rejected_after_install(self):
  ctrl,p,c=self.prepare();plan=self.pipeline(ctrl,p,c);self.store_then_install(ctrl,plan,c)
  ctrl,p,c=self.prepare()
  with self.assertRaisesRegex(ValueError,'already committed'):self.pipeline(ctrl,p,c)
 def test_precompose_rejects_independent_native_serial_collision(self):
  ctrl,p,c=self.prepare();plan=self.pipeline(ctrl,p,c);t=plan.stages[0].transition
  ours=copy.deepcopy(t.effects.state);ours.setdefault('buffs',{}).setdefault(str(self.e.actor),{})['a']={'source':self.e.actor,'native':True,'serial':123}
  other=copy.deepcopy(t.effects.before_state)if t.effects.before_state else{}
  other.setdefault('buffs',{}).setdefault(str(self.e.actor),{})['b']={'source':self.e.actor,'native':True,'serial':123}
  # Parent compose validates every independently quoted final state pre-Store.
  with self.assertRaises(ValueError):
   from native_career_state_patch import compose,validate_native_instances
   validate_native_instances(compose(t.effects.before_state,[ours,other]),self.e.actor)
 def test_all_fourteen_clean_profiles_accept_real_owner_full_damage(self):
  for career in range(14):
   with self.subTest(career=career):
    self.role(career);ctrl,p,c=self.prepare(10)
    plan=self.pipeline(ctrl,p,c,event='all:'+str(career));self.assertLessEqual(plan.damage_remaining,10)
    self.assertEqual(self.e.state,None)
 def test_original_numeric_action_cancels_damage_without_guessed_counter_dps(self):
  self.role(1);self.seed(16102001)
  ctrl,p,c=self.prepare(300,facts=dict(counterable=True,attack_has_control=False))
  plan=self.pipeline(ctrl,p,c);self.assertEqual(plan.damage_remaining,0)
  t=plan.stages[0].transition
  self.assertTrue(any(a['kind']=='counter_skill_request'and a['no_extra_damage_guessed']for a in t.unexecuted_deferred))
  self.assertEqual(self.w.state['mobs'][self.actor]['hp'],ctrl.attacker.before['hp'])
 def test_active_zhenwu_unproved_piercing_is_diagnostic_not_fabricated_immunity(self):
  self.role(0);self.seed(18110001)
  ctrl,p,c=self.prepare(300);plan=self.pipeline(ctrl,p,c)
  self.assertEqual(plan.damage_remaining,300)
  self.assertTrue(any(a['kind']=='defer_mechanic'for a in plan.stages[0].transition.unexecuted_deferred))
 def test_generic_damage_multiplier_alias_applies_only_to_incoming_math(self):
  self.role(0);self.seed(18110001)
  ctrl,p,c=self.prepare(300,facts=dict(pierces_immunity=False))
  plan=self.pipeline(ctrl,p,c);self.assertEqual(plan.damage_remaining,0)
  self.assertNotIn('incoming_damage_multiplier',plan.stages[0].transition.modifiers)
 def test_required_counter_damage_deferred_before_store_not_false_hit(self):
  self.role(13);self.effect.powers[10]=(0,4);self.seed(11160101)
  c=self.context();pos=self.w.state['mobs'][self.actor]['physical_position']
  angle=math.atan2(pos[1]-c['position'][1],pos[0]-c['position'][0])
  ctrl,p,c=self.prepare(100,facing=angle);raw=self.w.store.path.read_bytes();before=copy.deepcopy(self.e.state)
  with self.assertRaises(inc.Deferred):self.pipeline(ctrl,p,c)
  self.assertEqual(self.w.store.path.read_bytes(),raw);self.assertEqual(self.e.state,before)
 def test_real_primitive_control_install_preserves_same_store_new_npc_hp(self):
  proposed=copy.deepcopy(self.w.store.state);proposed.powers[0]=(200,1000);self.w.store._commit(proposed)
  ctrl,p,c=self.prepare(1);plan=self.pipeline(ctrl,p,c)
  t=plan.stages[0].transition;self.assertTrue(t.effects.targets)
  validate(plan,c['scope'],c['powers']);self.w.store._commit(copy.deepcopy(self.w.store.state));committed(plan)
  copied=copy.deepcopy(self.w.state['mobs']);copied[self.actor]['hp']=(1,copied[self.actor]['hp'][1])
  ctrl.install_after_store(t,target_nodes=copied)
  self.assertEqual(copied[self.actor]['hp'][0],1);self.assertGreater(copied[self.actor]['career_control_until'],self.e.clock())
  self.assertFalse(self.e.state['status']['career_controls'][str(self.actor)]['native_animation_verified'])
 def test_complete_multiple_leaf_facts_keep_unclipped_original_hp(self):
  self.role(6)
  ctrl,p,c=self.prepare(3000);hits=copy.deepcopy(p['hits']);hits.append(copy.deepcopy(hits[0]))
  p=dict(p,hits=hits,incoming_damage=p['incoming_damage']*2);ctrl.attach_npc_quote(p)
  plan=self.pipeline(ctrl,p,c);self.assertEqual(plan.original_damage,6000)
  facts=ctrl._facts(c['powers'],6000,'leaves');self.assertEqual(facts['incoming_hit_count'],2)
  self.assertEqual(facts['powers'][0],(1000,1000));self.assertEqual(plan.hp_after,(0,1000))
 def test_live_power_change_rejected_before_store_and_missing_receipt_after(self):
  ctrl,p,c=self.prepare(10);plan=self.pipeline(ctrl,p,c)
  with self.assertRaises(ValueError):ctrl.install_after_store(plan.stages[0].transition)
  self.effect.powers[9]=(0,self.effect.powers[9][1])
  with self.assertRaises(ValueError):validate(plan,c['scope'],c['powers'])
 def test_second_install_and_mutated_effect_payload_are_rejected(self):
  ctrl,p,c=self.prepare(10);plan=self.pipeline(ctrl,p,c)
  self.store_then_install(ctrl,plan,c)
  with self.assertRaisesRegex(ValueError,'already installed'):ctrl.install_after_store(plan.stages[0].transition)
 def test_real_action_owner_loss_hp_full_pipeline_store_install(self):
  import native_career_action_owner as actions
  self.role(6);ctrl,p,c=self.prepare(100,action_owner=actions)
  plan=self.pipeline(ctrl,p,c);self.assertEqual(plan.hp_after,(900,1000))
  self.store_then_install(ctrl,plan,c);self.assertEqual(self.w.store.state.powers[0],(900,1000))
 def test_real_action_owner_only_custom_shield_cost_with_zero_hp_damage(self):
  import native_career_action_owner as actions
  self.role(5);ctrl,p,c=self.prepare(10,action_owner=actions)
  sh=BianfuShield(self.e.actor,clock=self.e.clock);sh.commit(sh.quote_open(c['scope'],1,self.e.profile,c['powers']),c['powers'])
  plan=self.pipeline(ctrl,p,c,sh);self.assertEqual(plan.damage_remaining,0);self.assertIn(9,plan.power_changes())
  self.store_then_install(ctrl,plan,c);self.assertEqual(self.w.store.state.powers[0],(1000,1000))
 def test_real_action_owner_zero_damage_state_receipt_installs_after_store(self):
  import native_career_action_owner as actions
  self.seed(12109001);before=copy.deepcopy(self.e.state)
  ctrl,p,c=self.prepare(100,action_owner=actions);plan=self.pipeline(ctrl,p,c)
  self.assertEqual(plan.damage_remaining,0);self.store_then_install(ctrl,plan,c)
  self.assertNotEqual(self.e.state,before);self.assertTrue(self.e.state['status'].get('career_action_receipts')is not None)
 def test_real_action_owner_counter_hp_quoted_same_store_and_installed(self):
  import native_career_action_owner as actions
  self.e.profile['_knack_deco_groups']=[12102101];self.e.profile['deco_ids']=expand_groups([12102101])
  self.w.rng=random.Random(3);self.seed(12101001)
  before=tuple(self.w.state['mobs'][self.actor]['hp']);ctrl,p,c=self.prepare(100,action_owner=actions)
  plan=self.pipeline(ctrl,p,c);t=plan.stages[0].transition
  self.assertTrue(t.effects.quotes,t.unexecuted_deferred)
  self.assertEqual(tuple(self.w.state['mobs'][self.actor]['hp']),before)
  self.store_then_install(ctrl,plan,c)
  self.assertLess(self.w.state['mobs'][self.actor]['hp'][0],before[0]);self.assertEqual(self.w.store.state.powers[0],(1000,1000))
 def test_first_incoming_aux_adopts_scope_without_losing_buff_or_serial(self):
  ctrl,p,c=self.prepare();plan=self.pipeline(ctrl,p,c)
  def aux():
   self.e.state=self.e.fresh_state(c['scope']);self.e.scope=c['scope'];self.e.serial+=1
   self.e.state['status']['same_store_aux']=True
  serial=self.e.serial;self.store_then_install(ctrl,plan,c,aux)
  self.assertTrue(self.e.state['status']['same_store_aux']);self.assertEqual(self.e.serial,serial+1)
 def test_actual_action_owner_failed_counter_store_leaves_world_rng_and_ledger(self):
  import native_career_action_owner as actions
  self.e.profile['_knack_deco_groups']=[12102101];self.e.profile['deco_ids']=expand_groups([12102101])
  self.w.rng=random.Random(3);self.seed(12101001)
  ctrl,p,c=self.prepare(100,action_owner=actions);plan=self.pipeline(ctrl,p,c)
  before=(copy.deepcopy(self.w.state),copy.deepcopy(self.e.state),self.w.rng.getstate());raw=self.w.store.path.read_bytes()
  self.assertEqual(plan.power_changes(),{})
  # Fully prevented HP damage leaves a no-op save; its real IO boundary is the current-save read.
  with patch('native_purchase_store._read_purchase_bytes',side_effect=OSError('read failed')) as read:
   with self.assertRaises(OSError):self.store_then_install(ctrl,plan,c)
  read.assert_called_once_with(self.w.store.path)
  self.assertEqual((self.w.state,self.e.state,self.w.rng.getstate()),before);self.assertEqual(self.w.store.path.read_bytes(),raw)
  self.assertFalse(getattr(self.e,'_career_incoming_receipts',{}))
  with patch('native_purchase_store.os.replace') as replace:self.store_then_install(ctrl,plan,c)
  replace.assert_not_called();self.assertEqual(self.w.store.path.read_bytes(),raw)
  self.assertLess(self.w.state['mobs'][self.actor]['hp'][0],before[0]['mobs'][self.actor]['hp'][0])
 def test_real_action_owner_unexecuted_damage_is_not_lost_under_wrong_field_name(self):
  import native_career_action_owner as actions
  self.role(13);self.effect.powers[10]=(0,4);self.seed(11160101)
  pos=self.w.state['mobs'][self.actor]['physical_position'];c=self.context()
  angle=math.atan2(pos[1]-c['position'][1],pos[0]-c['position'][0])
  ctrl,p,c=self.prepare(100,action_owner=actions,facing=angle)
  with self.assertRaises(inc.Deferred):self.pipeline(ctrl,p,c)

class IncomingGuaranteedBlockTests(CareerIncomingTests):
 # Subclass only for its fixture helpers; loader below limits this class to
 # the additional exact-math tests rather than rerunning the parent suite.
 def test_original_daosheng_pojun_receipt_binds_guaranteed_block_before_quote(self):
  from native_dungeon_damage import DamageRejected
  self.role(0);self.e.profile['_knack_deco_groups']=[18105300];self.e.profile['deco_ids']=expand_groups([18105300])
  self.seed(18105001,event='hit',hit=True,damage=10,target=self.actor,target_dingli_broken=False,
   drinking_triggered=True,killed=False,target_is_elite=False)
  ctrl,p,c=self.prepare(100);args=ctrl.quote_arguments();token=args['incoming_modifiers']
  self.assertEqual(token.block_chance_override,1);self.assertEqual(token.generation,ctrl.attacker.generation)
  self.assertEqual((token.attacker,token.defender,token.skill,token.scope,token.flow),
   (self.actor,self.e.actor,70001,c['scope'],5))
  defender=Combatant(self.e.actor,'player',1000,1000,level=130,position=c['position'],stats=CombatStats())
  defender=ctrl.pre_quote_stats(defender)
  attacker=Combatant(ctrl.attacker.actor,'npc',*ctrl.attacker.before['hp'],level=130,position=ctrl.attacker.physical)
  n=node(100);n['selection'].update(distanceMax=2**30,range=2**30)
  def rolls():
   values=iter((.1,.99));return lambda:next(values)
  guarded=quote_npc_attack(70001,attacker,defender,policy=POLICY,rng=rolls(),
   catalog_data=dict(nodes={'70001':n}),incoming=True,**args)
  self.assertTrue(guarded['hits'][0]['blocked'])
  normal=quote_npc_attack(70001,attacker,replace(defender,stats=replace(defender.stats,block_rate=1)),
   policy=POLICY,rng=lambda:.8,catalog_data=dict(nodes={'70001':n}),incoming=True)
  self.assertFalse(normal['hits'][0]['blocked'])
  with self.assertRaisesRegex(ValueError,'omitted bound guaranteed-block'):ctrl.attach_npc_quote(normal)
  with self.assertRaisesRegex(DamageRejected,'incoming_modifiers_require_complete_npc_quote'):
   quote_npc_attack(70001,attacker,defender,policy=POLICY,rng=lambda:.1,
    catalog_data=dict(nodes={'70001':n}),**args)


def load_tests(loader,tests,pattern):
 suite=unittest.TestSuite(loader.loadTestsFromTestCase(CareerIncomingTests))
 suite.addTest(IncomingGuaranteedBlockTests('test_original_daosheng_pojun_receipt_binds_guaranteed_block_before_quote'))
 return suite

if __name__=='__main__':unittest.main(verbosity=2)
