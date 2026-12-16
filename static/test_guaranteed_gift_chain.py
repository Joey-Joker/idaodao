"""Temporary-fixture tests for the single explicitly accepted offline chain."""
from pathlib import Path
from collections import Counter
import copy,json,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import gift_guaranteed_rules as guaranteed
import test_native_select_gifts as native
from native_items import NormalItem
from native_gifts import Gifts

class GuaranteedGiftTests(native.NativeSelectGiftsTests):
    # Inherit fixture helpers only; the loader below selects this class's own
    # tests, so the costly complete self-choice sweep is not repeated.
    def setUp(self):
        super().setUp()
        base=Path(__file__).resolve().parents[1]
        self.rows=json.loads((base/'static/gifts/item_gift_rows.json').read_text(encoding='utf8'))['items']
        self.resource=json.loads((base/'static/gifts/choice_bag_resources_20261101_102923.json').read_text(encoding='utf8'))
        # Deliberately synthesized source policy for compiler/transaction tests.
        # This does not claim the actual source expiry has been observed.
        self.resource['item_policies'][str(guaranteed.SOURCE_ID)]=dict(
            self.resource['item_policies'][str(guaranteed.TARGET_ID)],id=guaranteed.SOURCE_ID)
        self.rule=guaranteed.compile_rule(self.rows[str(guaranteed.SOURCE_ID)],self.catalog.items,self.resource)
        self.handler.catalog['items'][str(guaranteed.SOURCE_ID)]=self.rule
        self.handler.catalog['unsupported'].pop(str(guaranteed.SOURCE_ID),None)
        self.mall.items.bag.items={(2,7):NormalItem(guaranteed.SOURCE_ID,5,1,7,flags=1)};self.mall.persist()
    def test_guaranteed_chain_produces_exact_four_then_original_self_choices(self):
        packet=native.request(indices=(),amounts=())
        self.assertEqual(native.error(self.handler.handle_request(0x3e80,packet)),0)
        self.assertEqual(self.total(guaranteed.SOURCE_ID),0);self.assertEqual(self.total(guaranteed.TARGET_ID),4)
        saved=self.mall.store.path.read_bytes();self.handler.handle_request(0x3e80,packet)
        self.assertEqual(saved,self.mall.store.path.read_bytes())
        for tick,index in enumerate((0,1,0,1),2):
            child=next(i for i in self.mall.store.state.items if i.template_id==guaranteed.TARGET_ID)
            self.now[0]+=1
            result=self.handler.handle_request(0x3e80,native.request(tick,slot=child.position,indices=(index,)))
            self.assertEqual(native.error(result),0)
        self.assertEqual((self.total(guaranteed.TARGET_ID),self.total(45002601),self.total(45002701)),(0,2,2))
        self.assertEqual({i.template_id for i in self.mall.store.state.items},{45002601,45002701})
        loaded=self.attach();self.assertEqual(loaded.store.state,self.mall.store.state)
        retry=Gifts(loaded,native.ROLE,'select-session',lambda *a,**kw:None,catalog=self.handler.catalog)
        self.assertEqual(native.error(retry.handle_request(0x3e80,packet)),0)
        self.assertEqual(loaded.store.state,self.mall.store.state);self.assertEqual(loaded.consume(),0)
    def test_source_missing_or_expiring_never_compiles(self):
        source=self.resource['item_policies'].pop(str(guaranteed.SOURCE_ID))
        with self.assertRaisesRegex(ValueError,'missing_item_policy'):
            guaranteed.compile_rule(self.rows[str(guaranteed.SOURCE_ID)],self.catalog.items,self.resource)
        self.resource['item_policies'][str(guaranteed.SOURCE_ID)]=dict(source,expire_duration=1)
        with self.assertRaisesRegex(ValueError,'expiration'):
            guaranteed.compile_rule(self.rows[str(guaranteed.SOURCE_ID)],self.catalog.items,self.resource)
    def test_only_explicit_original_source_and_script_can_compile(self):
        source=self.rows[str(guaranteed.SOURCE_ID)]
        for changed in (dict(source,id=45110103),dict(source,other_effect='LuaActorUseRandomBox(10103)'),dict(source,other_effect='LuaActorUseRandomBox(10104);AddGoods(1,1)')):
            with self.subTest(changed=changed),self.assertRaisesRegex(ValueError,'id_or_script'):
                guaranteed.compile_rule(changed,self.catalog.items,self.resource)
    def test_full_bag_two_sources_retains_everything_on_failure(self):
        self.mall.items.bag.items={(2,i):NormalItem(2002018,100+i,9999,i) for i in range(32) if i!=7}
        self.mall.items.bag.items[(2,7)]=NormalItem(guaranteed.SOURCE_ID,5,2,7,flags=1)
        self.stable_reject(native.request(indices=(),amounts=()))
    def test_authorization_and_no_rare_drop_boundary_is_explicit(self):
        self.assertEqual(self.rule['mode'],'offline_guaranteed_only')
        self.assertEqual(self.rule['grants'],[dict(template_id=45110005,count=4,bound=True,binding=2)])
        self.assertEqual(self.rule['authorization'],guaranteed.AUTHORIZATION)
        self.assertIn('not recovered',self.rule['boundary'])
    def test_missing_generated_catalog_does_not_enable_rule(self):
        catalog={'items':{},'unsupported':{str(guaranteed.SOURCE_ID):{'reason':'original_unknown'}}}
        with tempfile.TemporaryDirectory() as tmp:guaranteed.apply_guaranteed_rules(catalog,Path(tmp)/'absent.json')
        self.assertEqual(catalog['items'],{});self.assertIn(str(guaranteed.SOURCE_ID),catalog['unsupported'])

def load_tests(loader,standard_tests,pattern):
    return unittest.TestSuite(GuaranteedGiftTests(name) for name in GuaranteedGiftTests.__dict__ if name.startswith('test_'))

if __name__=='__main__':unittest.main()
