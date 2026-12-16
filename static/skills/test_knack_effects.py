"""Selected groups must synchronize all rows and not reuse a changed base path."""
import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_knack_effects import expand_groups,base_motion_overridden
from native_skill_motion import apply_rush_path
from native_movement_state import MovementState
from skill_protocol import build_cast_visual_probe
from native_gameplay import Skills
from career_profiles import load_profiles
ROOT=Path(__file__).resolve().parents[2];ACTOR=0x10000034fa033

class KnackEffectTests(unittest.TestCase):
    def test_all_original_physical_rows_in_selected_group_are_retained(self):
        self.assertEqual(expand_groups([19001200]),[19001200,19001201,19001202])
        self.assertEqual(expand_groups([19001300]),[19001300,19001301,19001302])
        with self.assertRaises(ValueError):expand_groups([1])
    def test_override_does_not_apply_old_630_prediction_or_change_other_paths(self):
        m=MovementState(ACTOR,(1000,2000,30,0));m.sampled=True
        packet=build_cast_visual_probe(17105001,ACTOR,1,routine=257,caster_direction=0)
        for group in (19001200,19001300):
            profile={'_knack_deco_groups':[group]}
            self.assertTrue(base_motion_overridden(profile,17105001))
            replies,audit=apply_rush_path([packet],17105001,0,m,profile=profile)
            self.assertEqual(replies,[packet]);self.assertIsNone(audit)
            self.assertEqual(m.position,(1000,2000,30,0))
        _,audit=apply_rush_path([packet],17105001,0,m,profile={'_knack_deco_groups':[19001100]})
        self.assertEqual(audit['distance'],630)
    def test_switching_configuration_cancels_pending_phase_before_old_path_replays(self):
        profile=load_profiles(130)[5];m=MovementState(ACTOR,(1000,2000,30,0));m.sampled=True
        skill=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None,profile=profile,actor=ACTOR,movement=m)
        skill.pending=[(0,[],17105001,7,0)];skill.seen[(17105001,7)]=[b'old']
        skill.update_profile(dict(profile,_knack_deco_groups=[19001200]))
        self.assertEqual(skill.pending,[]);self.assertEqual(skill.seen[(17105001,7)],[])

if __name__=='__main__':unittest.main()
