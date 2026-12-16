from pathlib import Path
import hashlib,json,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE/'static'),str(CORE/'static/mall')]
import current_listen_static as n
import emulate_empty_actor as em
class NativeAutoSelectTests(unittest.TestCase):
 def test_source_guards_and_exact_literal_semantics(self):
  d=json.loads((CORE/'static/learning/native_autoselect_proof.json').read_bytes())
  for row in d['guards']:
   b=n.rd(int(row['va'],16),row['size']);self.assertEqual(b.hex(),row['bytes']);self.assertEqual(hashlib.sha256(b).hexdigest(),row['sha256'])
  self.assertEqual(n.string(0x5352E90),'AutoSelectCharacter_1')
  self.assertEqual(n.string(0x5352EA8),'AutoSelectCharacter0')
  ins=next(n.MD.disasm(n.rd(0x6AD3A3,10),0x6AD3A3));self.assertEqual(ins.operands[1].imm&0xffffffff,0xffffffff)
  self.assertEqual(n.rd(0x63EEDF8,4),b'\1\0\0\0')
 def test_config_root_getter_and_original_text_delimiters(self):
  self.assertEqual(int.from_bytes(n.rd(0x534ECD8,8),'little'),0x69D1C0)
  self.assertEqual(n.string(0x51E4948),'XYGameServer.fcf')
  self.assertEqual(n.string(0x56C5DC0),'AutoSelectCharacter')
  self.assertEqual(n.rd(0x535DFBC,3),b'%d\0')
  self.assertEqual(n.rd(0x5364750,6),b'{};\0=\0')
 def test_original_cpu_index2_reads_third_native_rid_without_rebasing(self):
  class Stop(Exception):pass
  original=em.instruction
  def instruction(va):
   if va==0x265F53E:raise Stop
   return original(va)
  for index in(0,1,2):
   cpu=em.CPU(b'');cpu.put('ecx',index)
   rd=cpu.read
   def read(a,size):
    if a==0x67EFA28:return 0
    if a==0x6423FEC+index*0x1348:return 281475032260657+index
    return rd(a,size)
   cpu.read=read
   with patch.object(em,'instruction',instruction),self.assertRaises(Stop):cpu.run(0x265F510)
   self.assertEqual(cpu.read(cpu.get('rsp')+0x24,8),281475032260657+index)
   self.assertEqual(cpu.calls,[])
if __name__=='__main__':unittest.main()
