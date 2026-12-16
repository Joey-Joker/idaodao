"""Pure GM catalog presentation and exact preexisting-rule preservation."""
from pathlib import Path
from types import SimpleNamespace
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog
from key_box_catalog import load_catalog as key_box_catalog
from gift_offline_rules import apply_offline_rules
from gift_guaranteed_rules import apply_guaranteed_rules,PATH
from native_mall_catalog import MallCatalog
from gm_server import GMApp,gift_presentation

ROOT=Path(__file__).resolve().parents[1]

class GiftLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog();cls.gifts=load_catalog()['items'];cls.gifts.update(key_box_catalog()['items'])
    def test_all_active_modes_have_distinct_accurate_labels(self):
        expected={1410008:('native_fixed','固定礼包可开'),2220165:('offline_equal_choice','离线等概率'),
                  45110005:('native_select','自选礼包可开'),45110104:('native_cached_random','随机礼包可开'),
                  2490962:('native_weighted_normal','随机礼包可开'),1001638:('native_key_box','钥匙宝箱可开'),
                  1001547:('native_cached_random','随机礼包可开'),2220409:('native_nonrepeat_fashion','不重复外观礼包可开')}
        app=SimpleNamespace(catalog=self.catalog,fixed_gifts=self.gifts)
        for tid,(mode,label) in expected.items():
            with self.subTest(tid=tid):
                rows=GMApp.find_items(app,str(tid),'',0,'gift')['items']
                row=next(r for r in rows if r['template_id']==tid)
                self.assertTrue(row['gift_supported']);self.assertEqual(row['gift_mode'],mode);self.assertEqual(row['gift_label'],label)
                if tid==45110104:self.assertIn('额外奖励',row['gift_note'])
                if tid==1001638:self.assertIn('每周合计可开启四十次',row['gift_note'])
    def test_sumeru_room_and_background_descriptions(self):
        for key,word in [('18001','别业库存'),('18057','全部解锁'),('18062','赤月血炼'),('18067','落雨炽星')]:
            info=gift_presentation(self.gifts[key])
            self.assertIn(word,info['gift_note'])
            self.assertNotRegex(info['gift_note'],r'\d')
        self.assertIn('首款未拥有的天气',gift_presentation(self.gifts['18068'])['gift_note'])

    def test_generic_item_or_unknown_future_mode_not_mislabeled_fixed_or_random(self):
        self.assertEqual(gift_presentation(None),dict(gift_mode=None,gift_label=None,gift_note=None))
        self.assertEqual(gift_presentation({'mode':'future'})['gift_label'],'礼包可开')
    def test_guaranteed_overlay_preserves_every_preexisting_fixed_and_equal_row(self):
        before=load_catalog(ROOT/'static/gifts/fixed_gift_catalog.json');apply_offline_rules(before)
        after=copy.deepcopy(before);apply_guaranteed_rules(after)
        self.assertEqual(set(after['items'])-set(before['items']),{'45110104'})
        self.assertEqual(set(before['unsupported'])-set(after['unsupported']),{'45110104'})
        for key,row in before['items'].items():
            with self.subTest(template_id=key):self.assertEqual(after['items'][key],row)
    def test_guaranteed_loader_rejects_extra_source_or_changed_reward(self):
        import tempfile
        original=json.loads(PATH.read_text(encoding='utf8'))
        for mutation in ('source','target'):
            doc=copy.deepcopy(original)
            if mutation=='source':doc['items']['45110103']=doc['items']['45110104']
            else:doc['items']['45110104']['grants'][0]['template_id']=45110004
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'rule.json';path.write_text(json.dumps(doc),encoding='utf8')
                catalog={'items':{},'unsupported':{}}
                with self.assertRaises(ValueError):apply_guaranteed_rules(catalog,path)
                self.assertEqual(catalog,{'items':{},'unsupported':{}})

if __name__=='__main__':unittest.main()
