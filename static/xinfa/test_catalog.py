"""Original-resource cost/gate regression tests, without reading real saves."""
import sys,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import xinfa_catalog as c
from native_xinfa import quote

class CostTests(unittest.TestCase):
 def test_old_per_level_exp_cap_and_cost(self):
  self.assertEqual(c.threshold(501,1),10)
  self.assertEqual(c.threshold(501,2),20)
  row={'id':501,'level':1,'exp':10,'cycle':0}
  p={'bag':{'0':row}}
  q=quote({'level':130},p,{'mid':0x459d,'position':0,'exp':10},0)
  self.assertEqual(q['costs'],{'xiuwei':10})
  self.assertEqual(q['progress']['bag']['0']['level'],2)
  self.assertEqual(q['progress']['bag']['0']['exp'],0)
  self.assertEqual(p['bag']['0']['level'],1)
  with self.assertRaises(ValueError):c.old_upgrade(row,-1)
  with self.assertRaises(ValueError):c.old_upgrade(row,c.remaining_to_cap(row)+1)
  with self.assertRaises(ValueError):c.old_breakthrough(row)
  ready=dict(row,level=30,exp=0)
  with self.assertRaises(ValueError):c.old_breakthrough(ready)
  ready['node_levels']={f'1010:{p}':1 for p in (0,2,4,6,8)}
  self.assertEqual(c.old_breakthrough(ready)[0]['cycle'],1)
 def test_old_native_sum_to_thirty_and_partial_level_restore(self):
  self.assertEqual(c.cumulative_cost(501,30),11290)
  self.assertEqual(c.cumulative_cost(518,30),16935)
  zero=dict(id=501,level=0,exp=0,cycle=0)
  result=c.old_upgrade(zero,20)
  self.assertEqual((result['level'],result['exp']),(1,10))
  result=c.old_upgrade(result,10)
  self.assertEqual((result['level'],result['exp']),(2,0))
  ready=c.old_upgrade(zero,11290)
  self.assertEqual((ready['level'],ready['exp']),(30,0))
  partial=dict(id=501,level=29,exp=100,cycle=0)
  self.assertEqual(c.remaining_to_cap(partial),840)
  restored=c.old_upgrade(partial,840)
  self.assertEqual((restored['level'],restored['exp']),(30,0))
  before=copy.deepcopy(zero)
  with self.assertRaises(ValueError):quote({'level':130},{'bag':{'0':zero}},dict(mid=0x459d,position=0,exp=11291),0)
  self.assertEqual(zero,before)
  q=quote({'level':130},{'bag':{'0':zero}},dict(mid=0x459d,position=0,exp=11290),0)
  self.assertEqual(q['costs'],{'xiuwei':11290})
  self.assertEqual((q['progress']['bag']['0']['level'],q['progress']['bag']['0']['exp']),(30,0))
 def test_current_gfx_breakthrough_ignores_retired_xp_gate(self):
  row=dict(id=501,level=0,exp=0,cycle=0,node_levels={f'1010:{p}':1 for p in (0,2,4,6,8)})
  before=copy.deepcopy(row)
  q=quote({'level':130},{'bag':{'0':row}},dict(mid=0x45a1,position=0),0)
  new=q['progress']['bag']['0']
  self.assertEqual((new['cycle'],new['level'],new['exp']),(1,0,0))
  self.assertEqual(q['costs'],{});self.assertEqual(q['materials'],[])
  self.assertEqual(int.from_bytes(q['notifications'][0][-4:],'big'),0)
  self.assertEqual(row,before)
  missing=copy.deepcopy(row);del missing['node_levels']['1010:8']
  with self.assertRaises(ValueError):c.old_breakthrough(missing)
  import xinfa_nodes as n
  from jingmai_catalog import node_tables
  def filled(cycle):
   row=dict(id=501,level=0,exp=0,cycle=cycle);tid=n.selected_topology(row);levels=node_tables()[0]
   row['node_levels']={f'{tid}:{pos}':max(level for group,level in levels if group==c.integer(place,'m_nAcupointGroup'))
                       for (t,pos),place in n.topology().items() if t==tid}
   return row
  with self.assertRaises(ValueError):c.old_breakthrough(filled(9))
  near=filled(6)
  with self.assertRaises(ValueError):c.old_breakthrough(near)
  near['skills']=[19000037]
  opened,charges=c.old_breakthrough(near)
  self.assertEqual((opened['cycle'],opened['is_awake'],n.selected_topology(opened)),(6,1,1017))
  self.assertEqual(charges,[])
  with self.assertRaises(ValueError):c.old_breakthrough(filled(7))
 def test_modern_exact_original_cost_and_duplicate(self):
  row=dict(id=1001,source_id=510,source_position=0,cycle=1,bitmap=[0]*17)
  p={'new_bag':{'0':row}}
  q=quote({'level':130},p,{'mid':0x4572,'position':0,'node':0},0)
  self.assertEqual(q['costs'],{'silver':180000})
  self.assertEqual(q['materials'],[{'template_id':151301,'count':12}])
  self.assertEqual(q['progress']['new_bag']['0']['bitmap'][0],1)
  self.assertEqual(row['bitmap'][0],0)
  with self.assertRaises(ValueError):quote({'level':130},q['progress'],{'mid':0x4572,'position':0,'node':0},0)
  with self.assertRaises(ValueError):c.yanxi_quote(row,99)
  with self.assertRaises(ValueError):c.yanxi_breakthrough(row)
  nodes=c.yanxi_rows(1001,1)
  ready=dict(row,bitmap=[int(i in nodes) for i in range(max(nodes)+1)])
  self.assertEqual(c.yanxi_breakthrough(ready)['cycle'],2)
 def test_modern_effects_exact_active_and_prior_rows(self):
  row=dict(id=1001,cycle=1,bitmap=[1,0])
  effects=c.effect_ids({'new_bag':{'0':row},'pages_new':{'0':{'0':0}}})
  self.assertEqual(effects['equipped']['0'],[3278,3556])
  self.assertNotIn(3557,effects['equipped']['0'])
 def test_modern_original_catalog_identity(self):
  self.assertEqual(len(c.rows('XinFa2YanxiTable')),3366)
  self.assertEqual({r['m_nMoneyType'] for r in c.rows('XinFa2YanxiTable')},{'0'})
  # Original 17-node cycle is not a packed-bit field.
  self.assertEqual(len(c.yanxi_rows(1001,1)),17)
 def test_old_node_default_connection_cost_and_original_primary(self):
  import xinfa_nodes as n
  req={'action':'upgrade','type':1,'channel':0,'position':0,'cost_bag':0,'cost_position':0}
  p={'bag':{'0':{'id':501,'exp':0,'level':0,'cycle':0,'primary':[0]*8}}}
  role={'level':130,'jingmai_point':7}
  q=n.quote(role,p,req,0)
  self.assertEqual(q['costs'],{})
  self.assertEqual(n.attributes_for_row(q['progress']['bag']['0']),{'m_nLidao':'1','m_nQijin':'1','m_nGengu':'1','m_nDongcha':'1','m_nShenfa':'1'})
  self.assertEqual(p['bag']['0']['primary'],[0]*8)
  nextq=n.quote(role,q['progress'],dict(req,position=2),0)
  self.assertEqual(nextq['costs'],{'xiuwei':4000})
  self.assertEqual(n.attributes_for_row(nextq['progress']['bag']['0'])['m_nLidao'],'6')
  with self.assertRaises(ValueError):n.quote(role,p,dict(req,position=2),0)
  with self.assertRaises(ValueError):n.quote({'level':130},p,req,0)
 def test_additional_collection_exact_and_no_cultivation_cap_leak(self):
  from xinfa_items import quote_learn_item
  from xinfa_attributes import attributes,sources
  p=quote_learn_item({'level':130},{},6304)['progress']
  self.assertEqual(attributes(p,{})['primary'],['1','0','1','1','3','0','0','0'])
  # TuPo limits of10 are not added as flat five-axis stats.
  p['pages']={'0':{'0':0}}
  self.assertEqual(attributes(p,{})['primary'],['1','0','1','1','3','0','0','0'])
  # Stage2 uses snapshots1201+1202, never stage0 history again.
  p['bag']['0']['cycle']=2
  p['bag']['0']['node_levels']={'1010:0':1}
  plan=sources(p,{})
  self.assertEqual([s['attr_id'] for s in plan['sources'] if s['source']=='equipped'],[1201,1202])
  self.assertFalse(any(s['source']=='current_nodes' for s in plan['sources']))
if __name__=='__main__':unittest.main()
