from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from jingmai_gems import quote,attributes,import_item_quote,upgrade_quote,thresholds

class GemTests(unittest.TestCase):
 def test_original_item_conversion_is_material_debit_not_free_grant(self):
  before={};out=import_item_quote(dict(level=110),before,110101)
  self.assertEqual(before,{})
  self.assertEqual(out['materials'],[dict(template_id=110101,count=1)])
  self.assertEqual(out['progress']['gems'][0]['group'],10101)
  self.assertEqual(out['progress']['gems'][0]['exp'],600)
  bound=import_item_quote(dict(level=110),{},110101,flags=1)['progress']['gems'][0]
  self.assertTrue(bound['bound'])
  with self.assertRaises(ValueError):import_item_quote(dict(level=110),{},110101,flags=2)
  with self.assertRaises(ValueError):import_item_quote(dict(level=110),{},110101,count=2)
  with self.assertRaises(ValueError):import_item_quote(dict(level=110),{},2220250)
 def base(self):
  return dict(nodes=[dict(channel=3,position=0,level=1)],unlocked_locks=[245],gems=[dict(position=0,group=10101,level=1,exp=600)])
 def test_stone_mother_uses_exact_stack_and_cumulative_native_exp(self):
  inventory=[dict(template_id=140101,guid=77,count=3,position=8,container=2,flags=0)]
  role=dict(level=110,inventory=inventory);before=self.base();old=copy.deepcopy(before)
  req=dict(action='gem_upgrade',position=0,gems=[],items=[dict(slot=8,count=1)])
  out=upgrade_quote(role,before,req,0);g=out['progress']['gems'][0]
  self.assertEqual(before,old);self.assertEqual(inventory[0]['count'],3)
  self.assertEqual(out['consumes'],[dict(guid=77,count=1)]);self.assertEqual(out['materials'],[])
  self.assertEqual((g['level'],g['exp']),(2,1600));self.assertEqual(thresholds(10101)[2],1500)
  self.assertEqual(out['notifications'][0][4:8],bytes.fromhex('00004598'))
  self.assertEqual(out['notifications'][0][-4:],bytes(4)) # Quiet existing-stone update.
 def test_cultivation_accepts_bound_and_refuses_missing_or_over_cap_materials(self):
  item=dict(template_id=140101,guid=77,count=3,position=8,container=2,flags=0)
  req=dict(action='gem_upgrade',position=0,gems=[],items=[dict(slot=8,count=1)])
  with self.assertRaises(ValueError):upgrade_quote(dict(level=110,inventory=[]),self.base(),req,0)
  bound=dict(item,flags=1)
  plan=upgrade_quote(dict(level=110,inventory=[bound]),self.base(),req,0)
  self.assertTrue(plan['progress']['gems'][0]['bound'])
  self.assertEqual(plan['consumes'],[dict(guid=77,count=1)])
  with self.assertRaises(ValueError):upgrade_quote(dict(level=10,inventory=[item]),self.base(),req,0)
  req['items'][0]['count']=4
  with self.assertRaises(ValueError):upgrade_quote(dict(level=110,inventory=[item]),self.base(),req,0)
 def test_gem_bag_consumes_donor_experience_and_preserves_target_placement(self):
  role=dict(level=160)
  state=dict(gems=[dict(position=0,group=11801,level=1,exp=12000,trade_forbid=17,
                        attachments=[[3,1]]+[[0,0]]*9)])
  state=import_item_quote(role,state,140102,flags=1)['progress']
  state=import_item_quote(role,state,140103,flags=1)['progress']
  state=import_item_quote(role,state,110903,flags=1)['progress']
  state['gems'][3]['exp']=15000
  self.assertEqual([g['exp'] for g in state['gems']],[12000,10000,100000,15000])
  req=dict(action='gem_upgrade',position=0,gems=[1,2,3],items=[])
  plan=upgrade_quote(role,state,req,0)
  target,=plan['progress']['gems']
  self.assertEqual((target['level'],target['exp'],target['bound'],target['trade_forbid']),(3,137000,True,17))
  self.assertEqual(target['attachments'],state['gems'][0]['attachments'])
  self.assertEqual(plan['consumes'],[])
  self.assertEqual([int.from_bytes(p[4:8],'big') for p in plan['notifications']],[0x4598,0x4598,0x4589])
  self.assertEqual(len(state['gems']),4)
  for slots in ([0],[1,1],[4]):
   with self.assertRaises(ValueError):upgrade_quote(role,state,dict(req,gems=slots),0)
  state['gems'][3]['attachments'][1]=[3,2]
  with self.assertRaises(ValueError):upgrade_quote(role,state,req,0)
 def test_place_take_ownership_and_attributes(self):
  before=self.base();old=copy.deepcopy(before)
  req=dict(action='gem_place',bag=0,bag_position=0,channel=3,position=1)
  out=quote(dict(level=110),before,req,0);state=out['progress']
  self.assertEqual(before,old);self.assertEqual(out['costs'],{})
  self.assertEqual(state['selections'],[[dict(channel=3,position=1,group=10101)]])
  from achievement_catalog import catalog as achievement_catalog
  from achievement_progress import Conditions
  from native_purchase_store import State
  saved=State([], {0:(100,100),1:(100,100)}, {}, {}, {})
  saved.cultivation['jingmai']=state
  conditions=Conditions(saved,dict(career=5,level=110))
  self.assertTrue(conditions.eligible(achievement_catalog()['definitions']['701'],0))
  self.assertFalse(conditions.eligible(achievement_catalog()['definitions']['702'],0))
  saved.cultivation['jingmai']=dict(state,pages=['经脉一','经脉二'],page=1,selections=[state['selections'][0],[]])
  self.assertFalse(conditions.eligible(achievement_catalog()['definitions']['701'],0))
  self.assertEqual(attributes(state),{'m_nWaigongAtkMax':'4','m_nWaigongAtkMin':'4'})
  self.assertEqual(len(out['notifications']),1)
  self.assertEqual(out['notifications'][0][4:8],bytes.fromhex('00004598'))
  self.assertEqual(out['notifications'][0][14:16],bytes([3,1]))
  taken=quote(dict(level=110),state,dict(action='gem_take',channel=3,position=1),0)['progress']
  self.assertEqual(attributes(taken),{});self.assertEqual(len(taken['gems']),1)
  self.assertEqual(taken['gems'][0]['attachments'],[[0,0]]*10)
  saved.cultivation['jingmai']=taken
  self.assertFalse(conditions.eligible(achievement_catalog()['definitions']['701'],0))
 def test_pvp_stone_retains_original_extra_crit_when_mounted(self):
  from additional_attributes import normalize_node_attributes

  state=self.base()
  state['gems'][0].update(group=63101,exp=12000,bound=True)
  role=dict(level=160)
  req=dict(action='gem_place',bag=0,bag_position=0,channel=3,position=1)
  result=quote(role,state,req,0)['progress']
  projected=normalize_node_attributes(attributes(result))
  self.assertEqual(projected['fight'][156],5)
 def test_replacement_detaches_previous_stone_before_notifying_new_attachment(self):
  state=self.base()
  state['gems'][0]['attachments']=[[3,1]]+[[0,0]]*9
  state['selections']=[[dict(channel=3,position=1,group=10101)]]
  state['gems'].append(dict(position=4,group=10101,level=1,exp=600,attachments=[[0,0]]*10))
  out=quote(dict(level=130),state,dict(action='gem_place',bag=0,bag_position=4,channel=3,position=1),0)
  notices=out['notifications']
  self.assertEqual([int.from_bytes(p[12:14],'big') for p in notices],[0,4])
  self.assertEqual(notices[0][14:16],bytes(2));self.assertEqual(notices[1][14:16],bytes([3,1]))
  self.assertTrue(all(p[-4:]==bytes(4) for p in notices))
  self.assertEqual(out['progress']['gems'][0]['attachments'][0],[0,0])
  self.assertEqual(state['gems'][0]['attachments'][0],[3,1])
 def test_moving_mounted_stone_sends_detach_then_attach_without_duplicating_ownership(self):
  state=self.base();state['unlocked_locks'].append(246)
  state['gems'][0]['attachments']=[[3,1]]+[[0,0]]*9
  state['selections']=[[dict(channel=3,position=1,group=10101)]]
  out=quote(dict(level=130),state,dict(action='gem_place',bag=0,bag_position=0,channel=3,position=2),0)
  self.assertEqual([p[14:16] for p in out['notifications']],[bytes(2),bytes([3,2])])
  self.assertEqual(len(out['progress']['gems']),1)
  self.assertEqual(out['progress']['gems'][0]['attachments'][0],[3,2])
 def test_upgrading_mounted_stone_refreshes_its_display_level(self):
  state=self.base();state['gems'][0]['attachments']=[[3,1]]+[[0,0]]*9
  role=dict(level=130,inventory=[dict(template_id=140101,guid=77,count=1,position=8,container=2,flags=0)])
  out=upgrade_quote(role,state,dict(action='gem_upgrade',position=0,gems=[],items=[dict(slot=8,count=1)]),0)
  self.assertEqual([p[14:16] for p in out['notifications']],[bytes(2),bytes([3,1])])
  self.assertEqual([p[36] for p in out['notifications']],[1,2])
 def test_cannot_forge_missing_gem_or_bypass_connectivity(self):
  req=dict(action='gem_place',bag=0,bag_position=0,channel=3,position=1)
  with self.assertRaises(ValueError):quote(dict(level=110),{},req,0)
  state=self.base();state['nodes']=[]
  with self.assertRaises(ValueError):quote(dict(level=110),state,req,0)
  state=self.base();state['gems'][0]['group']=20101
  with self.assertRaises(ValueError):quote(dict(level=110),state,req,0)
  state=self.base();req['bag']=1
  with self.assertRaises(ValueError):quote(dict(level=110),state,req,0)

 def test_locked_slot_cannot_receive_gem_and_unlock_does_not_create_one(self):
  req=dict(action='gem_place',bag=0,bag_position=0,channel=3,position=1)
  state=self.base();state['unlocked_locks']=[];before=copy.deepcopy(state)
  with self.assertRaises(ValueError):quote(dict(level=130),state,req,0)
  self.assertEqual(state,before)
  from jingmai_catalog import quote as transition
  unlocked=transition(dict(level=130),state,dict(action='unlock',value=245),0)['progress']
  self.assertEqual(unlocked['gems'],before['gems'])
  placed=quote(dict(level=130),unlocked,req,0)['progress']
  self.assertEqual(len(placed['gems']),1)
  self.assertEqual(placed['gems'][0]['attachments'][0],[3,1])

 def test_yulingong_gem_place_checks_subtype_and_computes_attributes(self):
  from jingmai_catalog import gem_slot_locks
  locks=gem_slot_locks()
  state=dict(pages=['经脉一'],page=0,point=0,nodes=[dict(channel=10,position=0,level=1)],selections=[[]],
             unlocked_locks=[lid for key in ((10,5),(10,13)) if (lid:=locks.get(key)) is not None],
             gems=[dict(position=0,group=36101,level=1,exp=0,attachments=[[0,0]]*10)])
  # Slot (10,5) has m_eTopologyGemType=AcupointTopology_Gem_YULINGONG, m_eTopologyGemSubType=1; group 36101 has m_nAbilitySubType=1.
  placed=quote(dict(level=120),state,dict(action='gem_place',bag=0,bag_position=0,channel=10,position=5),0)
  self.assertEqual(placed['progress']['gems'][0]['attachments'][0],[10,5])
  self.assertTrue(attributes(placed['progress']))
  # Mismatched subtype (slot (10,13) requires subtype 2) must be rejected.
  with self.assertRaises(ValueError):
   quote(dict(level=120),placed['progress'],dict(action='gem_place',bag=0,bag_position=0,channel=10,position=13),0)

 def test_normal_gem_group_can_replace_unique_gem_and_unique_groups_stay_unique(self):
  from jingmai_catalog import gem_slot_locks
  from jingmai_gems import unique_gem_groups
  self.assertEqual(len(unique_gem_groups()),13)
  self.assertIn(34101,unique_gem_groups())
  self.assertNotIn(63601,unique_gem_groups())
  locks=gem_slot_locks()
  state=dict(pages=['经脉一'],page=0,point=0,
             nodes=[dict(channel=3,position=p,level=1)for p in(6,7,8)],
             selections=[[dict(channel=3,position=6,group=63601),dict(channel=3,position=7,group=34101)]],
             unlocked_locks=[locks[k]for k in((3,6),(3,7),(3,8))if k in locks],
             gems=[dict(position=0,group=63601,level=17,exp=5912000,attachments=[[3,6]]+[[0,0]]*9),
                   dict(position=1,group=34101,level=17,exp=17536000,attachments=[[3,7]]+[[0,0]]*9),
                   dict(position=2,group=63601,level=1,exp=12000,attachments=[[0,0]]*10)])
  role=dict(level=150)
  # 63601 is not a unique stone; replacing the unique 34101 at (3,7) must succeed.
  out=quote(role,state,dict(action='gem_place',bag=0,bag_position=2,channel=3,position=7),0)
  result=out['progress']
  self.assertEqual([s['group']for s in result['selections'][0]if s['position']==7],[63601])
  self.assertEqual(result['gems'][1]['attachments'][0],[0,0])
  self.assertEqual(result['gems'][2]['attachments'][0],[3,7])
  # Original unique stone 34101 remains unique across the whole meridian.
  state2=copy.deepcopy(state)
  state2['gems'][2].update(group=34101,level=1,exp=12000)
  with self.assertRaises(ValueError):
   quote(role,state2,dict(action='gem_place',bag=0,bag_position=2,channel=3,position=8),0)

if __name__=='__main__':unittest.main()
