import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import equipment_protocol as p
from native_items import EquipmentItem,NormalItem
ACTOR=0x10000034fa033
EQUIP=bytes.fromhex('0000002900003e800000000000000dcd00010000034fa03300003e800102001b010003000000000000')
SORT=bytes.fromhex('0000002e00003e8000000000000004ce00010000034fa03300003e80050200000000000000010000002000000000')


def packet(body):return struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,ACTOR,0x3e80)+body
def page_request(body):return struct.pack('>IIIIQI',28+len(body),0x496,0,1,ACTOR,0x496)+body


class EquipmentProtocolTests(unittest.TestCase):
    def test_actual_equip_request_zero_count(self):
        out=p.decode_request(0x3e80,EQUIP,ACTOR)
        self.assertEqual((out['operation'],out['source'],out['source_slot'],out['destination'],out['destination_slot'],out['count']),('equip',2,27,1,3,0))
        self.assertEqual(p.equipment_quantity(out['count']),1)
        self.assertEqual(p.equipment_quantity(1),1)
        for count in (-1,2,65535,True):
            with self.assertRaises(ValueError):p.equipment_quantity(count)

    def test_actual_action5_is_sort_not_equipping(self):
        self.assertIsNone(p.decode_request(0x3e80,SORT,ACTOR))
        self.assertEqual(p.decode_sort(SORT,ACTOR),dict(action=5,operation='sort',container=2,merges=[],swaps=[dict(source_slot=0,destination_slot=32)],callback=0))

    def test_sort_variable_arrays_and_bounds(self):
        body=struct.pack('>BBIHHHIHHi',5,2,1,2,4,3,1,9,10,-77)
        out=p.decode_sort(packet(body),ACTOR)
        self.assertEqual(out['merges'],[dict(source_slot=2,destination_slot=4,count=3)])
        self.assertEqual(out['swaps'],[dict(source_slot=9,destination_slot=10)])
        self.assertEqual(out['callback'],-77)
        for n in (129,0xffffffff):
            with self.assertRaises(ValueError):p.decode_sort(packet(b'\x05\x02'+struct.pack('>I',n)),ACTOR)
        for bad in (SORT[:-1],SORT+b'\0'):
            with self.assertRaises(ValueError):p.decode_sort(bad,ACTOR)

    def test_binding_preserves_every_other_flag(self):
        self.assertEqual(p.bound_flags(0xa4,p.BIND_USE,equipping=True),0xa5)
        self.assertEqual(p.bound_flags(0xa5,p.BIND_NONE,equipping=False),0xa5)
        self.assertEqual(p.bound_flags(0xa4,p.BIND_NONE,equipping=True),0xa4)
        self.assertEqual(p.bound_flags(0xa4,p.BIND_USE,equipping=False),0xa4)
        self.assertEqual(p.bound_flags(0xa4,p.BIND_GET,equipping=False),0xa5)
        with self.assertRaises(ValueError):p.bound_flags(0,3,equipping=True)

    def test_same_transfer_codec_supports_unload_swap(self):
        for source,dest,op in ((1,2,'unequip'),(8,2,'unequip'),(2,8,'equip'),(1,1,'equipment_move'),(8,8,'equipment_move'),(1,8,'equipment_move'),(2,2,'bag_transfer'),(52,1,'unsupported_transfer')):
            body=struct.pack('>BBHBHHi',1,source,3,dest,12,0,7)
            self.assertEqual(p.decode_request(0x3e80,packet(body),ACTOR)['operation'],op)
        with self.assertRaises(ValueError):p.decode_request(0x3e80,EQUIP,ACTOR+1)
        for bad in (EQUIP[:-1],EQUIP+b'\0'):
            with self.assertRaises(ValueError):p.decode_request(0x3e80,bad,ACTOR)

    def test_success_updates_then_notice_then_exact_result(self):
        load=EquipmentItem(100,500,3,1000,container=1,flags=0x81)
        unload=EquipmentItem(200,600,27,500,container=2,flags=1)
        before=(load,unload)
        packets=p.success_packets(before,(),template_id=100,callback=7,load_guid=500,unload_guid=600,bag_slots=200)
        self.assertEqual([int.from_bytes(x[4:8],'big') for x in packets],[0x3e82,0x3e83,0x3e81])
        self.assertEqual(packets[1][12:],struct.pack('>QQ',500,600))
        self.assertEqual(packets[2][12:],struct.pack('>BiIi',1,0,100,7))
        self.assertEqual(before,(load,unload))

    def test_ordinary_scope_cannot_emit_fashion_lingshi_or_duplicate_locations(self):
        options=dict(template_id=100,callback=0,bag_slots=200)
        for position in (16,50,52,101):
            with self.assertRaises(ValueError):p.success_packets([EquipmentItem(100,500,position,1000,container=1)],(),**options)
        with self.assertRaises(ValueError):p.success_packets([NormalItem(100,500,1,0)],(),**options)
        item=EquipmentItem(100,500,3,1000,container=1)
        with self.assertRaises(ValueError):p.success_packets([item],[(1,3)],**options)

    def test_pvp_snapshot_retains_container_and_slot_domain(self):
        item=EquipmentItem(6004040,700,4,1000,container=8)
        packets=p.success_packets([item],[(2,26)],template_id=item.template_id,callback=0,load_guid=700,bag_slots=32)
        self.assertEqual([int.from_bytes(x[4:8],'big') for x in packets],[0x3e82,0x3e83,0x3e81])
        # Keep both same-index equipment domains independently occupied.
        p.success_packets([item,EquipmentItem(6003084,701,4,1000,container=1)],(),template_id=6004040,callback=0,bag_slots=32)
        for slot in (-1,16,50,52):
            with self.assertRaises(ValueError):p.success_packets([EquipmentItem(6004040,700,slot,1000,container=8)],(),template_id=6004040,callback=0,bag_slots=32)

    def test_original_page_info_fixed_two_names_and_selector(self):
        for selected in (1,8):
            out=p.page_info(selected)
            body=b'\0\0\0\x04PVE\0\0\0\0\x04PVP\0'+bytes([selected])
            self.assertEqual(out,struct.pack('>III',12+len(body),0x492,0x492)+body)
        self.assertEqual(p.page_info(1,('',''))[12:],b'\0\0\0\x01\0'*2+b'\x01')
        for bad in (0,2,True,255):
            with self.assertRaises(ValueError):p.page_info(bad)
        for names in (('only',),('x','y','z'),('a'*36,'b'),('a\0b','c')):
            with self.assertRaises(ValueError):p.page_info(1,names)

    def test_page_request_actor_lengths_and_nonzero_failure(self):
        for selected in (1,8):
            req=p.decode_request(0x496,page_request(bytes([selected])),ACTOR)
            self.assertEqual(req,{'mid':0x496,'action':'switch','selected':selected})
            self.assertEqual(p.switch_page(selected)[12:],struct.pack('>iB',0,selected))
            self.assertEqual(p.failure(req,-117017)[12:],struct.pack('>iB',-117017,selected))
        # Invalid semantic selector is retained solely so owner can reject it.
        req=p.decode_request(0x496,page_request(b'\x02'),ACTOR)
        self.assertEqual(p.failure(req,-117002)[12:],struct.pack('>iB',-117002,2))
        with self.assertRaises(ValueError):p.switch_page(2)
        with self.assertRaises(ValueError):p.failure(req,0)
        with self.assertRaises(ValueError):p.decode_request(0x496,page_request(b'\x01'),ACTOR+1)
        for body in (b'',b'\x01\x08'):
            with self.assertRaises(ValueError):p.decode_request(0x496,page_request(body),ACTOR)


if __name__=='__main__':unittest.main()
