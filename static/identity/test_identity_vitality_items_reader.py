from pathlib import Path
import hashlib,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_vitality_items_reader import ITEM_IDS,read_vitality_items,read_vitality_item_limits

class MedicineReadTests(unittest.TestCase):
 def setUp(self):
  self.mem={};self.base=0x400000;self.world=0x10000000;self.manager=0x10010000;self.begin=0x11000000
  self.put(0x6ee5058,struct.pack('<Q',self.world));self.put(self.world+0x230,struct.pack('<Q',self.manager));self.put(self.world+0x2050,bytes(8))
  raw=bytearray(0x6e8*len(ITEM_IDS))
  for i,tid in enumerate(ITEM_IDS):
   o=i*0x6e8;struct.pack_into('<I',raw,o,tid);struct.pack_into('<i',raw,o+0x18,30+i*10);struct.pack_into('<i',raw,o+0xbc,1)
   struct.pack_into('<i',raw,o+0x280,99);struct.pack_into('<Q',raw,o+8,0x12000000+i*0x100)
   self.put(0x12000000+i*0x100,('药'+str(tid)).encode()+bytes(32))
  self.raw=raw;self.put(self.begin,raw);self.put(self.manager+0x78,struct.pack('<QQ',self.begin,self.begin+len(raw)))
 def put(self,p,b):self.mem[p]=bytes(b)
 def rd(self,p,n):
  for a,b in self.mem.items():
   if a<=p and p+n<=a+len(b):return b[p-a:p-a+n]
  raise ValueError('Unmapped fake data')
 def test_exact_nine_rows_no_tier_amount_guess(self):
  out=read_vitality_items(self.rd,self.base)
  self.assertEqual(out['missing'],[]);self.assertEqual(len(out['rows']),9)
  self.assertEqual(out['rows'][0]['raw_sha256'],hashlib.sha256(self.raw[:0x6e8]).hexdigest())
  self.assertNotIn('restore_amount',out['rows'][0]);self.assertEqual(out['rows'][0]['skill_effect'],0)
 def test_cooldown_mapping_is_exact_item_join(self):
  self.put(self.world+0x2050,struct.pack('<Q',0x13000000));self.put(0x13000020,struct.pack('<QQ',0x13010000,0x13010010))
  self.put(0x13010000,struct.pack('<4i',9554016,301,2002018,302))
  out=read_vitality_items(self.rd,self.base,include_skills=False)
  self.assertEqual(out['skill_item_cd'],[dict(template_id=9554016,skill_id=301)])
  self.assertIsNone(out['skill_item_cd_error'])
 def test_bad_vector_cannot_escape_bounds(self):
  struct.pack_into('<QQQ',self.raw,0x158,0x14000000,0x14010000,0x14010000);self.put(self.begin,self.raw)
  with self.assertRaisesRegex(ValueError,'vector bounds'):read_vitality_items(self.rd,self.base)
 def test_short_read_and_bad_table_reject(self):
  with self.assertRaises(ValueError):read_vitality_items(lambda p,n:b'',self.base)
  self.put(self.manager+0x78,struct.pack('<QQ',self.begin,self.begin+1))
  with self.assertRaisesRegex(ValueError,'ItemTable bounds'):read_vitality_items(self.rd,self.base)
 def test_native_count_limit_stride_and_reset_scalars(self):
  self.put(self.world+0x2e0,struct.pack('<Q',0x15000000));header=bytearray(0x38)
  struct.pack_into('<QQQ',header,0x20,0x15010000,0x15010040,0x15010040);self.put(0x15000000,header)
  self.put(0x15010000,struct.pack('<8i',5,2,-1,6,15,1,8,27)+struct.pack('<8i',10,-1,10,5,0,2,6,0))
  out=read_vitality_item_limits(self.rd,self.base)
  self.assertEqual(out['missing'],[]);self.assertEqual(out['rows'][0]['day_hour'],6);self.assertEqual(out['rows'][1]['week_day'],2)
  self.assertEqual(out['rows'][1]['week_hour'],6);self.assertEqual(out['rows'][0]['week_minute'],27);self.assertEqual(out['stride'],0x20)
if __name__=='__main__':unittest.main()
