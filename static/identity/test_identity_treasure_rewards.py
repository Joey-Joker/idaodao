import copy,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_treasure_rewards as p

class LocalTreasureRewardsTests(unittest.TestCase):
    def test_equal_frozen_three_original_products_once_each(self):
        ids=[]
        for ticket in range(3):
            frozen=p.freeze_material_ticket('p1',ticket)
            r=p.resolve_missing_drop(dict(type='TREASURE_REWARD_TYPE_DROP',id=4618),frozen=frozen,point_id='p1')
            self.assertEqual(r,p.resolve_missing_drop(dict(type='TREASURE_REWARD_TYPE_DROP',id=4618),frozen=frozen,point_id='p1'))
            ids.append(r['grants'][0]['template_id']);self.assertEqual(r['grants'][0]['amount'],1)
            self.assertFalse(r['original_drop_restored'])
        self.assertEqual(ids,[530023,530013,530003])
    def test_original_acquisition_bind_cannot_unbind(self):
        frozen=p.freeze_material_ticket('p',0)
        for inherited in(False,True):
            grant=p.resolve_missing_drop(dict(type='TREASURE_REWARD_TYPE_DROP',id=4618),frozen=frozen,point_id='p',inherited_bound=inherited)['grants'][0]
            self.assertTrue(grant['bound']);self.assertEqual(grant['flags'],1);self.assertEqual(grant['binding'],2)
    def test_no_main_npc_or_other_drop_substitution(self):
        for branch in(dict(type='TREASURE_REWARD_TYPE_NPC',id=30103109),dict(type='TREASURE_REWARD_TYPE_DROP',id=4218),dict(type='TREASURE_REWARD_TYPE_DROP',id=1)):
            self.assertIsNone(p.resolve_missing_drop(branch,frozen={},point_id='p'))
        for did in p.MISSING_DROP_IDS:
            self.assertIsNotNone(p.resolve_missing_drop(dict(type='TREASURE_REWARD_TYPE_DROP',id=did),frozen=p.freeze_material_ticket('p',1),point_id='p'))
    def test_ticket_scope_no_reroll_boolean_or_arbitrary_amount(self):
        f=p.freeze_material_ticket('p',0)
        with self.assertRaises(ValueError):p.freeze_material_ticket('p',1,existing=f)
        for ticket in(-1,3,True,1.0):
            with self.assertRaises(ValueError):p.freeze_material_ticket('p',ticket)
        with self.assertRaises(ValueError):p.resolve_missing_drop(dict(type='TREASURE_REWARD_TYPE_DROP',id=4618),frozen=f,point_id='foreign')
    def test_metadata_retains_original_id_text_and_sha(self):
        m=p.metadata();self.assertEqual(m['limits']['daily_digs'],20)
        for r in m['items']:
            self.assertIn('挖宝',r['original_record']);self.assertIn('iItemID="'+str(r['template_id'])+'"',r['original_record'])
            self.assertEqual(len(r['raw_sha256']),64)
        m['items'][0]['amount']=999
        self.assertEqual(p.metadata()['items'][0]['amount'],1)
if __name__=='__main__':unittest.main()
