"""原技能类别+10向量与GCD区域分离；全程使用离线字节夹具。"""
from pathlib import Path
import struct,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import read_fashion_skill_resources as reader
from static.shenbing import active_resource_reader as skills
from static.combat import skill_cd_binding_reader as cooldowns


class Memory:
    def __init__(self,values=(4,69),vector=None):
        self.definition=0x200000;self.categories=0x300000;self.old_categories=0x400000
        raw=bytearray(0x238)
        if vector is None:vector=(self.categories,self.categories+4*len(values),self.categories+4*len(values))
        struct.pack_into('<QQQ',raw,0x10,*vector)
        struct.pack_into('<QQQ',raw,0x140,self.old_categories,self.old_categories+4,self.old_categories+4)
        self.row=dict(id=20201200,definition=hex(self.definition),raw_hex=raw.hex())
        self.data={self.definition+0x10:bytes(raw[0x10:0x28]),self.definition+0x140:bytes(raw[0x140:0x158]),
            self.categories:struct.pack('<'+'i'*len(values),*values),self.old_categories:struct.pack('<i',777)}
        self.calls=[];self.payload_reads=0;self.change_header=False;self.change_contents=False

    def read(self,address,size):
        self.calls.append((address,size))
        if address==self.definition+0x10 and self.change_header:
            return struct.pack('<QQQ',self.categories,self.categories+4,self.categories+4)
        if address==self.categories:
            self.payload_reads+=1
            if self.change_contents and self.payload_reads==2:return bytes(size)
        value=self.data[address]
        if len(value)!=size:raise AssertionError(('Unexpected fixture read',address,size,len(value)))
        return value


class CategoryReaderTests(unittest.TestCase):
    def test_true_categories_differ_from_old_gcd_region(self):
        m=Memory()
        self.assertEqual(reader.read_additional_categories(m.read,m.row),[4,69])
        self.assertEqual(m.calls,[(m.categories,8),(m.definition+0x10,24),(m.categories,8)])

    def test_capture_uses_true_vector_with_stubbed_resource_rows(self):
        m=Memory();base=0x10000000;world=0x500000;table=0x600000
        m.data.update({base+0x6ae5058:struct.pack('<Q',world),world+0x798:struct.pack('<Q',table),
            table+0x78:struct.pack('<QQQ',0x700000,0x700000,0x700000)})
        def original_rows(rd,base,*,max_seconds=1,rows=(m.row,)):
            return dict(rows=[dict(row)for row in rows],capture_complete=True)
        with patch.object(skills,'read_active_resources',original_rows),patch.object(cooldowns,'read_skill_cd_bindings',return_value={}):
            result=reader.capture(m.read,base,None,None,dict(skill_ids=[20201200]))
        self.assertEqual(result['conditions']['skills']['rows'][0]['additional_categories'],[4,69])
        self.assertNotIn((m.definition+0x140,24),m.calls)
        self.assertNotIn((m.old_categories,4),m.calls)

    def test_empty_true_vector_ignores_nonempty_old_region(self):
        m=Memory(values=(),vector=(0,0,0))
        self.assertEqual(reader.read_additional_categories(m.read,m.row),[])
        self.assertEqual(m.calls,[(m.definition+0x10,24)])

    def test_original_4096_byte_upper_bound_is_retained(self):
        values=tuple(range(1024));m=Memory(values)
        self.assertEqual(reader.read_additional_categories(m.read,m.row),list(values))

    def test_invalid_bounds_are_rejected_without_payload_reads(self):
        b=0x300000
        for vector in((b,b-4,b),(b,b+8,b+4),(b,b+2,b+2),(b,b+4100,b+4100)):
            with self.subTest(vector=vector):
                m=Memory(vector=vector)
                with self.assertRaisesRegex(ValueError,'vector bounds'):reader.read_additional_categories(m.read,m.row)
                self.assertEqual(m.calls,[])

    def test_changed_true_vector_is_rejected(self):
        m=Memory();m.change_header=True
        with self.assertRaisesRegex(ValueError,'additional categories changed'):reader.read_additional_categories(m.read,m.row)
        self.assertEqual(m.payload_reads,1)

    def test_changed_true_contents_are_rejected(self):
        m=Memory();m.change_contents=True
        with self.assertRaisesRegex(ValueError,'contents changed'):reader.read_additional_categories(m.read,m.row)
        self.assertEqual(m.payload_reads,2)

    def test_old_gcd_region_changes_do_not_change_categories(self):
        m=Memory();m.data[m.definition+0x140]=bytes(24);m.data[m.old_categories]=b'BAD!'
        self.assertEqual(reader.read_additional_categories(m.read,m.row),[4,69])


if __name__=='__main__':unittest.main()
