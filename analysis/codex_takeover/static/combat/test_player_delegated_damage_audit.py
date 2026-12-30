"""Regression of source joins only; no game process or real stores."""
from pathlib import Path
import hashlib,json,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from audit_player_delegated_damage import ROOT,direct,compile_edges


class PlayerDelegationAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit=json.loads((HERE/'player_delegated_damage_audit.json').read_text(encoding='utf-8'))

    def test_all_fourteen_current_careers_and_source_files_exact(self):
        a=self.audit
        self.assertTrue(a['read_only']);self.assertEqual(a['summary']['careers'],14)
        self.assertEqual({r['career'] for r in a['careers']},set(range(14)))
        self.assertEqual(a['summary']['cast_references'],217)
        for s in a['sources']:
            raw=(ROOT/s['path']).read_bytes()
            self.assertEqual((len(raw),hashlib.sha256(raw).hexdigest()),(s['length'],s['sha256']))

    def test_feique_visuals_have_no_damage_and_landing_original_coefficients(self):
        r={n['id']:n for n in self.audit['feique']['rows']}
        for sid in (17104001,17104101,17104201):
            self.assertFalse(direct(r[sid]));self.assertFalse(r[sid]['declared_subskills'])
        f=r[17104301]['fields']
        self.assertEqual(f['m_eLifeDamageType'],6);self.assertEqual(f['m_nLifeDamageValue'],12)
        self.assertAlmostEqual(f['m_fLifeDamageFactor'],.648,places=6)
        self.assertAlmostEqual(f['m_fLifeDamageParam'],3.24,places=6)
        self.assertEqual(r[17104301]['selection']['range'],600)
        ops=r[17104001]['original_functions']['LogicFunc'][0]['operations']
        self.assertEqual([o['operation'] for o in ops],['AddBuff','AddBuff'])
        self.assertEqual([o['arguments'][2] for o in ops],['171041','1065'])

    def test_followups_preserve_original_marker_predicate_and_variant_is_separate(self):
        r={n['id']:n for n in self.audit['feique']['rows']}
        for sid in (17104101,17104201,17104301):
            predicate=r[sid]['original_functions']['NeedsStatusFunc'][0]
            self.assertEqual(predicate['conditions'][0]['operation'],'IsHaveBuff')
            self.assertEqual(predicate['conditions'][0]['arguments'][2],'171041')
            self.assertEqual(predicate['operations'][0]['operation'],'BlockEvent')
        self.assertEqual(r[17104404]['fields']['m_nLifeDamageValue'],42)
        self.assertNotEqual(r[17104404]['fields'],r[17104301]['fields'])

    def test_original_damage_delegation_not_invented_and_current_variants_fail_closed(self):
        a=self.audit
        self.assertEqual(len(a['candidates']),66)
        w=next(r for r in a['candidates'] if r['entry']==17106001)
        self.assertEqual(w['damage_paths'][0]['path'],[17106001,17106501])
        self.assertEqual(w['damage_paths'][0]['edges'][0]['kind'],'original_compiled_CastSkill')
        self.assertNotIn(17104001,a['summary']['candidate_entries'])
        self.assertEqual(a['summary']['current_resolver_rejections'],[
            {'career':3,'entry':13400001,'reason':'variant_children_require_resolved_spell'}])

    def test_exact_visual_dash_is_not_fixed_rush_or_damage_dispatch(self):
        b={r['id']:r for r in self.audit['feique']['original_behavior_summaries']}
        dash=b[171040]['motion'][0]
        self.assertEqual(dash['type'],6);self.assertEqual(dash['dash_fields']['type'],0)
        self.assertEqual(dash['dash_fields']['distance'],80)
        self.assertAlmostEqual(dash['leftTime'],.564706,places=6)
        self.assertEqual(b[171043]['motion'],[])
        no_target=self.audit['feique']['no_target_behavior']
        self.assertFalse(any(e['type'] in (3,5,6) for e in no_target['events']))


if __name__=='__main__':unittest.main()
