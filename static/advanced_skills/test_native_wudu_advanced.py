import copy
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from native_item_effects import ItemEffects
from native_wudu_advanced import WuduAdvanced,enhance_profile,SCRIPT_CASTS
from static.protocol.buff_codec_oracle import removed_pairs

ACTOR=0x10000034fa033


def opcodes(packets):return [int.from_bytes(p[4:8],'big') for p in packets]
def added(packets):
    return [struct.unpack_from('>IQIBIHBB',p,24) for p in packets if int.from_bytes(p[4:8],'big')==0x161]
def removed(packets):
    return [pair for p in packets if int.from_bytes(p[4:8],'big')==0x162 for pair in removed_pairs(p)]


class WuduControllerTests(unittest.TestCase):
    def setUp(self):
        self.time=[100.0]
        self.effect=ItemEffects(ACTOR,powers={0:(100,100),9:(3898,3898)})
        self.w=WuduAdvanced(ACTOR,clock=lambda:self.time[0])
        self.w.bind_power_effect(self.effect)

    def test_feique_real_power_wire_original_buffs_and_proved_no_target_visual(self):
        ps=self.w.handle_entry(17104001,1,1.25)
        self.assertEqual(opcodes(ps),[0x15f,0x161,0x161,0x15f,0xda3])
        self.assertEqual([int.from_bytes(p[12:16],'big')for p in ps if int.from_bytes(p[4:8],'big')==0x15f],[17104001,17104101])
        self.assertEqual(int.from_bytes(ps[0][12:16],'big'),17104001)
        self.assertEqual([(r[0],r[4],r[5]) for r in added(ps)],[(171041,1000,1),(1065,900,1)])
        self.assertEqual(struct.unpack_from('>QBBBIB',ps[-1],12),(ACTOR,1,0,26,1<<9,1))
        self.assertEqual(struct.unpack_from('>ii',ps[-1],28),(1949,3898))
        self.assertEqual(self.effect.powers[9],(1949,3898))
        self.assertEqual(self.effect.powers[0],(100,100))
    def test_selected_target_without_pursuit_still_casts_original_surrounding_form(self):
        packets=self.w.handle_entry(17104001,1,0,target_id=123)
        self.assertTrue(self.w.last_result['accepted'])
        self.assertEqual(self.w.last_result['visual_branch'],17104101)
        self.assertNotIn('pursuit',self.w.last_result)
        self.assertEqual(self.effect.powers[9],(1949,3898))
        self.assertTrue(all(p[32]==0 for p in packets if int.from_bytes(p[4:8],'big')==0x15f))

    def test_exact_feique_expiry_boundaries_and_once_only_removals(self):
        self.w.handle_entry(17104001,1,0)
        self.time[0]=100.899999
        self.assertEqual(self.w.poll(),[])
        self.time[0]=100.9
        self.assertEqual([r[0] for r in removed(self.w.poll())],[1065])
        self.assertTrue(self.w.permits(17104301))
        self.time[0]=101
        self.assertFalse(self.w.permits(17104301))
        self.assertEqual([r[0] for r in removed(self.w.poll())],[171041])
        self.assertEqual(self.w.poll(),[])

    def test_same_entry_frame_never_charges_or_refreshes(self):
        self.w.handle_entry(17104001,7,0)
        self.time[0]=100.5
        self.assertEqual(self.w.handle_entry(17104001,7,0),[])
        self.assertEqual(self.effect.powers[9],(1949,3898))
        self.time[0]=101
        self.assertFalse(self.w.permits(17104101))
        self.assertEqual(len(self.w.poll()),2)

    def test_handler_object_binding_survives_powers_dictionary_replacement(self):
        previous=self.effect.powers
        self.effect.powers={9:(3898,3898)}
        self.w.handle_entry(17104001,1,0)
        self.assertEqual(self.effect.powers[9],(1949,3898))
        self.assertEqual(previous[9],(3898,3898))

    def test_failed_resource_or_odd_cost_has_no_partial_side_effects(self):
        for flow,powers in enumerate(({9:(1948,3898)},{9:(3899,3899)},{}, {9:(-1,3898)}),1):
            self.effect.powers=powers.copy()
            ps=self.w.handle_entry(17104001,flow,0)
            self.assertEqual(opcodes(ps),[0x17d]);self.assertEqual(self.effect.powers,powers)
            self.assertEqual(self.w._buffs,{})
        self.assertFalse(self.w.permits(17104101))

    def test_free_cost_marker_does_not_remove_fifty_percent_gate(self):
        self.w.set_external_buffs([171502])
        self.effect.powers[9]=(1948,3898)
        self.assertEqual(opcodes(self.w.handle_entry(17104001,1,0)),[0x17d])
        self.effect.powers[9]=(1949,3898)
        self.w.handle_entry(17104001,2,0)
        self.assertEqual(self.effect.powers[9],(1949,3898))

    def test_stealth_start_30seconds_no_forced_self_disappearance(self):
        ps=self.w.handle_entry(17111001,1,0)
        self.assertEqual(opcodes(ps),[0x15f,0x161])
        self.assertEqual([(r[0],r[4]) for r in added(ps)],[(171110,30000)])
        self.assertTrue(self.w.permits(17111101))
        self.assertFalse(self.w.permits(17104101))
        self.time[0]=129.999
        self.assertEqual(self.w.poll(),[])
        self.time[0]=130
        self.assertFalse(self.w.permits(17111401))
        self.assertEqual([r[0] for r in removed(self.w.poll())],[171110])

    def test_recast_toggles_but_duplicate_does_not_toggle(self):
        self.w.handle_entry(17111001,1,0)
        self.assertEqual(self.w.handle_entry(17111001,1,0),[])
        self.assertTrue(self.w.permits(17111101))
        ps=self.w.handle_entry(17111001,2,0)
        self.assertEqual(opcodes(ps),[0x15f,0x162])
        self.assertFalse(self.w.permits(17111101))
        self.assertEqual(self.w.handle_entry(17111001,2,0),[])

    def test_other_accepted_martial_skill_breaks_stealth_once(self):
        self.w.handle_entry(17111001,1,0)
        self.assertEqual(self.w.on_other_cast(17111001),[])
        self.assertEqual([r[0] for r in removed(self.w.on_other_cast(17105001))],[171110])
        self.assertEqual(self.w.on_other_cast(17105001),[])
        self.assertFalse(self.w.permits(17111201))

    def test_failed_feique_does_not_break_stealth_accepted_feique_does(self):
        self.w.handle_entry(17111001,1,0)
        self.effect.powers[9]=(0,3898)
        self.w.handle_entry(17104001,2,0)
        self.assertTrue(self.w.permits(17111101))
        self.effect.powers[9]=(3898,3898)
        ps=self.w.handle_entry(17104001,3,0)
        self.assertEqual([r[0] for r in removed(ps)],[171110])
        self.assertFalse(self.w.permits(17111101))

    def test_scene_clear_removes_all_and_cancels_future_expiration(self):
        self.w.handle_entry(17104001,1,0)
        self.w.handle_entry(17111001,2,0)
        ps=self.w.clear()
        self.assertEqual(set(r[0] for r in removed(ps)),{1065,171041,171110})
        self.assertEqual(self.w.clear(),[])
        self.time[0]=200
        self.assertEqual(self.w.poll(),[])
        self.assertFalse(self.w.permits(17104101));self.assertFalse(self.w.permits(17111101))
        self.assertEqual(self.w._seen,{})
        self.w.handle_entry(17111001,2,0)
        self.assertTrue(self.w.permits(17111101))

    def test_invalid_frame_does_not_consume_and_unknown_or_passive_is_unhandled(self):
        before=self.effect.powers.copy()
        for flow,direction in ((65536,0),(1,float('nan'))):
            with self.assertRaises(ValueError):self.w.handle_entry(17104001,flow,direction)
        self.assertEqual(self.effect.powers,before);self.assertEqual(self.w._buffs,{})
        self.assertIsNone(self.w.handle_entry(17131101,1,0))
        self.assertIsNone(self.w.handle_entry(17104404,1,0))

    def test_profile_enhancement_exact_definitions_and_no_learning_grants(self):
        profiles=json.loads((ROOT/'static/careers/career_runtime_profiles.json').read_text(encoding='utf-8'))['profiles']
        original=profiles['5'];before=copy.deepcopy(original)
        changed=enhance_profile(original)
        self.assertEqual(original,before)
        self.assertEqual(changed['skills'],original['skills'])
        self.assertEqual(changed['main_slots'],original['main_slots'])
        self.assertEqual(changed['script_casts'],list(SCRIPT_CASTS))
        self.assertNotIn(17131101,changed['script_casts'])
        self.assertNotIn(17104404,changed['script_casts'])
        self.assertNotIn(17111501,changed['script_casts'])
        rows={r['id']:r for r in changed['resources']['rows']}
        self.assertEqual(rows[17104101]['behaviorID'],171042)
        self.assertEqual(rows[17104201]['behaviorID'],171040)
        self.assertEqual(enhance_profile(changed),changed)
        other=profiles['1'];self.assertIs(enhance_profile(other),other)


if __name__=='__main__':unittest.main()
