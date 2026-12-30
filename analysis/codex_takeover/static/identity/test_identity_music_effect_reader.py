"""Fake memory tests only; next-batch reader never opens a real process."""
import struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_music_effect_reader as reader
class Memory:
 def __init__(self):
  self.mem={};self.base=0x400000;self.world=0x10000000;self.manager=0x11000000
  self.put(0x6ee5058,struct.pack('<Q',self.world));self.put(self.world+0x2f0,struct.pack('<Q',self.manager))
  header=bytearray(24);struct.pack_into('<QI',header,8,0x12000000,1);self.put(self.manager+0x90,header)
  self.put(0x12000000,struct.pack('<Q',0x13000000))
  self.defs=[(900001,340016),(900002,340022),(900003,340023),(340088,99988),(340089,99989),(340016,1)]
  for i,(bid,group)in enumerate(self.defs):
   node=0x13000000+i*0x100;row=0x14000000+i*0x100
   self.put(node,struct.pack('<I4xQQ',bid,row,node+0x100 if i+1<len(self.defs)else 0))
   raw=bytearray(192);struct.pack_into('<I',raw,0,bid);struct.pack_into('<ii',raw,0x70,group,1);self.put(row,raw)
 def put(self,p,b):
  for i,v in enumerate(b):self.mem[p+i]=v
 def read(self,p,n):return bytes(self.mem[p+i]for i in range(n))
class Tests(unittest.TestCase):
 def test_group_is_not_id_and_child_scope_is_exact(self):
  m=Memory()
  with patch.object(reader,'read_identity_skills',return_value={'rows':[]})as skills:
   out=reader.read_music_effect_resources(m.read,m.base)
  self.assertEqual(out['buff_group_to_actual_ids'],{'340016':[900001],'340022':[900002],'340023':[900003]})
  self.assertEqual({r['id']for r in out['buff_rows']},{900001,900002,900003,340088,340089})
  self.assertEqual(out['missing_buff_ids'],[]);self.assertEqual(out['missing_buff_groups'],[])
  self.assertEqual(skills.call_args.args[2],list(reader.CHILD_SKILLS));self.assertEqual(skills.call_args.kwargs['full_ids'],reader.CHILD_SKILLS)
  self.assertLess(out['bytes_read'],10000)
 def test_budget_key_mismatch_and_unknown_expression_remain_explicit(self):
  m=Memory()
  with self.assertRaises(ValueError):reader.read_music_effect_resources(m.read,m.base,byte_limit=10)
  m.put(0x14000000,struct.pack('<I',1))
  with self.assertRaisesRegex(ValueError,'key mismatch'):reader.read_music_effect_resources(m.read,m.base)
  m=Memory();m.put(0x14000000+0x28,struct.pack('<Q',0x15000000));m.put(0x15000000,bytes(0x68))
  with patch.object(reader,'read_identity_skills',return_value={'rows':[]}):out=reader.read_music_effect_resources(m.read,m.base)
  self.assertIn('unparsed',out['buff_rows'][0]['functions']['PersistFunc'])
 def test_bounded_expression_error_and_owner_change_after_children(self):
  m=Memory();p=0x15000000;raw=bytearray(0x68);struct.pack_into('<Q',raw,0,m.base+0x556fbf8-0x400000)
  struct.pack_into('<QQQ',raw,0x50,p+0x100,p+0x101,p+0x101);m.put(p,raw);m.put(0x14000000+0x28,struct.pack('<Q',p))
  with patch.object(reader,'read_identity_skills',return_value={'rows':[]}):out=reader.read_music_effect_resources(m.read,m.base)
  self.assertEqual(out['expression_errors'][0]['id'],900001)
  def change(*args,**kwargs):m.put(0x6ee5058,struct.pack('<Q',m.world+1));return {'rows':[]}
  m=Memory()
  with patch.object(reader,'read_identity_skills',side_effect=change),self.assertRaisesRegex(ValueError,'during skill read'):
   reader.read_music_effect_resources(m.read,m.base)
 def test_only_optional_hunter_exact_literal_and_separate_outputs(self):
  m=Memory();node=0x13000600;row=0x14000600
  m.put(0x13000500+16,struct.pack('<Q',node));m.put(node,struct.pack('<I4xQQ',100015,row,0))
  raw=bytearray(192);struct.pack_into('<I',raw,0,100015);struct.pack_into('<ii',raw,0x70,99,1);m.put(row,raw)
  with patch.object(reader,'read_identity_skills',return_value={'rows':[]}):
   default=reader.read_music_effect_resources(m.read,m.base)
   extra=reader.read_music_effect_resources(m.read,m.base,extra_exact_buff_ids=(100015,))
  self.assertEqual(default['requested_extra_exact_buff_ids'],[]);self.assertEqual(default['extra_exact_buff_rows'],[])
  self.assertNotIn(100015,[r['id']for r in default['buff_rows']])
  self.assertEqual(extra['requested_buff_ids'],list(reader.BUFF_IDS));self.assertEqual(extra['requested_extra_exact_buff_ids'],[100015])
  self.assertEqual(extra['missing_extra_exact_buff_ids'],[]);self.assertEqual(extra['buff_group_to_actual_ids'],default['buff_group_to_actual_ids'])
  found=extra['extra_exact_buff_rows'][0]
  self.assertEqual(found['id'],100015);self.assertEqual(len(bytes.fromhex(found['raw'])),192)
  self.assertEqual(found['matches'],dict(exact_id=False,extra_exact_id=True,group_literal=None))
  self.assertEqual(set(found['functions']),set(reader.FUNCTIONS))
  for invalid in((100016,),(100015,100015),(340016,),[100015],(True,),(100015.0,)):
   with self.assertRaisesRegex(ValueError,'extra exact Buff scope'):reader.read_music_effect_resources(m.read,m.base,extra_exact_buff_ids=invalid)
if __name__=='__main__':unittest.main()
