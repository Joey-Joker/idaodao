"""Review gate/UI preservation and actual mixed physical charge callback."""
import copy,struct,unittest
from dataclasses import replace
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
from native_dungeon_packets import _cast_layout
import native_career_description_wire as wire

class WireTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def setUp(self):
  # These tests exercise the held diagnostic review. Publication has separate
  # source-bound tests;release defaults cannot turn this fixture into one.
  held=patch.object(wire,'PUBLICATION_ENABLED',False);held.start();self.addCleanup(held.stop)
 def profile(self,career=8,group=19113200):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True;p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group]);return p
 def ready(self):
  f=fixture.RouteCase(self.profile());self.addCleanup(f.close);f.route(19108001,2603);e=f.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result);return f,e
 def test_source_review_never_accepts_owner_strings_or_changes_committed_ids(self):
  p=self.profile();old=copy.deepcopy(p);r=wire.prepare(p);self.assertNotEqual(r.original_ids,r.candidate_ids);self.assertIn('restore_original_field:19113202:68',r.required_owners)
  self.assertFalse(wire.report(p)['ready_to_publish']);self.assertEqual(wire.ids_for_sync(p),p['deco_ids']);self.assertEqual(p,old)
  with self.assertRaises(ValueError):wire.publish_candidate(r,p)
  with self.assertRaises(TypeError):wire.prepare(p,implemented_owners=r.required_owners)
  with self.assertRaises(ValueError):wire.validate(replace(r,candidate_ids=r.original_ids),p)
 def test_native_knack_info_keeps_page_choice_group_ids_and_actor_sync_is_distinct(self):
  import knack_state as s
  from static.skills.test_knack_state import setup
  from native_knack import initial
  from knack_protocol import decode_info
  from deco_protocol import build_deco_sync,decode_deco_sync
  role,state=setup(8);state=s.change(role,state,dict(action='switch',page=3))
  slot=next(i for i in range(6)if any(r['iSkillDecoID']==19113200 for r in s.catalog().options(8,i)))
  kid=next(r['iKnackID']for r in s.catalog().options(8,slot)if r['iSkillDecoID']==19113200);state=s.change(role,state,dict(action='select',slot=slot,knack_id=kid));old=copy.deepcopy(state)
  info=decode_info(initial(role['actor_id'],state,career=8,level=130));self.assertEqual(info['pages'],state['pages']);self.assertEqual(info['deco_group_ids'],[19113200])
  p=self.profile();packet=build_deco_sync(role['actor_id'],wire.ids_for_sync(p));self.assertEqual(decode_deco_sync(packet),(role['actor_id'],tuple(p['deco_ids'])));self.assertEqual(state,old)
 def test_actual_charge_original19113202_precast_override59_once_body_and_end_untouched(self):
  f,e=self.ready();originals=[];returned=[]
  for _ in range(150):
   for raw in f.skills.poll_replies():
    phase=e.authorize(raw);out=f.r.accepted([raw])
    if phase and phase['kind']=='default':
     visuals=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f];self.assertEqual(len(visuals),1)
     tags=_cast_layout(visuals[0])[3];originals.append((phase['skill'],_cast_layout(raw)[3]));returned.append((phase['skill'],tags,visuals[0]))
   if len(returned)==5:break
   f.clock.advance(.02)
  self.assertEqual([x[0]for x in returned],[19108101,19108201,19108201,19108201,19108301]);self.assertTrue(all(59 not in tags for sid,tags in originals))
  first=returned[0];self.assertEqual(first[1].count(59),1);self.assertEqual(first[1].count(58),1);self.assertIn(b'\x3b'+struct.pack('>i',19108401),first[2]);self.assertTrue(all(59 not in tags for sid,tags,p in returned[1:]))
 def test_actual_charge_precast_io_failure_preserves_state_and_original_raw_retry_once(self):
  f,e=self.ready();raw=None
  for _ in range(50):
   packets=f.skills.poll_replies()
   for p in packets:
    phase=e.authorize(p)
    if phase and phase['kind']=='default'and phase['skill']==19108101:raw=p;break
    f.r.accepted([p])
   if raw:break
   f.clock.advance(.02)
  self.assertIsNotNone(raw);before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual charge PreCast Store failure')):self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.26);retry=f.skills.poll_replies();self.assertIn(raw,retry);out=f.r.accepted([raw]);visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f);self.assertEqual(_cast_layout(visual)[3].count(59),1);self.assertEqual(f.r.accepted([raw]),[])
 def test_dedicated_gb_xp_does_not_enter_additional_entry_only_source_guard(self):
  from native_career_additional_owner import capture_hit,route
  from types import SimpleNamespace
  p=SimpleNamespace(controller=SimpleNamespace(profile={'id':3}),issued={'root':13400001})
  self.assertIsNone(capture_hit(p,None,0,None));actions=[dict(kind='existing_dedicated_xp')];ctx={'event_id':'xp'};self.assertEqual(route(p,actions,ctx,None),(actions,ctx))
  from static.skill_semantics.audit_description_forms import route,pump
  profile=copy.deepcopy(self.profiles[3]);profile['_description_semantics_enabled']=True;f=fixture.RouteCase(profile);self.addCleanup(f.close);maximum=f.effect.powers[4][1];f.effect.powers[4]=(maximum,maximum);draft=copy.deepcopy(f.store.state);draft.powers[4]=(maximum,maximum);f.store._commit(draft);route(f,13400001,2604);pump(f)
  self.assertTrue(any(v.get('damage',0)>0 for k,v in f.events if k=='dungeon_player_hit'));self.assertFalse(any(k=='career_description_phase_exception'for k,v in f.events))

if __name__=='__main__':unittest.main()
