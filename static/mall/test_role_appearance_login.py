"""Saved outfits must reach each role's2EF and refresh on repeated login queries."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_career_session_integration as fixture
from native_role_protocol import build_login_response,decode_login_response
from role_appearance_protocol import encode_avatar,decode_avatar
from fashion_protocol import build_set_wire

class RoleAppearanceLoginTests(unittest.TestCase):
    def setUp(self):self.case=fixture.CareerSessionTests();self.case.setUp()
    def tearDown(self):self.case.tearDown()
    def list_roles(self):
        replies=self.case.session.handle_request(0x2e4,fixture.captured(0x2e4,1))
        return decode_login_response(replies[0])['roles']
    def save_outfit(self,fashion,item_id):
        store=self.case.session.active[2].store
        proposed=copy.deepcopy(store.state);proposed.fashion_owned[fashion]=0
        ids=[0]*35;ids[2]=fashion
        proposed.fashion_sets[1]=build_set_wire(ids,name='选人测试').hex();proposed.fashion_active=1
        store._commit(proposed)
        return store.path.read_bytes()
    def test_avatar_dynamic_model_lengths_preserve_identity_and_all_51_positions(self):
        role=fixture.decode_login_response(self.case.session.handle_request(0x2e4,fixture.captured(0x2e4,1))[0])['roles'][0]
        equipment=[0]*51;equipment[16]=8104035;equipment[18]=8104036;equipment[33]=6000659;equipment[50]=8110303
        role['avatar']=encode_avatar(equipment)
        packet=build_login_response(5555,[role],123)
        decoded=decode_login_response(packet)['roles'][0]
        self.assertEqual(decoded,role)
        self.assertEqual(decode_avatar(decoded['avatar'])['equipment'],tuple(equipment))
    def test_repeated_list_reads_latest_outfit_without_writing_or_touching_model(self):
        role=self.case.session.roles.roles[0];identity=copy.deepcopy(role)
        self.case.select(self.case.session,role)
        saved=self.save_outfit(8048,8109959)
        first=self.list_roles()[0]
        self.assertEqual(decode_avatar(first['avatar'])['equipment'][18],8109959)
        self.assertEqual(first['model'],bytes.fromhex(identity['model']))
        self.assertEqual(self.case.session.active[2].store.path.read_bytes(),saved)
        saved=self.save_outfit(1059,8104036)
        second=self.list_roles()[0]
        self.assertEqual(decode_avatar(second['avatar'])['equipment'][18],8104036)
        self.assertEqual(self.case.session.active[2].store.path.read_bytes(),saved)
        self.assertEqual(role,identity)
    def test_other_role_and_unequip_do_not_reuse_worn_fashion(self):
        first=self.case.session.roles.roles[0];self.case.select(self.case.session,first)
        self.save_outfit(8048,8109959)
        other=self.case.create(1)
        listed={r['actor_id']:r for r in self.list_roles()}
        self.assertEqual(decode_avatar(listed[first['actor_id']]['avatar'])['equipment'][18],8109959)
        self.assertEqual(decode_avatar(listed[other['actor_id']]['avatar'])['equipment'][18],0)
        self.case.select(self.case.session,first)
        store=self.case.session.active[2].store;proposed=copy.deepcopy(store.state);proposed.fashion_active=0;store._commit(proposed)
        listed={r['actor_id']:r for r in self.list_roles()}
        self.assertEqual(decode_avatar(listed[first['actor_id']]['avatar'])['equipment'][18],0)

if __name__=='__main__':unittest.main()
