import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from jingwei_protocol import data,scheme_data,decode_request
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
from emulate_empty_actor import CPU,OUTPUT
class CodecTests(unittest.TestCase):
 def test_minimal_and_nonempty(self):
  self.assertEqual(data({})[12:],bytes(8));self.assertEqual(scheme_data({})[12:],bytes(8))
  p=data({'bag':{'101':2},'boards':[{'id':1,'slots':[0,101,0]}]})
  self.assertEqual(struct.unpack('>30i',p[12:]),(1,2,101,1,1,0,101,0,*([0]*22)))
 def test_original_bag_semantics(self):
  packet=data({'bag':{'101':2,'201':7}})
  cpu=CPU(packet[12:]);result,used=cpu.run(0x3905c20)
  self.assertEqual((result,used),(0,len(packet)-12))
  # 335AC5F copies this structure to manager+2876. Original getter
  # 336E080 compares group*100+level against manager+287E+8*index,
  # so pair.second is pieceID; pair.first is the owned count.
  self.assertEqual(cpu.read(OUTPUT,4),2)
  self.assertEqual([(cpu.read(OUTPUT+4+8*i,4),cpu.read(OUTPUT+8+8*i,4)) for i in range(2)],[(2,101),(7,201)])
  # Interpret the actual native lookup over the decoded structure too.
  manager=OUTPUT+0x10000
  for i in range(0,0x11c0,4):cpu.write(manager+0x2876+i,cpu.read(OUTPUT+i,4),4)
  cpu.reg.update(rcx=manager,rdx=1,r8=1)
  cpu.write(cpu.reg['rsp'],0,8)
  found,_=cpu.run(0x336e080)
  self.assertEqual(found,0)
 def test_capacity(self):
  for p in ({'bag':{str(i):1 for i in range(451)}},{'boards':[{'id':i,'slots':[]} for i in range(10)]},{'boards':[{'id':1,'slots':[0]*26}]}):
   with self.assertRaises(ValueError):data(p)
  with self.assertRaises(ValueError):scheme_data({'schemes':[{'name':'x'*32}]})
 def test_owned_request(self):
  raw=struct.pack('>IIQQI',32,0x19fb,0,123,0x19fb)+bytes(4)
  self.assertEqual(decode_request(0x19fb,raw,123)['values'],[0])
  with self.assertRaises(ValueError):decode_request(0x19fb,raw,124)
 def test_original_decoders(self):
  for packet,codec in ((data({}),0x3905c20),(data({'bag':{'101':2},'boards':[{'id':1,'slots':[0,101,0]}]}),0x3905c20),(scheme_data({}),0x3b37360),(scheme_data({'schemes':[{'name':'测试','boards':[{'id':1,'slots':[0,101]}]}]}),0x3b37360)):
   cpu=CPU(packet[12:]);result,used=cpu.run(codec)
   self.assertEqual(result,0);self.assertEqual(used,len(packet)-12)
if __name__=='__main__':unittest.main()
