"""Actual saved original58D decoder interpreted offline;no native execution."""
from pathlib import Path
import hashlib,struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/mall'),str(ROOT/'static')]
from emulate_empty_actor import CPU,OUTPUT
import current_listen_static as original
from npc_protocol import NpcSpawn,build_npc_spawn
import native_xueyi_sister_source as sister

class SisterSourceTests(unittest.TestCase):
 def npc(self,**kw):return NpcSpawn(0x2000000001234,sister.TEMPLATE,100,200,300,name='雪衣妹妹',level=115,**kw)
 def test_exact_raw_source_dedicated_flag_model_not_quest_npc(self):
  row=sister.original_template();self.assertEqual(row['attributes']['dwNpcID'],'11113001')
  self.assertEqual(row['attributes']['enumNpcType'],'ET_SISTER');self.assertEqual(row['attributes']['m_bXYSisterNpc'],'TRUE')
  self.assertFalse(row['native_instance_created']);self.assertFalse(row['native_render_verified'])
  self.assertEqual(hashlib.sha256((ROOT/'static/skill_semantics/xueyi_sister_original_row.xml').read_bytes()).hexdigest(),sister.ROW_SHA256)
 def test_independent_original_sister_config_maps_same_template_and_preserves_raw_units(self):
  row=sister.original_config();self.assertEqual(row['attributes']['iNpcId'],'11113001')
  self.assertEqual(row['attributes']['iSisterExistBuffID'],'231004');self.assertFalse(row['inherit_ratio_unit_verified'])
  props={v['szAttrName']:v for v in row['common_inherit']}
  self.assertEqual(props['SpeedBack']['iSpecValue'],'500');self.assertEqual(props['MaxHP']['iAttrInheritRatio'],'1000')
 def test_original_decoder_eight_name_hp_variants_owner_template_and_no_puppet_disguise(self):
  owner=0x10000034fa033
  for name in('','妹','雪衣妹妹','SnowSister'):
   for hp in(None,(10000,10000)):
    with self.subTest(name=name,hp=hp):
     n=NpcSpawn(0x2000000001234,sister.TEMPLATE,100,200,300,name=name,level=115,hp=hp)
     packet=sister.build_candidate_spawn(n,owner);cpu=CPU(packet[12:])
     self.assertEqual(cpu.run(sister.SOURCES['npc_enter_decoder']),(0,len(packet)-12))
     self.assertEqual(cpu.read(OUTPUT+sister.NATIVE_OWNER_OFFSET,8),owner)
     self.assertEqual(cpu.read(OUTPUT+0x132,8),n.actor);self.assertEqual(cpu.read(OUTPUT+0x15a,4),sister.TEMPLATE)
     self.assertEqual(cpu.read(OUTPUT+0x4eec,1),0);self.assertEqual(cpu.read(OUTPUT+0x162,1),115)
     plain=build_npc_spawn(n);offset=213+len(name.encode('utf8'))+1-7+(8 if hp else 0)
     self.assertEqual(packet[:12+offset],plain[:12+offset]);self.assertEqual(packet[12+offset+8:],plain[12+offset+8:])
     if hp:self.assertEqual(cpu.read(OUTPUT+0x503e,4),10000)
 def test_native_image_is_original_encoder_input_and_owner_not_component_offset(self):
  image=sister.build_candidate_native_image(self.npc(),0x10000034fa033)
  self.assertEqual(len(image),0x5fc6);self.assertEqual(struct.unpack_from('<Q',image,0x53d6)[0],0x10000034fa033)
  self.assertEqual(image[0x1238:0x1240],bytes(8))
 def test_task_named_meimei_and_puppet_owner_cannot_substitute_for_original_source(self):
  for template in(10160045,2280,101,0):
   with self.assertRaises(ValueError):sister.build_candidate_spawn(NpcSpawn(0x2000000001234,template,0,0,0),0x10000034fa033)
  for owner in(0,-1,0x1f000000000123,0x2000000001234):
   with self.assertRaises(ValueError):sister.build_candidate_spawn(self.npc(),owner)
 def test_saved_original_exact_constructor_and_owner_instructions_match_source_claims(self):
  guards={0x1cefb01:'410fb685dd010000',0x1cf037d:'488d1594798103',
   0x66aea0:'488905311f2b06',0x36cb229:'ba18390000',
   0x1d0bbd1:'498b87d6530000',0x1d0bbd8:'4989842438120000',
   0x36cb49c:'498b9f38120000',0x3aee77b:'488b97d6530000',0x3aef096:'488d97d6530000'}
  for va,hexbytes in guards.items():self.assertEqual(original.rd(va,len(bytes.fromhex(hexbytes))).hex(),hexbytes,hex(va))

if __name__=='__main__':unittest.main(verbosity=2)
