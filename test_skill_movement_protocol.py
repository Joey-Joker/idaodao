import math
import struct
import unittest
from skill_protocol import build_cast_visual_probe
from skill_movement_protocol import MovePoint,MoveSegment,build_big_jump_path,build_move_event,with_move_path

class NativeBigJumpPathTests(unittest.TestCase):
    def test_scene_export_path_wire_layout(self):
        points = [MovePoint(-1, 0x020304, -300, 7), MovePoint(10, -20, 30, 6)]
        packet = build_big_jump_path(0x0102030405060708, points, 1.5,
                                     move_type=6, direction_sync=1)
        self.assertEqual(packet, bytes.fromhex(
            '00000035 00000014 00000014 0102030405060708 06 02 '
            'ffffffff 00020304 fffffed4 07 0000000a ffffffec 0000001e 06 01 3fc00000'))

    def test_native_point_limit_and_direction(self):
        point = MovePoint(-(1 << 31), (1 << 31) - 1, 0, 255)
        for count in (1, 20):
            packet = build_big_jump_path(1, [point] * count, 0, move_type=0, direction_sync=0)
            self.assertEqual((packet[21], len(packet)), (count, 27 + 13 * count))
        for count in (0, 21):
            with self.assertRaises(ValueError):
                build_big_jump_path(1, [point] * count, 0, move_type=0, direction_sync=0)
        with self.assertRaises(ValueError):
            build_big_jump_path(1, [point], math.inf, move_type=0, direction_sync=0)

class NativeMovePathTests(unittest.TestCase):
    def test_wire_layout_two_points_and_segments(self):
        points=[MovePoint(0x010203,0x040506,0x070809,0xff),MovePoint(10,20,30,0)]
        event=build_move_event(points,0)
        self.assertEqual(event[:5],b'\x1f\x00\x00\x00\x02')
        self.assertEqual(event[5:15],bytes.fromhex('010203040506070809ff'))
        self.assertEqual(event[15:25],bytes.fromhex('00000a00001400001e00'))
        self.assertEqual(event[25:],bytes(4))
    def test_negative_heading_wraps_without_reversing(self):
        points=[MovePoint(100,200,300),MovePoint(100,1900,300)]
        positive=build_move_event(points,math.pi/2)
        negative=build_move_event(points,-math.pi/2)
        self.assertEqual(struct.unpack_from('>H',positive,2)[0],15707)
        self.assertEqual(struct.unpack_from('>H',negative,2)[0],47123)
    def test_combines_direction_event_and_path_without_altering_decoration(self):
        base=build_cast_visual_probe(16103001,18,19,routine=0x101,caster_direction=1)
        packet=with_move_path(base,[MovePoint(1,2,3),MovePoint(1701,2,3)],1)
        self.assertEqual((len(packet),packet[37]),(82,2))
        self.assertEqual(packet[38:45],base[38:45])
        self.assertEqual(packet[45],31)
        self.assertEqual(packet[-8:],base[-8:])
    def test_native_boundaries_and_variant_segment(self):
        points=[MovePoint(0,0,0)]*17
        self.assertEqual(len(build_move_event(points,0)),5+17*12)
        self.assertEqual(len(build_move_event(points[:2],0,segments=[MoveSegment(1,1,33),MoveSegment()])),31)
        for invalid in (points[:1],points+[points[0]],[MovePoint(-1,0,0)]*2):
            with self.assertRaises(ValueError):build_move_event(invalid,0)
        with self.assertRaises(ValueError):build_move_event(points,math.inf)

if __name__=='__main__':unittest.main()
