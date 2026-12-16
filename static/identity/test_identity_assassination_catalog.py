"""Original source/canonical identity tests, no game or reward fixture success."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_assassination_catalog import catalog,publications

class AssassinationCatalogTests(unittest.TestCase):
    def test_exact_original_counts_and_all1027_points(self):
        c=catalog();self.assertEqual(len(c.tasks),342)
        self.assertEqual(sum(len(r['targets'])for r in c.tasks.values()),1027)
        self.assertEqual(len(c.npcs),341)
        self.assertEqual(len(c.template_rows),1005)
        self.assertEqual(c.template_data['source']['retail_byte_identical_rows'],1005)
    def test_real_jiangnan_target_and_unmerged_attributes(self):
        c=catalog();r=c.task(35);self.assertEqual(r['original']['Target_name'],'沧海坞无赖')
        t=r['targets'][0];self.assertEqual((t['map_id'],t['instance_id'],t['template_id']),(10011,1907,20107850))
        self.assertEqual((t['point']['PosX'],t['point']['PosY'],t['point']['PosZ']),('148164','219140','9234'))
        n=c.original_npc(20107850)['attributes']
        self.assertEqual((n['nLevel'],n['nTmplID'],n['nMAX_HP'],n['dwGang']),('-1','20','9','14'))
        self.assertEqual(c.base(20,130)['attributes']['nMAX_HP'],3637)
        self.assertFalse(c.ingredients(35,0,130)['composition_resolved'])
    def test_original_level_segment_cost_reward_and_detached_rows(self):
        c=catalog();r=c.level_row(10,130)
        self.assertEqual((r['Need_item_id'],r['Need_item_num'],r['Reward'],r['BindReward']),('40102007','1','60000','0'))
        r['Reward']='999';self.assertEqual(c.level_row(10,130)['Reward'],'60000')
        self.assertEqual(len(c.eligible(130,map_id=10011)),56)
        with self.assertRaises(ValueError):c.level_row(10,30)
        with self.assertRaises(ValueError):c.task(9999999)
    def test_publication_id_not_level_or_universal15(self):
        p=publications();self.assertEqual(len(p['rows']),52)
        self.assertNotIn('130',{r['original']['ID']for r in p['rows']})
        self.assertIn('300',{r['original']['Max_quantity']for r in p['rows']})
        self.assertFalse(p['resource_id_is_actor_level'])
        self.assertFalse(p['original_publication_trigger_mapping_resolved'])

if __name__=='__main__':unittest.main()
