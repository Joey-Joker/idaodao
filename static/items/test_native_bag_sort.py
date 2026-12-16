from dataclasses import asdict
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_items import NormalItem,EquipmentItem
from native_bag_sort import quote


def command(merges=(),swaps=()):return dict(action=5,operation='sort',container=2,merges=list(merges),swaps=[dict(source_slot=a,destination_slot=b) for a,b in swaps],callback=77)
def role(items):return dict(bag_slots=32,inventory=[asdict(x) for x in items],stack_limits={10:9})


class NativeBagSortTests(unittest.TestCase):
    def test_original_food_auto_partition_retains_guid_and_count(self):
        food=NormalItem(2220250,8070450532247928833,5,0)
        r=role([food]);plan=quote(r,{},command(swaps=[(0,32)]),10)
        self.assertNotIn('error',plan)
        self.assertEqual(plan['bag_replacement'],[NormalItem(2220250,food.guid,5,32)])
        again=quote(role(plan['bag_replacement']),{},command(swaps=[(32,331)]),11)
        self.assertEqual(again['bag_replacement'][0].position,331)
        self.assertEqual(quote(r,{},command(swaps=[(0,332)]),12)['error'],-117003)

    def test_special_area_cannot_admit_ordinary_equipment_via_swap(self):
        r=role([NormalItem(2220250,100,5,32),EquipmentItem(10000,200,0,777)])
        before=copy.deepcopy(r)
        plan=quote(r,{},command(swaps=[(32,0)]),10)
        self.assertEqual(plan['error'],-117003)
        self.assertEqual(r,before)
        self.assertNotIn('bag_replacement',plan)

    def test_actual_out_of_capacity_swap_is_original_error_and_atomic(self):
        r=role([NormalItem(10,100,4,0)]);before=copy.deepcopy(r)
        plan=quote(r,{},command(swaps=[(0,32)]),10)
        self.assertEqual(plan['error'],-117003)
        self.assertNotIn('bag_replacement',plan)
        self.assertEqual(r,before)
        self.assertEqual(int.from_bytes(plan['response'][0][13:17],'big',signed=True),-117003)

    def test_ordered_swap_move_retains_every_item_field(self):
        a=NormalItem(10,100,4,0,flags=0x81)
        b=EquipmentItem(10000,200,7,777,flags=0xa1,lingshi=dict(main_attr=1,refine=2,identified=1,lingli=3,refining=0,entries=[]))
        r=role([a,b]);plan=quote(r,{},command(swaps=[(0,7),(7,31)]),0)
        final={x.position:x for x in plan['bag_replacement']}
        self.assertEqual(asdict(final[31]),dict(asdict(a),position=31))
        self.assertEqual(asdict(final[0]),dict(asdict(b),position=0))
        self.assertEqual(plan['affected_slots'],[0,7,31])
        self.assertEqual(len(plan['notifications']),1)

    def test_merges_before_swaps_preserve_destination_guid(self):
        r=role([NormalItem(10,100,3,0,flags=1),NormalItem(10,200,4,1,flags=1)])
        merges=[dict(source_slot=0,destination_slot=1,count=3)]
        plan=quote(r,{'kept':1},command(merges,[(1,2)]),1)
        self.assertEqual(plan['bag_replacement'],[NormalItem(10,200,7,2,flags=1)])
        self.assertEqual(plan['progress'],{'kept':1})
        self.assertEqual(plan['affected_slots'],[0,1,2])

    def test_late_failure_discards_earlier_valid_operations(self):
        r=role([NormalItem(10,100,3,0),NormalItem(10,200,4,1)])
        original=copy.deepcopy(r)
        plan=quote(r,{},command([dict(source_slot=0,destination_slot=1,count=1)],[(1,32)]),1)
        self.assertEqual(plan['error'],-117003)
        self.assertEqual(r,original)
        self.assertNotIn('bag_replacement',plan)
        self.assertEqual(plan['notifications'],[])

    def test_merge_identity_quantity_and_limit_rejections(self):
        for source,dest,count,err in [
            (NormalItem(10,100,3,0),NormalItem(10,200,4,1,flags=1),1,-117007),
            (NormalItem(10,100,3,0),NormalItem(10,200,4,1),0,-117006),
            (NormalItem(10,100,3,0),NormalItem(10,200,8,1),2,-117005),
            (EquipmentItem(10,100,0,800),NormalItem(10,200,4,1),1,-117007),
        ]:
            r=role([source,dest]);plan=quote(r,{},command([dict(source_slot=0,destination_slot=1,count=count)]),1)
            self.assertEqual(plan['error'],err)
            self.assertNotIn('bag_replacement',plan)
        r=role([NormalItem(10,100,3,0),NormalItem(10,200,4,1)]);r['stack_limits']={}
        self.assertEqual(quote(r,{},command([dict(source_slot=0,destination_slot=1,count=1)]),1)['error'],-117009)

    def test_villa_fengshui_items_cannot_merge_and_keep_values_when_moved(self):
        source=NormalItem(183001,100,1,0,subtype=14,villa_furniture={'fs_value':70})
        dest=NormalItem(183001,200,1,1,subtype=14,villa_furniture={'fs_value':90})
        plan=quote(role([source,dest]),{},command([dict(source_slot=0,destination_slot=1,count=1)]),1)
        self.assertEqual(plan['error'],-117007)
        self.assertNotIn('bag_replacement',plan)
        moved=quote(role([source,dest]),{},command(swaps=[(0,2),(1,0)]),1)
        self.assertNotIn('error',moved)
        self.assertEqual({item.position:item.villa_furniture['fs_value']
                          for item in moved['bag_replacement']},{0:90,2:70})

    def test_nop_no_replacement_and_authoritative_lock(self):
        r=role([NormalItem(10,100,3,0)])
        plan=quote(r,{},command(swaps=[(0,0),(1,2)]),0)
        self.assertNotIn('bag_replacement',plan)
        self.assertEqual(plan['affected_slots'],[])
        r['locked_guids']=[100]
        self.assertEqual(quote(r,{},command(swaps=[(0,1)]),0)['error'],-117021)

    def test_strict_capacity_and_original_data_integrity(self):
        for capacity in (31,465,65536,True):
            r=role([]);r['bag_slots']=capacity
            with self.assertRaises(ValueError):quote(r,{},command(),0)
        for items in ([NormalItem(10,100,3,32)], [NormalItem(10,100,3,0),NormalItem(10,100,4,1)]):
            with self.assertRaises(ValueError):quote(role(items),{},command(),0)
        self.assertEqual(quote(role([]),{},command(swaps=[(True,1)]),0)['error'],-117003)


if __name__=='__main__':unittest.main()
