from pathlib import Path
import sys,unittest
HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE/'static/mall'))
import lingshi_protocol as p
from emulate_empty_actor import CPU,OUTPUT
class Tests(unittest.TestCase):
 def test_native_item_full(self):
  row=dict(main_attr=8102012,refine=30,identified=1,lingli=1400,entries=[{'id':101,'refine':12},{'id':102,'refine':13}])
  raw=p.item(row);c=CPU(raw);self.assertEqual(c.run(0x3926cc0),(0,len(raw)))
  self.assertEqual(c.read(OUTPUT,4),8102012);self.assertEqual(c.read(OUTPUT+4,2),30);self.assertEqual(c.read(OUTPUT+7,4),1400)
  self.assertEqual(c.read(OUTPUT+13,4),101)
  decoded,used=p.read_item(raw);self.assertEqual(used,len(raw));self.assertEqual(decoded['entries'],row['entries'])
 def test_native_data_empty_and_slots(self):
  for state in ({},{'slots':{str(i):i for i in range(12)}}):
   packet=p.data(state);c=CPU(packet[12:]);self.assertEqual(c.run(0x3b55990),(0,len(packet)-12))
 def test_bounds(self):
  with self.assertRaises(ValueError):p.item({'entries':[{'id':1}]*6})
  with self.assertRaises(ValueError):p.read_item(bytes(12))
 def test_forge_result_original_decoder(self):
  from lingshi_protocol import forge_response
  for sids in ([],[0x7000000000009991,0x7000000000009992],list(range(1,31))):
   packet=forge_response(sids,4)
   cpu=CPU(packet[12:]);ret,used=cpu.run(0x3b53d20)
   self.assertEqual((ret,used),(0,len(packet)-12))
   self.assertEqual(cpu.read(OUTPUT+4,4),len(sids));self.assertEqual(cpu.read(OUTPUT+0xf8,4),4)
   for i,sid in enumerate(sids):self.assertEqual(cpu.read(OUTPUT+8+8*i,8),sid)
 def test_forge_request_adapter_and_original_decoder(self):
  import native_lingshi,struct
  raw_body=struct.pack('>BBBi',1,1,0,3)
  cpu=CPU(raw_body);ret,used=cpu.run(0x3940e60)
  self.assertEqual((ret,used),(0,7));self.assertEqual(cpu.read(OUTPUT+3,4),3)
  raw=struct.pack('>IIQQI',35,0x206c,0,123,0x206c)+raw_body
  self.assertEqual(native_lingshi.decode_request(raw,123),{'mid':0x206c,'action':'forge','forge_id':111,'count':3})
  raw=raw[:-7]+struct.pack('>BBBi',0,1,0,3)
  with self.assertRaises(ValueError):native_lingshi.decode_request(raw,123)
 def test_mix_wire_compact_choices_original_decoders(self):
  import struct
  actor=0x1000000004354
  for mid,body,leaf,fields in (
      (p.MIX_REQ,struct.pack('>IIi',2,7,5),0x3b54ac0,{'left':2,'right':7,'coins':5}),
      *((p.MIX_CFM,struct.pack('>i',i),0x38f24d0,{'selection':i}) for i in range(3))):
   raw=struct.pack('>IIQQI',28+len(body),mid,0,actor,mid)+body
   self.assertEqual(p.decode_request(mid,raw,actor),dict(fields,mid=mid))
   self.assertEqual(CPU(body).run(leaf),(0,len(body)))
  choices=[
      dict(main_attr=8102015,identified=1,lingli=1000+i,entries=[dict(id=1416+i,refine=10+i)])
      for i in range(3)]
  preview=p.mix_preview(4020509,choices)
  cpu=CPU(preview[12:]);self.assertEqual(cpu.run(0x3b54c70),(0,len(preview)-12))
  self.assertEqual(cpu.read(OUTPUT+4,4),4020509)
  self.assertEqual([cpu.read(OUTPUT+pos+7,4) for pos in (8,0x33,0x5e)],[1000,1001,1002])
  self.assertEqual([cpu.read(OUTPUT+pos+13,4) for pos in (8,0x33,0x5e)],[1416,1417,1418])
  pending=p.data({'pending_mix':{'template_id':4020509,'choices':choices},'slots':{'0':2}})
  body=pending[12:]
  self.assertEqual(body[4:5],b'\1')
  self.assertEqual(body[5:5+len(preview)-16],preview[16:])
  cpu=CPU(body)
  self.assertEqual(cpu.run(0x3b55990),(0,len(body)))
  self.assertEqual(cpu.read(OUTPUT+5,4),4020509)
  self.assertEqual([cpu.read(OUTPUT+pos+7,4) for pos in (9,0x34,0x5f)],[1000,1001,1002])
  self.assertNotEqual(CPU(body[:-1]).run(0x3b55990)[0],0)
  packet=p.mix_result(actor)
  cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x38f5fd0),(0,len(packet)-12))
  self.assertEqual(cpu.read(OUTPUT+4,8),actor)
  for mid,body in ((p.MIX_REQ,struct.pack('>IIi',2,2,0)),(p.MIX_REQ,struct.pack('>IIi',2,7,-1)),
      (p.MIX_CFM,struct.pack('>i',3)), (p.MIX_CFM,bytes(3))):
   with self.assertRaises(ValueError):
    p.decode_request(mid,struct.pack('>IIQQI',28+len(body),mid,0,actor,mid)+body,actor)
 def test_orange_reidentify_request_and_error_original_decoders(self):
  import native_lingshi,struct
  mid,actor=0x2080,123
  body=struct.pack('>Iii',7,1416,1436)
  cpu=CPU(body)
  self.assertEqual(cpu.run(0x38f9c40),(0,12))
  self.assertEqual([cpu.read(OUTPUT+i,4) for i in (0,4,8)],[7,1416,1436])
  raw=struct.pack('>IIQQI',28+len(body),mid,0,actor,mid)+body
  request=native_lingshi.decode_request(raw,actor)
  self.assertEqual(request,dict(mid=mid,action='reidentify',container=2,slot=7,old_entry=1416,new_entry=1436))
  packet=native_lingshi.failure(request,'no silver')
  self.assertEqual(struct.unpack_from('>I',packet,4),(0x2081,))
  cpu=CPU(packet[12:])
  self.assertEqual(cpu.run(0x3935220),(0,8))
  self.assertEqual(cpu.read(OUTPUT,4),(-120008)&0xffffffff)
  self.assertEqual(cpu.read(OUTPUT+4,4),7)
if __name__=='__main__'  :unittest.main()

