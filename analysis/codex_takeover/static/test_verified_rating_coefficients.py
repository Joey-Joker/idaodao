"""Real saved guarded table snapshot and fail-closed coefficient construction."""
from pathlib import Path
import copy,json,struct,sys,unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'static/ratings'))
from build_verified_coefficients import build

class VerifiedRatingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source=ROOT/'static/cultivation/runtime_20261031_000451/events.jsonl'
        found=[]
        with source.open(encoding='utf-8') as stream:
            for line in stream:
                if 'rating_tables_snapshot' not in line:continue
                event=json.loads(line).get('payload',{})
                if event.get('kind')=='rating_tables_snapshot':found.append(event['snapshot'])
        if len(found)!=1:raise ValueError('Expected one guarded snapshot')
        cls.snapshot=found[0]
        cls.evidence=json.loads((ROOT/'static/ratings/rating_resources.json').read_text(encoding='utf-8'))
    def test_current_two_tables_produce_exact_saved_fourteen_career_coefficients(self):
        result=build(self.snapshot,self.evidence)
        saved=json.loads((ROOT/'static/ratings/verified_coefficients.json').read_text(encoding='utf-8'))
        self.assertEqual(result['modes'],saved['modes'])
        for rows in result['modes'].values():self.assertEqual(set(rows),set(map(str,range(14))))
        self.assertEqual(result['modes']['zhanli']['5']['m_fGongliTransRatio'],'0')
    def test_legacy_or_missing_careers_do_not_substitute_for_current_table(self):
        snapshot=copy.deepcopy(self.snapshot);snapshot['tables']['jianxin']['count']=1
        with self.assertRaises(ValueError):build(snapshot,self.evidence)
        snapshot=copy.deepcopy(self.snapshot);snapshot['tables']['zhanli']['rows'].pop()
        with self.assertRaises(ValueError):build(snapshot,self.evidence)
    def test_changed_coefficient_is_detected_independently_of_reported_mismatch_count(self):
        snapshot=copy.deepcopy(self.snapshot)
        snapshot['tables']['zhanli']['rows'][0]['values']['m_fLidaoTransRatio']=0.9
        with self.assertRaisesRegex(ValueError,'coefficient differs'):build(snapshot,self.evidence)
    def test_unresolved_nonzero_cross_score_slot_never_assumes_zero(self):
        snapshot=copy.deepcopy(self.snapshot)
        snapshot['tables']['zhanli']['rows'][0]['raw_words'][8]=struct.unpack('<I',struct.pack('<f',0.25))[0]
        with self.assertRaisesRegex(ValueError,'Unresolved'):build(snapshot,self.evidence)
    def test_wrong_raw_career_and_non_pure_snapshot_fail(self):
        snapshot=copy.deepcopy(self.snapshot);snapshot['tables']['jianxin']['rows'][0]['raw_words'][0]=99
        with self.assertRaisesRegex(ValueError,'career'):build(snapshot,self.evidence)
        snapshot=copy.deepcopy(self.snapshot);snapshot['read_only']=False
        with self.assertRaisesRegex(ValueError,'pure'):build(snapshot,self.evidence)

if __name__=='__main__':unittest.main()
