"""Real fish weights survive native packets, store reload and bag operations."""
import copy,json,struct,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_items import NormalItem,Inventory,item_wire
from native_inventory_transfer import BagTransfers
from native_purchase_store import PurchaseStore,PurchaseError,Offer
from native_mall_catalog import MallCatalog

class FishItemsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
        self.policies=MallCatalog().policies
    def store(self,**kwargs):return PurchaseStore(self.path,123,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100,**kwargs)
    def test_original_weight_union_offset_and_old_normal_wire_unchanged(self):
        item=NormalItem(88113,100,1,0,fish_weight=37);raw=item_wire(item)
        self.assertEqual(len(raw),63);self.assertEqual(struct.unpack_from('>i',raw,59)[0],37)
        self.assertEqual(raw[:59],item_wire(NormalItem(88113,100,1,0))[:59])
    def test_weighted_and_unweighted_awards_never_merge_or_erase_on_reload(self):
        s=self.store(initial_items=[NormalItem(88113,100,1,0,fish_weight=37)])
        s._deliver(s.state,Offer('test',88113,1,'points',0),1)
        s._deliver(s.state,Offer('test',88113,1,'points',0),1,fish_weight=42)
        s._commit(s.state);self.assertEqual(self.store().state,s.state)
        self.assertEqual(sorted((i.fish_weight,i.count) for i in s.state.items),[(0,1),(37,1),(42,1)])
        old=json.loads(self.path.read_text());old['version']=14;old.pop('identity');old.pop('installed_bags');old.pop('bag_expansion_history');self.path.write_text(json.dumps(old))
        with self.assertRaises(PurchaseError):self.store()
    def test_bag_swap_retains_each_fish_weight_and_rejects_weight_on_food(self):
        a=NormalItem(88113,100,1,0,fish_weight=37);b=NormalItem(88113,101,1,1,fish_weight=42)
        bag=Inventory([a,b]);h=BagTransfers(bag,bag_slots=32,stack_limits={88113:9999})
        body=struct.pack('>BBHBHHi',1,2,0,2,1,1,88)
        raw=struct.pack('>IIQQI',28+len(body),0x3e80,1,123,0x3e80)+body
        h.handle_request(0x3e80,raw)
        self.assertEqual(h.last_result['operation'],'swap')
        self.assertEqual((bag.items[(2,1)].guid,bag.items[(2,1)].fish_weight),(100,37))
        with self.assertRaises(PurchaseError):self.store(initial_items=[NormalItem(2220250,3,1,0,fish_weight=37)])

if __name__=='__main__':unittest.main()
