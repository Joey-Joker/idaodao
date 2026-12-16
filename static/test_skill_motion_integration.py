"""Verify actual own-role cast dispatch includes native path and client heading."""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_gameplay import Skills
from native_movement_state import MovementState
from career_profiles import load_profiles
from native_skill_motion import apply_rush_path,RUSH_DISTANCE
from skill_protocol import build_cast_visual_probe
ROOT=Path(__file__).resolve().parents[1];ACTOR=0x10000034fa032
class MotionTests(unittest.TestCase):
    def setUp(self):
        self.motion=MovementState(ACTOR,(269200,362800,9764,0))
        self.skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
            profile=load_profiles()[1],actor=ACTOR,movement=self.motion)
    def cast(self,flow=1,direction=-1.5707963705):
        body=struct.pack('>IIHBffQB',0,16103001,flow,3,direction,0,0,0)
        return struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
    def test_unsampled_position_rejects_instead_of_reverse_compensation(self):
        reply=self.skills.handle_request(0x172,self.cast())
        self.assertEqual(int.from_bytes(reply[0][4:8],'big'),0x17d)
    def test_cast_path_uses_ground_sample_and_forward_axis(self):
        self.motion.sampled=True
        reply=self.skills.handle_request(0x172,self.cast())[0]
        self.assertEqual(len(reply),82);self.assertEqual(reply[37],2)
        self.assertEqual(reply[38:40],bytes([36,0]));self.assertEqual(reply[45:47],bytes([31,0]))
        self.assertEqual(self.motion.position,(269200,361100,9764,0))
        self.assertEqual(self.skills.handle_request(0x172,self.cast())[0],reply)
        self.assertEqual(self.motion.position,(269200,361100,9764,0))
        self.skills.handle_request(0x172,self.cast(2))
        self.assertEqual(self.motion.position,(269200,359400,9764,0))
    def test_opposite_requested_heading_moves_opposite_without_angle_hack(self):
        self.motion.sampled=True
        self.skills.handle_request(0x172,self.cast(direction=1.5707963705))
        self.assertEqual(self.motion.position,(269200,364500,9764,0))
    def test_each_audited_rush_has_exact_resource_distance_and_native_events(self):
        for skill,distance in RUSH_DISTANCE.items():
            with self.subTest(skill=skill):
                self.motion.position=(269200,362800,9764,0);self.motion.sampled=True
                packet=build_cast_visual_probe(skill,ACTOR,1,routine=257,caster_direction=0)
                result,audit=apply_rush_path([packet],skill,0,self.motion)
                self.assertEqual(self.motion.position,(269200+distance,362800,9764,0))
                self.assertEqual(len(result[0]),82);self.assertEqual(result[0][37],2)
                self.assertEqual(audit['distance'],distance)
    def test_wudu_basic_attack_moves_only_native_branch_and_keeps_signed_total(self):
        self.motion.sampled=True
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
            profile=load_profiles()[5],actor=ACTOR,movement=self.motion)
        body=struct.pack('>IIHBffQB',0,17100001,1,3,-1.5707963705,0,0,0)
        request=struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
        packets=skills.handle_request(0x172,request)
        self.assertEqual([int.from_bytes(p[12:16],'big') for p in packets],[17100001,17100101])
        self.assertEqual([len(p) for p in packets],[53,82])
        self.assertEqual(self.motion.position,(269200,362717,9764,0))
    def test_wudu_curve_uses_resource_horizontal_distance_without_fake_jump(self):
        self.motion.sampled=True
        clock=[0.0]
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
            profile=load_profiles()[5],actor=ACTOR,movement=self.motion,clock=lambda:clock[0])
        body=struct.pack('>IIHBffQB',0,17105001,1,3,-1.5707963705,0,0,0)
        request=struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
        packets=skills.handle_request(0x172,request)
        self.assertEqual([len(p) for p in packets],[53])
        self.assertEqual(int.from_bytes(packets[0][35:37],'big'),33)
        self.assertEqual(self.motion.position,(269200,362800,9764,0))
        clock[0]=.259;self.assertEqual(skills.poll_replies(),[])
        clock[0]=.260;impact=skills.poll_replies()
        self.assertEqual([len(p) for p in impact],[82])
        self.assertEqual(int.from_bytes(impact[0][35:37],'big'),256)
        self.assertEqual(self.motion.position,(269200,362170,9764,0))
        self.assertEqual(skills.poll_replies(),[])
    def test_zhenwu_basic_attack_uses_own_signed_native_group(self):
        self.motion.sampled=True
        skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
            profile=load_profiles()[0],actor=ACTOR,movement=self.motion)
        body=struct.pack('>IIHBffQB',0,18101001,1,3,0,0,0,0)
        request=struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
        packets=skills.handle_request(0x172,request)
        visuals=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual([int.from_bytes(p[12:16],'big') for p in visuals],[18101001,18101101])
        self.assertEqual([len(p) for p in visuals],[53,82])
        self.assertEqual(int.from_bytes(packets[-1][4:8],'big'),0x161)
        self.assertEqual(self.motion.position,(269432,362800,9764,0))
    def test_taibai_first_skill_uses_its_small_signed_group_not_rush_distance(self):
        self.motion.sampled=True
        body=struct.pack('>IIHBffQB',0,16105001,1,3,-1.5707963705,0,0,0)
        request=struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body
        packets=self.skills.handle_request(0x172,request)
        self.assertEqual([int.from_bytes(p[12:16],'big') for p in packets],[16105001])
        self.assertEqual([len(p) for p in packets],[82])
        self.assertEqual(self.motion.position,(269200,362713,9764,0))
if __name__=='__main__':unittest.main()
