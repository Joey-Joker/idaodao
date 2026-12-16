from pathlib import Path
p=Path('analysis/codex_takeover/native_lingshi_catalog.py');s=p.read_text(encoding='utf8').replace("'quality_scope':'identified GREEN/BLUE only',","'quality_scope':'identified GREEN/BLUE only',\n 'entry_order':'higher fixed quality selected before lower quality',").replace("skills=[],response=b''","skills=[],response=[]");p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_catalog.py');s=p.read_text(encoding='utf8').replace("forge_plan({'level':120},111,b'x')","forge_plan({'level':120},111,b'x',power_for_skills=lambda ids:len(ids)*10)").replace("{'bound_silver':250000}","{'silver_total':250000}")
s=s.replace("if __name__=='__main__'",''' def test_offline_forge_batch_ext_validity_atomic_failures_and_replay(self):
  from native_lingshi_catalog import quote
  role={'level':120,'actor_id':123,'lingshi_seed':b'fixed-server-seed','lingshi_power_for_skills':lambda ids:len(ids)*10}
  original={};request={'action':'forge','forge_id':111,'count':30}
  plan=quote(role,original,request,12.5);self.assertEqual(original,{})
  self.assertEqual(plan,quote(role,original,request,12.5))
  items=[r for r in plan['grants'] if 'lingshi' in r];self.assertEqual(len(items),30)
  for item in items:
   ext=item['lingshi'];validate_template_item(item['template_id'],ext)
   self.assertEqual(ext['lingli'],10*(len(ext['entries'])+1))
   groups=[next(r['iEntryGroupId'] for r in tables()['LingshiEntryTable'] if int(r['iEntryId'])==sub['id']) for sub in ext['entries']]
   self.assertEqual(len(groups),len(set(groups)))
  self.assertEqual(plan['costs'],{'silver_total':7500000})
  self.assertEqual(plan['materials'],[{'template_id':3333001,'count':90}])
  self.assertEqual(plan['progress']['forge_serial'],1)
  self.assertEqual(plan['response_after_grants']['equipment_count'],30)
  for invalid in ({'action':'forge','forge_id':141},{'action':'forge','forge_id':111,'count':31}):
   with self.assertRaises(ValueError):quote(role,original,invalid,12.5)
  with self.assertRaises(ValueError):quote({'level':120},original,request,12.5)
  self.assertEqual(original,{})
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
