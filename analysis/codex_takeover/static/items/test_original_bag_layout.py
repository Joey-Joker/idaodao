"""Original class-restricted second bag region + temporary schema14 atomicity."""
import copy,json,sys,tempfile,unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import original_bag_layout as layout
from native_purchase_store import PurchaseStore,PurchaseError,ItemPolicy,Offer,VERSION,row
from native_items import NormalItem,EquipmentItem
ACTOR=0x10000034fa033
FOOD=2220250;CROP=182301;MEDICINE=2002018
POLICIES={FOOD:ItemPolicy('normal',9999,allowed_flags=(0,1)),CROP:ItemPolicy('normal',9999),
          MEDICINE:ItemPolicy('normal',9999),100:ItemPolicy('normal',10),
          200:ItemPolicy('equipment',1,1000),999001:ItemPolicy('normal',10)}


class OriginalLayoutTests(unittest.TestCase):
    def test_original_source_identity_and_class_counts(self):
        catalog=json.loads((CORE/'static/mall/item_catalog.json').read_text(encoding='utf-8'))
        manifest=json.loads((CORE/'items_candidate.manifest.json').read_text(encoding='utf-8'))
        self.assertEqual((layout.ORDINARY_SLOTS,layout.SPECIAL_SLOTS,layout.TOTAL_SLOTS),(32,300,332))
        self.assertEqual(len(layout._special_templates()),327)
        for tid in (FOOD,CROP):
            item=catalog['items'][str(tid)]
            self.assertEqual(item['source_table'],0x230);self.assertEqual(item['kind'],'normal')
            self.assertIn(item['ext_param_type'],(23,28))
        self.assertEqual(next(r for r in manifest['resources'] if r['id']==FOOD)['extParamType'],23)
        reader=(CORE/'static/mall/read_item_catalog.js').read_text(encoding='utf-8')
        self.assertIn("[0x230,'normal']",reader);self.assertIn('ext_param_type:p.add(0x284).readS32()',reader)
    def test_strict_class_boundaries_and_unknown_cannot_gain_special_positions(self):
        food=NormalItem(FOOD,1,1,0)
        self.assertTrue(layout.is_special_item(food));self.assertTrue(layout.is_special_item(row(food)))
        for pos in (0,31,32,331):self.assertTrue(layout.valid_item_position(food,pos))
        for pos in (-1,332,65535,True):self.assertFalse(layout.valid_item_position(food,pos))
        for item in (NormalItem(MEDICINE,2,1,0),NormalItem(999001,3,1,0),EquipmentItem(FOOD,4,0,1000),
                     {'kind':'normal','template_id':999001,'ext_param_type':23}):
            self.assertFalse(layout.is_special_item(item));self.assertTrue(layout.valid_item_position(item,31))
            self.assertFalse(layout.valid_item_position(item,32));self.assertEqual(layout.allocation_slots(item),range(32))
        self.assertFalse(layout.valid_item_position(FOOD,32)) # class is required for persisted position.
        self.assertEqual(layout.allocation_slots(FOOD),range(32,332))
        self.assertEqual(layout.allocation_slots(CROP),range(32,332))
        self.assertEqual(layout.allocation_slots(food),range(32,332))
        self.assertEqual(layout.allocation_slots(999001),range(32))
    def test_conflicting_native_catalog_or_manifest_facts_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);catalog=root/'catalog.json';manifest=root/'manifest.json'
            doc={'schema':'tianya-native-item-resources','version':1,'source':'original-native-capture',
                 'items':{str(FOOD):{'template_id':FOOD,'kind':'normal','source_table':560,'ext_param_type':23}}}
            source={'resource_source':'original-native-capture','resource_sha256':'a'*64,
                    'resources':[{'kind':'native_item_resource','id':FOOD,'extParamType':23}]}
            catalog.write_text(json.dumps(doc));manifest.write_text(json.dumps(source))
            self.assertEqual(layout._load_special_templates(catalog,manifest),frozenset((FOOD,)))
            for mutation in ({'source_table':664},{'ext_param_type':0},{'kind':'equipment'}):
                bad=copy.deepcopy(doc);bad['items'][str(FOOD)].update(mutation);catalog.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):layout._load_special_templates(catalog,manifest)
            catalog.write_text(json.dumps(doc));source['resources'][0]['extParamType']=28;manifest.write_text(json.dumps(source))
            with self.assertRaises(ValueError):layout._load_special_templates(catalog,manifest)


