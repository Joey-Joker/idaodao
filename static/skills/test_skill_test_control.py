"""Synthetic C2S self-test controls exercise real isolated normal handlers."""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,json,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/combat')]
import native_skill_test_control as t
import test_career_session_integration as careerfixture
from native_local_server import LocalServer,FrameReader
from native_dungeon_damage import POLICY
import audit_normal_skill_routes as routes
from career_profiles import load_profiles

TOKEN='f'*32;REQUEST='e'*32

class TestControls(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.events=[]
        self.server=NS(candidate=self.root/'candidate.dat',log_path=self.root/(TOKEN+'.server.jsonl'),
            emit=lambda *a,**k:self.events.append((a,k)))
    def grant(self,role,entry):
        data=dict(schema=t.SCHEMA,session=TOKEN,actor=role['actor_id'],career=role['career'],level=role['level'],
                  expires=1800,requests={REQUEST:entry})
        (self.root/t.AUTH_FILE).write_text(json.dumps(data),encoding='utf8');return data
    def command(self):return dict(action='skill_autotest',request_id=REQUEST,session=TOKEN)
    def role_case(self):
        f=careerfixture.CareerSessionTests();f.setUp();self.addCleanup(f.tearDown);return f
    def cast_case(self):
        routes.fixture.RuntimeTests.setUpClass();case=routes.RouteCase(load_profiles(130)[5]);self.addCleanup(case.close)
        c=case.c;r=case.r;c.npcs.scene=r.scene='a'*32;c.session_nonce='d'*32
        role=dict(actor_id=case.store.actor,career=5,level=130);c.role=role;c.roles=NS(uid=55,roles=[role]);c.dungeon=r;c.world_mobs=None
        proposed=copy.deepcopy(case.store.state);proposed.travel['instance']['session']=c.session_nonce;case.store._commit(proposed)
        def normal(mid,packet):
            self.assertEqual(mid,0x172);before=r.preflight(mid,packet)
            return before if before is not None else r.accepted(case.skills.handle_request(mid,packet)or[])
        c.handle_request=normal
        entry=dict(operation='cast',spell=17106001,target='current_boss',scene=r.scene,instance=str(r.instance))
        return case,role,entry
    def test_synthetic_entry_is_disabled_without_mutating_local_role_or_dispatching(self):
        f=self.role_case();c=f.session;role=c.roles.roles[0];self.grant(role,dict(operation='enter'))
        with self.assertRaisesRegex(ValueError,'local role-selection context'):
            t.dispatch(self.server,NS(handlers=[c]),self.command(),clock=lambda:1000)
        self.assertIsNone(c.role);self.assertFalse(self.events);self.assertFalse(hasattr(self.server,'_skill_test_used'))
    def test_real_normal_cast_hits_with_one_use_and_no_pool_edit(self):
        case,role,entry=self.cast_case();self.grant(role,entry);hp=case.r.boss['hp'][0];maximum=case.r.boss['hp'][1]
        out=t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
        case.drain()
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in out));self.assertLess(case.r.boss['hp'][0],hp)
        self.assertEqual(case.r.boss['hp'][1],maximum)
        after=case.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'consumed'):t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
        self.assertEqual(case.store.path.read_bytes(),after)
    def test_original_accumulation_stage_is_encoded_in_normal_parent_request_only(self):
        from native_offline_learning import decorate_profile
        case,role,entry=self.cast_case();profile=decorate_profile(case.profile);case.profile=case.c.profile=profile;case.skills.update_profile(profile)
        e=case.skills.entry_skills;original=e.authority
        def authority(action,proposal):
            value=original(action,proposal)
            if action=='snapshot':value['native_grounded']=True
            return value
        e.bind_authority(authority);entry.update(spell=1101700,target='self',charge_stage=5);self.grant(role,entry)
        t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
        self.assertEqual(e.pending['plan']['stages'][0]['skill'],1101751)
        sent=next(v for k,v in self.events if k==('skill_autotest_dispatched',))
        from skill_protocol import decode_cast_request
        request=decode_cast_request(bytes.fromhex(sent['typed_request_hex']))
        self.assertEqual((request['spell_id'],request['sequence_id']),(1101700,1101751))
        self.assertNotIn(1101751,profile['skills'])
    def test_stale_scene_foreign_actor_passive_and_expiry_reject_before_dispatch(self):
        case,role,entry=self.cast_case()
        variants=[dict(entry,scene='b'*32),dict(entry,spell=99999999),dict(entry,instance='0')]
        for bad in variants:
            self.grant(role,bad)
            with self.assertRaises(ValueError):t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
            self.assertFalse(hasattr(self.server,'_skill_test_used'))
        self.grant(role,entry)
        with self.assertRaisesRegex(ValueError,'expired'):t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1900)
        with self.assertRaisesRegex(ValueError,'another server'):t.dispatch(self.server,NS(handlers=[case.c]),dict(self.command(),session='a'*32),clock=lambda:1000)
    def test_native_cleanup_control_requires_real_committed_producer_not_learning(self):
        import struct
        from native_offline_learning import decorate_profile
        case,role,entry=self.cast_case();profile=decorate_profile(case.profile)
        case.profile=case.c.profile=profile;case.skills.update_profile(profile)
        entry.update(spell=1105002,target='self');self.grant(role,entry)
        with self.assertRaisesRegex(ValueError,'producer'):
            t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
        self.assertFalse(hasattr(self.server,'_skill_test_used'))
        body=struct.pack('>IIHB',0,1105013,3,0)+b'\x33'+struct.pack('>ffQB',0.,0.,0,0)
        case.c.handle_request(0x172,t.frame(0x172,role['actor_id'],body))
        before=copy.deepcopy(case.store.state.powers)
        out=t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
        self.assertTrue(out);self.assertEqual(case.store.state.powers,before)
        e=case.skills.entry_skills
        self.assertFalse(e.members(e.state,e.actor,'ID',11028,case.clock()))
        self.assertNotIn(1105002,profile['skills']);self.assertNotIn(1105002,profile.get('script_casts',[]))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
    def test_no_raw_packet_code_path_or_duplicate_json_authority(self):
        f=self.role_case();role=f.session.roles.roles[0];self.grant(role,dict(operation='enter'))
        for key in('inner_hex','code','path','level','actor'):
            with self.assertRaises(ValueError):t.dispatch(self.server,NS(handlers=[f.session]),dict(self.command(),**{key:'bad'}),clock=lambda:1000)
        p=self.root/t.AUTH_FILE;raw=p.read_text();p.write_text(raw[:-1]+',"schema":"bad"}')
        with self.assertRaises(ValueError):t.dispatch(self.server,NS(handlers=[f.session]),self.command(),clock=lambda:1000)
    def test_downstream_failure_consumes_attempt_without_retry(self):
        case,role,entry=self.cast_case();c=case.c;self.grant(role,entry)
        with patch.object(c,'handle_request',side_effect=OSError('temporary test failure')):
            with self.assertRaises(OSError):t.dispatch(self.server,NS(handlers=[c]),self.command(),clock=lambda:1000)
        with self.assertRaisesRegex(ValueError,'consumed'):t.dispatch(self.server,NS(handlers=[c]),self.command(),clock=lambda:1000)
    def test_all4_original_hs_intrinsics_use_observed_union3_without_187_or_new_grant(self):
        from native_offline_learning import decorate_profile
        from skill_protocol import decode_cast_request
        for sid in(1107001,1107002,1107003,1107004):
            with self.subTest(root=sid):
                if hasattr(self.server,'_skill_test_used'):del self.server._skill_test_used
                case,role,entry=self.cast_case();profile=decorate_profile(case.profile)
                case.profile=case.c.profile=profile;case.skills.update_profile(profile)
                before=copy.deepcopy(profile);hp=case.r.boss['hp'];mp=case.store.state.powers[1][0]
                entry.update(spell=sid,target='self');self.grant(role,entry)
                t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
                sent=[v for k,v in self.events if k==('skill_autotest_dispatched',)][-1]
                request=decode_cast_request(bytes.fromhex(sent['typed_request_hex']))
                self.assertEqual((request['spell_id'],request['sequence_id'],request['target_type'],request['target_raw'],request['selected_target_id']),
                                 (sid,0,3,'',0))
                self.assertTrue(case.skills.entry_skills.last_result['accepted'])
                self.assertEqual(mp-case.store.state.powers[1][0],70)
                self.assertEqual(case.r.boss['hp'],hp);self.assertEqual(profile,before)
                self.assertNotIn(sid,profile['skills']);self.assertNotIn(sid,profile.get('script_casts',()))
                with self.assertRaisesRegex(ValueError,'consumed'):
                    t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
    def test_hs_qa_cannot_bypass_source_anchor_or_controller_authority(self):
        from native_offline_learning import decorate_profile
        for cause in('anchor','authority','foreign_target'):
            with self.subTest(cause=cause):
                case,role,entry=self.cast_case();profile=decorate_profile(case.profile)
                if cause=='anchor':profile['_offline_learning']['intrinsic_ids'].remove(1107002)
                case.profile=case.c.profile=profile;case.skills.update_profile(profile)
                if cause=='authority':case.skills.entry_skills.data['entries'][1107001]['intrinsic']=False
                entry.update(spell=1107001,target='current_boss'if cause=='foreign_target'else'self');self.grant(role,entry)
                disk=case.store.path.read_bytes()
                with self.assertRaises(ValueError):t.dispatch(self.server,NS(handlers=[case.c]),self.command(),clock=lambda:1000)
                self.assertEqual(case.store.path.read_bytes(),disk)
                self.assertFalse(hasattr(self.server,'_skill_test_used'))
    def test_local_server_prebuilds_wire_and_notes_echo_responses(self):
        server=LocalServer.__new__(LocalServer);server.control_path=self.root/'test.control.jsonl';server.control_offset=0
        server.emit=lambda *a,**k:self.events.append((a,k));server.log_path=self.server.log_path;server.candidate=self.server.candidate
        server.control_path.write_text(json.dumps(self.command())+'\n',encoding='utf8')
        sent=[];reader=FrameReader(allow_attribute_echo=True)
        packet=bytes.fromhex('00000020000001bd000001bd00010000034fa033000000000000000000000000')
        with patch('native_skill_test_control.dispatch',return_value=[packet]):
            server._controls(NS(sendall=sent.append),NS(),reader)
        self.assertEqual(len(sent),1);self.assertTrue(any(a==('control_response',)for a,k in self.events))
        self.assertEqual(reader.feed(packet),[])

if __name__=='__main__':unittest.main()
