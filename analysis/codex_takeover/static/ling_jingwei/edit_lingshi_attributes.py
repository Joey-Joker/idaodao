from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_lingshi_equipment.py');s=p.read_text(encoding='utf8').replace('from lingshi_equipment import quote_equip','from lingshi_equipment import quote_equip,attribute_sources')
s=s.replace("if __name__=='__main__'",''' def test_equipped_attributes_are_native_ids_with_original_refine_multiplier(self):
  row=item(11,0,52);row['lingshi']['refine']=200;row['lingshi']['entries'][0]['refine']=100
  sources=attribute_sources([row])
  self.assertEqual([(r['attribute_id'],r['scale_numerator'],r['scale_denominator']) for r in sources],[(8102012,1200,1000),(8101012,1100,1000),(8101022,1000,1000)])
  self.assertEqual(attribute_sources([item(11,23)]),[])
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
