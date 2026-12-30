import hashlib,struct,sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from identity_cook_boxes_reader import read_cook_box_resources,BOX_IDS

class Memory:
    def __init__(self):self.parts={};self.reads=[]
    def put(self,p,b):self.parts[p]=bytes(b)
    def read(self,p,n):
        self.reads.append((p,n))
        for base,data in self.parts.items():
            if base<=p and p+n<=base+len(data):return data[p-base:p-base+n]
        raise ValueError('unmapped fixture read')
def memory():
    m=Memory();world=bytearray(0x1000);struct.pack_into('<Q',world,0x230,0x110000);struct.pack_into('<Q',world,0x2e0,0x130000);struct.pack_into('<Q',world,0x970,0x140000)
    m.put(0x6ee5058,struct.pack('<Q',0x100000));m.put(0x100000,world)
    table=bytearray(0x90);struct.pack_into('<QQQ',table,0x78,0x120000,0x120000+4*0x6e8,0x120000+4*0x6e8);m.put(0x110000,table)
    items=bytearray(4*0x6e8)
    for i,tid in enumerate(BOX_IDS):
        off=i*0x6e8;struct.pack_into('<I',items,off,tid);struct.pack_into('<i',items,off+0x1e0,2 if i==0 else 0)
        struct.pack_into('<i',items,off+0xbc,0 if i==0 else 1);struct.pack_into('<i',items,off+0x280,9999)
    m.put(0x120000,items)
    limit=bytearray(0x38);struct.pack_into('<QQQ',limit,0x20,0x131000,0x131020,0x131020);m.put(0x130000,limit)
    m.put(0x131000,struct.pack('<8i',2,-1,10,0,0,1,6,30))
    drop=bytearray(0x90);struct.pack_into('<QQQ',drop,0x78,0x141000,0x141080,0x141080);m.put(0x140000,drop)
    d=bytearray(0x80);struct.pack_into('<I',d,0x20,5401);m.put(0x141000,d);return m

class ReaderTests(unittest.TestCase):
    def test_exact_use_count_limit_and_drop_presence_not_loot_authority(self):
        m=memory();out=read_cook_box_resources(m.read,0x400000)
        self.assertEqual(out['missing'],[]);self.assertEqual(out['rows'][0]['use_num'],0);self.assertEqual(out['rows'][0]['count_limit_id'],2)
        self.assertEqual(out['item_limits']['rows'][0]['week_minute'],30);self.assertEqual(out['drop_headers']['missing'],[5400,5402])
        self.assertEqual(out['drop_headers']['rows'][0]['id'],5401);self.assertTrue(all(n<=65536 for _,n in m.reads))
    def test_short_read_or_bad_vector_rejected(self):
        m=memory()
        with self.assertRaises(ValueError):read_cook_box_resources(lambda p,n:m.read(p,n)[:-1],0x400000)
        t=bytearray(m.parts[0x110000]);struct.pack_into('<Q',t,0x80,0x120001);m.put(0x110000,t)
        with self.assertRaises(ValueError):read_cook_box_resources(m.read,0x400000)
    def test_byte_budget_rejected_before_unbounded_scan(self):
        m=memory()
        with self.assertRaises(ValueError):read_cook_box_resources(m.read,0x400000,byte_limit=64)
if __name__=='__main__':unittest.main()
