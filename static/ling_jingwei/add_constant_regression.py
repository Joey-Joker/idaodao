from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/edit_lingshi_attributes.py');s=p.read_text(encoding='utf8').replace('(8102012,10200,10000),(8101012,10100,10000),(8101022,10000,10000)','(8102012,1200,1000),(8101012,1100,1000),(8101022,1000,1000)');p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_lingshi_equipment.py');s=p.read_text(encoding='utf8').replace("if __name__=='__main__'",''' def test_original_refine_divisor_from_shipped_constant(self):
  import struct
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
  from inspect_native import m
  divisor=struct.unpack('<f',m.rd(0x582fd98,4))[0]
  self.assertEqual(divisor,1000.0)
  row=item(11,0,52);row['lingshi']['refine']=200
  main=attribute_sources([row])[0]
  self.assertEqual(main['scale_numerator']/main['scale_denominator'],1+200/divisor)
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
