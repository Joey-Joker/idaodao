from pathlib import Path
import copy,json,sys,tempfile,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import native_autoselect_selection as a
from native_role_store import load_roles
from native_roles import Roles
from native_role_protocol import decode_login_response
from build_create_role_probe import records_from_file

class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.original=(CORE/'offline_roles.json').read_bytes();(self.root/'offline_roles.json').write_bytes(self.original)
        self.roles=load_roles(self.root/'offline_roles.json');self.actor=self.roles[2]['actor_id'];self.path=self.root/a.FILENAME
    def grant(self,**changes):
        d=dict(schema=a.SCHEMA,actor=self.actor,expires=1100);d.update(changes)
        self.path.write_text(json.dumps(d),encoding='utf8');return d
    def test_default_manual_preserves_order_and_absent_config_creates_nothing(self):
        self.assertIsNone(a.read_selection(self.root,clock=lambda:1000));self.assertFalse(self.path.exists())
        self.assertEqual(a.wire_order(self.roles,None),self.roles);self.assertEqual(a.launch_flag(None),'-AutoSelectCharacter_1')
    def test_exact_existing_selection_is_read_once_and_role_save_never_reordered(self):
        self.grant();d=a.read_selection(self.root,clock=lambda:1000);self.assertEqual(d['actor'],self.actor)
        self.assertEqual(d['career'],self.roles[2]['career']);self.assertEqual(a.launch_flag(d['actor']),'-AutoSelectCharacter0')
        ordered=a.wire_order(self.roles,d['actor']);self.assertEqual(ordered[0]['actor_id'],self.actor)
        self.assertEqual(set(r['actor_id']for r in ordered),set(r['actor_id']for r in self.roles))
        self.assertEqual((self.root/'offline_roles.json').read_bytes(),self.original)
    def test_invalid_expired_foreign_and_oversized_grants_fail_closed_not_auto0(self):
        self.grant(expires=999);self.assertIsNone(a.read_selection(self.root,clock=lambda:1000))
        self.assertEqual(a.launch_flag(None),'-AutoSelectCharacter_1')
        for changes in(dict(expires=1901),dict(actor=281475099999999),dict(actor=True),dict(schema='wrong'),dict(path='bad')):
            self.grant(**changes)
            with self.assertRaises(ValueError):a.read_selection(self.root,clock=lambda:1000)
        self.path.write_text('{"schema":"x","schema":"y"}',encoding='utf8')
        with self.assertRaises(ValueError):a.read_selection(self.root,clock=lambda:1000)
        self.path.write_bytes(b' '*4097)
        with self.assertRaises(ValueError):a.read_selection(self.root,clock=lambda:1000)
        with self.assertRaises(ValueError):a.launch_flag(True)
    def test_real_native_login_codec_has_authorized_first_and_all_other_models_intact(self):
        events=[];selected=[]
        r=Roles(CORE/'player_speed_candidate.dat',self.root/'offline_roles.json',lambda *x,**v:events.append((x,v)),
                lambda *x:selected.append(x),lambda *_:True,lambda _,packets:packets,autoselect_actor=self.actor)
        incoming=next(p for m,d,p in records_from_file(CORE/'player_speed_candidate.dat')if m==0x2e4 and d==1)
        packet=r.handle_request(0x2e4,incoming)[0];out=decode_login_response(packet)
        self.assertEqual(out['roles'][0]['actor_id'],self.actor);self.assertEqual(len(out['roles']),len(self.roles));self.assertFalse(selected)
        for row in out['roles']:
            old=next(x for x in self.roles if x['actor_id']==row['actor_id'])
            self.assertEqual(row['model'],bytes.fromhex(old['model']));self.assertEqual((row['career'],row['level']),(old['career'],old['level']))
        self.assertEqual(r.roles,self.roles);self.assertEqual((self.root/'offline_roles.json').read_bytes(),self.original)
    def test_removed_role_cannot_silently_fall_back_to_wrong_first_character(self):
        with self.assertRaises(ValueError):a.wire_order(self.roles,self.actor+9999)

if __name__=='__main__':unittest.main()
