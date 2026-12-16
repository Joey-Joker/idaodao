"""Original expressions compose once; native role flow uses saved progress."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from career_profiles import load_profiles
from native_shenbing_profile import compose_profile
from native_purchase_store import PurchaseError
from shenbing_state import default_progress
from progression_state import scaled_powers

def progress(level=1,chapter=1):
    value=default_progress()
    value['rows'][1]=dict(level=level,zhuhun=0,zhiliao={101:dict(level=chapter,timestamp=0)} if chapter else {})
    return value

class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(110)
    def test_all_careers_preserve_base_and_other_resources(self):
        for career,base in self.profiles.items():
            with self.subTest(career=career):
                old=copy.deepcopy(base);p=compose_profile(base,progress())
                self.assertEqual(base,old)
                expected=list(base['primary']);expected[0]=int((expected[0]+3)*1.003);expected[4]+=2
                self.assertEqual(p['primary'],expected)
                self.assertEqual(p['powers'][3:],base['powers'][3:])
                self.assertEqual(p['main_slots'],base['main_slots'])
                self.assertTrue(set(base['skills'])<=set(p['skills']))
                self.assertEqual(compose_profile(base,progress()),p)
                with self.assertRaises(PurchaseError):compose_profile(p,progress())
    def test_native_precision_and_secondary_conversion(self):
        base=copy.deepcopy(self.profiles[5]);base['primary']=[0]*6;base.pop('primary_cache',None)
        p=compose_profile(base,progress())
        deltas={i:p['fight'][i]-v for i,v in enumerate(base['fight']) if p['fight'][i]!=v}
        # Original +.0004 fractions are below one native cache unit(.001).
        self.assertEqual(deltas,{7:2,8:2,10:1,74:4})
        self.assertEqual(len(p['primary_cache']),8)
    def test_empty_progress_returns_independent_base(self):
        base=self.profiles[5];p=compose_profile(base,default_progress())
        self.assertEqual(p,base);self.assertIsNot(p,base)
        before=base['primary'][0];p['primary'][0]=123;self.assertEqual(base['primary'][0],before)
    def test_percentage_uses_original_literal_and_current_base(self):
        base=copy.deepcopy(self.profiles[5]);base['primary'][0]=1000
        p=compose_profile(base,progress(chapter=0))
        self.assertEqual(p['primary'][0],1003) # original 0.003, not tooltip 0.5%
        self.assertEqual(base['primary'][0],1000)
    def test_hp_ratio_survives_derived_maximum(self):
        base=self.profiles[5];p=compose_profile(base,progress())
        old={0:(base['powers'][0]//2,base['powers'][0]),1:(0,base['powers'][1])}
        scaled=scaled_powers(old,p)
        self.assertEqual(scaled[1][0],0)
        self.assertLessEqual(abs(scaled[0][0]/scaled[0][1]-.5),.001)
    def test_eight_slot_base_preserves_gongli_and_jianxin(self):
        base=copy.deepcopy(self.profiles[5]);base['primary_cache']=[*base['primary'],777,12]
        p=compose_profile(base,progress())
        self.assertEqual(p['primary_cache'][6:],[777,12])
        self.assertEqual(base['primary_cache'][6:],[777,12])
    def test_audited_conditional_rows_use_runtime_without_fabricated_permanent_stats(self):
        for sid,level in ((11,1),(12,16),(13,28)):
            with self.subTest(shenbing=sid,level=level):
                value=default_progress();value['rows'][sid]=dict(level=level,zhiliao={},zhuhun=int(level>16))
                p=compose_profile(self.profiles[5],value)
                if sid in(11,12):self.assertEqual(p['fight'],self.profiles[5]['fight'])
                if sid==13:self.assertIn(202663011,p['skills'])
                from native_shenbing_profile import resources
                original=resources();effects=copy.deepcopy(original[1])
                selected=next(s for s in p['_shenbing_skills']if effects[str(s)].get('unsupported'))
                effects[str(selected)]['unsupported']=['Unaudited conditional effect']
                with patch('native_shenbing_profile.resources',return_value=(original[0],effects,*original[2:])):
                    with self.assertRaisesRegex(PurchaseError,'Unsupported conditional'):compose_profile(self.profiles[5],value)
    def test_rank_two_learns_original_group_and_rank(self):
        p=compose_profile(self.profiles[5],progress(level=2,chapter=0))
        entry=next(row for row in p['skill_entries'] if row['skill_id']==122501710)
        self.assertEqual(entry,dict(group_id=122501709,level=2,skill_id=122501710,type=0))
        from types import SimpleNamespace
        from gm_core import sync_packets
        from skill_protocol import decode_learn_all
        packet=sync_packets(SimpleNamespace(actor=0x1000000001234),dict(action='resync_skills'),profile=p)[0]
        _,entries=decode_learn_all(packet)
        learned=next(e for e in entries if e.skill_id==122501710)
        self.assertEqual((learned.group_id,learned.level),(122501709,2))

class SessionTests(unittest.TestCase):
    def setUp(self):
        from test_career_session_integration import CareerSessionTests
        self.case=CareerSessionTests();self.case.setUp()
    def tearDown(self):self.case.tearDown()
    def test_activation_upgrade_relogin_and_failed_save(self):
        from native_role_store import save_roles
        from test_native_shenbing import req
        from test_career_session_integration import op
        from build_full_attr_cache_probe import build_cache_sync
        c=self.case;role=dict(c.session.roles.roles[0],career=5,level=110)
        save_roles(c.root/'offline_roles.json',[role]);session=c.fresh();c.login(session);c.select(session,role)
        mall=session.active[2];state=copy.deepcopy(mall.store.state)
        state.wallets['shenbing_soul']=100
        # Grant only the original material required by level1 in this test save.
        from native_purchase_store import Offer
        mall.store._deliver(state,Offer('test',1082002,1,'points',0,1),1)
        mall.store._commit(state);mall._restore()
        jump=session.active[0].jump_ids.copy();pending=session.active[0].pending
        activate=req(0x76c1,1,actor=role['actor_id'])
        response=session.handle_request(0x76c1,activate)
        activation=next(p for p in response if op(p)==0x76c2)
        self.assertEqual(struct.unpack_from('>i',activation,12)[0],0)
        before=mall.store.path.read_bytes();base_profile=session.profile
        upgrade=req(0x76c5,1,tick=2,actor=role['actor_id'])
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):session.handle_request(0x76c5,upgrade)
        self.assertEqual(mall.store.path.read_bytes(),before)
        self.assertIs(session.profile,base_profile)
        response=session.handle_request(0x76c5,upgrade)
        upgrade_result=next(p for p in response if op(p)==0x76c6)
        self.assertEqual(struct.unpack_from('>i',upgrade_result,12)[0],0)
        self.assertEqual(session.active[0].jump_ids,jump)
        self.assertIs(session.active[0].pending,pending)
        saved=copy.deepcopy(mall.store.state)
        self.assertEqual(session.gm.profile,session.profile)
        self.assertIn(122501709,session.profile['skills'])
        # Same wire retry cannot consume the material a second time.
        session.handle_request(0x76c5,upgrade)
        self.assertEqual(mall.store.state,saved)
        fresh=c.fresh();c.login(fresh);packets=c.select(fresh,role)
        self.assertEqual(fresh.profile,session.profile)
        self.assertEqual(next(p for p in packets if op(p)==0x515),
                         build_cache_sync(fresh.profile['primary_cache'],fresh.profile['fight']))
        self.assertEqual(fresh.shenbing.initial(),session.shenbing.initial())
        loaded=struct.pack('>IIIIQIIII',40,0xd47,0,3,role['actor_id'],0xd47,10001,0,0)
        packets=fresh.handle_request(0xd47,loaded)
        self.assertTrue(fresh.scene_ready)
        self.assertEqual([p for p in packets if op(p)==0x76c9],[fresh.shenbing.initial()])

    def test_gm_relevel_keeps_shenbing_and_scales_from_composed_maximum(self):
        from native_role_store import save_roles
        from gm_levels import execute_level
        c=self.case;role=dict(c.session.roles.roles[0],career=5,level=110)
        save_roles(c.root/'offline_roles.json',[role]);c.select(c.session,role)
        mall=c.session.active[2];state=copy.deepcopy(mall.store.state)
        state.shenbing=progress();state.powers={0:(500,1000),1:(100,200)}
        mall.store._commit(state);mall._restore()
        execute_level(mall,role,dict(action='set_level',level=140),'f'*32)
        from native_growth_profile import compose_profile as growth_profile
        profile=growth_profile(load_profiles(140)[5],mall.store.state)
        self.assertEqual(mall.store.state.powers,scaled_powers(state.powers,profile))
        self.assertEqual(mall.store.state.shenbing,progress())

class AdvancedResponseTests(unittest.TestCase):
    def test_success_ack_contains_committed_setting(self):
        import tempfile
        from test_native_shenbing import TestMall,req,ROLE
        from native_shenbing import Shenbing
        for action,mid,sid,level in [('toggle',0x76ca,15,8),('zhuhun',0x76cc,1,16)]:
            with self.subTest(action=action),tempfile.TemporaryDirectory() as tmp:
                mall=TestMall(Path(tmp)/'role.mall.json');state=copy.deepcopy(mall.store.state)
                state.shenbing['rows'][sid]=dict(level=level,zhiliao={},zhuhun=0)
                mall.store._commit(state);mall._restore()
                h=Shenbing(mall,dict(ROLE,level=140),'advanced',lambda *a,**kw:None,wall_clock=lambda:1000.)
                packets=h.handle_request(mid,req(mid,1))
                ack=next(packet for packet in packets if int.from_bytes(packet[4:8],'big')==mid+1)
                self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
                if action=='toggle':
                    self.assertEqual(struct.unpack_from('>ii',ack,16),(1,1000))
                    self.assertEqual(mall.store.state.shenbing['qls_enabled'],1)
                else:
                    self.assertEqual(ack[16],1)
                    self.assertEqual(mall.store.state.shenbing['rows'][sid]['zhuhun'],1)

if __name__=='__main__':unittest.main()
