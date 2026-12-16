import math
import struct
import unittest
from skill_protocol import build_cast_visual_probe
from skill_direction_protocol import with_caster_direction

class NativeDirectionTests(unittest.TestCase):
    def test_exact_negative_request_angle_and_unmodified_fields(self):
        baseline=build_cast_visual_probe(16103001,0x10000034fa031,19,routine=0x101)
        packet=with_caster_direction(baseline,-math.pi/2)
        self.assertEqual(len(packet),53)
        self.assertEqual(packet[4:37],baseline[4:37])
        self.assertEqual(packet[37:45],b'\x01\x24\x00\xbf\xc9\x0f\xdb\x01')
        self.assertEqual(packet[45:],baseline[38:])
    def test_nonforced_variant(self):
        packet=with_caster_direction(build_cast_visual_probe(17,18,19,routine=0x101),0.0,force=False)
        self.assertEqual(struct.unpack_from('>BBfB',packet,38),(36,0,0.0,0))
    def test_builder_preserves_opposed_request_angles(self):
        baseline=build_cast_visual_probe(17,18,19,routine=0x101)
        self.assertEqual(len(baseline),46)
        for angle in (-math.pi/2,math.pi/2):
            packet=build_cast_visual_probe(17,18,19,routine=0x101,caster_direction=angle)
            event_type,index,actual,force=struct.unpack_from('>BBfB',packet,38)
            self.assertEqual((event_type,index,force),(36,0,1))
            self.assertAlmostEqual(actual,angle,places=6)
        with self.assertRaises(ValueError):
            build_cast_visual_probe(17,18,19,routine=0x101,caster_direction=math.nan)
    def test_refuse_unknown_packet_shape_or_nonfinite(self):
        baseline=build_cast_visual_probe(17,18,19,routine=0x101)
        for angle in (math.nan,math.inf,-math.inf,'1'):
            with self.assertRaises(ValueError):with_caster_direction(baseline,angle)
        for packet in (b'',baseline+b'\0',with_caster_direction(baseline,1)):
            with self.assertRaises(ValueError):with_caster_direction(packet,1)

if __name__=='__main__':unittest.main()
