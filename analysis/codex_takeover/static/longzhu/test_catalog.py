"""Pure fixture tests: never open a save, network, process or game."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_longzhu_catalog import LongzhuCatalog,LongzhuError

class CatalogTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.c=LongzhuCatalog()
 def fixture(self,career=5,pos=4):
  records=self.c.defaults(career);r=next(x for x in records if x['position']==pos);q=self.c.upgrade_requirements(r['current'])
  item=dict(template_id=q['material_template'],guid=900001,count=q['count'],position=7,container=2,flags=1,subtype=0)
  role=dict(career=career,level=130,inventory=[item],equipped=[])
  command=dict(action='upgrade',slot=pos,count=q['count'],material_container=2,material_position=7)
  return role,records,command,q
 def test_every_original_supported_group(self):
  seen=0
  for career in range(14):
   for r in self.c.defaults(career):
    role,records,cmd,q=self.fixture(career,r['position']);before=copy.deepcopy((role,records,cmd))
    if career==13 or q['target']['iDecoIDArray']:
     with self.assertRaises(LongzhuError):self.c.quote_upgrade(role,records,cmd)
    else:
     plan=self.c.quote_upgrade(role,records,cmd);target=next(x for x in plan['records']if x['position']==r['position'])
     self.assertEqual(target['current'],q['target']['iId']);self.assertEqual(target['exp'],0)
     self.assertEqual(plan['costs'],{'silver_total':q['current']['iCost_money']})
     self.assertEqual(plan['consumes'],[{'guid':900001,'count':q['count']}]);seen+=1
    self.assertEqual((role,records,cmd),before)
  self.assertEqual(seen,103) #104 original material groups minus unresolved penetration callback
 def test_known_five_poison_cost_is_current_not_target(self):
  role,records,cmd,q=self.fixture();plan=self.c.quote_upgrade(role,records,cmd)
  self.assertEqual(cmd['count'],5);self.assertEqual(q['target']['iCost_money'],0)
  self.assertEqual(plan['costs']['silver_total'],115200000)
  self.assertEqual(plan['records'][1]['current'],27101)
 def test_reject_no_debit_plan_on_invalid_requests(self):
  for mutation in ('wrong_template','wrong_slot','short_stack','wrong_count','already_learned','partial','guid','container','level'):
   role,records,cmd,q=self.fixture();item=role['inventory'][0]
   if mutation=='wrong_template':item['template_id']=180903
   elif mutation=='wrong_slot':cmd['material_position']=8
   elif mutation=='short_stack':item['count']-=1
   elif mutation=='wrong_count':cmd['count']-=1
   elif mutation=='already_learned':next(r for r in records if r['position']==4)['current']=27101
   elif mutation=='partial':next(r for r in records if r['position']==4)['exp']=1
   elif mutation=='guid':item['guid']=0
   elif mutation=='container':cmd['material_container']=52
   elif mutation=='level':role['level']=0
   before=copy.deepcopy((role,records,cmd))
   with self.assertRaises(LongzhuError,msg=mutation):self.c.quote_upgrade(role,records,cmd)
   self.assertEqual((role,records,cmd),before)
 def test_effects_only_after_activation_preserve_unique_deco(self):
  rows=self.c.defaults(1);self.assertEqual(self.c.effects(rows,1),[])
  next(r for r in rows if r['position']==5)['current']=21601
  effects=self.c.effects(rows,1);self.assertEqual(len(effects),1)
  self.assertEqual(effects[0]['deco_ids'],[16200357]);self.assertEqual(effects[0]['attr_ids'],[])

if __name__=='__main__':unittest.main()
