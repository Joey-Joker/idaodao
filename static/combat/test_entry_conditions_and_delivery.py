"""Retained full original QS and actual normal Skills delivery evidence."""
from pathlib import Path
import hashlib,json,struct,sys,unittest
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(CORE),str(HERE)]
import audit_entry_conditions_and_delivery as audit

class EntryDeliveryAuditTests(unittest.TestCase):
    def test_full325_eight_functions_original_sources_and_no_guessed_defaults(self):
        d=audit.source_audit();self.assertEqual(d['definitions'],325);self.assertEqual(d['function_pointer_slots'],2600)
        self.assertEqual(d['supplemental_definitions'],2);self.assertEqual(d['summary']['original_unsupported_baseline'],79)
        self.assertEqual(d['summary']['roots_with_original_CastSkill'],[13121001]);self.assertEqual(d['summary']['missing_CastSkill_targets'],[])
        self.assertEqual(d['expression_errors'],[])
        self.assertTrue(all(r['no_guessed_condition_defaults']for r in d['roots']))
        for s in d['sources']:self.assertEqual(hashlib.sha256((CORE/s['path']).read_bytes()).hexdigest(),s['sha256'])
    def test_original_tiger_root_condition_partition_and_child_cost_are_not_a_default_branch(self):
        d=audit.source_audit();r=next(r for r in d['roots']if r['entry']==13121001)
        self.assertEqual(r['classification'],'original_conditional_CastSkill_captured_authority_unavailable')
        calls=r['original_CastSkill'];self.assertEqual([c['arguments']for c in calls],[['EventSource','EventSource','13122001','0','1'],['EventSource','EventSource','13120101','0','1']])
        self.assertTrue(all(c['conditions']for c in calls));self.assertIn('native_ground_relative_height',r['unresolved_authority'])
        self.assertIn('authoritative_buff_membership_or_category',r['unresolved_authority'])
        children={x['id']:x for x in r['supplemental_child_resources']};normal=children[13122001];enhanced=children[13120101]
        self.assertEqual((normal['behavior'],normal['words'][24],normal['words'][25],normal['selection']['range']),(131190,4,7,550))
        self.assertEqual((enhanced['behavior'],enhanced['words'][24],enhanced['words'][25],enhanced['selection']['range']),(131210,4,14,800))
        self.assertAlmostEqual(struct.unpack('<f',struct.pack('<I',normal['words'][26]))[0],.26,places=6)
        frames=enhanced['functions']['CostExtraFunc']['frames'];self.assertEqual(frames[0]['operations'][0]['arguments'],['EventSource','Add','LI','-25'])
        self.assertTrue(frames[0]['conditions']);self.assertTrue(all(not x['learned_permission_granted']for x in children.values()))
    def test_saved227_actual_delivery_routes_have_no_positive_visual_without_quoted_leaf(self):
        d=json.loads((HERE/'normal_skill_delivery_audit.json').read_bytes())
        self.assertEqual(d['summary']['references'],227);self.assertEqual(d['summary']['prepared'],10)
        self.assertEqual(d['summary']['unmatched_positive_visual'],[]);self.assertEqual(d['summary']['profile_mutations'],0)
        self.assertEqual(d['sources'],audit.a.stamps())
        self.assertTrue(all(r['typed172']and r['real_Skills']and r['real_Runtime']for r in d['rows']))
        zw=next(r for r in d['rows']if r['career']==0 and r['spell']==18102001 and r['prepare']==18101001)
        self.assertEqual(zw['quoted_leaf_ids'],[18101501]);self.assertGreater(zw['hp_delta'],0)
        feique=next(r for r in d['rows']if r['career']==5 and r['spell']==17104001 and r['prepare']is None)
        self.assertEqual(feique['quoted_leaf_ids'],[17104301]);self.assertGreater(feique['hp_delta'],0)
    def test_actual_supported_driver_and_zero_damage_support_use_real_route_not_injected_child(self):
        ps=audit.a.load_profiles(130);audit.a.fixture.RuntimeTests.setUpClass()
        zw=audit.delivery_case(ps[0],18102001,18101001)
        self.assertEqual(zw['quoted_leaf_ids'],[18101501]);self.assertEqual(zw['positive_visual_unquoted'],[])
        # Stealth AddBuff presentation must not be turned into arbitrary damage.
        stealth=audit.delivery_case(ps[5],17111001)
        self.assertEqual(stealth['positive_visual_ids'],[]);self.assertEqual(stealth['quoted_leaf_ids'],[]);self.assertEqual(stealth['hp_delta'],0)
    def test_longer_real_entry_channel_finishes_last_original_postponed_default(self):
        ps=audit.a.load_profiles(130);audit.a.fixture.RuntimeTests.setUpClass()
        result=audit.delivery_case(ps[3],13108001)
        self.assertIn(13108701,result['quoted_leaf_ids']);self.assertEqual(result['positive_visual_unquoted'],[])
        self.assertGreater(result['hp_delta'],0);self.assertTrue(result['profile_unchanged'])

if __name__=='__main__':unittest.main()
