"""A real local socket receives the delayed phase without further requests."""
from pathlib import Path
import socket,struct,sys,tempfile,time,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_gameplay import Skills
from native_movement_state import MovementState
from native_local_server import LocalServer,wire
from career_profiles import load_profiles
from skill_phase_policy import POSTPONE_MS,POSTPONE_OPEN_ROUTINE
ROOT=Path(__file__).resolve().parents[1];ACTOR=0x10000034fa033
class PostponeTransportTests(unittest.TestCase):
    def test_each_staged_skill_matches_native_snapshot_and_original_delay(self):
        import json
        audited=json.loads((ROOT/'static/careers/staged_cast_candidates.json').read_text(encoding='utf-8'))
        evidence={r['skill']:r for r in audited['candidates']};profiles=load_profiles()
        for spell,ms in POSTPONE_MS.items():
            with self.subTest(spell=spell):
                self.assertEqual(evidence[spell]['castType'],2)
                self.assertEqual(evidence[spell]['castLengthMs'],ms)
                profile=next(p for p in profiles.values() if spell in p['skills'])
                now=[1000.0];move=MovementState(ACTOR,(269200,362800,9764,0));move.sampled=True
                skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
                    profile=profile,actor=ACTOR,movement=move,clock=lambda:now[0])
                body=struct.pack('>IIHBffQB',0,spell,7,3,0,0,0,0)
                request=struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
                chant=skills.handle_request(0x172,request)
                self.assertEqual(int.from_bytes(chant[0][35:37],'big'),33)
                now[0]=1000+ms/1000-.0001;self.assertEqual(skills.poll_replies(),[])
                now[0]=1000+ms/1000;impact=skills.poll_replies()
                self.assertEqual(len(impact),1)
                self.assertEqual(int.from_bytes(impact[0][35:37],'big'),256)
                self.assertEqual(len(impact[0]),82 if spell==17105001 else 53)
    def test_new_accepted_cast_cancels_old_impact_without_advancing_position(self):
        now=[0.0];move=MovementState(ACTOR,(269200,362800,9764,0));move.sampled=True
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
            profile=load_profiles()[5],actor=ACTOR,movement=move,clock=lambda:now[0])
        def request(spell,flow):
            body=struct.pack('>IIHBffQB',0,spell,flow,3,0,0,0,0)
            return struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
        old=request(17105001,1);skills.handle_request(0x172,old)
        now[0]=.1
        accepted=skills.handle_request(0x172,request(17107001,2))
        self.assertTrue(accepted)
        self.assertTrue(all(int.from_bytes(p[4:8],'big')!=0x17d for p in accepted))
        now[0]=1;self.assertEqual(skills.poll_replies(),[])
        self.assertEqual(move.position,(269200,362800,9764,0))
        self.assertEqual(skills.handle_request(0x172,old),[])
    def test_postpone_phases_are_ordered_and_timer_driven(self):
        move=MovementState(ACTOR,(269200,362800,9764,0));move.sampled=True
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
                      profile=load_profiles()[5],actor=ACTOR,movement=move)
        with tempfile.TemporaryDirectory() as tmp:
            server=LocalServer(ROOT/'player_speed_candidate.dat',Path(tmp)/'log.jsonl',lambda emit:[skills]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    body=struct.pack('>IIHBffQB',0,17105001,7,3,-1.5707963705,0,0,0)
                    request=struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
                    started=time.monotonic();client.sendall(wire(request))
                    with client.makefile('rb') as stream:
                        def frame():
                            size=struct.unpack('<I',stream.read(4))[0];return stream.read(size)
                        chant=frame();impact=frame();elapsed=time.monotonic()-started
                    self.assertEqual((len(chant),len(impact)),(53,82))
                    self.assertEqual([int.from_bytes(p[35:37],'big') for p in (chant,impact)],[33,256])
                    self.assertEqual([int.from_bytes(p[33:35],'big') for p in (chant,impact)],[7,7])
                    self.assertGreaterEqual(elapsed,.20)
                    self.assertEqual(move.position,(269200,362170,9764,0))
            finally:server.close()
    def test_postponed_deadline_reaches_transport_without_changing_cast(self):
        from native_local_server import ReplaySession
        now=[10.0]
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
                      profile=load_profiles()[5],actor=ACTOR,clock=lambda:now[0])
        body=struct.pack('>IIHBffQB',0,17106001,7,3,0,0,0,0)
        request=struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
        skills.handle_request(0x172,request)
        session=ReplaySession(ROOT/'player_speed_candidate.dat',[skills])
        pending=skills.pending[:]
        now[0]=10.295
        self.assertAlmostEqual(session.next_skill_poll_delay(),.005)
        self.assertEqual(skills.pending,pending)
        self.assertEqual(skills.poll_replies(),[])
        now[0]=10.3
        self.assertEqual(session.next_skill_poll_delay(),0.)
        self.assertTrue(skills.poll_replies())
        self.assertIsNone(skills.next_skill_poll_delay())
    def test_rejected_entry_preserves_accepted_delayed_phase(self):
        now=[0.]
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
                      profile=load_profiles()[5],actor=ACTOR,clock=lambda:now[0])
        def request(spell,flow):
            body=struct.pack('>IIHBffQB',0,spell,flow,3,0,0,0,0)
            return struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
        skills.handle_request(0x172,request(17106001,1))
        pending=skills.pending[:]
        skills.handle_request(0x172,request(17100001,2))
        self.assertFalse(skills.entry_skills.last_result['accepted'])
        self.assertEqual(skills.pending,pending)
        now[0]=.3
        self.assertTrue(skills.poll_replies())
    def test_postpone_opener_passes_native_cast_type_gate_and_keeps_animation_usage(self):
        from skill_cast_routines import visual_element_flags
        #371acf4 jump table:START->desc1,CHANT->desc2,ALT->desc0x800.
        #37189e4[CT_POSTPONE=2]->371866d, test desc flags against0xdd8.
        ordinary_descriptor=1|2;postpone_descriptor=1|0x800
        self.assertEqual(ordinary_descriptor&0xdd8,0)
        self.assertNotEqual(postpone_descriptor&0xdd8,0)
        self.assertEqual(POSTPONE_OPEN_ROUTINE,0x21)
        self.assertEqual(visual_element_flags(POSTPONE_OPEN_ROUTINE),0x22)
if __name__=='__main__':unittest.main()
