"""Original food/crop region: native move/use/sort and full resynchronization."""
import copy,struct,sys,unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[2]),str(Path(__file__).resolve().parents[1])]
from native_items import Inventory,NormalItem,EquipmentItem
from native_inventory_transfer import BagTransfers
from gm_core import sorted_bag
from native_purchase_store import ItemPolicy

def move(a,b,count=0):
    body=struct.pack('>BBHBHHi',1,2,a,2,b,count,0)
    return struct.pack('>IIQQI',28+len(body),0x3e80,1,281475032260659,0x3e80)+body

class SpecialBagOperations(unittest.TestCase):
    def test_native_drag_split_merge_and_end_boundary(self):
        food=NormalItem(2220250,100,5,32);bag=Inventory([food])
        transfers=BagTransfers(bag,bag_slots=32,stack_limits={2220250:9999},zero_means_all=True)
        for a,b,n in [(32,331,2),(331,32,0),(32,33,0)]:
            packets=transfers.handle_request(0x3e80,move(a,b,n))
            self.assertTrue(transfers.last_result['accepted']);self.assertEqual(packets[-1][13:17],bytes(4))
            self.assertEqual(sum(i.count for i in bag.items.values()),5)
        before=copy.deepcopy(bag.items)
        transfers.handle_request(0x3e80,move(33,332))
        self.assertFalse(transfers.last_result['accepted']);self.assertEqual(bag.items,before)
    def test_villa_fengshui_source_stays_distinct_on_split_and_swap(self):
        first=NormalItem(183001,100,2,0,subtype=14,villa_furniture={'fs_value':70})
        second=NormalItem(183001,200,1,1,subtype=14,villa_furniture={'fs_value':90})
        bag=Inventory([first,second])
        transfers=BagTransfers(bag,bag_slots=32,stack_limits={183001:9})
        before=copy.deepcopy(bag.items)
        transfers.handle_request(0x3e80,move(0,1,1))
        self.assertFalse(transfers.last_result['accepted']);self.assertEqual(bag.items,before)
        transfers.handle_request(0x3e80,move(0,2,1))
        self.assertTrue(transfers.last_result['accepted'])
        self.assertEqual({slot:item.villa_furniture['fs_value'] for (_,slot),item in bag.items.items()},
                         {0:70,1:90,2:70})
        transfers.handle_request(0x3e80,move(0,1,1))
        self.assertTrue(transfers.last_result['accepted'])
        self.assertEqual({slot:(item.villa_furniture['fs_value'],item.count)
                          for (_,slot),item in bag.items.items()},
                         {0:(90,1),1:(70,1),2:(70,1)})
    def test_equipment_cannot_displace_food_into_ordinary_item_special_slot(self):
        bag=Inventory([NormalItem(2220250,100,5,32),EquipmentItem(6003084,200,0,1800)])
        transfers=BagTransfers(bag,bag_slots=32,stack_limits={2220250:9999},zero_means_all=True)
        before=copy.deepcopy(bag.items)
        transfers.handle_request(0x3e80,move(0,32))
        self.assertFalse(transfers.last_result['accepted']);self.assertEqual(bag.items,before)
    def test_original_use_can_decrement_and_clear_special_slot(self):
        bag=Inventory([NormalItem(2220250,100,2,32)],consumables=[2220250],effect_handler=lambda *a:[])
        body=b'\x03'+struct.pack('>BHB',2,32,0)+bytes(4)+struct.pack('>HHHi',1,0,0,0)
        raw=struct.pack('>IIQQI',28+len(body),0x3e80,1,281475032260659,0x3e80)+body
        self.assertIsNotNone(bag.handle_request(0x3e80,raw));self.assertEqual(bag.items[(2,32)].count,1)
        self.assertIsNotNone(bag.handle_request(0x3e80,raw));self.assertEqual(bag.items,{})
    def test_gm_sort_keeps_original_partition_and_identity(self):
        items=[NormalItem(2220250,100,5,32),NormalItem(100,200,4,31)]
        result=sorted_bag(items,{2220250:ItemPolicy('normal',9999),100:ItemPolicy('normal',9)})
        self.assertEqual({i.guid:i.position for i in result},{100:32,200:0})
        self.assertEqual(sum(i.count for i in result),9)

if __name__=='__main__':unittest.main()
