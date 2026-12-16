from pathlib import Path
import sys,struct,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_gameplay import Skills
from career_profiles import load_profiles
from native_movement_state import MovementState
from native_buff_protocol import build_buff_add,build_buff_remove
from static.protocol.buff_codec_oracle import decode_remove

ROOT=Path(__file__).resolve().parents[1];OWNER=0x10000034fa034
def mid(p):return int.from_bytes(p[4:8],'big')

class DriverWindowTests(unittest.TestCase):
    def setUp(self):
        self.now=[100.];m=MovementState(OWNER,(269100,362800,5640,0));m.sampled=True
        self.skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,
            profile=load_profiles()[0],actor=OWNER,movement=m,clock=lambda:self.now[0])
    def cast(self,spell,flow):
        b=struct.pack('>IIHBffQB',0,spell,flow,3,0,0,0,0)
        return self.skills.handle_request(0x172,struct.pack('>IIIIQI',28+len(b),0x172,0,1,OWNER,0x172)+b)
    def test_native_buff_layout_zero_parameters_and_expiration(self):
        p=build_buff_add(OWNER,180108,OWNER,17,2000)
        self.assertEqual(struct.unpack_from('>IIIQi',p),(49,0x161,0x161,OWNER,1))
        self.assertEqual(struct.unpack_from('>IQIBIHBB',p,24),(180108,OWNER,17,0,2000,1,0,0))
        self.assertEqual(decode_remove(build_buff_remove(OWNER,180108,17)),
            dict(target=OWNER,count=1,records=[dict(buff_id=180108,instance=17)]))
    def test_driver_children_require_real_basic_cast_and_consumption_closes_window(self):
        self.assertEqual(mid(self.cast(18102201,1)[0]),0x17d)
        p=self.cast(18101001,2);self.assertEqual([mid(x) for x in p],[0x15f,0x15f,0x161])
        self.now[0]+=.1
        self.assertEqual([mid(x) for x in self.cast(18101501,3)],[0xb,0x15f])
        self.assertEqual([mid(x) for x in self.cast(18102201,4)],[0x15f,0x162])
        self.assertEqual(mid(self.cast(18102201,5)[0]),0x17d)
    def test_window_expires_and_other_accepted_skill_cancels_it(self):
        self.cast(18101001,1);self.now[0]+=2
        self.assertEqual(mid(self.cast(18101501,2)[0]),0x17d)
        self.cast(18101001,3)
        self.assertIn(0x162,[mid(p) for p in self.cast(18105001,4)])
        self.assertEqual(mid(self.cast(18102201,5)[0]),0x17d)
    def test_window_matches_audited_behavior_duration(self):
        import json
        es=[json.loads(l).get('payload',{}) for l in (ROOT/'static/feature_resources/runtime_20261029_162012/items.jsonl').read_text().splitlines()]
        r=next(e for e in es if e.get('skill')==18101101)
        self.assertEqual(r['defaultCases'][0]['strikeTime'],2)
        self.assertEqual(load_profiles()[0]['script_casts'],[18101501,18102201])
        self.assertNotIn(18102201,load_profiles()[0]['skills'])
    def test_real_driver_entry_dispatches_shadow_chant_and_owner_animation(self):
        self.cast(18101001,1);self.now[0]+=.5
        packets=self.cast(18102001,2)
        visuals=[p for p in packets if mid(p)==0x15f]
        self.assertEqual([int.from_bytes(p[12:16],'big') for p in visuals],[18102001,18101501,18102201])
        self.assertEqual([int.from_bytes(p[35:37],'big') for p in visuals],[257,33,257])
        self.assertEqual([mid(p) for p in packets[-2:]],[0x162,0x161])
        self.now[0]+=.599;self.assertEqual(self.skills.poll_replies(),[])
        self.now[0]+=.001
        tail=self.skills.poll_replies()
        self.assertEqual([mid(p) for p in tail],[0xb,0x15f])
        self.assertEqual([(int.from_bytes(p[12:16],'big'),int.from_bytes(p[35:37],'big')) for p in tail if mid(p)==0x15f],[(18101501,256)])
        self.now[0]+=.4;self.assertEqual([mid(p) for p in self.skills.poll_replies()],[0x162])
    def test_marker_expiry_is_sent_without_further_input(self):
        self.cast(18101001,1);self.now[0]+=2
        self.assertEqual([mid(p) for p in self.skills.poll_replies()],[0x162])
        self.assertEqual(self.skills.poll_replies(),[])
        self.assertEqual(mid(self.cast(18102001,2)[0]),0x17d)
    def test_driver_direction_targets_owner_and_bound_shadow_without_inversion(self):
        import math
        from native_zhenwu_window import build_driver_visuals
        for direction in (0,-math.pi/2,math.pi/2,math.pi):
            with self.subTest(direction=direction):
                initial,tail=build_driver_visuals(OWNER,7,direction)
                for packets in (initial,tail):
                    turn=packets[0];self.assertEqual(mid(turn),0xb)
                    self.assertEqual(int.from_bytes(turn[12:20],'big'),0x1f0000034fa034)
                    self.assertAlmostEqual(struct.unpack_from('>f',turn,20)[0],direction,places=6)
                for p in initial+tail:
                    if mid(p)!=0x15f:continue
                    self.assertEqual(len(p),60);self.assertEqual(p[37],2)
                    self.assertEqual(p[38:40],b'\x24\0');self.assertEqual(p[45:47],b'\x24\1')
                    self.assertAlmostEqual(struct.unpack_from('>f',p,40)[0],direction,places=6)
                    self.assertAlmostEqual(struct.unpack_from('>f',p,47)[0],direction,places=6)
                    self.assertEqual((p[44],p[51]),(1,1))
    def test_driver_uses_original_signed_backstep_in_all_four_headings(self):
        import math,json
        from native_zhenwu_window import build_driver_visuals
        source=ROOT/'static/feature_resources/runtime_20261030_095507/items.jsonl'
        e=next(json.loads(l)['payload'] for l in source.read_text().splitlines() if json.loads(l).get('payload',{}).get('kind')=='zhenwu_shadow_behavior' and json.loads(l)['payload'].get('skill')==18102201)
        dash=next(r for r in e['events'] if r['type']==6 and r['strikeType']==0)
        self.assertEqual((dash['dashType'],dash['target'],dash['distance']),(5,1,-300))
        for direction in (0,math.pi/2,-math.pi/2,math.pi):
            with self.subTest(direction=direction):
                m=MovementState(OWNER,(1000,2000,100,0));m.sampled=True
                initial,_=build_driver_visuals(OWNER,7,direction,movement=m)
                p=next(p for p in initial if mid(p)==0x15f and int.from_bytes(p[12:16],'big')==18102201)
                end=(round(1000-300*math.cos(direction)),round(2000-300*math.sin(direction)),100,0)
                self.assertEqual(m.position,end);self.assertEqual(len(p),89)
                self.assertEqual((p[37],p[52],p[53],p[56]),(3,31,0,2))
                self.assertEqual(tuple(int.from_bytes(p[67+i*3:70+i*3],'big') for i in range(3))+tuple(p[76:77]),end)
                self.assertAlmostEqual(struct.unpack_from('>f',p,40)[0],direction,places=6)

if __name__=='__main__':unittest.main()
