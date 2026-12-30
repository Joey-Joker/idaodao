from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fishing_resource_reader import read_fishing_region_groups,read_fishing_item_resources

class Memory:
    def __init__(self):self.values={}
    def put(self,p,b):self.values.update({p+i:x for i,x in enumerate(b)})
    def read(self,p,n):return bytes(self.values.get(p+i,0)for i in range(n))

def fixture():
    m=Memory();base=0x400000;manager,buckets,node,array=0x100000,0x110000,0x120000,0x130000;aid=80355
    m.put(0x67ef9e4,struct.pack('<I',10011));m.put(0x67efab8,struct.pack('<Q',manager))
    header=bytearray(0xa0);struct.pack_into('<QI',header,0x38,buckets,2);m.put(manager,header)
    m.put(buckets,struct.pack('<3Q',0,node,0x140000))
    raw=bytearray(0xb0);struct.pack_into('<i',raw,0,aid);struct.pack_into('<iiQQQ',raw,8,aid,3,array,array+96,array+96);m.put(node,raw)
    row=bytearray(96);struct.pack_into('<5i',row,0,aid,0,5000,6000,7000);struct.pack_into('<3i',row,0x20,400,500,800);m.put(array,row)
    return m,base,node

class FishingReadTests(unittest.TestCase):
    def test_exact_native_hash_group_and_raw_row(self):
        m,base,node=fixture();r=read_fishing_region_groups(m.read,base,10011,[80355,80356])
        self.assertEqual(r['missing'],[80356]);g=r['groups'][0]
        self.assertEqual((g['area_id'],g['plane']),(80355,3))
        self.assertEqual((g['rows'][0]['x'],g['rows'][0]['half_x'],g['rows'][0]['half_y'],g['rows'][0]['radius']),(5000,500,400,800))
        self.assertEqual(len(bytes.fromhex(g['rows'][0]['raw'])),96)
    def test_map_and_vector_guards(self):
        m,base,node=fixture()
        with self.assertRaises(ValueError):read_fishing_region_groups(m.read,base,10001,[80355])
        m.put(node+0x18,struct.pack('<Q',0x130000+95))
        with self.assertRaises(ValueError):read_fishing_region_groups(m.read,base,10011,[80355])
    def test_item_reader_fixed_literals(self):
        m=Memory();world,table,begin=0x200000,0x210000,0x220000
        m.put(0x6ee5058,struct.pack('<Q',world));m.put(world+0x230,struct.pack('<Q',table));m.put(table+0x78,struct.pack('<QQ',begin,begin+2*0x6e8))
        rows=bytearray(2*0x6e8);struct.pack_into('<I',rows,0,4024004);struct.pack_into('<i',rows,0x18,45);struct.pack_into('<I',rows,0x6e8,999999);m.put(begin,rows)
        result=read_fishing_item_resources(m.read,0x400000)
        self.assertEqual(result['scanned'],2);self.assertEqual([r['id']for r in result['rows']],[4024004]);self.assertEqual(result['rows'][0]['min_level'],45)
        self.assertEqual(len(bytes.fromhex(result['rows'][0]['raw'])),0x6e8)
    def test_all_identity_scope_is_only_2b0(self):
        m=Memory();world,normal,tools,begin=0x200000,0x210000,0x220000,0x230000
        m.put(0x6ee5058,struct.pack('<Q',world));m.put(world+0x230,struct.pack('<Q',normal));m.put(world+0x2b0,struct.pack('<Q',tools))
        m.put(normal+0x78,struct.pack('<QQ',begin,begin+0x6e8));m.put(tools+0x78,struct.pack('<QQ',begin+0x6e8,begin+2*0x6e8))
        raw=bytearray(2*0x6e8);struct.pack_into('<I',raw,0,999999);struct.pack_into('<I',raw,0x6e8,999998);m.put(begin,raw)
        result=read_fishing_item_resources(m.read,0x400000,table_offsets=(0x230,0x2b0),include_all_identity=True)
        self.assertEqual([r['id']for r in result['rows']],[999998])
        self.assertEqual(result['rows'][0]['source_table'],0x2b0)
        self.assertIn('use_condition',result['rows'][0]['equipment'])

if __name__=='__main__':unittest.main()
