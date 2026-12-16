import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deco_protocol import *

ACTOR=0x1000000001234


class DecoProtocolTests(unittest.TestCase):
    def test_trailing_actor_and_original_native_offsets(self):
        ids=(251021110,251021111)
        p=build_deco_sync(ACTOR,ids)
        self.assertEqual(struct.unpack('>IIIiiiQ',p),(32,0x1b8,0x1b8,2,*ids,ACTOR))
        self.assertEqual(decode_deco_sync(p),(ACTOR,ids))
        image=build_deco_native_image(ACTOR,ids)
        self.assertEqual(len(image),0x40c)
        self.assertEqual(struct.unpack_from('<iii',image),(2,*ids))
        self.assertEqual(struct.unpack_from('<Q',image,0x404)[0],ACTOR)
        self.assertEqual(image[12:0x404],bytes(0x404-12))

    def test_empty_and_maximum(self):
        self.assertEqual(len(build_deco_sync(ACTOR,())),24)
        ids=tuple(range(1,257))
        self.assertEqual(len(build_deco_sync(ACTOR,ids)),1048)
        self.assertEqual(decode_deco_sync(build_deco_sync(ACTOR,ids)),(ACTOR,ids))
        with self.assertRaises(ValueError):build_deco_sync(ACTOR,range(1,258))

    def test_invalid_identity_ids_and_count(self):
        for actor in (0,0x2000000001234,True):
            with self.assertRaises(ValueError):build_deco_sync(actor,())
        for ids in ((1,1),(0,),(-1,),(2**31,),(True,)):
            with self.assertRaises(ValueError):build_deco_sync(ACTOR,ids)

    def test_malformed_wire_never_read_as_learning(self):
        p=build_deco_sync(ACTOR,(1,))
        for bad in (p[:-1],p+b'\0',p[:12]+struct.pack('>i',-1)+p[16:],p[:4]+struct.pack('>I',0x187)+p[8:]):
            with self.assertRaises(ValueError):decode_deco_sync(bad)

    def test_full_union_preserves_unrelated_base_sources(self):
        self.assertEqual(merge_deco_ids((100,200),(200,251021110),(251021111,)),(100,200,251021110,251021111))
        with self.assertRaises(ValueError):merge_deco_ids(range(1,257),(300,))


if __name__=='__main__':unittest.main()
