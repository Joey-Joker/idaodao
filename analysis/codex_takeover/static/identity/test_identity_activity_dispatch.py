"""Cross-adapter starts cannot create concurrent owned combat registries."""
import copy,struct,sys,unittest
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity as fixture

class DispatcherTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.policies=fixture.NativeIdentityTests.setUpClass.__func__(fixture.NativeIdentityTests) or fixture.NativeIdentityTests.policies
 def setUp(self):fixture.NativeIdentityTests.setUp(self)
 def test_treasure_blocks_new_arrest_and_escort_without_charge(self):
  self.identity.treasure=NS(state={'active':{'id':'owned'}},pending=None)
  before=copy.deepcopy(self.mall.store.state)
  for mid,body,expected in((0x515f,struct.pack('>BBBQB',0,3,0,123,1),0x5160),(0x48f9,struct.pack('>QiiBB',123,90115,1,1,0),0x4903)):
   replies=self.identity.handle_request(mid,fixture.request(mid,body))
   self.assertEqual([int.from_bytes(p[4:8],'big')for p in replies],[expected]);self.assertNotEqual(replies[0][-4:],bytes(4))
  self.assertEqual(before,self.mall.store.state)
 def test_assassin_blocks_shovel_and_pending_shovel_blocks_assassin(self):
  self.identity.assassination=NS(state={'active':{'id':'owned'}},pending=None)
  before=copy.deepcopy(self.mall.store.state)
  replies=self.identity.handle_request(0x4807,fixture.request(0x4807,struct.pack('>iB',0,1)))
  self.assertEqual(int.from_bytes(replies[0][4:8],'big'),0x4808)
  self.identity.assassination=NS(state={'active':{}},pending=None)
  self.identity.treasure=NS(state={'active':{}},pending={'id':'preflight'})
  replies=self.identity.handle_request(0x4848,fixture.request(0x4848,struct.pack('>QQQ',1,0,123)))
  self.assertEqual(int.from_bytes(replies[0][4:8],'big'),0x4851);self.assertEqual(before,self.mall.store.state)

if __name__=='__main__':unittest.main()
