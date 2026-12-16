"""Exact ASN schema checks against retained original decoder instructions."""
from pathlib import Path
import sys,struct,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
from emulate_empty_actor import CPU
import identity_assassination_protocol as p

ACTOR=0x10000034FA033
def request(mid,body):return struct.pack('>IIQQI',28+len(body),mid,1,ACTOR,mid)+body
def accepted():return dict(serial=123,object_rid=0x2000001000123,object_map=10011,map_x=148164,map_y=219140,
    map_index=0,object_map_rid=0,object_level=130,online=1,reward_money=60000,left_secs=10800)

class AssassinationCodecTests(unittest.TestCase):
    def native(self,packet):
        cpu=CPU(packet[8:]);result,consumed=cpu.run(0x3c3f980)
        self.assertEqual(result,0);self.assertEqual(consumed,len(packet)-8)
        return cpu
    def test_list_request_real_filters_count4_and_variable_union(self):
        body=struct.pack('>iii',0,10,1)+struct.pack('>iB',1,1)+struct.pack('>iB',2,1)
        r=p.decode_request(0x4846,request(0x4846,body),ACTOR)
        self.assertEqual(r['filters'],[dict(type=1,value=1)])
        self.assertEqual((r['start'],r['size'],r['order_key'],r['descending']),(0,10,2,1))
        self.native(p.response(0x4846,body))
        bad=struct.pack('>iii',0,10,5)+bytes(25)
        with self.assertRaises(ValueError):p.decode_request(0x4846,request(0x4846,bad),ACTOR)
    def test_native_accept_begin_giveup_and_post(self):
        for mid,body in[(0x4848,struct.pack('>QQQ',123,0,456)),(0x4849,struct.pack('>Q',456)),
                         (0x484a,struct.pack('>Q',123)),(0x484b,bytes(4))]:
            self.assertIsNotNone(p.decode_request(mid,request(mid,body),ACTOR));self.native(p.response(mid,body))
        text='原留言'.encode();body=struct.pack('>QBI',456,1,len(text)+1)+text+b'\0'+struct.pack('>QBQ',60000,0,789)
        r=p.decode_request(0x4847,request(0x4847,body),ACTOR)
        self.assertEqual((r['object_rid'],r['custom_info'],r['reward_money'],r['npc_rid']),(456,'原留言',60000,789))
        self.native(p.response(0x4847,body))
    def test_nonzero_original_list_entry_and_page_max10(self):
        a=accepted();row=dict(serial=a['serial'],object_rid=a['object_rid'],object_level=130,object_name='沧海坞无赖',online=1,
            object_map=10011,failure_count=0,reward_money=60000,fee=0,due_date=10000,is_open=1,is_mine=0,status=0,next_accept=0)
        self.native(p.reward_list(0,1,[row]));self.native(p.reward_list(0,0,[]))
        with self.assertRaises(ValueError):p.reward_list(0,11,[row]*11)
        with self.assertRaises(ValueError):p.list_row(dict(row,object_name='名字过长'*20))
    def test_original_accepted57byte_rows_and_max3(self):
        row=accepted();self.assertEqual(len(p.accepted_row(row)),57)
        self.native(p.accepted_add(row));self.native(p.accepted_sync([row]));self.native(p.accepted_sync([]))
        with self.assertRaises(ValueError):p.accepted_sync([row]*4)
    def test_original_scalar_notifications_and_failures(self):
        for packet in[p.result(mid,123,-120008)for mid in(0x4850,0x4851,0x4852,0x4853)]+[
            p.removed(123,0),p.fight_finish(123,1),p.accept_cd(12345),p.mine_list_empty(),p.fight_begin_notify(ACTOR)]:
            self.native(packet)
        with self.assertRaises(ValueError):p.failure(dict(action='asn_accept',serial=123),0)
    def test_positions_always_fixed3_slots(self):
        row=dict(serial=123,target_rid=456,x=148164,y=219140,z=9234,layer=0)
        empty=p.target_positions([]);one=p.target_positions([row])
        self.assertEqual(len(empty),103);self.assertEqual(len(one),103)
        self.native(empty);self.native(one)
    def test_request_actor_size_and_trailing_strictness(self):
        raw=request(0x4848,struct.pack('>QQQ',1,0,2))
        with self.assertRaises(ValueError):p.decode_request(0x4848,raw,ACTOR+1)
        for value in(raw[:-1],raw+b'x'):
            with self.assertRaises(ValueError):p.decode_request(0x4848,value,ACTOR)

if __name__=='__main__':unittest.main()
