"""Offline graph guards and exact duplicate source-catalog verification."""
from pathlib import Path
import json,re,sys,unittest
ROOT=Path(__file__).resolve().parent/'npc';sys.path.insert(0,str(ROOT))
from extract_npc_function_graph import build

def table(rows):return {'rows':rows}
def node(i,children=(),conditions=(),quest=0):
 return {'id':i,'attributes':{'iId':str(i),'iFunc_type':'1'},'arrays':{
  'child_idx':list(children),'cond_idx_lst':list(conditions),
  'questCond_lst':[{'attributes':{'iId':str(quest),'eIdType':'0'}}]}}
def graph(nodes,roots,conditions=()):
 entry={'id':10,'attributes':{},'arrays':{'func':roots}}
 return build([10],table([entry]),table([]),table(nodes),table(conditions),table([]))['10']

class ResourceTests(unittest.TestCase):
 def test_ancestor_requirement_cannot_be_bypassed(self):
  condition={'id':1,'attributes':{'iType':'18'},'arrays':{'data':[200,10,0,0]}}
  result=graph([node(100,[101],[1]),node(101)],[100],[condition])
  self.assertEqual(result['unconditional_leaves'],[])
  self.assertIn('unknown_condition_type:18',result['excluded'][0]['reasons'])
 def test_unknown_quest_and_missing_nodes_rejected(self):
  result=graph([node(100,quest=7)],[100,999])
  self.assertEqual(result['unconditional_leaves'],[])
  self.assertEqual(len(result['excluded']),2)
 def test_four_unconditional_roots_not_silently_truncated(self):
  result=graph([node(i) for i in range(100,104)],list(range(100,104)))
  self.assertEqual(result['unconditional_roots'],list(range(100,104)))
  self.assertTrue(result['over_protocol_function_limit'])
 def test_explicit_type_zero_is_unconditional(self):
  condition={'id':1,'attributes':{'iType':'0'},'arrays':{'data':[0,0,0,0]}}
  self.assertEqual(graph([node(100,conditions=[1])],[100],[condition])['unconditional_leaves'],[100])
 def test_binary_and_xml_function_catalogs_agree(self):
  binary=json.loads((ROOT/'npc_functions.json').read_text('utf8'))['rows']
  xml=json.loads((ROOT/'NpcFuncListTable.json').read_text('utf8'))['rows'];byid={r['id']:r for r in xml}
  self.assertEqual(len(binary),len(xml))
  for row in binary:
   other=byid[row['id']];a=other['attributes']
   normalized=re.sub(r'\r\n|[\r\n\t]',' ',row['text'])
   self.assertEqual((normalized,row['type'],row['params'],row['event_group_id']),
                    (a['szText'],int(a['iFunc_type']),other['arrays']['func_param'],int(a['iEvent_group_id'])))

if __name__=='__main__':unittest.main()
