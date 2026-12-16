from pathlib import Path
import sys,struct,unittest
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_puppet_protocol import PuppetState,build_puppet_sync,build_puppet_turn

class PuppetProtocolTests(unittest.TestCase):
    def test_native_layout_and_signed_position(self):
        owner=0x10000034fa034;s=PuppetState(0x1f0000034fa034,owner,10,2,0,0,269200,362800,-20)
        p=build_puppet_sync(owner,[s])
        self.assertEqual(struct.unpack_from('>IIIQBBBB',p),(60,0xda3,0xda3,owner,1,0,9,1))
        self.assertEqual(struct.unpack_from('>QQIBBBiiiB',p,24),(s.actor,owner,10,2,0,0,269200,362800,-20,0))
        self.assertEqual(build_puppet_sync(owner,[replace(s,state=0)])[44],0)
    def test_bounds_and_owner(self):
        owner=1;s=PuppetState(2,owner,10,1,0,0,1,2,3)
        for change in (dict(actor=owner),dict(owner=3),dict(config=0),dict(state=3),dict(index=6),dict(x=2**31)):
            with self.subTest(change=change),self.assertRaises(ValueError):build_puppet_sync(owner,[replace(s,**change)])
        for items in ([],[s]*11):
            with self.assertRaises(ValueError):build_puppet_sync(owner,items)
    def test_shadow_turn_is_native24_bytes_and_rejects_owner_or_nonfinite_angle(self):
        actor=0x1f0000034fa034
        self.assertEqual(struct.unpack('>IIIQf',build_puppet_turn(actor,-1.5)),(24,0xb,0xb,actor,-1.5))
        for rid,angle in ((1,0),(actor,float('nan')),(actor,float('inf'))):
            with self.assertRaises(ValueError):build_puppet_turn(rid,angle)

if __name__=='__main__':unittest.main()
