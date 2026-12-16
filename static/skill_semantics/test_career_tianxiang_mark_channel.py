"""True native XiangyiHen phases and scoped actualStore duplicate claims."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
import native_career_tianxiang_mark_channel as channel

class MarkChannelTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,group=None):
  p=dict(copy.deepcopy(self.profiles[7]),_description_semantics_enabled=True)
  if group:p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;body=f.f.terrain.point
  f.r.boss['physical']=(body[0]+500,*body[1:]);f.r.boss['wire']=(body[0]+500,body[1],500,body[3]);f.route(channel.ROOT,1430);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertIsInstance(getattr(e,channel.ATTR,None),channel.CastSource)
  return f,e
 def pump(self,f,seconds=3.5):
  for _ in range(round(seconds/.05)):f.r.accepted(f.skills.poll_replies());f.clock.advance(.05)
 def facts(self,f,e):
  from native_entry_runtime import _snapshot
  from native_career_tick_owner import _facts
  return _facts(f.r,e,_snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True)))[0]
 def request(self):return dict(kind='periodic_area_damage',source_root=channel.ROOT,coefficient_from_root=channel.ROOT,additional_hits=1,trigger_recursive=False,trigger_root=0,replace_existing_periodic_schedule=True,require_trusted_registry=True)
 def due(self):
  f,e=self.ready();f.r.accepted(f.skills.poll_replies());f.clock.advance(1.01);return f,e,self.facts(f,e)
 def test_all_four_forms_original3_positive_phases_no_extra_tick_damage(self):
  for group in(None,12114101,12114201,12114301):
   with self.subTest(group=group):
    f,e=self.ready(group);self.pump(f);hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==channel.ROOT]
    self.assertEqual([v['resolved']for v in hits],list(channel.STAGES));self.assertTrue(all(v['damage']>0 for v in hits))
    ticks=[v for k,v in f.events if k=='career_description_tick_committed'];self.assertTrue(ticks);self.assertTrue(all(v['quotes']==0 for v in ticks));self.assertFalse([a for v in ticks for a in v['unexecuted']if a.get('kind')=='periodic_area_damage'and a.get('source_root')==channel.ROOT])
 def test_cast_only_no_actual_positive_store_cannot_claim_generic_periodic(self):
  f,e=self.ready();f.clock.advance(1.01);self.assertFalse(channel.claim(e,self.request(),self.facts(f,e)))
 def test_failed_original_first_phase_store_cannot_promote_provisional_source(self):
  f,e=self.ready();raw=f.skills.poll_replies();before=copy.deepcopy((f.r.boss,e.state,e.serial,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual mark primary source Store')):f.r.accepted(raw)
  self.assertEqual((f.r.boss,e.state,e.serial,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(1.01);self.assertFalse(channel.claim(e,self.request(),self.facts(f,e)))
  f.r.accepted(raw);self.assertTrue(channel.claim(e,self.request(),self.facts(f,e)))
 def test_actual_due_claim_is_readonly_and_no_own_body_as_remote_actor(self):
  f,e,facts=self.due();before=copy.deepcopy((f.r.boss,e.state,e.serial,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  self.assertTrue(channel.claim(e,self.request(),facts));self.assertEqual((f.r.boss,e.state,e.serial,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertNotIn('umbrella_position',facts);self.assertNotIn('puppet',facts)
 def test_scope_nonce_cancel_schedule_receipt_and_expiry_fail_closed(self):
  for mode in('scope','nonce','cancel','schedule','receipt','expiry'):
   with self.subTest(mode=mode):
    f,e,facts=self.due();self.assertTrue(channel.claim(e,self.request(),facts))
    if mode=='scope':f.r.c.npcs.scene='b'*32
    elif mode=='nonce':f.r.c.session_nonce='nextsession'
    elif mode=='cancel':e.cancel('sourcecancel')
    elif mode=='schedule':e.pending['plan']['stages'].pop()
    elif mode=='receipt':e._career_action_installed.clear()
    elif mode=='expiry':f.clock.advance(3.1);facts['now']=f.clock()
    self.assertFalse(channel.claim(e,self.request(),facts))
 def test_actual_tick_store_failure_preserves_source_and_no_second_rng(self):
  from native_career_tick_owner import prepare,commit
  f,e,facts=self.due();before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes();p=prepare(e)
  self.assertFalse([a for a in p.deferred if a.get('kind')=='periodic_area_damage'])
  with patch.object(f.store,'_commit',side_effect=OSError('actual mark Tick source')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  p=prepare(e);commit(p);self.assertEqual(f.r.boss,before[1]);self.assertEqual(f.r.rng.getstate(),before[2])

if __name__=='__main__':unittest.main()
