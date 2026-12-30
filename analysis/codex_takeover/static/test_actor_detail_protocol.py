"""Current actor-detail envelope, role identity and foreign lookup rejection."""
from pathlib import Path
import json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from actor_detail_protocol import build,decode_request
HERE=Path(__file__).resolve().parents[1]
ROLES=json.loads((HERE/'offline_roles.json').read_text(encoding='utf-8'))['roles']
def request(actor,looked_up=None):
    body=struct.pack('>iiQi',3,1,actor if looked_up is None else looked_up,1)
    return struct.pack('>IIIIQI',48,0xbe6,0,1,actor,0xbe6)+body
class ActorDetailTests(unittest.TestCase):
    def test_current_saved_roles_preserve_identity_and_shape(self):
        for role in ROLES:
            actor=role['actor_id'];packet=build(actor,role)
            self.assertEqual(struct.unpack_from('>IIIiiQ',packet),(len(packet),0xbe7,0xbe7,3,1,actor))
            name=role['name'].encode();self.assertEqual(packet[28],role['level'])
            self.assertIn(name+b'\0',packet)
            self.assertIn(bytes.fromhex(role['model'])[48:],packet)
            self.assertEqual(packet[-4:],b'\0\0\0\1')
            self.assertEqual(decode_request(request(actor),actor)['actors'],(actor,))
    def test_foreign_and_malformed_queries_rejected(self):
        actor=ROLES[0]['actor_id'];good=request(actor)
        for packet in (good[:-1],good+b'\0',request(actor,actor+1)):
            with self.assertRaises(ValueError):decode_request(packet,actor)
        with self.assertRaises(ValueError):decode_request(good,actor+1)
if __name__=='__main__':unittest.main()
