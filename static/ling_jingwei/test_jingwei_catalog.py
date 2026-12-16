from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_jingwei_catalog import quote,base_skills,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards,ensure_open_boards
class Tests(unittest.TestCase):
 def test_upgrade_uses_real_costs_without_changing_input(self):
  initial={'bag':{'101':2}};plan=quote({'level':130},initial,{'action':'upgrade','target_id':102,'count':2},0)
  self.assertEqual(initial,{'bag':{'101':2}})
  self.assertEqual(plan['progress']['bag'],{'102':2});self.assertEqual(plan['costs'],{'bound_silver':100000})
  self.assertEqual(plan['materials'],[{'template_id':45000101,'count':2}])
 def test_mount_unmount_conserves_and_does_not_add_unowned(self):
  initial={'bag':{'101':2}}
  mounted=quote({'level':130},initial,{'action':'mount','board':1,'col':1,'row':0,'piece':101},0)['progress']
  self.assertEqual(initial,{'bag':{'101':2}});self.assertEqual(mounted['bag'],{'101':1})
  self.assertEqual(mounted['boards'][0]['slots'][1],101);self.assertEqual(base_skills(mounted),[4500101])
  unmounted=quote({'level':130},mounted,{'action':'unmount','board':1,'col':1,'row':0},0)['progress']
  self.assertEqual(unmounted['bag'],initial['bag']);self.assertFalse(any(unmounted['boards'][0]['slots']))
 def test_gates_and_wrong_types_are_atomic(self):
  original={'bag':{'101':1}};before=copy.deepcopy(original)
  for level,request in ((120,{'action':'upgrade','target_id':101}), (130,{'action':'mount','board':1,'col':0,'row':0,'piece':101}), (130,{'action':'mount','board':1,'col':1,'row':0,'piece':9999})):
   with self.assertRaises(ValueError):quote({'level':level},original,request,0)
  self.assertEqual(original,before)
 def test_scheme_lifecycle_conserves_owned_pieces(self):
  original={'bag':{'101':1},'boards':[{'id':1,'slots':[0,101]+[0]*23}]}
  created=quote({'level':130},original,{'action':'scheme_create','name':'方案一'},0)['progress']
  self.assertNotIn('schemes',original)
  created=quote({'level':130},created,{'action':'scheme_create','name':'临时'},0)['progress']
  empty=quote({'level':130},created,{'action':'unmount','board':1,'col':1,'row':0},0)['progress']
  switched=quote({'level':130},empty,{'action':'scheme_switch','index':0},0)['progress']
  self.assertEqual(switched['bag'],{'101':1});self.assertEqual(base_skills(switched),[4500101])
  renamed=quote({'level':130},switched,{'action':'scheme_rename','index':0,'name':'方案二'},0)['progress']
  self.assertEqual(renamed['schemes'][0]['name'],'方案二')
  deleted=quote({'level':130},renamed,{'action':'scheme_delete','index':1},0)['progress']
  self.assertEqual(len(deleted['schemes']),1);self.assertEqual(deleted['boards'],switched['boards'])
 def test_scheme_missing_owned_piece_rejected_without_mutation(self):
  progress={'bag':{},'schemes':[{'name':'x','boards':[{'id':1,'slots':[0,101]+[0]*23}]}]}
  before=copy.deepcopy(progress)
  with self.assertRaises(ValueError):quote({'level':130},progress,{'action':'scheme_switch','index':0},0)
  self.assertEqual(progress,before)
 def test_breakdown_uses_exact_resource_reward_and_count(self):
  original={'bag':{'101':3}}
  plan=quote({'level':130},original,{'action':'breakdown','pieces':[{'piece':101,'count':2}]},0)
  self.assertEqual(plan['progress']['bag'],{'101':1})
  self.assertEqual(plan['grants'],[{'template_id':45100001,'count':2,'flags':1}])
  self.assertEqual(plan['costs'],{});self.assertEqual(original,{'bag':{'101':3}})
  with self.assertRaises(ValueError):quote({'level':130},original,{'action':'breakdown','pieces':[{'piece':101,'count':4}]},0)
 def test_upgrade_cost_is_current_level_not_target_and_first_level_import_only(self):
  plan=quote({'level':130},{'bag':{'102':1}},{'action':'upgrade','target_id':103},0)
  self.assertEqual(plan['costs'],{'bound_silver':50000})
  self.assertEqual(plan['materials'],[{'template_id':45000101,'count':1}])
  self.assertEqual(plan['progress']['bag'],{'103':1})
  with self.assertRaises(ValueError):quote({'level':130},{},{'action':'upgrade','target_id':101},0)
 def test_active_scheme_records_current_mount_layout(self):
  created=quote({'level':130},{'bag':{'101':1}},{'action':'scheme_create','name':'当前'},0)['progress']
  mounted=quote({'level':130},created,{'action':'mount','board':1,'col':1,'row':0,'piece':101},0)['progress']
  self.assertEqual(mounted['active_scheme'],0)
  self.assertEqual(mounted['schemes'][0]['boards'],mounted['boards'])
  switched=quote({'level':130},mounted,{'action':'scheme_switch','index':0},0)['progress']
  self.assertEqual(switched['boards'],mounted['boards']);self.assertEqual(switched['bag'],{})
 def test_scheme_delete_keeps_last_and_protects_current_layout(self):
  created=quote({'level':130},{},{'action':'scheme_create','name':'保留'},0)['progress']
  with self.assertRaises(ValueError):quote({'level':130},created,{'action':'scheme_delete','index':0},0)
  created=quote({'level':130},created,{'action':'scheme_create','name':'当前'},0)['progress']
  with self.assertRaises(ValueError):quote({'level':130},created,{'action':'scheme_delete','index':1},0)
  removed=quote({'level':130},created,{'action':'scheme_delete','index':0},0)['progress']
  self.assertEqual(removed['active_scheme'],0);self.assertEqual(removed['schemes'][0]['name'],'当前')
 def test_original_board_open_levels_no_pieces_and_unknown_ids(self):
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
if __name__=='__main__'                       :unittest.main()
