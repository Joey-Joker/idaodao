"""Exact original ExtItem membership and full normal-resource use conditions."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import copy,hashlib,json,struct,sys,tempfile,unittest

HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE)]
import native_bag_expansion as expansion
from build_bag_expansion_catalog import build
from native_items import NormalItem,Inventory
from native_inventory_transfer import BagTransfers
from native_mall import Mall
from native_purchase_store import ItemPolicy

class OriginalBagCatalogTests(unittest.TestCase):
    def tearDown(self):expansion.catalog.cache_clear()

    def test_exact_read_only_source_build_matches_catalog_and_all_capacities(self):
        doc=json.loads(expansion.CATALOG_PATH.read_text(encoding='utf8'))
        source=Path(doc['source']);self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),doc['source_sha256'])
        self.assertEqual(build(source),doc)
        self.assertEqual(sum(r['supported'] for r in expansion.catalog().values()),14)
        self.assertEqual({tid:expansion.bag_row(tid)['capacity'] for tid in (9554007,9554008,9554009,9554051,9554069,9554077)},
                         {9554007:12,9554008:15,9554009:18,9554051:24,9554069:30,9554077:40})
        self.assertEqual(doc['items']['9554009']['characteristics'],[10000,6])
        self.assertEqual(doc['items']['10901020']['characteristics'],[6,10000])
        with self.assertRaises(expansion.BagError):expansion.bag_row(9554026)
        with self.assertRaises(expansion.BagError):expansion.bag_row(9554006)

    def test_unrecovered_script_or_category_mutation_is_not_silently_accepted(self):
        original=json.loads(expansion.CATALOG_PATH.read_text(encoding='utf8'))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'catalog.json'
            for field,value in [('condition','return false'),('client_effect','Unknown()'),('preprocess',1),('characteristics',[10000,7]),('expire_type',3),('count_limit_id',1)]:
                with self.subTest(field=field):
                    bad=copy.deepcopy(original);bad['items']['9554009'][field]=value
                    path.write_text(json.dumps(bad),encoding='utf8');expansion.catalog.cache_clear()
                    with patch.object(expansion,'CATALOG_PATH',path):
                        with self.assertRaises(expansion.BagError):expansion.catalog()

    def test_real_original_eighteen_row_drives_one_durable_install_without_mock_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            actor=281475032260659;bag=Inventory([NormalItem(9554009,101,1,0)],
                effect_handler=SimpleNamespace(powers={0:(280,280),1:(500,500)},ready_at={},clock=lambda:100.))
            owner=SimpleNamespace(actor=actor,bag=bag,save_path=Path(folder)/'role.json',equipment=(),
                transfers=BagTransfers(bag,bag_slots=32,stack_limits={},zero_means_all=True))
            mall=Mall(owner,'b'*32,lambda *a,**k:None,catalog=SimpleNamespace(products={},
                policies={9554009:ItemPolicy('normal',1,allowed_flags=(0,1))}))
            handler=expansion.BagExpansion(mall,{'level':130},'b'*32,lambda *a,**k:None)
            body=b'\x03'+struct.pack('>BHB',2,0,0)+bytes(4)+struct.pack('>HHHi',1,0,0,77)
            request=struct.pack('>IIQQI',28+len(body),0x3e80,1,actor,0x3e80)+body
            packets=handler.handle_request(0x3e80,request)
            self.assertEqual(int.from_bytes(packets[-1][13:17],'big',signed=True),0)
            self.assertEqual(mall.store.state.bag_slots,50)
            self.assertEqual(mall.store.state.installed_bags,[NormalItem(9554009,101,1,0,container=3,flags=1)])
            self.assertEqual(json.loads(mall.store.path.read_text())['bag_slots'],50)

if __name__=='__main__':unittest.main()
