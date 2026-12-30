"""限时商品在时效恢复前不扣款；全部交易仅使用临时档。"""
from pathlib import Path
import copy,hashlib,json,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from static import test_native_mall as shared
from career_transfer_rules import BOX_PRODUCT
from native_mall_catalog import MallCatalog,CatalogError
from timed_fashion_catalog import enabled_ids

ROOT=Path(__file__).resolve().parents[1]

class TimedMallTests(unittest.TestCase):
    attach=shared.MallTests.attach
    error=shared.MallTests.error
    setUp=shared.MallTests.setUp
    tearDown=shared.MallTests.tearDown

    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog()
        cls.scope=json.loads((ROOT/'static/mall/timed_direct_quote_diagnostic_20261112.json').read_bytes())['products']
        supported=enabled_ids()
        cls.remaining=[p for p in cls.scope if any(i['id']not in supported for i in p['items'])]
        cls.restored=[p for p in cls.scope if p not in cls.remaining]

    def price_row(self,cid):
        p=self.catalog.products[cid]
        price=0 if p['is_free'] else p['discount'] if p['use_discount'] else p['price']
        return cid,1,price,p['currency_id']

    def test_lifetime_resource_exactly_preserves_all_known_original_fields(self):
        doc=json.loads((ROOT/'static/mall/item_lifetimes.json').read_bytes())
        raw=(ROOT/doc['source']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),doc['source_sha256'])
        original=json.loads(raw)['item_policies'];fields=next(iter(doc['items'].values())).keys()
        expected={k:{f:v[f]for f in fields}for k,v in original.items()if any(v[f]for f in fields)}
        self.assertEqual(doc['items'],expected)
        self.assertEqual(len(expected),342)
        self.assertEqual({i['policy']['expire_type']for p in self.scope for i in p['items']},{2,3})

    def test_transfer_box_delivers_one_of_each_pill_and_only_times_return(self):
        mall=self.attach();before=copy.deepcopy(mall.store.state)
        now=1795053600
        mall.store.wall_clock=lambda:now
        self.assertEqual(len(self.remaining),1)
        self.assertEqual(self.remaining[0]['product_id'], BOX_PRODUCT)
        replies=mall.handle_request(0x3a6b,shared.request([self.price_row(BOX_PRODUCT)],tick=100))
        self.assertEqual(self.error(replies),0)
        self.assertEqual(mall.store.state.wallets,dict(before.wallets,bound_points=before.wallets['bound_points']-50000))
        self.assertEqual(sorted((i.template_id,i.count,i.flags&1,i.expire_time) for i in mall.store.state.items
                                if i.template_id in (180956,180958)),[(180956,1,1,now+2592000),(180958,1,1,0)])

    def test_restored_349_products_have_authoritative_quotes_for_verified_timed_wardrobe(self):
        self.assertEqual(len(self.restored),349)
        for p in self.restored:
            cid,count,price,currency=self.price_row(p['product_id'])
            entries=self.catalog.quote(dict(commodity_id=cid,count=count,price=price,price_type=currency))
            self.assertTrue(entries)
            self.assertTrue(all(offer.template_id in enabled_ids()for offer,quantity in entries if str(offer.template_id)in self.catalog.timed_items))

    def test_mixed_cart_and_mixed_bundle_preserve_existing_file_and_bag(self):
        mall=self.attach();self.assertEqual(self.error(mall.handle_request(0x3a6b,shared.request([self.price_row(313)]))),0)
        before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes();bag=dict(self.items.bag.items)
        good=self.price_row(313);timed=(BOX_PRODUCT,1,49999,1)
        for rows in ([good,timed],[timed,good]):
            self.assertEqual(self.error(mall.handle_request(0x3a6b,shared.request(rows,tick=25))),-68520)
            self.assertEqual(mall.store.state,before)
            self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(self.items.bag.items,bag)
        product=dict(self.catalog.products[313],items=[{'template_id':150300,'count':1},{'template_id':180956,'count':1}])
        with patch.dict(self.catalog.products,{313:product}):
            self.assertEqual(self.error(mall.handle_request(0x3a6b,shared.request([good],tick=26))),-68520)
        self.assertEqual(mall.store.state,before)
        self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_existing_committed_timed_order_retry_still_deduplicates_after_reload(self):
        mall=self.attach();packet=shared.request([self.price_row(8309)])
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        before.items.sort(key=lambda item:item.position)
        mall=self.attach()
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        self.assertEqual(mall.store.state,before)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(self.error(mall.handle_request(0x3a6b,shared.request([self.price_row(8309)],tick=20))),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],before.wallets['bound_points']-50000)

    def test_lifetime_gate_changes_only_products_with_pending_lifetimes(self):
        def quote_outcomes():
            outcomes={}
            for product_id in self.catalog.products:
                cid,count,price,currency=self.price_row(product_id)
                try:
                    self.catalog.quote(dict(commodity_id=cid,count=count,price=price,price_type=currency),
                        now=1794901000,level=200,role_model='00000001',completed_achievements={})
                except CatalogError as error:
                    outcomes[cid]=str(error)
                else:
                    outcomes[cid]=None
            return outcomes

        with patch.object(self.catalog,'timed_items',{}), patch('native_mall_catalog.BOX_PRODUCT', -1):
            baseline=quote_outcomes()
        actual=quote_outcomes()
        changed={cid:reason for cid,reason in actual.items()if reason!=baseline[cid]}
        self.assertEqual(changed,{})

if __name__=='__main__':unittest.main()
