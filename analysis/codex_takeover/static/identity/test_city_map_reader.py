"""Bounded synthetic memory only; never opens any process."""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from city_map_reader import read_city_map_config
class Memory:
    def __init__(self):
        self.base=0x800000;self.table=0x10000000;self.start=0x11000000;self.data={};self.calls=0
        self.put(self.base+0x78d2c70-0x400000,struct.pack('<Q',self.table))
        self.put(self.table+0x20,struct.pack('<QQ',self.start,self.start+0x1a0*4))
        for i,mid in enumerate((10010,202618,202587,521731)):
            a=self.start+i*0x1a0;raw=bytearray(0x1a0);struct.pack_into('<I',raw,0,mid);struct.pack_into('<I',raw,0x38,i)
            for off,s in((8,'灵枢绘世'if mid==202618 else'other'),(0x18,'level_010HZ'),(0x28,'planes_'+str(mid))):
                b=s.encode('utf8');self.assert_short(b);raw[off:off+len(b)]=b;raw[off+15]=15-len(b)
            self.put(a,raw)
    @staticmethod
    def assert_short(b):assert len(b)<16
    def put(self,a,b):
        for i,v in enumerate(b):self.data[a+i]=v
    def read(self,a,n):
        self.calls+=1;return bytes(self.data[a+i]for i in range(n))
class ReaderTests(unittest.TestCase):
    def test_original_layout_base_relocation_and_strict_three_ids(self):
        m=Memory();r=read_city_map_config(m.read,m.base)
        self.assertEqual([x['map_id']for x in r['rows']],[202618,202587,521731]);self.assertEqual(r['missing'],[])
        self.assertEqual(r['rows'][0]['root_dir'],'level_010HZ');self.assertEqual(r['rows'][0]['config_subdir'],'planes_202618')
        self.assertEqual(r['rows'][0]['name'],'灵枢绘世');self.assertTrue(r['stable']);self.assertLess(r['bytes_read'],4096)
    def test_budget_corruption_and_partial_read_are_rejected(self):
        m=Memory()
        with self.assertRaisesRegex(ValueError,'byte budget'):read_city_map_config(m.read,m.base,byte_limit=16)
        m.put(m.table+0x28,struct.pack('<Q',m.start+1))
        with self.assertRaisesRegex(ValueError,'bounds'):read_city_map_config(m.read,m.base)
        m=Memory()
        with self.assertRaisesRegex(ValueError,'partial read'):read_city_map_config(lambda a,n:m.read(a,n)[:-1],m.base)
    def test_table_changes_and_duplicate_ids_fail_closed(self):
        m=Memory();original=m.read;seen=0
        def changed(a,n):
            nonlocal seen
            if a==m.base+0x78d2c70-0x400000:
                seen+=1
                if seen>1:return struct.pack('<Q',m.table+0x100)
            return original(a,n)
        with self.assertRaisesRegex(ValueError,'changed'):read_city_map_config(changed,m.base)
        m=Memory();m.put(m.start+0x1a0*2,struct.pack('<I',202618))
        with self.assertRaisesRegex(ValueError,'duplicate'):read_city_map_config(m.read,m.base)
if __name__=='__main__':unittest.main()
