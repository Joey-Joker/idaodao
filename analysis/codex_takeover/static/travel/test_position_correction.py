from pathlib import Path
import json,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from static.travel.position_correction import build_physical_correction
from emulate_empty_actor import CPU,OUTPUT

class PositionCorrectionTests(unittest.TestCase):
 def test_original_bc_sync_decoder_preserves_xyz_status_and_reason(self):
  actor=281475032260659;evidence=[]
  for xyz in ((0,0,0),(269200,362800,6340),(0x123456,0xabcdef,0xffffff)):
   packet=build_physical_correction(actor,*xyz,7);body=packet[12:]
   self.assertEqual(len(packet),32)
   self.assertEqual(packet[4:12],bytes.fromhex('0000000f0000000f'))
   cpu=CPU(body);self.assertEqual(cpu.run(0x3be1fe0),(0,20))
   self.assertEqual(cpu.read(OUTPUT,8),actor)
   decoded=[cpu.read(OUTPUT+8+i*3,1)*65536+cpu.read(OUTPUT+9+i*3,2) for i in range(3)]
   self.assertEqual(decoded,list(xyz));self.assertEqual(cpu.read(OUTPUT+17,1),7)
   self.assertEqual(cpu.read(OUTPUT+18,1),3);self.assertEqual(cpu.read(OUTPUT+19,1),13)
   for n in range(20):self.assertNotEqual(CPU(body[:n]).run(0x3be1fe0)[0],0)
   evidence.append(dict(xyz=xyz,decoder='0x3be1fe0',bytes=len(body),decoded=decoded,status=3,reason=13,truncated_rejected=20))
  (Path(__file__).parent/'position_codec_validation.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
 def test_negative_or_ambiguous_physical_coordinates_are_not_wrapped(self):
  for xyz in ((-1,0,0),(0,0,-1),(0,0,0x1000000),(1.,2,3),(True,2,3)):
   with self.assertRaises(ValueError):build_physical_correction(1,*xyz)
  for layer in (-1,128,True):
   with self.assertRaises(ValueError):build_physical_correction(1,1,2,3,layer)

if __name__=='__main__':unittest.main()
