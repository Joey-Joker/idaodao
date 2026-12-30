from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_catalog.py')
s=p.read_text(encoding='utf-8');s=s.replace("if __name__=='__main__'",''' def test_scheme_lifecycle_conserves_owned_pieces(self):
  original={'bag':{'101':1},'boards':[{'id':1,'slots':[0,101]+[0]*23}]}
  created=quote({'level':130},original,{'action':'scheme_create','name':'方案一'},0)['progress']
  self.assertNotIn('schemes',original)
  empty=quote({'level':130},created,{'action':'unmount','board':1,'col':1,'row':0},0)['progress']
  switched=quote({'level':130},empty,{'action':'scheme_switch','index':0},0)['progress']
  self.assertEqual(switched['bag'],{'101':1});self.assertEqual(base_skills(switched),[4500101])
  renamed=quote({'level':130},switched,{'action':'scheme_rename','index':0,'name':'方案二'},0)['progress']
  self.assertEqual(renamed['schemes'][0]['name'],'方案二')
  deleted=quote({'level':130},renamed,{'action':'scheme_delete','index':0},0)['progress']
  self.assertEqual(deleted['schemes'],[]);self.assertEqual(deleted['boards'],switched['boards'])
 def test_scheme_missing_owned_piece_rejected_without_mutation(self):
  progress={'bag':{},'schemes':[{'name':'x','boards':[{'id':1,'slots':[0,101]+[0]*23}]}]}
  before=copy.deepcopy(progress)
  with self.assertRaises(ValueError):quote({'level':130},progress,{'action':'scheme_switch','index':0},0)
  self.assertEqual(progress,before)
if __name__=='__main__' ''')
p.write_text(s,encoding='utf-8')
