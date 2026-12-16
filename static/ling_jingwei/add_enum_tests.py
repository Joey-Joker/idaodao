from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_catalog.py')
s=p.read_text(encoding='utf-8').replace('RandomStream,forge_plan','RandomStream,forge_plan,enum_quality,enum_slot,validate_template_item')
s=s.replace("if __name__=='__main__'",''' def test_native_enum_domains_and_template_extension_validation(self):
  from lingshi_protocol import validate_item
  self.assertEqual(enum_quality('E_LINGSHI_QUALITY_TYPE_GREEN'),1)
  self.assertEqual(enum_quality('E_LINGSHI_QUALITY_ENTRY_TYPE_ORANGE',True),5)
  self.assertEqual(enum_slot('E_LINGSHI_SLOT_TYPE_SUNSET_1'),4)
  self.assertEqual(enum_slot('E_LINGSHI_SLOT_TYPE_NIGHT_4'),11)
  row={'main_attr':8102012,'refine':0,'identified':1,'lingli':15,'refining':0,'entries':[{'id':1012,'refine':0},{'id':1022,'refine':0}]}
  self.assertEqual(validate_template_item(4020501,row),row)
  for patch in ({'identified':True},{'refining':2},{'refine':65536},{'lingli':-1}):
   with self.assertRaises(ValueError):validate_item({**row,**patch})
  with self.assertRaises(ValueError):validate_template_item(4020501,{**row,'main_attr':8102013})
  with self.assertRaises(ValueError):validate_template_item(4020501,{**row,'entries':[{'id':12,'refine':0}]})
if __name__=='__main__' ''')
p.write_text(s,encoding='utf8')