class Schema14Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
    def store(self,**kwargs):return PurchaseStore(self.path,ACTOR,POLICIES,initial_wallets={'coin':100},wall_clock=lambda:1000.,mono_clock=lambda:100.,**kwargs)
    def ordinary_full(self):return [EquipmentItem(200,1000+i,i,1000) for i in range(32)]
    def special_full(self):return [NormalItem(FOOD,2000+i,9999,32+i) for i in range(300)]
    def schema14_fixture(self):
        doc=json.loads(self.path.read_text(encoding='utf-8'))
        fields=('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns',
                'wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active',
                'gm_history','shenbing','shenbing_history','cultivation','cultivation_history','travel')
        result={key:doc[key] for key in fields}
        for field in ('fusion','zhenpai','affix'):
            del result['cultivation'][field]
        return result
    def test_special_delivery_does_not_expand_ordinary_capacity(self):
        store=self.store(initial_items=self.ordinary_full())
        self.assertTrue(store.purchase(Offer('food',FOOD,2,'coin',3,flags=1),1,'food-order'))
        food=next(i for i in store.state.items if i.template_id==FOOD)
        self.assertEqual((food.position,food.count,food.flags),(32,2,1))
        before=store.state;raw=self.path.read_bytes()
        with self.assertRaises(PurchaseError):store.purchase(Offer('ordinary',100,1,'coin',1),1,'ordinary-full')
        self.assertIs(store.state,before);self.assertEqual(self.path.read_bytes(),raw)
        doc=json.loads(raw);self.assertEqual((doc['version'],doc['bag_slots']),(VERSION,32));self.assertGreaterEqual(VERSION,14)
        loaded=self.store();self.assertEqual(loaded.state.items,sorted(store.state.items,key=lambda x:x.position))
        self.assertFalse(loaded.purchase(Offer('food',FOOD,2,'coin',3,flags=1),1,'food-order'))
        self.assertEqual(self.path.read_bytes(),raw)
    def test_special_full_does_not_fall_back_to_empty_ordinary_positions(self):
        store=self.store(initial_items=self.special_full());store._commit(store.state)
        before=store.state;raw=self.path.read_bytes()
        with self.assertRaises(PurchaseError):store.purchase(Offer('food',FOOD,1,'coin',1),1,'special-full')
        self.assertIs(store.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(len(store.state.items),300)
    def test_full332_state_and_equipped_fields_preserved(self):
        equipment=[EquipmentItem(200,900,4,800,container=1),EquipmentItem(200,901,4,900,container=8)]
        store=self.store(initial_items=self.ordinary_full()+self.special_full(),initial_equipped=equipment)
        store.state.fashion_owned={501:0};store.state.gm_history={'old':{'command':{'action':'test'},'result':{'ok':True}}}
        before=copy.deepcopy(store.state);store._commit(store.state);loaded=self.store()
        self.assertEqual(loaded.state,before);self.assertEqual(len(loaded.state.items),332)
        with self.assertRaises(PurchaseError):store.commit_inventory(store.state.items+[NormalItem(FOOD,99999,1,332)],store.state.powers,{})
        self.assertEqual(self.store().state,before)
    def test_only_verified_normal_items_may_persist_in_special_region(self):
        for invalid in (NormalItem(MEDICINE,1,1,32),NormalItem(999001,1,1,32),EquipmentItem(200,1,32,1000)):
            with self.subTest(item=invalid):
                with self.assertRaises(PurchaseError):self.store(initial_items=[invalid])
        store=self.store(initial_items=[NormalItem(CROP,1,1,331)]);store._commit(store.state)
        self.assertEqual(self.store().state.items,store.state.items)
    def test_merge_existing_old_ordinary_food_then_allocate_special_new_stack(self):
        store=self.store(initial_items=[NormalItem(FOOD,11,9998,17)])
        store.purchase(Offer('food',FOOD,2,'coin',1),1,'merge-old')
        self.assertEqual({(i.guid,i.position,i.count) for i in store.state.items},
                         {(11,17,9999),(0x7000000000100000,32,1)})
    def test_old_schemas2_through13_are_read_without_rewrite_then_commit14(self):
        base=self.store(initial_items=[NormalItem(FOOD,11,4,17)]);base._commit(base.state)
        doc=self.schema14_fixture()
        thresholds={3:('equipped',),4:('fashion_owned',),5:('fashion_sets','fashion_active'),6:('gm_history',),
                    7:('shenbing','shenbing_history'),8:('cultivation','cultivation_history'),9:('travel',)}
        for version in range(2,15):
            with self.subTest(version=version):
                old=copy.deepcopy(doc);old['version']=version
                for minimum,keys in thresholds.items():
                    if version<minimum:
                        for key in keys:old.pop(key)
                self.path.write_text(json.dumps(old),encoding='utf-8');raw=self.path.read_bytes()
                loaded=self.store();self.assertEqual(raw,self.path.read_bytes())
                self.assertIn(NormalItem(FOOD,11,4,17),loaded.state.items)
                loaded.purchase(Offer('crop',CROP,1,'coin',1),1,'upgrade')
                upgraded=json.loads(self.path.read_text(encoding='utf-8'))
                self.assertEqual((upgraded['version'],upgraded['bag_slots']),(VERSION,32))
                self.assertEqual(next(i for i in loaded.state.items if i.template_id==CROP).position,32)
    def test_old_schema_cannot_smuggle_new_position_and_io_failure_is_atomic(self):
        store=self.store(initial_items=[NormalItem(FOOD,11,1,32)]);store._commit(store.state)
        doc=self.schema14_fixture();doc['version']=13;self.path.write_text(json.dumps(doc));raw=self.path.read_bytes()
        with self.assertRaises(PurchaseError):self.store()
        self.assertEqual(self.path.read_bytes(),raw)
        doc['version']=14;self.path.write_text(json.dumps(doc));store=self.store();before=store.state;raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):store.purchase(Offer('crop',CROP,1,'coin',1),1,'failed')
        self.assertIs(store.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertNotIn('failed',store.state.receipts)


if __name__=='__main__':unittest.main()
