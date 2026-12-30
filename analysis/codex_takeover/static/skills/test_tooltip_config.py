"""Bounds/schema checks for original empty KNACK INFO initialization."""
import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_skill_tooltip_config import (build_empty_knack_info,
    decode_knack_info_request,empty_knack_native_image,KNACK_INFO_REQ)


class TooltipConfigTests(unittest.TestCase):
    def test_native_empty_fields_and_no_actor_or_error_trailer(self):
        packet=build_empty_knack_info()
        self.assertEqual(packet.hex(),'000000120000196600001966000000000000')
        self.assertEqual(struct.unpack('>III',packet[:12]),(18,0x1966,0x1966))
        first,page_count=struct.unpack_from('>BB',packet,12)
        self.assertEqual((first,page_count),(0,0))
        selected_count=struct.unpack_from('>i',packet,14)[0]
        self.assertEqual(selected_count,0)
        self.assertEqual(len(packet),18)

    def test_native_image_count_offsets_and_capacity(self):
        image=empty_knack_native_image()
        self.assertEqual(len(image),0x272)
        self.assertEqual(image[:2],bytes(2))
        self.assertEqual(struct.unpack_from('<i',image,0x246)[0],0)
        self.assertEqual(len(image[0x24a:]),10*4)

    def test_request_is_32_byte_query_not_a_learning_packet(self):
        packet=struct.pack('>IIIIQII',32,KNACK_INFO_REQ,0,1,
                           0x10000034fa033,KNACK_INFO_REQ,0)
        self.assertEqual(decode_knack_info_request(packet),0)
        for bad in (packet[:-1],packet+bytes(1),packet[:24]+bytes(4)+packet[28:]):
            with self.assertRaises(ValueError):decode_knack_info_request(bad)


if __name__=='__main__':unittest.main()
