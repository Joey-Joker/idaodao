"""Original missing-table bridge, strict identity and non-mutating compilation."""
import copy,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import gift_identity_resources as bridge
from gift_catalog import compile_row
from identity_tools import row,policies
from native_purchase_store import ItemPolicy

class IdentityGiftResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items=json.loads((ROOT/'static/mall/item_catalog.json').read_text(encoding='utf8'))['items']
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_text(encoding='utf8'))['items']
    def test_exact_original_bridge_does_not_mutate_mall_capture(self):
        bindings={1001701:2,1002501:0};original=copy.deepcopy(self.items)
        items,actual,evidence=bridge.extend_item_resources(self.items,bindings)
        self.assertEqual(self.items,original);self.assertNotIn(4022007,bindings)
        self.assertEqual(items['4022007']['source_table'],0x2b0)
        self.assertEqual((actual[4022007],items['4022007']['use_count']),(1,100))
        self.assertEqual(evidence[0]['raw_sha256'],bridge.RAW_SHA256)
        for tid in (2100123,40102007,10301022,2100002):actual[tid]=0
        rule=compile_row(self.rows['1001701'],items,actual)
        self.assertEqual([(g['template_id'],g['count'],g['bound'])for g in rule['grants']],
            [(2100123,10,True),(40102007,10,True),(10301022,10,True),(4022007,1,True),(2100002,15,True)])
    def test_conflicting_item_table_or_binding_is_not_overwritten(self):
        items=copy.deepcopy(self.items);items['4022007']=dict(kind='normal',source_table=0x230)
        with self.assertRaises(ValueError):bridge.extend_item_resources(items,{})
        with self.assertRaises(ValueError):bridge.extend_item_resources(self.items,{4022007:0})
    def test_wrong_raw_identity_or_table_is_rejected(self):
        for field,value in (('id',4022006),('source_table',0x298),('raw_sha256','0'*64)):
            resource=row(4022007);resource[field]=value
            with self.subTest(field=field),patch.object(bridge,'row',return_value=resource):
                with self.assertRaises(ValueError):bridge.extend_item_resources(self.items,{})
    def test_timed_or_extended_target_cannot_become_permanent_gift(self):
        for field in('expire_type','expire_duration2','count_limit_id','ext_param_type','equip_ext_type'):
            resource=row(4022007);resource['equipment'][field]=1
            with self.subTest(field=field),patch.object(bridge,'row',return_value=resource):
                with self.assertRaises(ValueError):bridge.extend_item_resources(self.items,{})
    def test_runtime_tool_counter_must_agree_with_original(self):
        changed=policies();changed[4022007]=ItemPolicy('equipment',1,0,(0,1),99)
        with patch.object(bridge,'policies',return_value=changed):
            with self.assertRaises(ValueError):bridge.extend_item_resources(self.items,{})
    def test_only_two_verified_recipes_were_added(self):
        diff=json.loads((ROOT/'static/gifts/identity_tool_gift_catalog_diff.json').read_text(encoding='utf8'))
        self.assertEqual(diff['added'],['1001701','1002501'])
        self.assertEqual(diff['removed'],[]);self.assertEqual(diff['changed_existing'],[])

if __name__=='__main__':unittest.main()
