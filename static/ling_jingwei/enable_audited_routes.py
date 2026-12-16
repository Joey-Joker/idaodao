from pathlib import Path
p=Path('analysis/codex_takeover/jingwei_items.py');s=p.read_text(encoding='utf8').replace("if type(count) is not int or count!=1 or type(flags) is not int or flags!=0:","if type(count) is not int or count!=1 or type(flags) is not int or flags not in (0,1):");p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/native_jingwei.py');s=p.read_text(encoding='utf8').replace('REQUESTS=(0x19fb,0x8a17)','REQUESTS=(0x19fb,0x19ff,0x1a01,0x8a17,0x8a19,0x8a1b,0x8a1d,0x8a1f)').replace('with separately gated numeric mutations.','with audited deterministic numeric mutations.').replace('New mutation routes must be enabled\nonly after the runtime UI packet is correlated with the named action.','Mount/unmount/plan routes use the original sender field order; their runtime\nUI behavior is still subject to integration acceptance. Upgrade19FD remains disabled.').replace('# This normalizer is not enabled as a network route before a live click audit.','# Remaining source-transfer fields are rejected until independently audited.')
p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_items.py');s=p.read_text(encoding='utf8').replace("{'guid':123,'flags':1}","{'guid':123,'flags':2}")
s=s.replace(" def test_numeric_sender_fields_keep_source_gate",''' def test_bound_clicked_stack_consumes_its_guid_only(self):
  role={'level':130,'inventory':[{'template_id':45000101,'guid':123,'container':2,'position':23,'count':2,'flags':1,'subtype':0},{'template_id':45000101,'guid':124,'container':2,'position':24,'count':3,'flags':0,'subtype':0}]}
  before=copy.deepcopy(role)
  plan=items.quote_import_item(role,{},45000101,flags=1,guid=123)
  self.assertEqual(plan['consumes'],[{'guid':123,'count':1}]);self.assertEqual(plan['materials'],[])
  self.assertEqual(plan['progress']['bag'],{'101':1});self.assertEqual(role,before)
  with self.assertRaises(ValueError):items.quote_import_item(role,{},45000101,flags=0,guid=123)
 def test_numeric_sender_fields_keep_source_gate''');p.write_text(s,encoding='utf8')
