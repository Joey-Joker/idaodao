"""Real172 routing must use transient windows without replaying old Buffs."""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_gameplay import Skills
from career_profiles import load_profiles
from native_movement_state import MovementState
from native_item_effects import ItemEffects

ROOT=Path(__file__).resolve().parents[1];ACTOR=0x10000034fa033
def mid(packet):return int.from_bytes(packet[4:8],'big')

class WuduRouteTests(unittest.TestCase):
    def setUp(self):
        self.now=[100.];self.events=[]
        motion=MovementState(ACTOR,(100,200,300,0));motion.sampled=True
        self.skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**kw:self.events.append((a,kw)),
            profile=load_profiles(130)[5],actor=ACTOR,movement=motion,clock=lambda:self.now[0])
        self.effect=ItemEffects(ACTOR,powers={0:(100,100),1:(100,100),9:(200,200)})
        self.skills.bind_power_effect(self.effect)
    def cast(self,spell,flow,actor=ACTOR,selected=0):
        body=struct.pack('>IIHBffQB',0,spell,flow,3,0,0,selected,0)
        frame=struct.pack('>IIIIQI',28+len(body),0x172,0,1,actor,0x172)+body
        return self.skills.handle_request(0x172,frame)
    def test_selecting_an_unmarked_enemy_does_not_disable_surrounding_feique(self):
        packets=self.cast(17104001,99,selected=0x2000000000123)
        visuals=[p for p in packets if mid(p)==0x15f]
        self.assertEqual([int.from_bytes(p[12:16],'big')for p in visuals],[17104001,17104101])
        self.assertTrue(all(p[32]==0 for p in visuals))
        self.assertEqual(self.effect.powers[9],(100,200))
    def test_real_feique_request_uses_state_and_half_gauge_once(self):
        self.assertEqual(mid(self.cast(17104101,1)[0]),0x17d)
        packets=self.cast(17104001,2)
        self.assertEqual([mid(p)for p in packets],[0x15f,0x161,0x161,0x15f,0xda3])
        self.assertEqual([int.from_bytes(p[12:16],'big')for p in packets if mid(p)==0x15f],[17104001,17104101])
        self.assertEqual(self.effect.powers[9],(100,200))
        self.assertEqual(self.cast(17104001,2),[])
        self.assertEqual(self.effect.powers[9],(100,200))
        self.assertIn(0x15f,[mid(p)for p in self.cast(17104101,3)])
        self.now[0]+=1
        self.assertEqual([mid(p)for p in self.skills.poll_replies()],[0x162,0x162])
        self.assertEqual(mid(self.cast(17104101,4)[0]),0x17d)
        self.assertEqual(self.cast(17104001,2),[]) # expired entry cannot be revived by retry
    def test_stealth_toggle_other_cast_and_expiry(self):
        self.assertEqual([mid(p)for p in self.cast(17111001,1)],[0x15f,0x161])
        self.assertEqual(self.cast(17111001,1),[])
        self.assertEqual([mid(p)for p in self.cast(17111001,2)],[0x15f,0x162])
        self.cast(17111001,3)
        self.assertIn(0x162,[mid(p)for p in self.cast(17105001,4)])
        self.cast(17111001,5);self.now[0]+=30
        self.assertEqual([mid(p)for p in self.skills.poll_replies()],[0x162])
    def test_failed_cast_preserves_stealth_and_old_postponed_skill(self):
        self.cast(17111001,1)
        self.effect.powers[9]=(0,200)
        self.assertEqual(mid(self.cast(17104001,2)[0]),0x17d)
        self.assertTrue(self.skills.wudu_advanced.permits(17111101))
        self.cast(17105001,3)
        pending=list(self.skills.pending)
        self.assertTrue(pending)
        self.cast(17104001,4)
        self.assertEqual(self.skills.pending,pending)
    def test_actor_guard_passive_and_scene_clear(self):
        self.assertEqual(self.cast(17104001,1,ACTOR+1),[])
        self.assertEqual(self.effect.powers[9],(200,200))
        self.assertEqual(mid(self.cast(17131101,2)[0]),0x17d)
        self.assertEqual(mid(self.cast(17104404,22)[0]),0x17d)
        self.assertEqual(mid(self.cast(17111501,23)[0]),0x17d)
        self.cast(17111001,3);self.skills.clear_wudu_state();self.now[0]+=31
        self.assertEqual(self.skills.poll_replies(),[])
        self.assertFalse(self.skills.wudu_advanced.permits(17111101))

if __name__=='__main__':unittest.main()
