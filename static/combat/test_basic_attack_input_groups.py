"""Original fields and grouping regression; all sources are retained files."""
import copy,hashlib,json,struct,unittest
from unittest.mock import patch
from static.combat import build_basic_attack_input_groups as b

class BasicInputGroupsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=b.read('static/combat/basic_attack_input_groups.json')
        cls.catalog=b.read('static/combat/basic_attack_entry_resources.json')
    def test_original_native_reflection_anchors_match_exact_retained_code(self):
        evidence=b.read('static/combat/basic_attack_native_input_evidence.json')
        self.assertEqual(b.build_evidence(),evidence)
        field=evidence['anchors'][0]
        self.assertIn('4883c140',field['raw_hex']);self.assertIn('4883c240',field['raw_hex'])
        self.assertEqual(evidence['literals'][0]['value'],'m_bAutoCast')
        for a in evidence['anchors']:
            self.assertEqual(b.native.rd(int(a['va'],16),a['size']).hex(),a['raw_hex'])
    def test_original_autocast_flags_define_three_gaibang_manual_inputs(self):
        e=self.data['entries']['13118001']
        self.assertEqual(e['input_groups'],[[13118101],[13118201,13118401],[13118301,13118501]])
        self.assertEqual(e['manual_stages'],[13118101,13118201,13118301])
        self.assertEqual([e['row_guards'][str(s)]['original_auto_cast']for s in e['stages']],
                         [False,False,True,False,True])
        self.assertFalse(e['native_authoritative_schedule_recovered'])
        self.assertIsNone(e['automatic_native_delay'])
    def test_twelve_other_numbered_basics_keep_one_child_per_input(self):
        self.assertEqual(len(self.data['entries']),13)
        for root,e in self.data['entries'].items():
            if root!='13118001':self.assertEqual(e['input_groups'],[[s]for s in e['stages']])
            for sid,g in e['row_guards'].items():
                raw=bytes.fromhex(self.catalog['rows'][sid]['raw_hex'])
                self.assertEqual(raw[0x40],int(g['original_auto_cast']))
                self.assertEqual(struct.unpack_from('<ii',raw,0x98),(g['cast_group_id'],g['cast_group_sn']))
                self.assertEqual(hashlib.sha256(raw).hexdigest(),g['raw_sha256'])
    def test_source_hashes_and_reproduction(self):
        self.assertEqual(b.build_groups(),self.data)
        for source in self.data['sources']:
            self.assertEqual(hashlib.sha256((b.CORE/source['path']).read_bytes()).hexdigest(),source['sha256'])
    def test_non_boolean_or_initial_auto_or_nonconsecutive_stage_rejects(self):
        for sid,offset,value in(('13118101',0x40,1),('13118401',0x40,2),('13118401',0x9c,8)):
            with self.subTest(sid=sid,value=value):
                catalog=copy.deepcopy(self.catalog);raw=bytearray.fromhex(catalog['rows'][sid]['raw_hex'])
                raw[offset]=value;catalog['rows'][sid]['raw_hex']=raw.hex()
                original=b.read
                with patch.object(b,'read',side_effect=lambda p:catalog if p.endswith('basic_attack_entry_resources.json')else original(p)):
                    with self.assertRaises(ValueError):b.build_groups()

if __name__=='__main__':unittest.main()
