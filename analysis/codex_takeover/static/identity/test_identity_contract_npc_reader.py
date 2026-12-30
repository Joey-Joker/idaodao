import struct,sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from identity_contract_npc_reader import read_npc_metadata,NPC_IDS
from static.identity.test_identity_cook_boxes_reader import Memory

def fixture():
    m=Memory();world=bytearray(0x1000);struct.pack_into('<Q',world,0x2f8,0x110000);m.put(0x100000,world)
    m.put(0x6ee5058,struct.pack('<Q',0x100000));table=bytearray(0x90)
    struct.pack_into('<QQQ',table,0x78,0x120000,0x120000+0x288*2,0x120000+0x288*2);m.put(0x110000,table)
    raw=bytearray(0x288*2)
    for i,tid in enumerate((20104578,30103104)):
        off=i*0x288;struct.pack_into('<I',raw,off,tid);struct.pack_into('<ii',raw,off+0x24,-1,33)
        struct.pack_into('<i',raw,off+0x30,3);struct.pack_into('<i',raw,off+0xc4,90000674);raw[off+0x27c]=1
    m.put(0x120000,raw);return m
class ReaderTests(unittest.TestCase):
    def test_exact25_default_scope_and_missing_preserved(self):
        self.assertEqual(len(NPC_IDS),25);m=fixture();out=read_npc_metadata(m.read,0x400000)
        self.assertEqual(len(out['rows']),2);self.assertEqual(len(out['missing']),23)
        self.assertEqual(out['rows'][0]['attribute_template_id'],33);self.assertEqual(out['rows'][0]['level'],-1)
        self.assertTrue(all(n<=65536 for _,n in m.reads))
    def test_invalid_scope_duplicate_short_or_budget_rejected(self):
        m=fixture()
        for ids in((),[20104578]*2,[True],list(range(1,66))):
            with self.assertRaises(ValueError):read_npc_metadata(m.read,0x400000,ids)
        with self.assertRaises(ValueError):read_npc_metadata(lambda p,n:m.read(p,n)[:-1],0x400000)
        with self.assertRaises(ValueError):read_npc_metadata(m.read,0x400000,byte_limit=16)
    def test_changed_table_header_is_not_marked_stable(self):
        m=fixture();counter=[]
        def read(p,n):
            b=m.read(p,n)
            if p==0x110078:
                counter.append(1)
                if len(counter)>1:return b[:-1]+bytes([b[-1]^1])
            return b
        with self.assertRaises(ValueError):read_npc_metadata(read,0x400000)
if __name__=='__main__':unittest.main()
