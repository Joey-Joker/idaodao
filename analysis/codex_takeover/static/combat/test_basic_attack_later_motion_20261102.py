"""Exact retained capture and packet tests; no live process access."""
from pathlib import Path
import copy,json,math,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parents[1])]
import test_basic_attack_motion_20261102 as first_tests
ACTOR=first_tests.ACTOR
from build_basic_attack_later_motion_20261102 import build,classify
from native_basic_attack_motion import KNOWN,CHANT_KNOWN,prepare,accept_open
from skill_protocol import build_cast_visual_probe
from native_dungeon_packets import _cast_layout,append_damage_feedback
from emulate_empty_actor import CPU

class LaterMotionTests(unittest.TestCase):
 def fixture(self,career,root,skill,routine=0x101):
  h,old,phase,c,n=first_tests.BasicMotionTests().fixture(career,root,skill,direction=math.pi)
  p=build_cast_visual_probe(skill,ACTOR,11,routine=routine,caster_direction=math.pi)
  h.c.active[0].entry_skills.authorize=lambda raw:phase if raw==p else None
  if routine==0x21:phase['kind']='open'
  return h,p,phase,c,n
 def test_all_six_actual_native_groups_recompute_from_typed_float32_member_order(self):
  d=build();rows=[r for r in d['rows']if r['career']!=3];self.assertEqual(len(rows),6)
  for r in rows:
   key=(r['career'],r['root'],r['skill']);actual=(CHANT_KNOWN if r['phase']=='open_alternate_chant'else KNOWN)[key]
   self.assertEqual(actual,r['distance']);self.assertEqual(r['native_group']['type'],0)
   self.assertEqual(r['direction'],2);self.assertEqual(r['direction_offset'],0)
   h,p,phase,c,n=self.fixture(*key,routine=int(r['routine'],16));job=prepare(h,p,phase,c)
   self.assertEqual(job['distance'],actual);self.assertEqual(job['end'],(round(10000-actual),20000,500,0))
   self.assertEqual(CPU(job['packet'][12:]).run(0x3befef0),(0,len(job['packet'])-12))
 def test_taibai_third_path_only_alternate_chant_not_default_or_normal_chant(self):
  key=(1,16105001,16105301);h,p,phase,c,n=self.fixture(*key)
  self.assertIsNone(prepare(h,p,phase,c));self.assertIsNone(accept_open(h,p,phase,c))
  for routine in(3,0x101,0x121):
   h,p,phase,c,n=self.fixture(*key,routine=routine);phase['kind']='open'
   with self.subTest(routine=routine),self.assertRaises(ValueError):prepare(h,p,phase,c)
 def test_open_once_no_hp_store_or_damage_event_then_distinct_default_damage_packet(self):
  key=(1,16105001,16105301);h,p,phase,c,n=self.fixture(*key,routine=0x21);before=copy.deepcopy(h.store.state)
  out=accept_open(h,p,phase,c);self.assertEqual(len(out),1);self.assertTrue(phase['done'])
  self.assertEqual(h.store.state.powers,before.powers);self.assertEqual(h.store.state.travel,before.travel)
  _,_,_,tags=_cast_layout(out[0]);self.assertIn(31,tags);self.assertNotIn(37,tags)
  self.assertEqual(accept_open(h,p,phase,c),[])
  # The phase helper does no damage. The original separate DEFAULT alone is
  # the input to the shared once-only HP settlement, not this CHANT packet.
  default=build_cast_visual_probe(key[2],ACTOR,11,routine=0x101,caster_direction=math.pi)
  default_phase=dict(phase,kind='default',done=False);self.assertIsNone(accept_open(h,default,default_phase,c))
  feedback=append_damage_feedback(default,[(562949953421313,48,699952,0)])
  _,_,_,tags=_cast_layout(feedback);self.assertIn(37,tags);self.assertNotIn(31,tags)
  self.assertEqual(CPU(feedback[12:]).run(0x3befef0),(0,len(feedback)-12))
 def test_open_rejects_new_scope_generation_or_revoked_phase_before_marking_done(self):
  for change in('scope','generation','revoked'):
   h,p,phase,c,n=self.fixture(1,16105001,16105301,routine=0x21)
   if change=='scope':c['scope']=(ACTOR,10011,'b'*32,0)
   elif change=='generation':h.c.active[0].entry_skills.generation+=1
   else:phase['valid']=False
   with self.subTest(change=change),self.assertRaises(ValueError):accept_open(h,p,phase,c)
   self.assertNotIn('done',phase)
 def test_two_different_owned_open_phases_do_not_share_duplicate_guard(self):
  for i in range(2):
   h,p,phase,c,n=self.fixture(1,16105001,16105301,routine=0x21)
   self.assertEqual(len(accept_open(h,p,phase,c)),1);self.assertEqual(accept_open(h,p,phase,c),[])
 def test_source_mutation_native_group_order_and_distance_reject(self):
  d=json.loads((HERE/'f885eed33a044a09b05394f800e79e86_basic_motion_later_basic_motion.json').read_text(encoding='utf8'))
  row=d['resources']['rows'][0]
  for field in('order','length','direction'):
   r=copy.deepcopy(row);c=r['elements'][0]['groups'][0]['strikes'][0]['cases'][0]
   if field=='order':c['movement_groups'][0]['members'].reverse()
   elif field=='length':c['movement_groups'][0]['signed_length']+=1
   else:r['direction_offset']=math.pi
   with self.subTest(field=field),self.assertRaises(ValueError):classify(r)
 def test_gaibang_signature1_defender_only_never_guessed_into_three_press_groups(self):
  d=build();r={r['skill']:r for r in d['rows']if r['career']==3};self.assertFalse(d['gaibang_schedule']['proved'])
  for sid in(13118401,13118501):self.assertEqual(r[sid]['status'],'NO_MATCHING_CASTER_CASE_CAPTURED');self.assertIsNone(r[sid]['distance'])
  for sid in(13118101,13118201,13118301):self.assertEqual(r[sid]['status'],'PROVED_SINGLE_SIGNED_GROUND_GROUP')
  self.assertFalse(any((3,13118001,sid)in KNOWN for sid in(13118401,13118501)))

if __name__=='__main__':unittest.main()
