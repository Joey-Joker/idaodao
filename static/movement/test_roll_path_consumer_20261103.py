"""Original codec/consumer bytes plus conditional path-cardinality examples."""
from pathlib import Path
import sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/mall')]
import current_listen_static as native
from emulate_empty_actor import CPU,OUTPUT,STREAM
from skill_movement_protocol import MovePoint,MoveSegment,build_move_event
from static.movement.roll_path_consumer_model_20261103 import group_endpoint_indexes,one_group_endpoints


class NativePathTests(unittest.TestCase):
    def test_actual31_decoder_default_segments_are_not_blocked_or_dynamic(self):
        points=[MovePoint(1000+x,1000,500,0)for x in(0,100,200,300)]
        event=build_move_event(points,0)
        cpu=CPU(event[1:]);cpu.reg.update(rdx=31,r8=STREAM)
        self.assertEqual(cpu.run(0x3BEE3E0),(0,len(event)-1))
        for index in range(4):
            self.assertEqual(cpu.read(OUTPUT+0xAE+4*index,1),0)
            self.assertEqual(cpu.read(OUTPUT+0xAF+4*index,1),0)
        # Original consumer explicitly writes node+11 only for wire type1,
        # whereas the following wire byte becomes node+10(dynamic).
        self.assertEqual(native.rd(0x2CC5ED2,3),bytes.fromhex('884611'))
        self.assertEqual(native.rd(0x2CC5F06,3),bytes.fromhex('884610'))
        self.assertIn('dynamic %d blocked %d',native.string(0x5699D50))
    def test_type1_and_second_byte_have_distinct_schema_fields(self):
        event=build_move_event([MovePoint(1000,1000,500),MovePoint(1300,1000,500)],0,
            segments=[MoveSegment(),MoveSegment(type=1,blocked=1,parameter=27)])
        cpu=CPU(event[1:]);cpu.reg.update(rdx=31,r8=STREAM)
        self.assertEqual(cpu.run(0x3BEE3E0),(0,len(event)-1))
        self.assertEqual([cpu.read(OUTPUT+0xB2,1),cpu.read(OUTPUT+0xB3,1),cpu.read(OUTPUT+0xB4,2)],[1,1,27])
        self.assertEqual(cpu.read(OUTPUT+0xAE,4),0) # descriptor0 consumed at node1
        self.assertEqual(native.rd(0x2CC5EF4,4),bytes.fromhex('41ff4648'))
    def test_group_cardinality_is_conditional_not_a_claim_about_actual_roll(self):
        self.assertEqual(native.rd(0x3714F70,4),bytes.fromhex('418d4701'))
        self.assertEqual(native.rd(0x3714F84,3),bytes.fromhex('4403c0'))
        self.assertEqual(native.rd(0x3715546,5),bytes.fromhex('448b7c2460'))
        self.assertEqual(group_endpoint_indexes(4,1),[1])
        self.assertEqual(group_endpoint_indexes(4,3),[1,2,3])
        self.assertEqual(group_endpoint_indexes(2,1),[1])
        pts=[MovePoint(x,1000,500)for x in(1000,1100,1200,1300)]
        with self.assertRaises(ValueError):one_group_endpoints(pts,proved_native_group_count=None)
        self.assertEqual(one_group_endpoints(pts,proved_native_group_count=1),[pts[0],pts[-1]])


if __name__=='__main__':unittest.main()
