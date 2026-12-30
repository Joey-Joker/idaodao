"""Actual finite C2S/manual Source/fourth DEFAULT quote,temporary Store."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_original_manual_groups as fixture
import native_changsheng_five_source as manual
import native_yihua_wuyun_charge as charge
import native_career_phase_bridge as phase_bridge
from native_entry_runtime import _snapshot

class WuyunChargeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ManualGroupsTests.setUpClass()
 def ready(self):
  h=fixture.ManualGroupsTests();self.addCleanup(h.doCleanups);f,e=h.ready(9,charge.ROOT);f.c.session_nonce='actual-wuyun-proxy-session'
  return h,f,e
 def three(self):
  h,f,e=self.ready();timing=[]
  for index in range(3):
   at=f.clock();f.route(charge.ROOT,5100+index);self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[charge.STAGES[index]])
   h.settle(f,e);current=manual._rows(e)[charge.ROOT]
   timing.append(dict(index=index,accepted_at=at,eligible_at=current.eligible_at,after_default_store=f.clock(),until=current.until,hold=current.eligible_at-at))
  previous=manual.source_for_next_input(e,charge.ROOT,dict(scope=e.scope),previous_index=2)
  self.assertIsNotNone(previous);self.assertEqual(previous.stage,charge.THIRD)
  self.assertEqual([v['resolved']for v in h.hits(f,charge.ROOT)],[20001301,20001401])
  return h,f,e,previous,timing
 def issue_fourth(self,h,f,e,*,extra=0,flow=5103,settle=True):
  f.clock.advance(extra);f.route(charge.ROOT,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
  p=e.pending['plan'];self.assertEqual([s['skill']for s in p['stages']],[charge.FOURTH]);marker=p['stages'][0]['row'][charge.MARKER]
  if settle:h.settle(f,e)
  return marker
 def snapshot(self,f,e):return copy.deepcopy((f.store.state,e.state,e.scope,e.serial,e.generation,f.r.boss,f.r.rng.getstate(),f.r.cooldowns,f.effect.powers,manual._rows(e)))
 def observe_fourth(self,h,f,e,*,extra=0,settle=True):
  hits=[];original=phase_bridge.quote_player
  def observe(p,*a,**kw):
   result=original(p,*a,**kw)
   if p.issued['skill']==charge.FOURTH:hits.append((copy.deepcopy(result),copy.deepcopy(p.facts)))
   return result
  with patch.object(phase_bridge,'quote_player',side_effect=observe):marker=self.issue_fourth(h,f,e,extra=extra,settle=settle)
  return marker,hits
 def observe_fifth(self,h,f,e,*,settle=True,miss=False):
  hits=[];original=phase_bridge.quote_player
  def observe(p,*a,**kw):
   if miss and p.issued['skill']==charge.STAGES[-1]:
    from dataclasses import replace
    owner,skill,caster,target,*rest=a
    caster=replace(caster,level=1,stats=replace(caster.stats,hit_rate=0))
    a=(owner,skill,caster,target,*rest)
   result=original(p,*a,**kw)
   if p.issued['skill']==charge.STAGES[-1]:hits.append((copy.deepcopy(result),copy.deepcopy(p.facts)))
   return result
  with patch.object(phase_bridge,'quote_player',side_effect=observe):
   f.route(charge.ROOT,5104);self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[charge.STAGES[-1]])
   if settle:h.settle(f,e)
  return hits
 def test_source11_literals_and_authorized_local_envelope_are_not_native_mul(self):
  self.assertTrue(charge.source());rows=[charge.tier_quote(n*3000/11+.001)for n in range(11)]
  self.assertEqual([r['tier']for r in rows],list(range(1,12)));self.assertEqual(tuple(r['original_literal']for r in rows),charge.LITERALS)
  self.assertEqual(rows[6]['raw_value'],.4);self.assertEqual(rows[6]['effective_value'],.45)
  self.assertTrue(all(a['damage_factor']<=b['damage_factor']for a,b in zip(rows,rows[1:])))
  for bad in(True,-1,float('nan'),float('inf')):
   with self.assertRaises(ValueError):charge.tier_quote(bad)
 def test_actual_three_inputs_hold_then_fourth_original_target_quote_and_fifth_no_charge(self):
  h,f,e,prev,timing=self.three();before_cd=copy.deepcopy(f.r.cooldowns);before_mp=f.effect.powers[1];hp=f.r.boss['hp'][0]
  marker=self.issue_fourth(h,f,e);self.assertGreater(f.r.boss['hp'][0],0);self.assertLess(f.r.boss['hp'][0],hp)
  self.assertEqual(marker['tier'],3);self.assertAlmostEqual(marker['elapsed_ms'],800,delta=1)
  self.assertEqual(marker['damage_factor'],1.3);self.assertEqual(f.effect.powers[1],before_mp);self.assertEqual(f.r.cooldowns,before_cd)
  self.assertTrue(all(abs(t['hold']-.8)<.000001 for t in timing))
  buffs=(e.state or{}).get('buffs',{}).get(str(e.actor),{});self.assertNotIn(str(charge.BUFF),buffs)
  source=manual._rows(e)[charge.ROOT];self.assertEqual(source.index,3);self.assertEqual(len(charge._service(e)['active']),1)
  f.route(charge.ROOT,5104);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertNotIn(charge.MARKER,e.pending['plan']['stages'][0]['row']);h.settle(f,e)
  self.assertEqual([v['resolved']for v in h.hits(f,charge.ROOT)],[20001301,20001401,20001501,20001601])
  self.assertEqual(f.r.cooldowns,before_cd)
 def test_wuyun_suppression_is_only_installed_by_the_actual_damaging_fifth_phase(self):
  h,f,e,previous,timing=self.three();self.issue_fourth(h,f,e)
  hits=self.observe_fifth(h,f,e);self.assertEqual(len(hits),1)
  plan,facts=hits[0];actor=f.r.boss['actor'];control=e.state['status']['career_controls'][str(actor)]
  self.assertGreater(plan['damage'],0);self.assertEqual(facts['phase'],charge.STAGES[-1]);self.assertIs(facts['last_phase'],True)
  self.assertEqual(control['control'],'suppression');self.assertEqual(control['source'],charge.ROOT)
  self.assertAlmostEqual(control['until']-facts['now'],1.0)
  self.assertEqual(f.r.boss['career_control_until'],control['until'])
 def test_wuyun_fifth_miss_and_registered_control_immunity_do_not_suppress(self):
  for immune in(False,True):
   with self.subTest(immune=immune):
    h,f,e,previous,timing=self.three();self.issue_fourth(h,f,e)
    if immune:f.r.boss['control_immune']=True
    else:f.r.rng.seed(0)
    hits=self.observe_fifth(h,f,e,miss=not immune);self.assertTrue(hits)
    if not immune:
     self.assertTrue(all(not plan['hits'][0]['hit']and plan['damage']==0 for plan,facts in hits),hits)
    self.assertNotIn(str(f.r.boss['actor']),e.state['status'].get('career_controls',{}))
    self.assertEqual(f.r.boss.get('career_control_until',0),0)
 def test_wuyun_control_store_failure_does_not_install_and_same_phase_retry_installs_once(self):
  h,f,e,previous,timing=self.three();self.issue_fourth(h,f,e)
  f.route(charge.ROOT,5104);packets=f.skills.poll_replies()
  raw=next(p for p in packets if e.authorize(p)and e.authorize(p)['skill']==charge.STAGES[-1])
  before=self.snapshot(f,e);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual Wuyun fifth DEFAULT Store IO')):f.r.accepted(packets)
  self.assertEqual(self.snapshot(f,e),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertNotIn(str(f.r.boss['actor']),e.state['status'].get('career_controls',{}));self.assertIsNot(e.authorize(raw).get('done'),True)
  f.clock.now=e.pending['next_at']+.00001;retry_packets=f.skills.poll_replies()
  self.assertEqual([e.authorize(packet)['skill']for packet in retry_packets],[charge.STAGES[-1]])
  f.r.accepted(retry_packets)
  after=self.snapshot(f,e);control=e.state['status']['career_controls'][str(f.r.boss['actor'])]
  f.r.accepted([raw]);self.assertEqual(self.snapshot(f,e),after)
  self.assertEqual(control['control'],'suppression');self.assertEqual(control['source'],charge.ROOT)
 def test_real_earliest_and_long_input_intervals_freeze_reachable_tiers_and_only_one_multiplier(self):
  observed=[]
  for elapsed in(.80002,1.5,1.8,2.999):
   h,f,e,previous,timing=self.three();f.clock.now=previous.cast.mechanic_context['now']+elapsed;f.r.rng.seed(19)
   marker,hits=self.observe_fourth(h,f,e);self.assertEqual(len(hits),1)
   plan,facts=hits[0];expected=charge.tier_quote(elapsed*1000)
   self.assertEqual(marker['tier'],expected['tier']);self.assertEqual(marker['damage_factor'],expected['damage_factor'])
   self.assertAlmostEqual(marker['elapsed_ms'],elapsed*1000,delta=.01)
   self.assertEqual(facts['sequence_damage_multiplier'],marker['damage_factor']);self.assertGreater(plan['damage'],0)
   self.assertFalse(any(str(charge.BUFF)in buffs for buffs in e.state.get('buffs',{}).values()))
   observed.append((marker,plan))
  # Same original RNG and coefficients;longer accepted input intervals grow
  # this LOCAL factor without adding a second hit/rolling a second time.
  self.assertEqual([p['hits'][0]['rolls']for m,p in observed],[observed[0][1]['hits'][0]['rolls']]*4)
  self.assertTrue(all(a[1]['damage']<=b[1]['damage']for a,b in zip(observed,observed[1:])))
  self.assertEqual(observed[0][0]['tier'],3);self.assertEqual(observed[-1][0]['tier'],11)
 def test_failed_fourth_cast_store_freezes_original_input_elapsed_for_same_request_retry(self):
  h,f,e,previous,timing=self.three();before=self.snapshot(f,e);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual fourth accepted Cast IO')):f.route(charge.ROOT,5103)
  self.assertFalse(e.last_result['accepted'],e.last_result);self.assertEqual(self.snapshot(f,e),before);self.assertEqual(f.store.path.read_bytes(),disk)
  service=charge._service(e);self.assertEqual(len(service['pending']),1);frozen=next(iter(service['pending'].values()));self.assertFalse(service['active'])
  f.clock.advance(.5);marker=self.issue_fourth(h,f,e)
  self.assertEqual(marker['key'],frozen.key);self.assertEqual(marker['elapsed_ms'],frozen.elapsed_ms);self.assertEqual(marker['damage_factor'],frozen.factor)
 def test_failed_fourth_default_then_late_requote_preserves_factor_after_third_cursor_expiry(self):
  h,f,e,previous,timing=self.three();marker=self.issue_fourth(h,f,e,settle=False)
  source=manual._rows(e)[charge.ROOT];self.assertEqual(source.index,3)
  packets=f.skills.poll_replies();raw=next(p for p in packets if e.authorize(p)and e.authorize(p)['skill']==charge.FOURTH)
  before=self.snapshot(f,e)
  with patch.object(f.store,'_commit',side_effect=OSError('actual fourth DEFAULT Store IO')):f.r.accepted(packets)
  self.assertEqual(self.snapshot(f,e),before);self.assertIsNot(e.authorize(raw).get('done'),True)
  f.clock.now=previous.until+.1;self.assertGreater(f.clock(),previous.until)
  self.assertIsNotNone(e.authorize(raw));f.r.accepted([raw]);self.assertTrue(e.authorize(raw)['done'])
  after=self.snapshot(f,e);f.r.accepted([raw]);self.assertEqual(self.snapshot(f,e),after)
  active=charge._service(e)['active'][marker['key']];self.assertEqual(active.charge.elapsed_ms,marker['elapsed_ms']);self.assertEqual(active.charge.factor,marker['damage_factor'])
 def test_phase_context_idempotent_keeps_other_source_factor_and_rejects_forged_marker_nonce(self):
  h,f,e,previous,timing=self.three();marker=self.issue_fourth(h,f,e,settle=False)
  raw=next(p for p in f.skills.poll_replies()if e.authorize(p)and e.authorize(p)['skill']==charge.FOURTH);phase=e.authorize(raw)
  from native_career_sequence import resolve_phase_row
  ctx=_snapshot(f.r,dict(spell=charge.ROOT,flow=5103,target=f.r.boss['actor']));row=resolve_phase_row(e,phase,ctx)
  ctx['sequence_damage_multiplier']=1.25;out=charge.phase_context(e,phase,row,ctx)
  self.assertEqual(out['sequence_damage_multiplier'],1.25*marker['damage_factor']);self.assertEqual(charge.phase_context(e,phase,row,out),out)
  forged=copy.deepcopy(row);forged[charge.MARKER]['damage_factor']=999
  with self.assertRaises(ValueError):charge.phase_context(e,phase,forged,ctx)
  phase['valid']=False
  with self.assertRaises(ValueError):charge.phase_context(e,phase,row,ctx)
  phase['valid']=True;clock=f.clock.now;f.clock.now=phase['expires']+.01
  with self.assertRaises(ValueError):charge.phase_context(e,phase,row,ctx)
  f.clock.now=clock
  f.c.session_nonce='new-session'
  with self.assertRaises(ValueError):charge.phase_context(e,phase,row,ctx)
 def public_three(self):
  from static.skill_semantics import test_yihua_dayin_owner as public_fixture
  public_fixture.DayinProductionTests.setUpClass();h=public_fixture.DayinProductionTests();self.addCleanup(h.doCleanups)
  f,r,e,b,tx,rx,ctx,targets=h.start(public=True)
  for index in range(3):
   self.public_issue(f,e,targets[0],5200+index);self.public_settle(f,e)
  previous=manual.source_for_next_input(e,charge.ROOT,dict(scope=e.scope),previous_index=2);self.assertIsNotNone(previous)
  return f,e,targets,previous
 def public_issue(self,f,e,target,flow):
  from static.dungeons.test_dungeon_runtime import request
  raw=request(charge.ROOT,flow,target,actor=e.actor);pre=f.r.preflight(0x172,raw)
  out=pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow);return out
 def public_settle(self,f,e):
  for _ in range(25):
   if not e.pending:break
   f.clock.now+=max(0,e.pending['next_at']-f.clock())+.00001;f.r.accepted(f.skills.poll_replies())
  c=manual._rows(e)[charge.ROOT]
  if f.clock()<c.eligible_at:f.clock.now=c.eligible_at+.00001;f.r.accepted(f.skills.poll_replies())
 def test_wuyun_public_fifth_suppression_reaches_the_actual_world_target(self):
  f,e,targets,previous=self.public_three();target=targets[0]
  self.public_issue(f,e,target,5203);self.public_settle(f,e)
  self.assertNotIn(str(target),e.state['status'].get('career_controls',{}))
  self.public_issue(f,e,target,5204);self.public_settle(f,e)
  control=e.state['status']['career_controls'][str(target)];node=f.r.state['mobs'][target]
  self.assertEqual(control['control'],'suppression');self.assertEqual(control['source'],charge.ROOT)
  self.assertEqual(control['generation'],node['generation']);self.assertEqual(node['career_control_until'],control['until'])
  self.assertTrue(e.controlled(target));self.assertFalse(any('exception'in kind for kind,data in f.events))
 def test_fourth_may_change_target_and_real_public_generation_death_respawn_cannot_reuse_charge(self):
  f,e,targets,previous=self.public_three();other=targets[1];untouched=f.r.state['mobs'][targets[0]]['hp']
  node=f.r.state['mobs'][other];node['hp']=(1,node['hp'][1]);f.r.entries[node['point_id']]['hp']=node['hp']
  self.public_issue(f,e,other,5203);marker=e.pending['plan']['stages'][0]['row'][charge.MARKER]
  active=charge._service(e)['active'][marker['key']];self.assertEqual(active.charge.target,other);self.assertNotEqual(active.charge.target,previous.cast.mechanic_context['target'])
  packets=f.skills.poll_replies();raw=next(p for p in packets if e.authorize(p)and e.authorize(p)['skill']==charge.FOURTH);phase=e.authorize(raw)
  from native_career_sequence import resolve_phase_row
  from native_entry_world import snapshot
  ctx=snapshot(f.r,dict(spell=charge.ROOT,flow=5203,target=other));row=resolve_phase_row(e,phase,ctx)
  # Isolated lifetime corruption must fail even before a native duplicate
  # receipt could reject it;never trust only the numerical actor ID.
  node['generation']+=1
  with self.assertRaises(ValueError):charge.phase_context(e,phase,row,ctx)
  node['generation']-=1
  f.r.accepted(packets);self.assertEqual(f.r.state['mobs'][other]['hp'][0],0);self.assertEqual(f.r.state['mobs'][targets[0]]['hp'],untouched)
  point=f.r.state['mobs'][other]['point_id'];oldgen=f.r.entries[point]['generation'];due=f.r.entries[point]['respawn_at']
  f.clock.now=due+.01;f.r.poll_replies();self.assertGreater(f.r.entries[point]['generation'],oldgen)
  self.assertNotEqual(f.r.entries[point]['actor'],other);self.assertIsNone(e.authorize(raw))
  with self.assertRaises(ValueError):charge.phase_context(e,phase,row,ctx)
 def test_no_charge_from_old_window_or_wrong_source_object(self):
  h,f,e,previous,timing=self.three();ctx=_snapshot(f.r,dict(spell=charge.ROOT,flow=5103,target=f.r.boss['actor']))
  from native_career_sequence import base_plan
  import native_career_manual_groups as groups
  # This actual three-input cursor may prepare a fourth only with its real
  # typed Source;untrusted dictionaries cannot stand in for its receipt.
  ctx.update(root=charge.ROOT,flow=5103,generation=e.generation+1)
  f.r.preflight(0x172,__import__('static.dungeons.test_dungeon_runtime',fromlist=['request']).request(charge.ROOT,5103,f.r.boss['actor']))
  ctx=groups.cast_facts(e,ctx);plan=groups.adapt(e,base_plan(e,charge.ROOT,5103,0.,ctx),ctx)
  with self.assertRaises(ValueError):charge.project_plan(e,plan,ctx,previous_source={'stage':charge.THIRD})
  f.clock.now=previous.until+.01;self.assertIsNone(manual.source_for_next_input(e,charge.ROOT,ctx,previous_index=2))

if __name__=='__main__':unittest.main(verbosity=2)
