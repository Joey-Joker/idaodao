"""Pure retained-data checks; never reads or launches a game process."""
import hashlib,json,struct,unittest
from static.combat.build_basic_attack_entry_resources import CORE,HERE,ROOTS,SLOTS,build

class BasicEntryResourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.data=json.loads((HERE/'basic_attack_entry_resources.json').read_text(encoding='utf8'))
    def test_reproduction_and_sources(self):
        self.assertEqual(build(),self.data)
        for ref in self.data['sources']:
            self.assertEqual(hashlib.sha256((CORE/ref['path']).read_bytes()).hexdigest(),ref['sha256'])
    def test_exact_roots_and_consecutive_native_numbering(self):
        self.assertEqual(set(map(int,self.data['entries'])),set(ROOTS.values()))
        self.assertEqual(len(self.data['rows']),53)
        self.assertNotIn('14119001',self.data['entries'])
        for key,entry in self.data['entries'].items():
            root=int(key)
            self.assertEqual(entry['mode'],'combo')
            for n,sid in enumerate(entry['stages'],1):
                row=self.data['rows'][str(sid)];raw=bytes.fromhex(row['raw_hex'])
                self.assertEqual(struct.unpack_from('<I',raw)[0],sid)
                self.assertEqual(struct.unpack_from('<ii',raw,0x98),(root,n))
                self.assertIn(struct.unpack_from('<i',raw,0x78)[0],(2,7))
    def test_complete_callbacks_and_raw_integrity(self):
        for row in self.data['rows'].values():
            self.assertEqual(set(row['functions']),SLOTS)
            raw=bytes.fromhex(row['raw_hex'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(),row['raw_sha256'])
            for fn in row['functions'].values():
                self.assertFalse(fn.get('complete')is False)
                if fn.get('pointer')=='0x0':self.assertEqual(fn['frames'],[])
                for frame in fn.get('frames',[]):
                    for section in('conditions','operations'):
                        for cell in frame[section]:
                            for arg in cell['arguments']:
                                self.assertEqual(len(bytes.fromhex(arg['raw'])),16)
                                self.assertIsNotNone(arg['flag']);self.assertIsNotNone(arg['value'])
    def test_wudu_root_arguments_and_children_true_null(self):
        row=self.data['rows']['17100001'];frames=row['functions']['PreCastFunc']['frames']
        self.assertEqual(len(frames),2)
        for frame,buff in zip(frames,('171110','171504')):
            self.assertEqual([a['value']for a in frame['conditions'][0]['arguments']],
                ['EventSource','ID',buff,'Stack','1','Source','All','>=','0','True'])
            self.assertEqual(frame['operations'][0]['operation_name'],'highlight')
            self.assertEqual([a['value']for a in frame['operations'][0]['arguments']],['5000'])
        for sid in('17100101','17100201','17100301'):
            self.assertEqual(len(bytes.fromhex(self.data['rows'][sid]['raw_hex'])),448)
            for fn in self.data['rows'][sid]['functions'].values():
                self.assertEqual(fn['pointer'],'0x0');self.assertTrue(fn['null']);self.assertTrue(fn['complete'])
    def test_original_gates_kept_and_no_invented_gaibang_mapping(self):
        for sid,name in(('11001001','NeedsCostExtraFunc'),('12112001','NeedsStatusFunc'),('11160001','NeedsStatusFunc')):
            self.assertTrue(self.data['rows'][sid]['functions'][name]['frames'])
        entry=self.data['entries']['13118001']
        self.assertTrue(entry['input_mapping_unproved'])
        self.assertEqual(entry['stages'],[13118101,13118201,13118401,13118301,13118501])
        self.assertNotIn('step_groups',entry)
        for sid in('13118201','13118301'):
            self.assertEqual(self.data['rows'][sid]['words'][24:29],[0]*5)

if __name__=='__main__':unittest.main()
