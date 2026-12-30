"""Source-join regressions,no live game or production gameplay mutations."""
from pathlib import Path
import hashlib,json,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from audit_unsupported_root_sources import build,CORE,FOCUS


class UnsupportedRootSourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.audit,cls.requests=build()

    def test_all66_are_retained_normal_rejections_not_damage_quotes_or_xp(self):
        a=self.audit;self.assertEqual(a['summary']['nonxp_unsupported'],66)
        self.assertEqual(a['sources'][0]['path'],'static/combat/entry_roots_normal_baseline.json')
        self.assertEqual(a['summary']['classes'],dict(needs_complete_original_qs_capture=62,complete_gates_unknown_execution_topology=4))
        self.assertEqual(a['summary']['proven_normal_entry_dispatches'],0)
        self.assertTrue(all(r['actual_normal_route']=='unsupported_career_branch'for r in a['rows']))
        self.assertTrue(all(r['entry']not in a['excluded_original_xp_ids']for r in a['rows']))
        self.assertTrue(all(not r['dispatcher_restored']and not r['original_default_child_proved']for r in a['rows']))
        for s in a['sources']:self.assertEqual(hashlib.sha256((CORE/s['path']).read_bytes()).hexdigest(),s['sha256'])

    def test_complete_wudu_baohun_gates_are_actual_null_not_uncaptured_assumptions(self):
        r=next(r for r in self.audit['rows']if r['entry']==17101001)
        self.assertEqual(r['classification'],'complete_gates_unknown_execution_topology')
        self.assertEqual(r['uncaptured_qs_ids'],[])
        self.assertEqual(set(r['complete_qs_sources']),{'17101001','17101101','17101201'})
        self.assertTrue(all(f['pointer']=='0x0'for q in r['complete_qs_sources'].values()for f in q['functions'].values()))
        self.assertEqual(r['original_executable_edges'],[])

    def test_phoenix_preserves_original_height_and_specific_target_buff_predicates(self):
        r=next(r for r in self.audit['rows']if r['entry']==17102001)
        q=r['complete_qs_sources'];self.assertEqual(r['uncaptured_qs_ids'],[])
        frame=q['17102001']['functions']['NeedsStatusFunc']['frames'][0]
        self.assertEqual(frame['conditions'],[dict(operation='CompareHeight',arguments=['EventSource','>','300'])])
        self.assertEqual(frame['operations'],[dict(operation='BlockEvent',arguments=['All'])])
        self.assertEqual(q['17102101']['functions']['NeedsStatusFunc']['pointer'],'0x0')
        for sid in (17102201,17102301,17102401,17102501,17102601):
            gate=q[str(sid)]['functions']['NeedsStatusFunc']['frames'][0]
            self.assertEqual(gate['conditions'][0]['operation'],'IsHaveBuff')
            self.assertEqual(gate['conditions'][0]['arguments'][:3],['EventTarget','ID','161140'])
            self.assertEqual(gate['operations'][0],dict(operation='BlockEvent',arguments=['All']))
        self.assertEqual(r['original_execution_topology'],'unknown')

    def test_gaibang_zhenwu_focus_get_exact_missing15_ids_not_first_child_policy(self):
        self.assertEqual(set(r['entry']for r in self.audit['focus']),set(FOCUS))
        self.assertEqual(self.requests['next_focus_missing_qs_ids'],[
            13101001,13101101,13101201,13101301,13101901,13102101,13102201,13102301,13102501,
            18103001,18103101,18103201,18103301,18103401,18103501])
        for sid in (13101001,13102101,18103001):
            r=next(r for r in self.audit['focus']if r['entry']==sid)
            self.assertEqual(r['complete_qs_sources'],{});self.assertTrue(r['uncaptured_qs_ids'])
            self.assertFalse(r['original_default_child_proved'])

    def test_perk_learning_and_conditional_buff_edges_are_not_standard_root_dispatch(self):
        a=self.audit
        self.assertTrue(all(r['original_entry_reference']['native_passive_byte']==0 for r in a['rows']))
        self.assertFalse(any(r['classification']=='confirmed_passive_ui'for r in a['rows']))
        self.assertTrue(all(not r['proves_official_default_dispatch']for r in a['existing_association_evidence']))
        self.assertEqual({r['buff_id']for r in a['related_original_conditional_buff_edges']},{171011,171016})
        self.assertTrue(all(r['condition_and_actions']['conditions']for r in a['related_original_conditional_buff_edges']))
        self.assertFalse(any(r['original_executable_edges']for r in a['rows']))


if __name__=='__main__':unittest.main()
