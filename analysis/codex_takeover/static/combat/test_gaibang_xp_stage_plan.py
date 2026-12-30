"""Source-based timing plan only,no live processes or production game changes."""
from pathlib import Path
import hashlib,json,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parents[1]))
from build_gaibang_xp_stage_plan import build,CORE
from skill_cast_routines import visual_element_flags


class GaibangXpStagePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.plan=build()
    def test_exact_original_vector_and_explicit_offline_timing_not_gcd(self):
        d=self.plan;self.assertFalse(d['original_server_scheduler_recovered'])
        self.assertEqual([s['skill_id']for s in d['stages']],
            [13400101,13400201,13401001,13401101,13401201,13401301,13401401,13401501,13401601,13401701])
        self.assertEqual([s['ordinal']for s in d['stages']],list(range(1,11)))
        self.assertEqual(d['stages'][0]['start_offset_seconds'],0.)
        for a,b in zip(d['stages'],d['stages'][1:]):self.assertEqual(a['end_offset_seconds'],b['start_offset_seconds'])
        self.assertAlmostEqual(d['total_duration_seconds'],17.666617166996005)
        self.assertTrue(all(s['guard_seconds']==.15 for s in d['stages']))
        self.assertGreater(d['stages'][0]['duration_seconds'],.555)
    def test_postpone_last_child_uses1200ms_alternate_chant_not_two_second_animation(self):
        s=self.plan['stages'][-1]
        self.assertEqual((s['open_routine'],s['default_routine'],s['default_delay_ms']),(0x21,0x101,1200))
        self.assertEqual(visual_element_flags(s['open_routine'])&2,2)
        self.assertEqual(visual_element_flags(s['default_routine'])&1,1)
        self.assertEqual(s['source']['cast_type'],2);self.assertEqual(s['source']['cast_length_ms'],1200.)
        self.assertEqual(s['source']['phases'][2]['animations'][0]['time'],2.)
        self.assertAlmostEqual(s['duration_seconds'],3.35)
        self.assertFalse(s['open_is_default'])
        self.assertTrue(all(s['open_is_default']and s['open_routine']==0x101 and s['default_delay_ms']==0 for s in self.plan['stages'][:-1]))
    def test_native_timing_bounds_keep_short_caster_animation_and_longer_raw_strike_distinct(self):
        move=self.plan['stages'][2];curve=self.plan['stages'][8]
        self.assertEqual(move['source']['default_span_seconds'],2.)
        a=move['source']['phases'][1]['animations'][0];self.assertAlmostEqual(a['time'],1.2,places=6)
        self.assertAlmostEqual(curve['source']['phases'][1]['animations'][0]['time'],.2,places=6)
        self.assertAlmostEqual(curve['source']['default_span_seconds'],1.3,places=6)
        self.assertFalse(curve['damage']);self.assertEqual(sum(s['damage']for s in self.plan['stages']),9)
        self.assertEqual([s['range_cm']for s in self.plan['stages']],[700]*8+[0,1800])
    def test_move_curve_dash_and_loop_parameters_stay_unknown_no_invented_path(self):
        for index,typ in ((2,3),(8,5),(9,6)):
            s=self.plan['stages'][index]
            self.assertIn(typ,s['known_unparsed_motion_types']);self.assertTrue(s['requires_motionmetadata']);self.assertTrue(s['path_requirement_unknown'])
            self.assertTrue(s['unsafe_to_invent_motion_path']);self.assertFalse(s['can_claim_complete_movement'])
            self.assertNotIn('path',s)
        e=json.loads((HERE/'gaibang_xp_event_type_evidence.json').read_text())
        self.assertEqual(next(r for r in e['rows']if r['type']==87)['rtti_name'],'.?AUstFullScreenMotionBlurBehavior@@')
        self.assertTrue(all('Not captured'in p['loop_flags_status']for s in self.plan['stages']for p in s['source']['phases'].values()))
    def test_all_client_lua_strings_empty_source_hashes_stable_and_no_evaluation(self):
        self.assertTrue(all(r['stage']==0 and r['source']==''for r in self.plan['client_stage_sources']))
        s=self.plan['source'];self.assertEqual(hashlib.sha256((CORE/s['path']).read_bytes()).hexdigest(),s['sha256'])
        self.assertEqual(hashlib.sha256((CORE/s['event_rtti_evidence']).read_bytes()).hexdigest(),s['event_rtti_evidence_sha256'])

if __name__=='__main__':unittest.main()
