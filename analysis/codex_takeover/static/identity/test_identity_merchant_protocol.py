"""Original merchant packet/field validation via retained native CPU decoder."""
from pathlib import Path
import sys,struct,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
from emulate_empty_actor import CPU,OUTPUT
import identity_merchant_protocol as p
ACTOR=0x10000034fa033
def request(mid,body):return struct.pack('>IIQQI',28+len(body),mid,1,ACTOR,mid)+body
class MerchantCodecTests(unittest.TestCase):
    def native(self,packet):
        c=CPU(packet[8:]);ret,consumed=c.run(0x3cc8fd0);self.assertEqual(ret,0);self.assertEqual(consumed,len(packet)-8);return c
    def test_native_fixed_three_buy_fields_not_nine(self):
        b=struct.pack('>3i',10,0,2);r=p.decode_request(0x80eb,request(0x80eb,b),ACTOR)
        self.assertEqual(r['counts'],[10,0,2]);self.native(p.response(0x80eb,b))
        with self.assertRaises(ValueError):p.decode_request(0x80eb,request(0x80eb,bytes(36)),ACTOR)
    def test_native_three_dynamic_sale_rows(self):
        rows=[[10,2,1],[],[3,4]];b=b''.join(p.sale_row(r)for r in rows)
        self.assertEqual(p.decode_request(0x80ed,request(0x80ed,b),ACTOR)['rows'],rows);self.native(p.response(0x80ed,b))
        with self.assertRaises(ValueError):p.decode_request(0x80ed,request(0x80ed,b+b'\0'),ACTOR)
        with self.assertRaises(ValueError):p.sale_row([0]*4)
    def test_native_full_nonzero_snapshot_every_domain(self):
        basic=dict(has_xing_xia_count=1,latest_xing_xia_time=1000,sys_buy_money_cost=1_000_000,latest_sys_buy_time=1100,
            avg_gongli=18000,avg_gongli_status=1,latest_update_avg_gongli_time=1200,
            cached_sys_practice_count=37,cached_sys_practice_time=1600,
            items=[dict(count=10,expire_time=1800000000),dict(count=0,expire_time=0),dict(count=2,expire_time=1800000000)])
        trade=dict(avg_gongli_status=1,total_cost_money=1_200_000,cities=[[1,2,3],[4,5,6],[]],update_time=1300)
        settlement=dict(sell_total_money=260000,extra_reward_count=0,time=1400)
        packet=p.snapshot(ACTOR,extra_item_price=600000,last_ranks=[dict(item_type=0,city_id=1)],basic=basic,trade=trade,settlement=settlement)
        c=self.native(packet);self.assertEqual(c.read(OUTPUT+4,8),600000)
        self.assertEqual(c.read(OUTPUT+4+0x54+8,8),1_000_000);self.assertEqual(c.read(OUTPUT+4+0x98,8),ACTOR)
        self.assertEqual(c.read(OUTPUT+4+0x54+0x24,4),10)
        self.assertEqual(c.read(OUTPUT+4+0x54+0x3c,4),37)
    def test_native_full_current_place_counts_and_bounds(self):
        rows=[dict(item_type=i%3,city_id=i//3,place_count=i*10)for i in range(9)]
        c=self.native(p.current_prices(rows,1800000000));self.assertEqual(c.read(OUTPUT+4+4,4),9)
        self.assertEqual(c.read(OUTPUT+4+4+4+8,4),0)
        self.native(p.current_prices([],0,-120008))
        with self.assertRaises(ValueError):p.current_prices(rows+[rows[0]],0)
        with self.assertRaises(ValueError):p.current_prices([dict(item_type=0,city_id=10010,place_count=1)],0)
        with self.assertRaises(ValueError):p.current_prices([dict(item_type=3,city_id=0,place_count=1)],0)
        with self.assertRaises(ValueError):p.current_prices([dict(item_type=0,city_id=0,place_count=-1)],0)
    def test_native_scalar_queries_results_and_actor_bounds(self):
        for mid in(0x80ef,0x80f1,0x80f3):
            body=struct.pack('>i',0);self.assertIsNotNone(p.decode_request(mid,request(mid,body),ACTOR));self.native(p.response(mid,body))
        for mid in(0x80ec,0x80ee,0x80f2):
            self.native(p.result(mid));self.native(p.result(mid,-120008))
        with self.assertRaises(ValueError):p.decode_request(0x80ef,request(0x80ef,bytes(4)),ACTOR+1)
        with self.assertRaises(ValueError):p.failure(dict(mid=0x80eb),0)
if __name__=='__main__':unittest.main()
