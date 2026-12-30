"""Pure original sources plus typed normal Skills/Runtime and temporary Store."""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from career_profiles import load_profiles
from native_career_enhancements import resources,source_check,selected_plan,enhance_profile,enhance_entry_leaf,combo_plan,combo_window,buff_material
from native_knack_effects import expand_groups
from knack_state import active_deco_ids
from native_knack_catalog import KnackCatalog

class EnhancementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(130)
    def selected(self,career,gid):
        p=copy.deepcopy(self.profiles[career]);meta=resources()['knack']['server_meta'][str(gid)]
        option=meta['knack_option_id'];catalog=KnackCatalog();ids=[0]*6
        slot=next(i for i in range(6)if option in[x['iKnackID']for x in catalog.options(career,i)])
        ids[slot]=option
        progress=dict(active=0,pages=[dict(name='fixture selected only',is_default=0,knack_ids=ids)])
        p['_knack_deco_groups']=active_deco_ids(progress,career,p['level'])
        p['deco_ids']=expand_groups(p['_knack_deco_groups']);return p
    def row(self,p,s):return next(r for r in p['resources']['rows']if r['id']==s)
    def test_original_hashes_and_full_conditions(self):
        self.assertTrue(source_check());d=resources();self.assertEqual(len(d['definitions']),325)
        self.assertEqual(len(d['knack']['groups']),252);self.assertEqual(len(d['knack']['definitions']),369)
        self.assertTrue(all(len(r['functions'])==8 for r in d['definitions'].values()))
    def test_selected_only_not_all_knacks_or_passives(self):
        p=self.profiles[8];q=enhance_profile(p)
        self.assertEqual(q['resources'],p['resources']);self.assertEqual(q['skills'],p['skills'])
        selected=self.selected(8,19107300);q=enhance_profile(selected)
        self.assertEqual(q['skills'],selected['skills']);self.assertEqual(q.get('script_casts'),selected.get('script_casts'))
        self.assertEqual(q['fight'],p['fight']);self.assertEqual(q['deco_ids'],[19107300,19107301])
    def test_original_multiplier_and_raw_preserved_idempotent(self):
        p=self.selected(8,19107300);before=copy.deepcopy(p);q=enhance_profile(p)
        a,b=self.row(p,19104001),self.row(q,19104001)
        f=lambda w:struct.unpack('<f',struct.pack('<I',w))[0]
        self.assertAlmostEqual(f(b['words'][26]),f(a['words'][26])*1.25,places=6)
        self.assertEqual(b.get('raw_hex'),a.get('raw_hex'));self.assertEqual(p,before)
        self.assertEqual(enhance_profile(q),q)
    def test_page_switch_restores_original_before_recompute(self):
        p=self.selected(8,19107300);q=enhance_profile(p)
        q['_knack_deco_groups']=[];q['deco_ids']=[];restored=enhance_profile(q)
        self.assertEqual(self.row(restored,19104001),self.row(p,19104001))
    def test_uncommitted_unknown_or_other_career_group_refused(self):
        p=self.selected(8,19107300);p['deco_ids']=[]
        with self.assertRaisesRegex(ValueError,'committed'):enhance_profile(p)
        p=self.selected(8,19107300);p['id']=4
        with self.assertRaisesRegex(ValueError,'another career'):enhance_profile(p)
        p=self.profiles[8]|{'_knack_deco_groups':[123]}
        with self.assertRaisesRegex(ValueError,'Unknown'):enhance_profile(p)
    def test_exact_original_range_and_changed_motion_boundary(self):
        p=self.selected(5,19001300);q=enhance_profile(p)
        self.assertEqual(self.row(q,17105001)['selection']['range'],550)
        plan=selected_plan(p,17105001)
        self.assertEqual(plan['behavior_overrides'][0]['strike_type_symbol'],'ST_TYPE_1')
        self.assertTrue(plan['unsupported_fields']);self.assertEqual(self.row(q,17105001)['behaviorID'],171051)
    def test_cast_length_from_original_numeric_operand(self):
        p=self.selected(0,18112100);q=enhance_profile(p)
        f=lambda w:struct.unpack('<f',struct.pack('<I',w))[0]
        self.assertAlmostEqual(f(self.row(q,18112201)['words'][23]),max(0,f(self.row(p,18112201)['words'][23])-300))
    def test_group_numbering_stronger_than_vector_not_reordered_silently(self):
        a=combo_plan(self.profiles[0],18103001)
        self.assertEqual(a['original_SN_order'],[18103101,18103201,18103301,18103401,18103501])
        a=combo_plan(self.profiles[1],16400000)
        self.assertEqual(a['original_SN_order'][4],16400015);self.assertEqual(a['original_SN_order'],a['original_vector'])
        self.assertFalse(a['official_dispatch_or_parameter_units_proved'])
    def test_bad_sequence_or_foreign_group_is_explicit_gap(self):
        d=resources()['numbered_combos']
        self.assertIn('child_not_same_original_COMBO_group',d['11012000']['problems'])
        self.assertEqual(d['11160901']['original_SN_order'],[])
        self.assertIn('original_sequence_numbers_not_unique_contiguous_1_to_N',d['11160901']['problems'])
    def test_large_terminal_parameter_is_bounded_not_animation(self):
        p=self.profiles[0];a=combo_window(p,18103501)
        self.assertGreater(a['original_parameter'],1e7);self.assertEqual(a['milliseconds'],2000)
        self.assertTrue(a['used_default']);self.assertFalse(a['animation_duration']);self.assertFalse(a['original_unit_proved'])
        a=combo_window(p,18103101);self.assertEqual(a['milliseconds'],1170)
    def test_unknown_buff_group_or_duration_not_invented(self):
        a=buff_material(121160);self.assertEqual(121160,a['definition']['id']);self.assertIsNone(a['lifetime_seconds'])
        self.assertTrue(a['original_addbuff_calls']);self.assertFalse(a['lifetime_unit_proved'])
        self.assertIsNone(buff_material(2147483647)['definition'])
        a=buff_material(171012);self.assertEqual(a['definition']['group'],171011)
    def test_no_original_root_scalar_means_leaf_unchanged(self):
        p=enhance_profile(self.selected(0,18112100));r=self.row(p,18103101)
        self.assertEqual(enhance_entry_leaf(p,18103001,r),r)
    def test_offline_leaf_inheritance_and_direct_row_dedup_fixture(self):
        # Synthetic projection-only modifier: no production original group is
        # changed or falsely reported as a real root-only multiplier source.
        p=copy.deepcopy(self.profiles[0]);entry=18103001;child=18103101
        p['_knack_deco_groups']=[999];p['_career_enhancement']=dict(plans=[])
        row=self.row(p,child);op=dict(row_id=123,field=5,operation='multiply',value=2.)
        f=lambda w:struct.unpack('<f',struct.pack('<I',w))[0]
        with patch('native_career_enhancements.selected_plan',return_value={'scalar_operations':[op]}):
            out=enhance_entry_leaf(p,entry,row)
            self.assertAlmostEqual(f(out['words'][26]),2*f(row['words'][26]),places=6)
            self.assertEqual(enhance_entry_leaf(p,entry,out),out)
            p['_career_enhancement']['plans']=[dict(skill_id=child,scalar_operations=[op])]
            self.assertEqual(enhance_entry_leaf(p,entry,row),row)
            with self.assertRaisesRegex(ValueError,'closure'):enhance_entry_leaf(p,entry,self.row(p,18101101))

class NormalTypedRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import audit_normal_skill_routes as route
        cls.route=route;route.fixture.RuntimeTests.setUpClass()
    def test_selected_scalar_reaches_real_typed_normal_route_and_deduplicates(self):
        p=EnhancementTests.profiles[8]if hasattr(EnhancementTests,'profiles')else load_profiles(130)[8]
        original=copy.deepcopy(p);p=copy.deepcopy(p)
        p['_knack_deco_groups']=[19107300];p['deco_ids']=expand_groups([19107300]);q=enhance_profile(p)
        base=self.route.scenario(p,19104001);boost=self.route.scenario(q,19104001)
        self.assertEqual(base['classification'],'accepted_damage_committed')
        self.assertEqual(boost['classification'],'accepted_damage_committed');self.assertGreater(boost['damage'],base['damage'])
        case=self.route.RouteCase(q)
        try:
            case.route(19104001,7);hp=tuple(case.r.boss['hp']);mp=case.store.state.powers[1]
            case.route(19104001,7)
            self.assertEqual(tuple(case.r.boss['hp']),hp);self.assertEqual(case.store.state.powers[1],mp)
            self.assertEqual(sum(e=='dungeon_player_hit'for e,v in case.events),1)
        finally:case.close()
        self.assertEqual(original,load_profiles(130)[8])

if __name__=='__main__':unittest.main()
