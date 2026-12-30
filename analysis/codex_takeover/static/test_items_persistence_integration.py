"""Real Items handler + persistence in an isolated temporary directory."""
from pathlib import Path
import json,socket,struct,sys,tempfile,unittest
from dataclasses import replace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_gameplay as gameplay
from native_inventory_store import SaveError
from native_item_effects import make_inventory as real_make_inventory
from native_local_server import LocalServer,wire

ROOT=Path(__file__).resolve().parents[1]
ACTOR=0x10000034fa031

def use(slot):
    body=struct.pack('>BBHBIHHHi',3,2,slot,0,0,1,0,0,77)
    return struct.pack('>II',28+len(body),0x3e80)+bytes(16)+struct.pack('>I',0x3e80)+body

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.here=Path(self.tmp.name)
        self.wall=1000.0;self.mono=10.0
        self.patches=[patch.object(gameplay,'HERE',self.here),
                      patch.object(gameplay,'make_inventory',side_effect=lambda actor,**kw:real_make_inventory(actor,clock=lambda:self.mono,**kw)),
                      patch('native_inventory_store.time.time',side_effect=lambda:self.wall)]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def new(self):return gameplay.Items(ACTOR,lambda *a,**kw:None)
    def test_consumed_empty_bag_stays_empty_on_restart(self):
        handler=self.new()
        handler.bag.items={key:replace(item,count=1) for key,item in handler.bag.items.items()}
        handler.persist()
        handler.handle_request(0x3e80,use(0));handler.handle_request(0x3e80,use(1))
        self.assertEqual(handler.bag.items,{})
        restarted=self.new();self.assertEqual(restarted.bag.items,{})
        packets=restarted.decorate_replies(0x320,[])
        updates=[p for p in packets if int.from_bytes(p[4:8],'big')==0x3e82]
        self.assertEqual(len(updates),1)  # Fixed equipped weapons, no consumables.
        self.assertEqual(len(updates[0]),173)
        self.assertEqual(struct.unpack_from('>I',updates[0],13)[0],2)
        for offset in (17,95):
            self.assertEqual(updates[0][offset+2],1)  # equipment container
            self.assertEqual(updates[0][offset+3],1)  # equipment item union
        self.assertEqual(restarted.bag.effect_handler.powers[9],(326,326))
    def test_restart_restores_remaining_cd_and_blocks_reuse(self):
        handler=self.new();handler.handle_request(0x3e80,use(0))
        self.wall+=60;self.mono=500
        restarted=self.new()
        self.assertEqual(restarted.bag.items[(2,0)].count,4)
        self.assertAlmostEqual(restarted.bag.effect_handler.ready_at[2220250],620)
        response=restarted.handle_request(0x3e80,use(0))
        self.assertEqual(len(response),1)
        self.assertEqual(int.from_bytes(response[0][4:8],'big'),0x3e81)
        self.assertNotEqual(int.from_bytes(response[0][13:17],'big',signed=True),0)
        self.assertEqual(restarted.bag.items[(2,0)].count,4)
        self.wall+=120;self.mono+=120
        restarted.handle_request(0x3e80,use(0))
        self.assertEqual(restarted.bag.items[(2,0)].count,3)
    def test_moved_position_survives_restart(self):
        handler=self.new()
        # Actual GUI drag in session93e0 sends zero for the whole stack.
        body=struct.pack('>BBHBHHi',1,2,0,2,31,0,77)
        request=struct.pack('>II',28+len(body),0x3e80)+bytes(16)+struct.pack('>I',0x3e80)+body
        handler.handle_request(0x3e80,request)
        restarted=self.new()
        self.assertNotIn((2,0),restarted.bag.items)
        self.assertEqual(restarted.bag.items[(2,31)].count,5)
        self.assertEqual(restarted.bag.items[(2,31)].guid,0x7000000000000001)
    def test_corruption_fails_constructor_without_reset(self):
        path=self.here/'offline_inventory.json';path.write_bytes(b'{broken')
        with self.assertRaises(SaveError):self.new()
        self.assertEqual(path.read_bytes(),b'{broken')
    def test_scene_ready_resends_same_equipment_without_refilling_bag(self):
        handler=self.new();handler.handle_request(0x3e80,use(0))
        before=dict(handler.bag.items)
        body=struct.pack('>III',10001,0,0)
        request=struct.pack('>II',40,0xd47)+bytes(16)+struct.pack('>I',0xd47)+body
        first=handler.handle_request(0xd47,request)
        self.assertEqual(first,handler.handle_request(0xd47,request))
        self.assertEqual(len(first),4)
        self.assertEqual(first[0].hex(),'00000010000005fb000005fb00000000')
        self.assertEqual(first[1].hex(),'000000140000048d0000048d0000000000000000')
        self.assertEqual(int.from_bytes(first[2][4:8],'big'),0x492)
        self.assertEqual(first[2][12:],struct.pack('>I4sI4sB',4,b'PVE\0',4,b'PVP\0',1))
        self.assertEqual(int.from_bytes(first[3][4:8],'big'),0x3e82)
        self.assertEqual(len(first[3]),173)
        self.assertEqual(handler.bag.items,before)
    def test_failed_commit_has_no_success_ack_over_socket(self):
        handler=self.new();handler.persist()
        path=self.here/'offline_inventory.json';before=path.read_bytes()
        server=LocalServer(ROOT/'player_speed_candidate.dat',self.here/'server.jsonl',
                           handler_factory=lambda emit:[self.new()]).start()
        try:
            with patch.object(gameplay,'save_state',side_effect=SaveError('simulated disk failure')):
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    client.settimeout(3);client.sendall(wire(use(0)))
                    self.assertEqual(client.recv(4096),b'')
        finally:server.close()
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.new().bag.items[(2,0)].count,5)
        logs=[json.loads(line) for line in (self.here/'server.jsonl').read_text().splitlines()]
        self.assertTrue(any(r['kind']=='connection_error' for r in logs))
        self.assertFalse(any(r['kind']=='response' for r in logs))

if __name__=='__main__':unittest.main()
