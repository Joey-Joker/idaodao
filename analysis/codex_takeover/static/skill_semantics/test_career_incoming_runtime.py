"""Actual private NPC attack entry; real EntrySkills and temporary Store only."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import audit_normal_skill_routes as fixture
from career_profiles import load_profiles
from native_career_mechanic_dispatch import Builder
from native_entry_runtime import _snapshot
import native_career_incoming as incoming

class IncomingRuntimeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(130)
 def case(self,career=6,enabled=True,groups=()):
  p=copy.deepcopy(self.profiles[career])
  if enabled:p['_description_semantics_enabled']=True
  if groups:
   from native_knack_effects import expand_groups
   p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(groups)
  x=fixture.RouteCase(p);self.addCleanup(x.close)
  x.f.mall._restore=lambda:x.effect.powers.update(x.store.state.powers)
  x.r.rng.seed(1);return x
 def seed(self,x,root,*,event='cast',**facts):
  e=x.skills.entry_skills;c=_snapshot(x.r,dict(spell=0,flow=0,target=0,observe_only=True))
  c.update(root=root,phase=root,flow=600,generation=1,ordinal=1,event_id='isolated-original-cast',now=e.clock(),accepted=True,battle=False)
  c.update(facts);state=e.fresh_state(c['scope']);b=Builder(e.profile,state,c);b.add(event);plan=b.finish()
  e.state=plan.apply_to_state(state);e.scope=c['scope'];x.effect.powers.update(plan.power_changes());return plan
 def attack(self,x):return x.r._attack(x.f.terrain.point)
 def test_default_gate_off_never_binds_new_incoming(self):
  x=self.case(enabled=False)
  with patch('native_career_incoming.bind',side_effect=AssertionError('gate off')):packets=self.attack(x)
  self.assertTrue(packets);self.assertFalse(getattr(x.skills.entry_skills,'_career_incoming_receipts',{}))
 def test_fourteen_enabled_clean_profiles_use_real_attack_owner_single_store(self):
  for career in range(14):
   with self.subTest(career=career):
    x=self.case(career);before=x.store.state.powers[0]
    with patch.object(x.store,'_commit',wraps=x.store._commit)as save:packets=self.attack(x)
    self.assertTrue(packets);self.assertEqual(save.call_count,1)
    receipts=getattr(x.skills.entry_skills,'_career_incoming_receipts',{})
    self.assertEqual(len(receipts),1);self.assertTrue(next(iter(receipts.values()))['installed'])
    self.assertEqual(x.effect.powers[0],x.store.state.powers[0]);self.assertLessEqual(x.store.state.powers[0][0],before[0])
    self.assertEqual(x.r.flow,1)
 def test_disk_failure_preserves_hp_ledger_receipts_rng_flow_then_retry(self):
  x=self.case();e=x.skills.entry_skills;raw=x.store.path.read_bytes()
  old=(copy.deepcopy(e.state),copy.deepcopy(x.effect.powers),x.r.rng.getstate(),x.r.flow)
  with patch('native_purchase_store.os.replace',side_effect=OSError('incoming disk unavailable')):
   with self.assertRaisesRegex(OSError,'incoming disk unavailable'):self.attack(x)
  self.assertEqual(x.store.path.read_bytes(),raw)
  self.assertEqual((e.state,x.effect.powers,x.r.rng.getstate(),x.r.flow),old)
  self.assertFalse(getattr(e,'_career_incoming_receipts',{}));self.assertTrue(self.attack(x))
 def test_movement_during_boss_quote_retries_without_dropping_connection(self):
  import native_career_action_owner as actions
  x=self.case(5);before=x.store.state;raw=x.store.path.read_bytes();rng=x.r.rng.getstate()
  validate=actions.validate
  def move_before_validation(*args,**kwargs):
   px,py,pz,layer=x.f.terrain.point
   x.f.terrain.point=(px+5,py,pz,layer)
   return validate(*args,**kwargs)
  with patch.object(actions,'validate',side_effect=move_before_validation):
   self.assertEqual(self.attack(x),[])
  self.assertIs(x.store.state,before);self.assertEqual(x.store.path.read_bytes(),raw)
  self.assertEqual((x.r.flow,x.r.rng.getstate()),(0,rng))
  self.assertTrue(any(event=='dungeon_npc_attack_resampled' for event,_ in x.events))
  self.assertTrue(self.attack(x));self.assertEqual(x.r.flow,1)
 def test_unowned_counter_status_rejected_before_store_with_no_false_hit(self):
  x=self.case(13);x.effect.powers[10]=(0,4);self.seed(x,11160101)
  # A pure Builder status is not an actual paid guard. Even a supplied front
  # angle cannot authorize it through the real counter source owner.
  original=incoming.bind
  def front(owner,entry,context,**kw):
   return original(owner,entry,context,**kw,defender_facing=3.141592653589793,facing_origin='actual_current_owned_pose')
  raw=x.store.path.read_bytes();old=copy.deepcopy(x.skills.entry_skills.state);rng=x.r.rng.getstate()
  with patch('native_career_incoming.bind',side_effect=front):
   with self.assertRaisesRegex(ValueError,'Actual original Wanxiang guard source'):self.attack(x)
  self.assertEqual(x.store.path.read_bytes(),raw)
  self.assertEqual(x.skills.entry_skills.state,old);self.assertEqual(x.r.rng.getstate(),rng);self.assertEqual(x.r.flow,0)
 def test_actual_tianxiang_immunity_installs_after_store_and_not_dingli_immunity(self):
  x=self.case(7);self.seed(x,12109001);hp=x.store.state.powers[0]
  captured=[]
  import native_dungeon_runtime as runtime
  original=runtime.quote_npc_attack
  def capture(*args,**kw):
   p=original(*args,**kw);captured.append(p);return p
  with patch('native_dungeon_runtime.quote_npc_attack',side_effect=capture):packets=self.attack(x)
  self.assertTrue(packets);self.assertEqual(x.store.state.powers[0],hp)
  self.assertEqual(x.effect.powers[3],captured[-1]['new_dingli'])
  self.assertEqual([v['damage']for e,v in x.events if e=='dungeon_npc_hit'],[0])
 def test_real_bianfu_open_then_enabled_boss_attack_same_store(self):
  from native_wudu_bianfu import WUQU
  x=self.case(5,groups=[WUQU]);x.effect.powers[9]=(10,1000)
  from native_wudu_bianfu import ENTRY
  x.route(ENTRY,501);e=x.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result);before=e.bianfu_controller.state
  # After the genuine short retreat immunity expires, the fifteen-second
  # shield owns the hit. An immediate hit correctly consumes no shield gas.
  x.clock.advance(1)
  hp=x.store.state.powers[0];resource=x.effect.powers[9];x.r.rng.seed(1)
  with patch.object(x.store,'_commit',wraps=x.store._commit)as save:packets=self.attack(x)
  self.assertTrue(packets);self.assertEqual(save.call_count,1)
  self.assertLess(x.effect.powers[9][0],resource[0]);self.assertLessEqual(x.store.state.powers[0][0],hp[0])
  self.assertNotEqual(e.bianfu_controller.state,before)
  self.assertTrue(e.controlled(x.r.boss['actor']))
  self.assertGreaterEqual(x.r.boss['next_attack'],x.r.boss['bianfu_control_until'])

 def test_wudu_ghost_actual_incoming_blocks_then_lands_and_breaks_stealth(self):
  for elapsed,protected in((0.,True),(1.499,True),(1.5,False),(1.51,False)):
   with self.subTest(elapsed=elapsed):
    x=self.case(5);e=x.skills.entry_skills
    x.route(17111001,620+int(elapsed*100))
    self.assertTrue(x.skills.wudu_advanced.last_result['accepted'])
    stealth=e.state['career_semantics']['5']['statuses']['stealth']
    self.assertEqual(stealth['ghost_until'],e.clock()+1.5)
    stealth_marker=x.skills.wudu_advanced._buffs[171110]
    if elapsed:x.clock.advance(elapsed)
    hp=x.store.state.powers[0];dingli=x.effect.powers[3]
    npc_quotes=[];incoming_quotes=[]
    import native_dungeon_runtime as runtime
    import native_combat_effect_pipeline as pipeline
    original_npc_quote=runtime.quote_npc_attack
    original_incoming_quote=pipeline.quote
    original_control_prepare=x.r.document_control.prepare
    def capture_npc_quote(*args,**kwargs):
     plan=original_npc_quote(*args,**kwargs);npc_quotes.append(plan);return plan
    def capture_incoming(*args,**kwargs):
     plan=original_incoming_quote(*args,**kwargs);incoming_quotes.append(plan);return plan
    with patch.object(runtime,'quote_npc_attack',side_effect=capture_npc_quote),\
         patch.object(pipeline,'quote',side_effect=capture_incoming),\
         patch.object(x.r.document_control,'prepare',wraps=original_control_prepare)as control_consumer,\
         patch.object(x.store,'_commit',wraps=x.store._commit)as save:
     packets=self.attack(x)
    self.assertTrue(packets)
    self.assertEqual(save.call_count,1)
    self.assertTrue(npc_quotes)
    self.assertTrue(any(hit['hit']for quote in npc_quotes for hit in quote['hits']))
    self.assertTrue(incoming_quotes)
    incoming_plan=incoming_quotes[-1]
    stages=[stage for stage in incoming_plan.stages if type(stage.controller)is incoming.Controller]
    self.assertEqual(len(stages),1)
    self.assertTrue(control_consumer.called)
    consumed=control_consumer.call_args.args[2]
    self.assertIsInstance(consumed,pipeline.Incoming)
    consumed_stages=[stage for stage in consumed.stages if type(stage.controller)is incoming.Controller]
    self.assertEqual(len(consumed_stages),1)
    self.assertEqual(consumed_stages[0].transition.modifiers,stages[0].transition.modifiers)
    self.assertEqual(consumed.damage_remaining,incoming_plan.damage_remaining)
    modifiers=stages[0].transition.modifiers
    if protected:
     self.assertTrue(modifiers['immune_control'])
     self.assertEqual(incoming_plan.damage_remaining,0)
     self.assertEqual(x.store.state.powers[0],hp)
     self.assertEqual(x.effect.powers[3],dingli)
     effective=control_consumer.call_args.args[1]
     self.assertEqual(effective['dingli_damage'],0)
     self.assertFalse(effective['dingli_broken'])
     self.assertTrue(all(hit['dingli_damage']==0 for hit in effective['hits']))
     self.assertIn('stealth',e.state['career_semantics']['5']['statuses'])
    else:
     self.assertFalse(modifiers.get('immune_control'))
     self.assertGreater(incoming_plan.damage_remaining,0)
     self.assertLess(x.store.state.powers[0][0],hp[0])
     self.assertLess(x.effect.powers[3][0],dingli[0])
     self.assertNotIn('stealth',e.state['career_semantics']['5']['statuses'])
     from native_buff_protocol import build_buff_remove
     self.assertIn(build_buff_remove(x.skills.wudu_advanced.actor,171110,stealth_marker[0]),
      x.skills.poll_replies())
     self.assertNotIn(171110,x.skills.wudu_advanced._buffs)

 def test_wudu_ghost_failed_incoming_keeps_dingli_stealth_and_marker_then_retries(self):
  for elapsed in(.5,1.5):
   with self.subTest(elapsed=elapsed):
    x=self.case(5);e=x.skills.entry_skills
    x.route(17111001,680);self.assertTrue(x.skills.wudu_advanced.last_result['accepted'])
    marker=x.skills.wudu_advanced._buffs[171110];x.clock.advance(elapsed);x.r.rng.seed(1)
    before=copy.deepcopy((e.state,x.store.state,x.effect.powers,x.skills.wudu_advanced._buffs,
      x.r.rng.getstate(),x.r.flow));raw=x.store.path.read_bytes()
    with patch.object(x.store,'_commit',side_effect=OSError('ghost incoming Store')):
     with self.assertRaisesRegex(OSError,'ghost incoming Store'):self.attack(x)
    self.assertEqual((e.state,x.store.state,x.effect.powers,x.skills.wudu_advanced._buffs,
      x.r.rng.getstate(),x.r.flow),before)
    self.assertEqual(x.store.path.read_bytes(),raw)
    self.assertTrue(self.attack(x))
    if elapsed<1.5:
     self.assertEqual(x.effect.powers[3],before[2][3])
     self.assertIn('stealth',e.state['career_semantics']['5']['statuses'])
     self.assertEqual(x.skills.wudu_advanced._buffs[171110],marker)
    else:
     self.assertLess(x.effect.powers[3][0],before[2][3][0])
     self.assertNotIn('stealth',e.state['career_semantics']['5']['statuses'])
     x.skills.poll_replies();self.assertNotIn(171110,x.skills.wudu_advanced._buffs)

 def test_all65_provider_receives_actual_typed_guaranteed_block(self):
  import native_all_dungeon_attacks as attacks
  x=self.case(0,groups=[18105300]);self.seed(x,18105001,event='hit',
   hit=True,damage=10,target=x.r.boss['actor'],target_dingli_broken=False,
   drinking_triggered=True,killed=False,target_is_elite=False)
  x.r.attack_provider=attacks
  choices=x.r._phase_attack_choices();row=choices[0];distance=(row['minimum_range']+row['maximum_range'])/2
  p=x.r.boss['physical'];x.f.terrain.point=(p[0]+distance,p[1],p[2],p[3])
  with patch.object(attacks,'quote_npc_attack',wraps=attacks.quote_npc_attack)as quote:
   self.assertTrue(self.attack(x))
  token=quote.call_args.kwargs['incoming_modifiers']
  self.assertEqual(token.block_chance_override,1);self.assertEqual(token.flow,1)
  self.assertEqual(token.scope[0],x.r.mall.actor)
  self.assertTrue(getattr(x.skills.entry_skills,'_career_incoming_receipts',{}))
 def test_private_lethal_counter_uses_existing_journal_and_one_store(self):
  import dungeon_journal
  x=self.case(7,groups=[12102101]);self.seed(x,12101001)
  x.r.reward_provider=lambda *args:[dict(template=150246,count=4,bound=True)]
  before=copy.deepcopy(x.store.state);actor=x.r.boss['actor']
  before.travel['instance']['hp'][str(actor)]=[1,x.r.boss['hp'][1]];x.store._commit(before)
  x.r.boss['hp']=(1,x.r.boss['hp'][1]);x.r.rng.seed(1)
  with patch.object(x.store,'_commit',wraps=x.store._commit)as save:packets=self.attack(x)
  self.assertEqual(save.call_count,1);self.assertEqual(x.r.boss['hp'][0],0)
  self.assertIn(actor,x.r.context['dead']);self.assertEqual(x.r.context['hp'][str(actor)][0],0)
  journal=dungeon_journal.journal(x.store.state)['runs'][str(x.r.instance)]
  self.assertEqual(len(journal['dead']),1);self.assertEqual(x.r.next_stage,x.clock()+3)
  pending=dungeon_journal.journal(x.store.state)['pending']
  self.assertEqual(len(pending),1);self.assertEqual(next(iter(pending.values()))['items'][0]['count'],4)
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x533 for p in packets))
 def test_private_counter_death_failure_does_not_grant_reward_or_advance_rng(self):
  x=self.case(7,groups=[12102101]);self.seed(x,12101001)
  state=copy.deepcopy(x.store.state);actor=x.r.boss['actor']
  state.travel['instance']['hp'][str(actor)]=[1,x.r.boss['hp'][1]];x.store._commit(state)
  x.r.boss['hp']=(1,x.r.boss['hp'][1]);x.r.rng.seed(1)
  raw=x.store.path.read_bytes();old=(copy.deepcopy(x.r.boss),copy.deepcopy(x.skills.entry_skills.state),x.r.rng.getstate(),x.r.flow)
  with patch('native_purchase_store.os.replace',side_effect=OSError('private counter disk unavailable')):
   with self.assertRaisesRegex(OSError,'private counter disk unavailable'):self.attack(x)
  self.assertEqual(x.store.path.read_bytes(),raw)
  self.assertEqual((x.r.boss,x.skills.entry_skills.state,x.r.rng.getstate(),x.r.flow),old)
  self.assertFalse(x.r.context['dead']);self.assertTrue(self.attack(x));self.assertIn(actor,x.r.context['dead'])

if __name__=='__main__':unittest.main(verbosity=2)
