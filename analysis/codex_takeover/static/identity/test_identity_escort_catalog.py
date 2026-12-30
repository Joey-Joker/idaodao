import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from identity_escort_catalog import catalog

class EscortSourceTests(unittest.TestCase):
    def test24_original_rows_four_maps_and_four_real_paths(self):
        c=catalog();r=c.data['routes'];self.assertEqual(len(r),24)
        self.assertEqual({v['map_id']for v in r},{10002,10010,10012,10013})
        self.assertEqual(len({(v['map_id'],v['path_id'])for v in r}),4)
        self.assertFalse(c.options(10011,130));self.assertFalse(c.options(10001,130))
    def test_edited_xml_order_is_replaced_only_by_original_explicit_number(self):
        c=catalog();r=next(r for r in c.data['routes']if r['map_id']==10002)
        self.assertEqual([int(p['Number'])for p in r['points']],list(range(1,37)))
        self.assertEqual(c.point(r['key'],1)['Number'],'1')
        self.assertEqual(c.point(r['key'],36)['Number'],'36')
    def test_raw_fields_and_no_guessed_speed_money_composition(self):
        for r in catalog().data['routes']:
            self.assertEqual({p['WalkSpeed']for p in r['points']},{'0'})
            self.assertTrue(all(p['Number']==p['PathIndex']for p in r['points']))
            if 'mCostItemCount'in r['original']:
                self.assertEqual(r['original']['mCostItemCount'],'1')
                self.assertTrue(all(k in r['original']for k in('mCompleteRewardCargoMoney','mTeamLeaderCompleteRewardCargoMoney','mBaseRewardCargoMoney')))
            else:self.assertEqual(r['original']['mCompleteRewardCargoMoney'],'0')
    def test_detached_rows_and_level_eligibility(self):
        c=catalog();self.assertFalse(c.options(10012,30))
        r=c.options(10012,31)[0];r['points'][0]['PosX']='0'
        self.assertNotEqual(c.route(r['key'])['points'][0]['PosX'],'0')
if __name__=='__main__':unittest.main()
