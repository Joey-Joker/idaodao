import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from camp_protocol import *


class CampProtocolTests(unittest.TestCase):
    def test_signed_wire_and_native_offsets(self):
        values = (0, -32768, -1, 32767)
        flags = b'\x81\x04'
        wire = build_camp_info(values, flags, required_camp_ids=())
        self.assertEqual(wire, bytes.fromhex('000000190000100f0000100f000400008000ffff7fff028104'))
        self.assertEqual(decode_camp_info_body(wire[12:]), CampInfo(values, flags))
        image = build_camp_native_image(values, flags, required_camp_ids=())
        self.assertEqual(len(image), 0x223)
        self.assertEqual(struct.unpack_from('<h4h', image), (4, *values))
        self.assertEqual(image[0x202:0x205], b'\x02\x81\x04')
        self.assertEqual(image[10:0x202], bytes(0x202-10))

    def test_maximum_shape(self):
        values = tuple(range(-128,128))
        flags = bytes(range(32))
        packet = build_camp_info(values, flags, required_camp_ids=range(256))
        self.assertEqual(len(packet), 559)
        self.assertEqual(packet[12:14], b'\x01\x00')
        self.assertEqual(packet[526], 32)
        self.assertEqual(decode_camp_info_body(packet[12:]), CampInfo(values, flags))

    def test_bit_order_and_required_coverage(self):
        info = CampInfo((0,)*11, b'\x81\x04')
        self.assertTrue(info.hostile(0))
        self.assertTrue(info.hostile(7))
        self.assertTrue(info.hostile(10))
        self.assertFalse(info.hostile(8))
        build_camp_info(info.prestige_values, info.hostile_flags, required_camp_ids=(10,))
        for values, flags in [((0,)*10,b'\x00\x00'),((0,)*11,b'\x00')]:
            with self.assertRaises(ValueError):
                build_camp_info(values, flags, required_camp_ids=(10,))

    def test_invalid_arrays(self):
        for values in [(0,)*257,(32768,),(-32769,),(True,),('1',)]:
            with self.assertRaises(ValueError):build_camp_info(values,b'',required_camp_ids=())
        for flags in [bytes(33),'',[],1]:
            with self.assertRaises(ValueError):build_camp_info((),flags,required_camp_ids=())
        for camp in [-1,256,True]:
            with self.assertRaises(ValueError):build_camp_info((0,)*256,bytes(32),required_camp_ids=(camp,))
        with self.assertRaises(TypeError):build_camp_info((),b'')

    def test_truncation_and_noncanonical_data_rejected(self):
        body = build_camp_info((1,2),b'\x01',required_camp_ids=())[12:]
        for offset in range(len(body)):
            with self.assertRaises(ValueError):decode_camp_info_body(body[:offset])
        for bad in [body+b'\0',b'\xff\xff\0',b'\x01\x01\0',b'\0\0\x21'+bytes(33)]:
            with self.assertRaises(ValueError):decode_camp_info_body(bad)


if __name__ == '__main__':unittest.main()
