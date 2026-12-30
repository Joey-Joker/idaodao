"""Canonical21row source validation and render-only immutable projection."""
import copy,unittest
import native_career_knack_text as text
class KnackTextTests(unittest.TestCase):
 def test_exact21_current_ui_malformed_rows_have_original_same_career_text(self):
  rows=text.rows();self.assertEqual(len(rows),21);self.assertEqual(sum(r['career']==11 for r in rows),3);self.assertEqual(sum(r['career']==13 for r in rows),18)
  for row in rows:
   self.assertTrue(row['text']);self.assertNotIn('效果描述',row['text']);self.assertEqual(row['group'],row['canonical_physical_id']);self.assertFalse(row['gameplay_status'].startswith('complete'))
 def test_render_uses_exact_name_and_old_text_no_caller_or_selection_mutation(self):
  row=text.contract(61503,11);data=dict(Name=row['name'],Tips=row['old_current_text'],selected=True,other={'x':4});old=copy.deepcopy(data);view=text.render(data)
  self.assertEqual(data,old);self.assertEqual(view['Tips'],row['text']);self.assertNotIn('短刀',view['Tips']);self.assertEqual(view['other'],data['other'])
  self.assertEqual(text.render(dict(data,Tips='Other text')),dict(data,Tips='Other text'));self.assertEqual(text.render(dict(data,Name='七杀')),dict(data,Name='七杀'))
 def test_original_variants_are_not_contradictorily_merged(self):
  rows={r['group']:r for r in text.rows()};r=rows[11416200]
  self.assertIn('消耗1点神韵',r['text']);self.assertTrue(any('不需要消耗神韵'in v['text']for v in r['variant_texts_not_merged']));self.assertNotIn('不需要消耗神韵',r['text'])
 def test_profile_selected_contract_cannot_change_committed_knack_groups_or_ids(self):
  p=dict(id=11,_description_semantics_enabled=True,_knack_deco_groups=[11241008],deco_ids=[11241008]);old=copy.deepcopy(p);r=text.selected_contracts(p);self.assertEqual([x['knack_id']for x in r],[61502]);self.assertEqual(p,old);self.assertEqual(text.selected_contracts(dict(p,id=13)),[])
 def test_lua_candidate_targets_proved_renderer_with_exact_guard_and_no_native_writes(self):
  source=text.lua_install();self.assertIn('q.AcupointTips',source);self.assertIn('row and tips==row.old',source);self.assertIn('return original(data,...)',source);self.assertIn('m.SetKnackTips==previous.wrapper',source)
  self.assertNotIn('Memory.',source);self.assertNotIn('NativeFunction',source);self.assertNotIn('0x1966',source);self.assertNotIn('封狼斩命中',source.split('text=')[1].split('}')[0])
if __name__=='__main__':unittest.main()
