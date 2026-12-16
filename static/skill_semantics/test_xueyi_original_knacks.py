"""Original three Huanxue forms through real Entry/private Store; no client."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_sister_production as sister
from native_knack_effects import expand_groups
import native_career_phase_bridge as phase
import native_career_target_conditions as conditions
import native_xueyi_original_knacks as original


class OriginalHuanxueTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):sister.ProductionTests.setUpClass()
 def ready(self,group=None):
  h=sister.ProductionTests();self.addCleanup(h.doCleanups);h.profiles=copy.deepcopy(h.profiles)
  p=h.profiles[11];p['_knack_deco_groups']=[]if group is None else[group];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
  f,e,service,tx,rx=h.ready();f.r.cooldowns[original.WEIMAN]=f.clock()+100
  return f,e
 def run_hit(self,f,e,*,fail=False):
  seen=[];old=phase.resolved_hit
  def observe(p,hit,**kw):
   if hit:seen.append(copy.deepcopy(hit))
   return old(p,hit,**kw)
  with patch.object(phase,'resolved_hit',side_effect=observe):
   f.route(original.ROOT,2801);self.assertTrue(e.last_result['accepted'],e.last_result)
   for _ in range(220):
    raw=f.skills.poll_replies()
    if raw:
     before=copy.deepcopy((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()))
     disk=f.store.path.read_bytes()
     if fail:
      with patch.object(f.store,'_commit',side_effect=OSError('Huanxue original actual IO')):f.r.accepted(raw)
     else:f.r.accepted(raw)
     if seen:return seen[-1],raw,before,disk
    f.clock.advance(.02)
  self.fail('No actual Huanxue positive quote: '+str(f.events[-8:]))
 def test_qisha_true_quote_original_fifty_percent_no_double_dingli_and_reset(self):
  values=[]
  for group in(None,11241007):
   f,e=self.ready(group);q,raw,_,_=self.run_hit(f,e)
   values.append((q['damage'],q['expected_dingli'][0]-q['new_dingli'][0]))
   self.assertEqual(f.r.cooldowns[original.WEIMAN],100 if group else 200)
   old=copy.deepcopy((f.r.boss,e.state,f.r.cooldowns,f.r.rng.getstate()));f.r.accepted(raw)
   self.assertEqual((f.r.boss,e.state,f.r.cooldowns,f.r.rng.getstate()),old)
  self.assertEqual(values[1][0],values[0][0]*1.5)
  # Original Dingli formula has a fixed term; no second1.5 multiplier.
  self.assertGreater(values[1][1],values[0][1]);self.assertLess(values[1][1],values[0][1]*1.6)
  self.assertEqual(original.LOCAL_EXTRA_DINGLI_MULTIPLIER,1)
 def test_wuqu_real_broken_target_condition_same_store_and_expiry(self):
  f,e=self.ready(11241008);f.r.boss['dingli']=(1,10000)
  q,raw,_,_=self.run_hit(f,e);actor=f.r.boss['actor']
  self.assertEqual(q['new_dingli'][0],0);self.assertTrue(conditions.restrictions(e,actor)['deny_qinggong'])
  rows=e.state['status'][conditions.KEY];self.assertEqual(len(rows),1)
  row=next(iter(rows.values()));self.assertEqual(row['source'],original.ROOT);self.assertEqual(row['until']-f.clock(),2)
  self.assertEqual(f.r.cooldowns[original.WEIMAN],200)
  f.clock.advance(2.01);self.assertFalse(conditions.restrictions(e,actor)['deny_qinggong'])
 def test_wuqu_not_broken_has_no_disorder(self):
  f,e=self.ready(11241008);q,*_=self.run_hit(f,e)
  self.assertGreater(q['new_dingli'][0],0);self.assertFalse(conditions.restrictions(e,f.r.boss['actor'])['deny_qinggong'])
 def test_pojun_actual_kill_only_resets_weiman_once(self):
  for kill in(False,True):
   f,e=self.ready(11241006)
   if kill:
    f.r.boss['hp']=(1,700000);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,700000];f.store._commit(draft)
   q,raw,_,_=self.run_hit(f,e);self.assertEqual(q['killed'],kill)
   self.assertEqual(f.r.cooldowns[original.WEIMAN],100 if kill else 200)
   old=copy.deepcopy((e.state,f.r.cooldowns,f.store.state));f.r.accepted(raw);self.assertEqual((e.state,f.r.cooldowns,f.store.state),old)
 def test_actual_store_failure_leaves_quote_cooldown_and_condition_uncommitted_retry_once(self):
  f,e=self.ready(11241008);f.r.boss['dingli']=(1,10000)
  q,raw,before,disk=self.run_hit(f,e,fail=True)
  self.assertEqual((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(conditions.restrictions(e,f.r.boss['actor'])['deny_qinggong'])
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertTrue(conditions.restrictions(e,f.r.boss['actor'])['deny_qinggong'])
  old=copy.deepcopy((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()));f.r.accepted(retry)
  self.assertEqual((f.r.boss,e.state,e.serial,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),old)
 def test_captured_actual_hit_unknown_generation_derived_and_forged_form_rejected(self):
  f,e=self.ready(11241008);f.r.boss['dingli']=(1,10000);captured=[];apply=original.apply
  def observe(event,p,s,c,b):
   if event=='hit':captured.append((event,p,copy.deepcopy(s),copy.deepcopy(c),b))
   return apply(event,p,s,c,b)
  with patch.object(original,'apply',side_effect=observe):self.run_hit(f,e)
  event,p,s,c,b=captured[-1];before=copy.deepcopy(s)
  unknown=dict(c,target_generation=None);q=apply(event,p,s,unknown,b)
  self.assertTrue(any(a['kind']=='requires_fact'for a in q.actions));self.assertFalse(any(a['kind']=='target_status_request'for a in q.actions));self.assertEqual(s,before)
  self.assertIs(apply(event,p,s,dict(c,derived_event=True),b),b)
  bad=copy.deepcopy(p);bad['deco_ids']=[]
  with self.assertRaises(ValueError):apply(event,bad,s,c,b)
  q=apply(event,p,s,c,b)
  with self.assertRaises(ValueError):q.validate(p,s,dict(c,scope=(e.actor,0,'other-scene',0)))

if __name__=='__main__':unittest.main()
