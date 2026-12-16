"""Independent instruction and byte-range validation for the reviewed layout."""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from raw_socket_capacity import load_manifest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import current_listen_static as binary
from native_local_server import FrameReader,MAX_FRAME,wire
class CapacityGuardTests(unittest.TestCase):
    def test_every_patch_preserves_instruction_and_only_changes_declared_fields(self):
        doc=load_manifest()
        for patch in doc['patches']:
            old=bytes.fromhex(patch['expected_hex']);new=bytes.fromhex(patch['replacement_hex'])
            self.assertEqual(binary.rd(patch['va'],len(old)),old)
            before=next(binary.MD.disasm(old,patch['va']));after=next(binary.MD.disasm(new,patch['va']))
            self.assertEqual((before.mnemonic,before.size),(after.mnemonic,after.size))
            rebuilt=bytearray(old)
            for field in patch['fields']:
                offset=field['byte_offset']
                self.assertEqual(struct.unpack_from('<I',old,offset)[0],field['old'])
                struct.pack_into('<I',rebuilt,offset,field['new'])
            self.assertEqual(rebuilt,new)
    def test_frame_bound_reserves_prefix_and_wardrobe_crosses_old_capacity(self):
        from fashion_protocol import build_wardrobe_info
        packet=build_wardrobe_info()
        self.assertGreater(len(packet),0x20000)
        self.assertLess(len(wire(packet)),0x100000)
        reader=FrameReader();self.assertEqual(reader.feed(wire(packet)),[packet])
        self.assertEqual(MAX_FRAME+4,0x100000)
        with self.assertRaises(ValueError):FrameReader().feed(struct.pack('<I',MAX_FRAME+1))
if __name__=='__main__':unittest.main()
