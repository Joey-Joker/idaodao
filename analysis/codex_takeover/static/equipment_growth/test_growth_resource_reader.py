"""Fixed cache capture checks without opening a process."""
import json,struct,unittest
from static.equipment_growth.growth_resource_reader import capture_tables,load_request

class Memory:
    def __init__(self,request=None):
        self.bytes={};self.base=0x140000000;self.world=0x70000000;self.tables={};self.rows={}
        request=load_request() if request is None else request
        for g in request['guards']:self.put(self.base+int(g['va'],16)-0x400000,bytes.fromhex(g['hex']))
        self.put(self.base+int(request['world_global_va'],16)-0x400000,struct.pack('<Q',self.world))
        for index,spec in enumerate(request['tables']):
            table=0x71000000+index*0x10000;begin=table+0x1000;raw=bytearray(spec['stride'])
            for field in spec['fields']:
                if field['type']=='i32_vector':
                    child=table+0x3000+field['offset']*16
                    struct.pack_into('<QQQ',raw,field['offset'],child,child+8,child+8)
                    self.put(child,struct.pack('<ii',1,3))
                else:struct.pack_into('<f' if field['type']=='f32' else '<i',raw,field['offset'],1)
            self.put(self.world+spec['world_offset'],struct.pack('<Q',table))
            self.put(table+spec['vector_offset'],struct.pack('<QQ',begin,begin+len(raw)))
            self.put(begin,raw);self.tables[spec['name']]=table;self.rows[spec['name']]=begin
        self.calls=[]
    def put(self,address,data):self.bytes.update((address+i,b) for i,b in enumerate(data))
    def read(self,address,size):
        self.calls.append((address,size))
        return bytes(self.bytes[address+i] for i in range(size))

class GrowthResourceReaderTests(unittest.TestCase):
    def test_fixed_nine_exact_scalars_vectors_and_level_flat_vector(self):
        m=Memory();r=capture_tables(m.read,m.base)
        self.assertTrue(r['capture_complete']);self.assertEqual(len(r['tables']),9)
        self.assertEqual(r['tables']['EquipMaterialTable']['rows'][0]['nPosArray'],[1,3])
        self.assertEqual(r['tables']['EquipEnhanceRateTable']['rows'][0]['fExpRate'],1.)
        self.assertEqual(r['tables']['EquipEnhanceLevelTable']['count'],1)
    def test_missing_table_is_explicitly_incomplete(self):
        m=Memory();spec=load_request()['tables'][0];m.put(m.world+spec['world_offset'],bytes(8))
        r=capture_tables(m.read,m.base)
        self.assertFalse(r['capture_complete']);self.assertEqual(r['missing_tables'],[spec['name']])
        self.assertNotIn(spec['name'],r['tables'])
    def test_exact_original_code_guard(self):
        m=Memory();g=load_request()['guards'][0];m.put(m.base+int(g['va'],16)-0x400000,b'\x00')
        with self.assertRaisesRegex(ValueError,'layout code changed'):capture_tables(m.read,m.base)
    def test_invalid_table_size_stops_before_row_read(self):
        m=Memory();s=load_request()['tables'][0];b=m.rows[s['name']]
        m.put(m.tables[s['name']]+s['vector_offset'],struct.pack('<QQ',b,b+s['stride']*10001))
        with self.assertRaisesRegex(ValueError,'bounds'):capture_tables(m.read,m.base)
        self.assertFalse(any(p==b for p,n in m.calls))
    def test_nonfinite_original_rate_rejected(self):
        m=Memory();m.put(m.rows['EquipEnhanceRateTable']+8,struct.pack('<f',float('nan')))
        with self.assertRaisesRegex(ValueError,'Nonfinite'):capture_tables(m.read,m.base)
    def test_table_mutation_rejected(self):
        m=Memory();address=m.rows['EquipEnhanceExpTable'];seen=0
        def read(p,n):
            nonlocal seen
            if p==address:
                seen+=1
                if seen==2:return b'\x02'+m.read(p,n)[1:]
            return m.read(p,n)
        with self.assertRaisesRegex(ValueError,'table changed'):capture_tables(read,m.base)
    def test_fixed_fumo_and_global_jiangxin_six_tables(self):
        from read_equipment_growth_resources import FUMO
        request=json.loads(FUMO.read_bytes());m=Memory(request)
        r=capture_tables(m.read,m.base,request=request)
        self.assertTrue(r['capture_complete']);self.assertEqual(len(r['tables']),6)
        self.assertEqual(r['tables']['EquipFumoAttrTable']['rows'][0]['nAddAttrValueArray'],[1,3])
    def test_only_original_empty_acc_effect_is_accepted(self):
        from read_equipment_growth_resources import FUMO
        request=json.loads(FUMO.read_bytes());m=Memory(request)
        spec=next(t for t in request['tables']if t['name']=='EquipFumoAccEffectTable')
        begin=m.rows[spec['name']]
        m.put(m.tables[spec['name']]+spec['vector_offset'],struct.pack('<QQ',begin,begin))
        self.assertTrue(capture_tables(m.read,m.base,request=request)['capture_complete'])

if __name__=='__main__':unittest.main()
