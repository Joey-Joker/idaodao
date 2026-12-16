"""Actual retained current trap rows, no live save or process access."""
import copy,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_hunting_capture_catalog as c
from static.identity import test_identity_hunting_capture as fixture

class CurrentTraps(unittest.TestCase):
    def test_actual_unique_name_level_join_preserves_native_ids_and_provenance(self):
        r=c.current_trap_definitions();self.assertEqual(r['missing'],[])
        self.assertEqual([r['definitions'][i]['dwAnimalTrapID']for i in range(30102001,30102009)],list(range(3005,3013)))
        for iid,row in r['definitions'].items():
            self.assertEqual(row['mapping_policy'],c.TRAP_BINDING_POLICY)
            self.assertEqual(row['item_id'],iid);self.assertEqual(row['source_trap_id'],row['dwAnimalTrapID'])
            self.assertEqual(len(row['source_file_sha256']),64);self.assertEqual(len(row['raw_sha256']),64)
    def test_same_actual_rows_without_explicit_policy_cannot_bind_by_name(self):
        d=json.loads(Path(__file__).with_name('activity_resources_20261101_095857.json').read_text('utf8'))['snapshot']['trap_table']
        self.assertEqual(len(c.verified_trap_definitions(d)['missing']),8)
        bad=copy.deepcopy(d);bad['rows'][5]['nEffectRange']+=1
        with self.assertRaises(ValueError):c.verified_trap_definitions(bad,binding_policy=c.TRAP_BINDING_POLICY)
    def test_actual_definition_places_and_tampering_cannot_raise_success(self):
        f=fixture.Capture();f.setUp();row=c.current_trap_definitions()['definitions'][30102001]
        q=fixture.h.place(fixture.h.initial_state(),f.ctx,f.item,row,1000,token='actual',policy=fixture.h.POLICY)
        self.assertEqual(q['after']['traps']['actual']['definition']['dwAnimalTrapID'],3005)
        self.assertEqual(q['after']['traps']['actual']['radius'],50)
        bad=copy.deepcopy(row);bad['nCaptureRate1']=100
        with self.assertRaises(ValueError):fixture.h.place(fixture.h.initial_state(),f.ctx,f.item,bad,1000,token='bad',policy=fixture.h.POLICY)
    def test_expanded_pool_keeps_exact_original_points_and_excludes_special(self):
        import identity_hunting_resources as r
        expanded=r._catalog(True);self.assertEqual(len(expanded['definitions']),129)
        self.assertNotIn(30105011,expanded['definitions']);self.assertNotIn(2400015,expanded['definitions'])
        self.assertNotIn(30101009,expanded['definitions']) # Original PQ_RARE; never ordinary False.
        for mid,points in expanded['maps'].items():
            for point in points:
                self.assertEqual(point['x'],int(point['original_placement']['PosX']))
                self.assertEqual(point['y'],int(point['original_placement']['PosY']))
                self.assertEqual(point['template_id'],int(point['original_placement']['TypeId']))

if __name__=='__main__':unittest.main()
