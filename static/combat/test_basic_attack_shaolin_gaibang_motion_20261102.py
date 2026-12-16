"""Source-bound additional motion regressions; no live/native operations."""
from pathlib import Path
import copy,math,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parents[1])]
import test_basic_attack_later_motion_20261102 as fixtures
from build_basic_attack_shaolin_gaibang_motion_20261102 import build
from native_basic_attack_motion import KNOWN,CHANT_KNOWN,prepare,accept_open
from native_dungeon_packets import _cast_layout
from emulate_empty_actor import CPU

class AdditionalBasicMotionTests(unittest.TestCase):
 def fixture(self,*args,**kwargs):return fixtures.LaterMotionTests().fixture(*args,**kwargs)
 def test_six_exact_typed_paths_match_runtime_phase_specific_constants(self):
  d=build();self.assertEqual(len(d['rows']),6)
  for r in d['rows']:
   key=(r['career'],r['root'],r['skill']);kind=r['phase'];routine=int(r['routine'],16)
   self.assertEqual((CHANT_KNOWN if kind=='open_alternate_chant'else KNOWN)[key],r['distance'])
   self.assertEqual(r['native_group']['type'],0);self.assertEqual(r['direction'],2);self.assertEqual(r['direction_offset'],0)
   h,p,phase,c,n=self.fixture(*key,routine=routine);before=copy.deepcopy(h.store.state);job=prepare(h,p,phase,c)
   self.assertEqual(job['distance'],r['distance']);self.assertEqual(job['end'],(round(10000-r['distance']),20000,500,0))
   self.assertEqual(h.store.state.powers,before.powers);self.assertEqual(h.store.state.travel,before.travel)
   _,_,_,tags=_cast_layout(job['packet']);self.assertIn(31,tags);self.assertNotIn(37,tags)
   self.assertEqual(CPU(job['packet'][12:]).run(0x3befef0),(0,len(job['packet'])-12))
 def test_shaolin_third_original500ms_open_no_default_path_no_duplicate(self):
  row=next(r for r in build()['rows']if r['skill']==11001301)
  self.assertEqual(row['cast_type'],2);self.assertEqual(row['cast_ms'],500.)
  self.assertEqual(row['usage'],2);self.assertEqual(row['routine'],'0x21')
  h,p,phase,c,n=self.fixture(6,11001001,11001301,routine=0x21)
  self.assertEqual(len(accept_open(h,p,phase,c)),1);self.assertEqual(accept_open(h,p,phase,c),[])
  h,p,phase,c,n=self.fixture(6,11001001,11001301,routine=0x101)
  self.assertIsNone(prepare(h,p,phase,c));self.assertIsNone(accept_open(h,p,phase,c))
 def test_gaibang_manual_motion_does_not_enable_defender_only_children(self):
  d=build();rows=[r for r in d['rows']if r['career']==3]
  self.assertEqual({r['skill']for r in rows},{13118101,13118201,13118301})
  for sid in(13118401,13118501):
   h,p,phase,c,n=self.fixture(3,13118001,sid);self.assertIsNone(prepare(h,p,phase,c))
  self.assertFalse(d['gaibang_automatic_dispatch']['proved'])
  for r in rows:
   caster=[e for e in r['keyframes']if e['group']=='attacker']
   self.assertEqual(len(caster),1);self.assertEqual(caster[0]['left_time'],0.)
 def test_shaolin_original_damage_gap_is_retained_without_substituting_damage(self):
  d=build();self.assertFalse(d['shaolin_damage']['proved'])
  for r in d['rows']:
   if r['career']!=6:continue
   self.assertEqual(r['raw_damage_fields'],[0]*5);self.assertFalse(r['damage_projectile_class_present'])
   self.assertEqual(r['damage_source_status'],'UNRECOVERED_NOT_ZERO_OR_SUBSTITUTE_DAMAGE')
   self.assertTrue(any(e['type']==2 and e['rtti']=='.?AUstBuffBehavior@@'for e in r['event_classes']))

if __name__=='__main__':unittest.main()
