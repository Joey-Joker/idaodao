from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_movement_state import MovementState

ACTOR=0x10000034fa032
# Exact requests from3ff704274138487cb2001c3638440947.server.jsonl.
MOVE=bytes.fromhex('0000004c000000040000000000004d3c00010000034fa032000000040000000200041b900005b80f000026240000041b8b0005b80b00002629000000000101bfc90fdb000001f40000000000')
MOVE2=bytes.fromhex('0000004c000000040000000000004d8100010000034fa032000000040000000200041b8c0005b6090000244e0000041b770005b4de000023ba000000000201bfc90fdb000001f40000000000')
PRELOGIN_STOP=bytes.fromhex('000000290000000c0000000000000004000000000000000a0000000c00000000000000000000000000')
def request(mid,body):return struct.pack('>IIQQI',28+len(body),mid,0,ACTOR,mid)+body

class MovementTests(unittest.TestCase):
    def setUp(self):self.state=MovementState(ACTOR,(269200,362800,0,0))
    def test_initial_not_sampled_and_unrelated_noop(self):
        self.assertFalse(self.state.sampled)
        self.assertFalse(self.state.observe(0x172,b''))
        self.assertEqual(self.state.position,(269200,362800,0,0))
        self.assertFalse(self.state.sampled)
    def test_real_move_start_not_future_endpoint(self):
        self.assertTrue(self.state.observe(4,MOVE))
        self.assertEqual(self.state.position,(269200,374799,9764,0))
        self.assertNotEqual(self.state.position,struct.unpack_from('>iiiB',MOVE,45))
        self.assertTrue(self.state.sampled);self.assertEqual(self.state.path_id,1)
        self.assertTrue(self.state.moving)
        self.state.observe(4,MOVE2)
        self.assertEqual(self.state.position,struct.unpack_from('>iiiB',MOVE2,32))
        self.assertEqual(self.state.path_id,2)
    def test_stop_uses_actual_position_and_preserves_path_id(self):
        self.state.observe(4,MOVE)
        self.assertTrue(self.state.observe(12,request(12,struct.pack('>iiiB',269177,373982,9146,0))))
        self.assertEqual(self.state.position,(269177,373982,9146,0))
        self.assertTrue(self.state.sampled);self.assertEqual(self.state.path_id,1)
        self.assertFalse(self.state.moving)
    def test_zero_count_does_not_sample_and_twenty_bound(self):
        tail=struct.pack('>IBfIiB',7,1,0.,500,0,0)
        self.assertTrue(self.state.observe(4,request(4,struct.pack('>i',0)+tail)))
        self.assertFalse(self.state.sampled)
        point=struct.pack('>iiiB',1,2,3,255)
        self.state.observe(4,request(4,struct.pack('>i',20)+point*20+tail))
        self.assertEqual(self.state.position,(1,2,3,255))
    def test_malformed_foreign_and_prelogin_do_not_mutate(self):
        bad=[PRELOGIN_STOP,MOVE[:-1],MOVE+b'\0',request(12,bytes(12))]
        for offset,fmt,value in [(0,'I',77),(4,'I',12),(24,'I',12),(16,'Q',ACTOR+1),(28,'i',-1),(28,'i',21),(28,'i',1),(63,'f',float('nan'))]:
            p=bytearray(MOVE);struct.pack_into('>'+fmt,p,offset,value);bad.append(p)
        for packet in bad:
            with self.subTest(packet=packet.hex()):
                with self.assertRaises(ValueError):self.state.observe(12 if packet in (PRELOGIN_STOP,bad[3]) else 4,packet)
                self.assertFalse(self.state.sampled)
                self.assertFalse(self.state.moving)
                self.assertEqual(self.state.position,(269200,362800,0,0))
    def test_invalid_initial_state(self):
        for pos in [(1,2,3),(1,2,True,0),(1<<31,0,0,0),(0,0,0,256)]:
            with self.assertRaises(ValueError):MovementState(ACTOR,pos)
        with self.assertRaises(ValueError):MovementState(True,(0,0,0,0))

if __name__=='__main__':unittest.main()
