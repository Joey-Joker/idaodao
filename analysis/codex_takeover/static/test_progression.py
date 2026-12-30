"""Original levels, all native level fields, dingli slot and safe HP/MP migration."""
from pathlib import Path
import copy,json,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from career_profiles import load_profiles
from native_role_store import save_roles,load_roles,validate
from native_role_protocol import build_login_response,decode_login_response
from native_roles import wire_role
from actor_detail_protocol import build_actor_row
from build_scene_probe import decode_scene
from native_item_effects import build_power_sync
from progression_state import align_powers
from set_role_level import change_level
from test_career_session_integration import CareerSessionTests,captured,request

class ProgressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(110)
    def setUp(self):
        self.case=CareerSessionTests();self.case.setUp();self.root=self.case.root
    def tearDown(self):self.case.tearDown()
    def test_all_career_levels_and_precise_dingli(self):
        for career,p in self.profiles.items():
            self.assertEqual(p['level'],110);self.assertEqual(p['powers'][3],p['fight'][62]);self.assertGreater(p['fight'][63],0)
        self.assertEqual(self.profiles[0]['powers'][3],110);self.assertEqual(self.profiles[4]['powers'][3],70)
        p=self.profiles[5]
        self.assertEqual((p['powers'][0],p['powers'][1],p['powers'][3]),(10390,718,100))
        self.assertEqual(p['powers'][9],3613)
        self.assertEqual(load_profiles()[5]['powers'][3],50)
        for level in (0,201,True,110.0):
            with self.assertRaises(ValueError):load_profiles(level)
    def select_level110(self):
        role=dict(self.case.session.roles.roles[0],career=5,level=110)
        save_roles(self.root/'offline_roles.json',[role]);session=self.case.fresh();self.case.login(session)
        packets=self.case.select(session,role)
        return role,session,packets
    def test_role_list_scene_actor_detail_and_power_sync_agree(self):
        role,session,packets=self.select_level110();profile=self.profiles[5]
        decoded=decode_scene(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd))
        self.assertEqual(decoded['level'],110);self.assertEqual(decoded['power_points'][3],100)
        self.assertEqual(decoded['nonzero_fight'][62],100);self.assertEqual(decoded['nonzero_fight'][63],8)
        login=self.case.login(session)
        self.assertEqual(login['roles'][0]['level'],110)
        self.assertEqual(build_actor_row(role)[0],110)
        sync=[p for p in packets if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==26]
        self.assertTrue(sync)
        for p in sync:
            mask,count=struct.unpack_from('>IB',p,23);indices=[i for i in range(15) if mask&(1<<i)]
            powers={index:struct.unpack_from('>ii',p,28+n*8) for n,index in enumerate(indices)}
            self.assertEqual(powers[3],(100,100));self.assertEqual(powers[0][1],36602);self.assertEqual(powers[1][1],718)
        self.assertEqual(session.active[2].store.state.powers,{0:(36602,36602),1:(718,718),4:(0,profile['fight'][64])})
    def test_hp_mp_alignment_preserves_every_other_state_and_does_not_refill(self):
        role=self.case.session.roles.roles[0];self.case.select(self.case.session,role);mall=self.case.session.active[2]
        state=copy.deepcopy(mall.store.state);state.powers={0:(135,270),1:(250,500)}
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state)
        self.assertTrue(align_powers(mall,self.profiles[5],lambda *a,**k:None))
        self.assertEqual(mall.store.state.powers,{0:(5195,10390),1:(359,718),4:(0,self.profiles[5]['fight'][64])})
        for field in vars(before):
            if field!='powers':self.assertEqual(getattr(before,field),getattr(mall.store.state,field),field)
        raw=mall.store.path.read_bytes();self.assertFalse(align_powers(mall,self.profiles[5],lambda *a,**k:None))
        self.assertEqual(raw,mall.store.path.read_bytes())
    def test_failed_power_commit_keeps_live_and_disk_unchanged(self):
        role=self.case.session.roles.roles[0];self.case.select(self.case.session,role);mall=self.case.session.active[2]
        old=copy.deepcopy(mall.store.state);raw=mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failed')):
            with self.assertRaises(OSError):align_powers(mall,self.profiles[5],lambda *a,**k:None)
        self.assertEqual(old,mall.store.state);self.assertEqual(raw,mall.store.path.read_bytes())
    def test_offline_command_changes_only_target_role_and_backs_up(self):
        original=load_roles(self.root/'offline_roles.json');target=original[0]
        other=dict(target,actor_id=target['actor_id']+1,name='other')
        save_roles(self.root/'offline_roles.json',[target,other]);raw=(self.root/'offline_roles.json').read_bytes()
        result=change_level(self.root,target['actor_id'],110)
        saved=load_roles(self.root/'offline_roles.json');self.assertEqual(saved[0],dict(target,level=110));self.assertEqual(saved[1],other)
        self.assertEqual(result['level'],110)
        backups=list((self.root/'progression_backups').glob('*.json'));self.assertEqual(len(backups),1);self.assertEqual(backups[0].read_bytes(),raw)
        change_level(self.root,target['actor_id'],110);self.assertEqual(len(list((self.root/'progression_backups').glob('*.json'))),1)

if __name__=='__main__':unittest.main()
