import struct,unittest
from static.equipment_growth.craft_fragment_resource_reader import capture_templates,load_request

class FragmentResourceReaderTests(unittest.TestCase):
    def memory(self):
        request=load_request();memory={};base=0x140000000;world=0x70000000;manager=0x71000000;begin=0x72000000
        def put(p,data):memory.update((p+i,b) for i,b in enumerate(data))
        def read(p,n):return bytes(memory[p+i] for i in range(n))
        for g in request['code_guards']:put(base+g['va']-0x400000,bytes.fromhex(g['hex']))
        put(base+request['world_global_va']-0x400000,struct.pack('<Q',world))
        put(world+request['manager_offset'],struct.pack('<Q',manager))
        put(manager+request['vector_offset'],struct.pack('<QQ',begin,begin+request['stride']*18))
        for i,tid in enumerate(request['ids']):
            raw=bytearray(request['stride']);struct.pack_into('<i',raw,0,tid)
            for name,field in request['fields'].items():
                if field['kind']=='signed32':struct.pack_into('<i',raw,field['offset'],27 if name=='ext_param_type' else 1)
            put(begin+i*request['stride'],raw)
        return request,base,world,manager,begin,read,put
    def test_all_eighteen_original_binary_lookups(self):
        request,base,_,_,_,read,_=self.memory();r=capture_templates(read,base)
        self.assertTrue(r['capture_complete']);self.assertEqual(len(r['rows']),18)
        self.assertTrue(all(v['ext_param_type']==27 and v['CanpianPrimeAttrID']==1 for v in r['rows'].values()))
    def test_unknown_template_is_not_fabricated(self):
        request,base,_,_,begin,read,put=self.memory();put(begin,struct.pack('<i',request['ids'][0]-1))
        r=capture_templates(read,base);self.assertFalse(r['capture_complete']);self.assertEqual(r['missing_ids'],[request['ids'][0]])
    def test_mutating_template_stops_capture(self):
        _,base,_,_,begin,read,_=self.memory();count=0
        def changing(p,n):
            nonlocal count
            if p==begin and n>4:
                count+=1
                if count==2:return read(p,n-1)+b'\x01'
            return read(p,n)
        with self.assertRaisesRegex(ValueError,'selected resource changed'):capture_templates(changing,base)
    def test_original_lookup_guard_is_required(self):
        request,base,_,_,_,read,put=self.memory();put(base+request['code_guards'][0]['va']-0x400000,b'\x00')
        with self.assertRaisesRegex(ValueError,'lookup code changed'):capture_templates(read,base)
    def test_table_bounds_before_any_search(self):
        request,base,_,manager,begin,read,put=self.memory();put(manager+request['vector_offset'],struct.pack('<QQ',begin,begin+1))
        with self.assertRaisesRegex(ValueError,'table bounds'):capture_templates(read,base)

if __name__=='__main__':unittest.main()
