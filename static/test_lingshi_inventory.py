"""Equipment ext5: native codec agreement and atomic store preservation."""
from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent/'mall'))
from emulate_empty_actor import CPU
import test_gm_tool as fixtures
from native_items import EquipmentItem,equipment_union,item_wire
from native_purchase_store import PurchaseError,Offer
from lingshi_protocol import item as extension

def sample(n=2):return dict(main_attr=8102012,refine=1,identified=2,lingli=123,refining=0,entries=[{'id':8101012+i,'refine':i} for i in range(n)])

class LingshiInventoryTests(unittest.TestCase):
    def test_original_equipment_decoder_consumes_ext5_and_preserves_old_bytes(self):
        plain=EquipmentItem(200,9,0,1000)
        self.assertEqual(len(equipment_union(plain)),36)
        for n in (0,2,5):
            value=EquipmentItem(200,9,0,1000,lingshi=sample(n));raw=equipment_union(value)
            self.assertEqual(raw[:27],equipment_union(plain)[:27]);self.assertEqual(raw[27],5)
            self.assertEqual(raw[28:28+13+6*n],extension(sample(n)));self.assertEqual(raw[-8:],bytes(8))
            cpu=CPU(raw);result,used=cpu.run(0x39294f0)
            self.assertEqual((result,used),(0,len(raw)))
            self.assertEqual(len(item_wire(value)),39+len(raw))
    def test_commit_restart_ordinary_purchase_keep_extension_and_binding(self):
        case=fixtures.GMTests();case.setUp()
        try:
            store=case.mall.store;proposed=copy.deepcopy(store.state)
            value=EquipmentItem(200,9,0,1000,flags=1,lingshi=sample())
            proposed.items.append(value);store._commit(proposed)
            loaded=case.make_mall().store
            self.assertEqual(next(i for i in loaded.state.items if i.guid==9),value)
            loaded.purchase(Offer('later',100,1,'points',1),1,'later')
            self.assertEqual(next(i for i in case.make_mall().store.state.items if i.guid==9),value)
        finally:case.tearDown()
    def test_invalid_ext_never_replaces_saved_state(self):
        case=fixtures.GMTests();case.setUp()
        try:
            store=case.mall.store;store._commit(copy.deepcopy(store.state));before=store.path.read_bytes()
            for change in ({'entries':[{}]},{'refine':65536},{'lingli':-1},{'refining':2}):
                proposed=copy.deepcopy(store.state);data=sample();data.update(change)
                proposed.items.append(EquipmentItem(200,9,0,1000,lingshi=data))
                with self.assertRaises(PurchaseError):store._commit(proposed)
                self.assertEqual(store.path.read_bytes(),before)
        finally:case.tearDown()

if __name__=='__main__':unittest.main()
