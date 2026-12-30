import copy,json,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from read_langwen_quality_resources import load_request,BoundedRead
from static.equipment_growth.craft_fragment_resource_reader import capture_templates

class QualityReaderTests(unittest.TestCase):
    def memory(self):
        q=load_request();memory={};base=0x140000000;world=0x70000000;manager=0x71000000;begin=0x72000000
        def put(p,data):memory.update((p+i,b)for i,b in enumerate(data))
        for g in q['code_guards']:put(base+g['va']-0x400000,bytes.fromhex(g['hex']))
        put(base+q['world_global_va']-0x400000,struct.pack('<Q',world));put(world+q['manager_offset'],struct.pack('<Q',manager))
        put(manager+q['vector_offset'],struct.pack('<QQ',begin,begin+q['stride']*250))
        for index,tid in enumerate(q['ids']):
            prefix=bytearray(20);struct.pack_into('<i',prefix,0,tid);struct.pack_into('<i',prefix,16,2+index%3)
            put(begin+index*q['stride'],prefix)
        def read(p,n):return bytes(memory[p+i]for i in range(n))
        return q,base,begin,read
    def test_exact250_reads_only_twenty_byte_prefixes(self):
        q,base,begin,read=self.memory();reader=BoundedRead(read);data=capture_templates(reader,base,request=q)
        self.assertTrue(data['capture_complete']);self.assertEqual(len(data['rows']),250);self.assertLess(reader.bytes_read,32768)
        self.assertTrue(all(len(row['raw_prefix_hex'])==40 and'raw_hex'not in row for row in data['rows'].values()))
    def test_changed_quality_is_rejected(self):
        q,base,begin,read=self.memory();seen=0
        def changed(p,n):
            nonlocal seen
            if p==begin and n==20:
                seen+=1
                if seen==2:return read(p,16)+struct.pack('<i',4)
            return read(p,n)
        with self.assertRaisesRegex(ValueError,'selected resource changed'):capture_templates(changed,base,request=q)

    def test_capture_binding_is_complete_immutable_and_hash_checked(self):
        import native_langwen_quality as binding
        q,base,begin,read=self.memory()
        data=capture_templates(BoundedRead(read),base,request=q)
        capture=dict(schema='owned-fixed250-langwen-quality-prefix20-v1',exe_sha256=binding.EXE_SHA,
            read_only=True,capture_complete=True,native_calls=False,process_writes=False,resource_loading=False,
            conditions=data,sources={binding.REQUEST.relative_to(binding.ROOT).as_posix():binding.REQUEST_SHA})
        with tempfile.TemporaryDirectory(dir=binding.BINDING.parent)as tmp:
            target=Path(tmp)/'capture.json';target.write_text(json.dumps(capture),encoding='utf8')
            values,digest=binding.read_capture(target);self.assertEqual(len(values),250)
            with patch.object(binding,'BINDING',Path(tmp)/'binding.json'):
                binding.qualities.cache_clear();self.addCleanup(binding.qualities.cache_clear)
                self.assertTrue(binding.bind_capture(target));self.assertFalse(binding.bind_capture(target))
                self.assertEqual(binding.qualities(),values)
                broken=copy.deepcopy(capture);broken['conditions']['rows'][str(q['ids'][0])]['quality']=99
                target.write_text(json.dumps(broken),encoding='utf8');binding.qualities.cache_clear()
                with self.assertRaises(ValueError):binding.qualities()

if __name__=='__main__':unittest.main()
