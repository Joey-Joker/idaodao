import sys,struct,copy,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
from emulate_empty_actor import CPU,OUTPUT
import native_jingwei
class Tests(unittest.TestCase):
 def test_native_breakdown_codec_count_triples_and_refund(self):
  body=struct.pack('>iiii',1,0,102,2)
  cpu=CPU(body);ret,used=cpu.run(0x3b78220)
  self.assertEqual((ret,used),(0,16));self.assertEqual(cpu.read(OUTPUT+8,4),102);self.assertEqual(cpu.read(OUTPUT+12,4),2)
  raw=struct.pack('>IIQQI',28+len(body),0x1a03,0,123,0x1a03)+body
  command=native_jingwei.decode_request(raw,123)
  original={'bag':{'102':2}}
  plan=native_jingwei.quote({'level':130},original,command,0)
  self.assertEqual(original,{'bag':{'102':2}});self.assertEqual(plan['progress']['bag'],{})
  self.assertEqual(plan['wallet_grants'],{'bound_silver':100000})
  self.assertEqual(plan['grants'],[{'template_id':45100001,'count':4,'flags':1}])
 def test_on_board_upgrade_keeps_position_current_cost_and_updates_plan(self):
  board={'id':1,'slots':[0,102]+[0]*23}
  original={'bag':{},'boards':[board],'active_scheme':0,'schemes':[{'name':'当前','boards':[copy.deepcopy(board)]}]}
  body=struct.pack('>iii',1,1,0);raw=struct.pack('>IIQQI',40,0x1a09,0,123,0x1a09)+body
  request=native_jingwei.decode_request(raw,123)
  plan=native_jingwei.quote({'level':130},original,request,0)
  self.assertEqual(original['boards'][0]['slots'][1],102)
  self.assertEqual(plan['progress']['boards'][0]['slots'][1],103)
  self.assertEqual(plan['progress']['schemes'][0]['boards'],plan['progress']['boards'])
  self.assertEqual(plan['skills'],[4500103]);self.assertEqual(plan['costs'],{'bound_silver':50000})
  self.assertEqual(plan['materials'],[{'template_id':45000101,'count':1}])
 def test_referenced_other_scheme_and_empty_cell_fail_without_changes(self):
  board={'id':1,'slots':[0,101]+[0]*23}
  original={'bag':{},'boards':[board],'active_scheme':0,'schemes':[{'name':'当前','boards':[copy.deepcopy(board)]},{'name':'备用','boards':[copy.deepcopy(board)]}]};before=copy.deepcopy(original)
  for command in ({'mid':0x1a09,'action':'upgrade_on_board','board':1,'col':1,'row':0},{'mid':0x1a09,'action':'upgrade_on_board','board':1,'col':2,'row':0}):
   with self.assertRaises(ValueError):native_jingwei.quote({'level':130},original,command,0)
  self.assertEqual(original,before)
if __name__=='__main__':unittest.main()
