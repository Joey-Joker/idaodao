from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_catalog.py');s=p.read_text(encoding='utf8').replace('quote,base_skills','quote,base_skills,ensure_open_boards')
s=s.replace("if __name__=='__main__'",''' def test_original_board_open_levels_no_pieces_and_unknown_ids(self):
  for level,ids in ((129,[]),(130,[1,2]),(131,[1,2]),(132,[1,2,3,4]),(134,[1,2,3,4,5,6])):
   original={};view=ensure_open_boards({'level':level},original)
   self.assertEqual(original,{})
   self.assertEqual([b['id'] for b in view['boards']],ids)
   self.assertTrue(all(len(b['slots'])==25 and not any(b['slots']) for b in view['boards']))
   self.assertEqual(base_skills(view),[])
  with self.assertRaises(ValueError):ensure_open_boards({'level':130},{'boards':[{'id':999,'slots':[]}]})
  with self.assertRaises(ValueError):ensure_open_boards({'level':130},{'boards':[{'id':1,'slots':[]},{'id':1,'slots':[]}]})
 def test_native_query_is_view_only_first_transition_persists_open_boards(self):
  import native_jingwei
  original={'bag':{'101':1}}
  plan=native_jingwei.quote({'level':130},original,{'mid':0x19fb,'action':'query'},0)
  self.assertEqual(plan['progress'],original);self.assertNotIn('boards',original)
  mounted=native_jingwei.quote({'level':130},original,{'mid':0x19ff,'action':'mount','board':1,'col':1,'row':0,'piece':101},0)
  self.assertEqual([b['id'] for b in mounted['progress']['boards']],[1,2])
  self.assertEqual(mounted['progress']['boards'][0]['slots'][1],101)
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
