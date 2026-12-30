"""Native movement-group filtering boundaries and captured-resource regressions."""
import copy,json,math,struct,unittest
from pathlib import Path
from audit_all_motion import audit,native_group_member
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'feature_resources/runtime_20261029_162012/items.jsonl'

def f32(bits):return struct.unpack('<f',struct.pack('<I',bits))[0]

class NativeGroupTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.rows={p['skill']:p for line in SOURCE.read_text().splitlines() if (p:=json.loads(line).get('payload',{})).get('kind')=='career_motion_behavior'}
 def test_native_threshold_signed_boundaries(self):
  bits=struct.unpack('<I',struct.pack('<f',0.001))[0]
  for typ in (3,5):
   for sign in (-1,1):
    with self.subTest(type=typ,sign=sign):
     self.assertFalse(native_group_member({'type':typ,'length':sign*f32(bits-1)}))
     self.assertTrue(native_group_member({'type':typ,'length':sign*f32(bits)}))
     self.assertTrue(native_group_member({'type':typ,'length':sign*0.001}))
   self.assertFalse(native_group_member({'type':typ,'length':-0.0}))
   self.assertTrue(native_group_member({'type':typ,'length':float('nan')}))
 def test_dash_is_not_zero_filtered(self):
  for length in (0,0.0001,-0.0001):
   self.assertTrue(native_group_member({'type':6,'distance':length}))
 def test_taibai_first_zero_segments_and_signed_recoil(self):
  r=audit(self.rows[16105001])
  self.assertEqual(r['status'],'candidate_requires_runtime_QA')
  self.assertEqual(len(r['native_omitted_events']),2)
  self.assertAlmostEqual(r['distance'],87.13580322265625,places=4)
  self.assertTrue(any(e.get('length',0)<0 for e in r['events']))
 def test_unknown_missing_member_stays_excluded(self):
  r=copy.deepcopy(self.rows[16105001]);r['defaultCases'][0]['groups'][0]['members'].pop()
  self.assertIn('native_group_members_disagree',audit(r)['reasons'])
 def test_omitted_small_segment_does_not_change_native_net(self):
  r=copy.deepcopy(self.rows[16105001])
  next(e for e in r['events'] if e.get('length')==0)['length']=0.0009
  result=audit(r)
  self.assertEqual(result['status'],'candidate_requires_runtime_QA')
  self.assertAlmostEqual(result['distance'],87.13580322265625,places=4)
 def test_rotate_and_target_gates_unchanged(self):
  self.assertIn('dash_rotated_direction',audit(self.rows[18106001])['reasons'])
  self.assertIn('dash_not_verified_self_target',audit(self.rows[11163501])['reasons'])
 def test_complete_snapshot_retains_single_group_direction_gates(self):
  for row in self.rows.values():
   result=audit(row)
   if result['status']=='candidate_requires_runtime_QA':
    self.assertIn(result['direction'],(1,2));self.assertEqual(result['directionOffset'],0)
    self.assertEqual(len(result['defaultCases']),1)
    self.assertEqual(len(result['defaultCases'][0]['groups']),1)

if __name__=='__main__':unittest.main()
