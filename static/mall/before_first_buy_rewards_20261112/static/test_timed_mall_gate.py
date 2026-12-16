"""限时商品在时效恢复前不扣款；全部交易仅使用临时档。"""
from pathlib import Path
import copy,hashlib,json,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_native_mall as shared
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

    def test_remaining_1_product_rejects_before_debit_or_receipt(self):
        mall=self.attach();before=copy.deepcopy(mall.store.state)
        self.assertEqual(len(self.remaining),1)
        for tick,p in enumerate(self.remaining,100):
            with self.subTest(product=p['product_id']):
                replies=mall.handle_request(0x3a6b,shared.request([self.price_row(p['product_id'])],tick=tick))
                self.assertEqual(self.error(replies),-68520)
                self.assertEqual(self.events[-1][1]['reason'],'item_lifetime_not_recovered')
                self.assertEqual(mall.store.state,before)
                self.assertFalse(mall.store.path.exists())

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
        good=self.price_row(313);timed=self.price_row(8309)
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
        # Simulate an order committed by the previous version, in this temp save.
        with patch.object(self.catalog,'timed_items',{}):
            self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        before.items.sort(key=lambda item:item.position)
        mall=self.attach()
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        self.assertEqual(mall.store.state,before)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(self.error(mall.handle_request(0x3a6b,shared.request([self.price_row(8309)],tick=20))),-68520)
        self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_all_other_original_quotes_keep_their_previous_result(self):
        historical=json.loads((ROOT/'static/mall/full_audit_20261111.json').read_bytes())['product_details']
        affected={p['product_id']for p in self.remaining}
        changed=[]
        for p in historical:
            cid,count,price,currency=self.price_row(p['id'])
            try:
                self.catalog.quote(dict(commodity_id=cid,count=count,price=price,price_type=currency))
                actual='quote_supported'
            except CatalogError:
                actual='rejected_before_charge'
            if actual!=p['purchase']:changed.append(cid)
        self.assertEqual(set(changed),affected)
        self.assertEqual(len(changed),1)

if __name__=='__main__':unittest.main()
