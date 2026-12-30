"""Real complete spin schedule is the only damage owner,not extra Tick DPS."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_bound_selectors import BoundSelectorTests as Fixture
from native_career_mechanic_state import NAMESPACE
import native_career_umbrella_channel as channel
import native_career_umbrella_source as anchor

class UmbrellaChannelTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):Fixture.setUpClass()
 def ready(self):
  t=Fixture();self.addCleanup(t.doCleanups);f,e=t.spin();self.assertIsInstance(getattr(e,channel.ATTR,None),channel.Source);return t,f,e
 def step(self,t,f,seconds=.05):
  out=t.step(f,seconds);out.extend(f.r.poll_replies());return out
 def facts(self,f,e):
  from native_entry_runtime import _snapshot
  from native_career_tick_owner import _facts
  return _facts(f.r,e,_snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True)))[0]
 def due(self):
  t,f,e=self.ready()
  for _ in range(5):self.step(t,f)
  f.clock.advance(.750001)
  return t,f,e,self.facts(f,e)
 def request(self):return dict(kind='periodic_area_damage',source_root=channel.ROOT,coefficient_from_root=channel.ROOT,additional_hits=1,trigger_recursive=False,trigger_root=0,replace_existing_periodic_schedule=True,require_trusted_registry=True)
 def test_actual_all7native_phases_have_exact6positive_hits_no_additional_tick_quote_or_rng(self):
  t,f,e=self.ready();p=getattr(e,channel.ATTR);original=__import__('native_career_phase_bridge').quote_player;quotes=[]
  def spy(phase,*args,**kwargs):
   result=original(phase,*args,**kwargs);quotes.append((phase,result));return result
  with patch('native_career_phase_bridge.quote_player',side_effect=spy):
   for _ in range(125):self.step(t,f)
  hits=t.hits(f,channel.ROOT);self.assertEqual([h['resolved']for h in hits],list(channel.POSITIVE));self.assertTrue(all(h['damage']>0 for h in hits));self.assertEqual(len({id(p.issued)for p,v in quotes}),6);self.assertEqual({p.issued['skill']for p,v in quotes},set(channel.POSITIVE))
  ticks=[v for k,v in f.events if k=='career_description_tick_committed'];self.assertTrue(ticks)
  self.assertFalse([a for v in ticks for a in v['unexecuted']if a.get('kind')=='periodic_area_damage'and a.get('source_root')==channel.ROOT])
  self.assertTrue(all(v['quotes']==0 for v in ticks));self.assertIsNone(e.pending)
  self.assertEqual(tuple(s['skill']for s in p.seq.plan['stages']),channel.STAGES);self.assertNotIn(12108201,e.profile['skills'])
 def test_public_original_six_phase_target_sets_and_no_tick_area_quote(self):
  t=Fixture();self.addCleanup(t.doCleanups);f,w,e=t.public(7);f.route(channel.ROOT,1420);self.assertTrue(e.last_result['accepted']);self.assertIsInstance(getattr(e,channel.ATTR,None),channel.Source)
  for _ in range(125):t.public_step(f,w)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==channel.ROOT]
  from collections import Counter
  # Real NPC ground progression puts the first target just outside original
  # ref1 scalar800 at phase2;do not invent arrival or a Tick hit to fill it.
  self.assertEqual(Counter(v['resolved']for v in hits),{sid:(1 if sid==12108201 else 2)for sid in channel.POSITIVE});self.assertTrue(all(v['damage']>0 for v in hits))
  ticks=[v for k,v in f.events if k=='career_description_tick_committed'];self.assertFalse([a for v in ticks for a in v['unexecuted']if a.get('kind')=='periodic_area_damage'and a.get('source_root')==channel.ROOT]);self.assertTrue(all(v['quotes']==0 for v in ticks))
  self.assertTrue(getattr(e,anchor.ATTR).committed);self.assertIsNone(e.pending)
 def test_no_anchor_before_original_first_store_cannot_claim_abstract_damage(self):
  t,f,e=self.ready();f.clock.advance(1.01);facts=self.facts(f,e)
  self.assertFalse(getattr(e,anchor.ATTR).committed);self.assertFalse(channel.claim(e,self.request(),facts))
 def test_actual_due_claim_reads_only_state_no_rng_hp_store_or_allocator_change(self):
  t,f,e,facts=self.due();before=copy.deepcopy((e.state,e.serial,e.pending,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  self.assertTrue(channel.claim(e,self.request(),facts));self.assertTrue(channel.claim(e,self.request(),facts));self.assertEqual((e.state,e.serial,e.pending,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
 def test_original_tick_store_io_keeps_due_namespace_and_retry_claim_no_damage(self):
  from native_career_tick_owner import prepare,commit
  t,f,e,facts=self.due();proposal=prepare(e);self.assertIsNotNone(proposal);before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual duplicate spin Tick Store')):
   with self.assertRaises(OSError):commit(proposal)
  self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  proposal=prepare(e);self.assertIsNotNone(proposal);self.assertFalse([a for a in proposal.deferred if a.get('kind')=='periodic_area_damage']);commit(proposal)
  self.assertEqual(f.r.boss,before[2]);self.assertEqual(f.r.rng.getstate(),before[3])
 def test_cancel_nonce_expiry_scope_and_source_schedule_tamper_refuse_claim(self):
  for mutation in('cancel','nonce','expiry','scope','schedule','row','receipt'):
   with self.subTest(mutation=mutation):
    t,f,e,facts=self.due();self.assertTrue(channel.claim(e,self.request(),facts))
    if mutation=='cancel':e.cancel('original new action cancelled')
    elif mutation=='nonce':f.r.c.session_nonce='new-session'
    elif mutation=='expiry':f.clock.advance(3.01);facts['now']=f.clock()
    elif mutation=='scope':f.r.c.npcs.scene='b'*32
    elif mutation=='schedule':e.pending['plan']['stages'].pop()
    elif mutation=='row':e.pending['plan']['stages'][1]['row']['words'][25]+=1
    elif mutation=='receipt':e._career_sequence_receipts.clear()
    self.assertFalse(channel.claim(e,self.request(),facts))
 def test_exact_root_request_only_no_recursive_or_other_damage_claim(self):
  t,f,e,facts=self.due();self.assertTrue(channel.claim(e,self.request(),facts))
  for key,value in(('source_root',12114001),('coefficient_from_root',12114001),('additional_hits',2),('trigger_recursive',True),('replace_existing_periodic_schedule',False),('trigger_root',12108001)):
   self.assertFalse(channel.claim(e,dict(self.request(),**{key:value}),facts))

def load_tests(loader,tests,pattern):return loader.loadTestsFromTestCase(UmbrellaChannelTests)
if __name__=='__main__':unittest.main()
