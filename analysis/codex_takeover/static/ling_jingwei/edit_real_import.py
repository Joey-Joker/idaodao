from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_items.py');s=p.read_text(encoding='utf8').replace("if __name__=='__main__'",''' def test_current_420_original_item_rules_and_clicked_card(self):
  from build_item_rules import audit
  import json
  source=Path(__file__).parent/'item_rows.json'
  rows=json.loads(source.read_text(encoding='utf8'));self.assertEqual(len(rows),420)
  rules=items.item_rules();self.assertEqual(len(rules),420)
  for row in rows:self.assertEqual(audit(row),rules[str(row['id'])])
  plan=items.quote_import_item({'level':130},{},45000101)
  self.assertEqual(plan['progress']['bag'],{'101':1})
  self.assertEqual(plan['materials'],[{'template_id':45000101,'count':1}]);self.assertEqual(plan['costs'],{})
  bad=copy.deepcopy(rows[0]);bad['other_effect']+=' ExtraUnverifiedEffect()'
  with self.assertRaises(ValueError):audit(bad)
  bad=copy.deepcopy(rows[0]);bad['cost_item_id']=1
  with self.assertRaises(ValueError):audit(bad)
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
