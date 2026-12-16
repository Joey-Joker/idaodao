"""Captured native jump requests through career handlers, no real save writes."""
from pathlib import Path
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from career_profiles import load_profiles
from native_gameplay import Skills
from native_jump import JUMP_IDS,jump_rows
from skill_protocol import decode_cast_request

HERE=Path(__file__).resolve().parents[1]
REQUESTS={int(k):bytes.fromhex(v) for k,v in json.loads((HERE/'static/movement/jump_requests.json').read_text()).items()}
ACTOR=int.from_bytes(REQUESTS[1101091][16:24],'big')
LIVE_SELECTED_TARGET_FRAME=bytes.fromhex('0000003900000172000000000002271000010000034fa03300000172000000000010dc7500140033bfc90fdb14d74800000229d7e5b627bf00')

class JumpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(110)
    def handler(self,career=5):
        self.events=[]
        return Skills(HERE/'player_speed_candidate.dat',lambda *a,**k:self.events.append((a,k)),profile=self.profiles[career],actor=ACTOR)
    def test_all_careers_require_shared_source_for_first_jump_preserve_speed_ack(self):
        for career in self.profiles:
            handler=self.handler(career);before=copy.deepcopy(self.profiles[career])
            for spell,request in REQUESTS.items():
                with self.subTest(career=career,spell=spell):
                    packets=handler.handle_request(0x172,request)
                    if spell==1101091:
                        # Bare old career profiles have no qualified native
                        # intrinsic/authority. The new normal first-jump path
                        # is tested with real temporary Stores separately.
                        self.assertEqual(packets,[]);continue
                    self.assertTrue(packets)
                    self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17d for p in packets))
                    cast=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x15f)
                    self.assertEqual(int.from_bytes(cast[12:16],'big'),spell)
                    self.assertEqual(int.from_bytes(cast[16:24],'big'),ACTOR)
                    self.assertEqual(int.from_bytes(cast[35:37],'big'),0x101)
                    self.assertEqual(cast[37],1) # direction event only; no invented jump path
            self.assertEqual(self.profiles[career],before)
    def test_repeat_deduplicates_and_jump_cancels_postponed_attack(self):
        handler=self.handler();handler.pending=[(0,[],17105001,99,0.)]
        request=REQUESTS[1105013]
        first=handler.handle_request(0x172,request);self.assertFalse(handler.pending)
        self.assertEqual(handler.handle_request(0x172,request),first)
        accepted=[e for e in self.events if e[0]==('native_jump_accepted',)]
        self.assertEqual(len(accepted),1)
        self.assertFalse(handler.poll_replies())
    def test_foreign_actor_and_unobserved_jump_variants_are_rejected(self):
        for offset,value in ((16,(ACTOR+1).to_bytes(8,'big')),(28,(1).to_bytes(4,'big')),(39,b'\x34')):
            raw=bytearray(REQUESTS[1101091]);raw[offset:offset+len(value)]=value
            with self.subTest(offset=offset):
                handler=self.handler();handler.pending=[(0,[],17105001,99,0.)]
                before_pending=copy.deepcopy(handler.pending);before_seen=copy.deepcopy(handler.seen)
                self.assertEqual(handler.handle_request(0x172,bytes(raw)),[])
                self.assertEqual(handler.pending,before_pending);self.assertEqual(handler.seen,before_seen)
                self.assertFalse([e for e in self.events if e[0] in (('native_jump_accepted',),('skill_cast_phase_cancelled',))])
                rejected=[e for e in self.events if e[0]==('native_jump_rejected',)]
                self.assertEqual(len(rejected),1);self.assertEqual(rejected[0][1]['actor'],ACTOR)
                self.assertEqual(rejected[0][1]['spell'],1101091);self.assertTrue(rejected[0][1]['reason'])
    def test_exact_live_selected_target_frame_is_safe_and_following_valid_cast_works(self):
        self.assertEqual(int.from_bytes(LIVE_SELECTED_TARGET_FRAME[16:24],'big'),281475032260659)
        req=decode_cast_request(LIVE_SELECTED_TARGET_FRAME)
        self.assertEqual((req['spell_id'],req['request_flow'],req['selected_target_id']),(1105013,20,608957202048959))
        handler=self.handler();handler.pending=[(0,[],17105001,99,0.)]
        before_pending=copy.deepcopy(handler.pending);before_seen=copy.deepcopy(handler.seen)
        selected_packets=handler.handle_request(0x172,LIVE_SELECTED_TARGET_FRAME)
        self.assertTrue(selected_packets);self.assertFalse(handler.pending)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17D for p in selected_packets))
        observed=[e[1]for e in self.events if e[0]==('skill_cast_request',)][-1]
        self.assertEqual(observed['selected_target_id'],0)
        self.assertEqual(observed['observed_selected_target_id'],608957202048959)
        rejected=[e[1] for e in self.events if e[0]==('native_jump_rejected',)]
        self.assertEqual(rejected,[])
        packets=handler.handle_request(0x172,REQUESTS[1105013])
        self.assertTrue(packets);self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17D for p in packets))
        self.assertFalse(handler.pending)
        self.assertEqual(len([e for e in self.events if e[0]==('native_jump_accepted',)]),2)
        self.assertEqual(len([e for e in self.events if e[0]==('skill_cast_phase_cancelled',)]),1)
    def test_unrelated_skill_stays_rejected_and_audit_is_bounded(self):
        raw=bytearray(REQUESTS[1101091]);raw[32:36]=(16103001).to_bytes(4,'big')
        packets=self.handler(5).handle_request(0x172,bytes(raw))
        self.assertEqual(int.from_bytes(packets[0][4:8],'big'),0x17d)
        self.assertEqual({r['id'] for r in jump_rows()},JUMP_IDS)

if __name__=='__main__':unittest.main()
