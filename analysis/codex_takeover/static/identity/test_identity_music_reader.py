import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_music_reader import read_music_resources,BUFF_IDS
class Memory:
 def __init__(self):
  self.mem={};self.base=0x400000;self.world=0x10000000;self.music=0x11000000;self.buffs=0x12000000
  self.put(0x6ee5058,struct.pack('<Q',self.world));self.put(self.world+0xa50,struct.pack('<Q',self.music));self.put(self.world+0x2f0,struct.pack('<Q',self.buffs))
  begin=0x13000000;self.put(self.music+0x20,struct.pack('<QQQ',begin,begin+17*200,begin+17*200))
  for i in range(17):
   raw=bytearray(200);struct.pack_into('<I',raw,0x20,i+1)
   struct.pack_into('<ii',raw,0x5c,1,0)
   struct.pack_into('<f',raw,0x50,10.)
   for off,value in ((0x54,340001+i if i<15 else 340013),(0x64,1000),(0x68,100),(0x6c,0),(0x70,0)):struct.pack_into('<i',raw,off,value)
   if i==0:
    struct.pack_into('<QQQ',raw,0x38,0x16000000,0x16000018,0x16000018)
    self.put(0x16000000,struct.pack('<QQQ',0x16000100,0x16000108,0x16000108));self.put(0x16000100,struct.pack('<ii',0,5))
   self.put(begin+i*200,raw)
  raw=bytearray(24);struct.pack_into('<QI',raw,8,0x14000000,1);self.put(self.buffs+0x90,raw)
  self.put(0x14000000,struct.pack('<Q',0x15000000))
  for i,bid in enumerate(BUFF_IDS):
   node=0x15000000+i*0x100;row=0x15100000+i*0x100
   self.put(node,struct.pack('<I4xQQ',bid,row,node+0x100 if i+1<len(BUFF_IDS)else 0))
   raw=bytearray(0xc0);struct.pack_into('<I',raw,0,bid);self.put(row,raw)
 def put(self,p,b):
  for i,v in enumerate(b):self.mem[p+i]=v
 def read(self,p,n):return bytes(self.mem[p+i]for i in range(n))
class Tests(unittest.TestCase):
 def test_exact_original_domains_and_prelude_vector(self):
  m=Memory();r=read_music_resources(m.read,m.base)
  self.assertEqual(r['missing_music'],[]);self.assertEqual(r['missing_buffs'],[])
  self.assertEqual(r['music_rows'][0]['prelude_enums'],[[0,5]])
  self.assertEqual(r['music_rows'][0]['rhythm_time'],10.)
  self.assertEqual(r['music_rows'][0]['qin_num'],1);self.assertEqual(r['music_rows'][0]['xiao_num'],0)
  self.assertEqual(r['music_rows'][0]['rhythm_partner_buff'],0)
  self.assertEqual(len(r['buff_rows']),15);self.assertLess(r['bytes_read'],20000)
 def test_budget_native_key_and_vector_corruption_fail(self):
  m=Memory()
  with self.assertRaises(ValueError):read_music_resources(m.read,m.base,byte_limit=10)
  m.put(0x15100000,struct.pack('<I',1))
  with self.assertRaisesRegex(ValueError,'key mismatch'):read_music_resources(m.read,m.base)
  m=Memory();m.put(m.music+0x20,struct.pack('<QQQ',0x13000000,0x13000001,0x13000001))
  with self.assertRaisesRegex(ValueError,'vector bounds'):read_music_resources(m.read,m.base)
  m=Memory();m.put(0x13000000+0x50,struct.pack('<f',float('nan')))
  with self.assertRaisesRegex(ValueError,'F32 duration'):read_music_resources(m.read,m.base)
 def test_no_unknown_expression_execution_and_owner_guard(self):
  m=Memory();m.put(0x15100000+0x28,struct.pack('<Q',0x17000000));m.put(0x17000000,bytes(0x68))
  r=read_music_resources(m.read,m.base)
  self.assertIn('unparsed',r['buff_rows'][0]['functions']['PersistFunc'])
  original=m.read;count=0
  def changed(p,n):
   nonlocal count
   if p==0x6ee5058:
    count+=1
    if count==2:return struct.pack('<Q',m.world+1)
   return original(p,n)
  with self.assertRaisesRegex(ValueError,'owner changed'):read_music_resources(changed,m.base)
if __name__=='__main__':unittest.main()
