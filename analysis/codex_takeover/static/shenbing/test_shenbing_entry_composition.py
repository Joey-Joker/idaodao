from pathlib import Path
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_entry import profile_decorators,owned_ids,row_overlay,attach_active
from native_shenbing_advanced import entry_categories
from shenbing_state import default_progress

ROOT=Path(__file__).resolve().parents[2]

def progress(sid=10,level=32):
    p=default_progress();p['rows'][sid]=dict(level=level,zhiliao={},zhuhun=int(level>16));return p

def original():
    return next(r for r in json.loads((ROOT/'static/learning/common_conditions.json').read_bytes())['rows']if r['id']==2101001)

class EntryCompositionTests(unittest.TestCase):
    def test_union_preserves_all_external_sources_and_current_rank_only(self):
        base=dict(id=0,deco_ids=[999,251023017],skills=[2101001])
        before=copy.deepcopy(base)
        p=profile_decorators(base,progress(11,32))
        self.assertEqual(base,before)
        self.assertEqual(p['deco_ids'],[999,251023017,251023018])
        self.assertEqual(owned_ids(p),(251023018,))
        #017 in base belongs to an independent declared source;don't erase it.
        again=profile_decorators(p,progress(11,28))
        self.assertEqual(again['deco_ids'],[999,251023017])
        self.assertEqual(owned_ids(again),(251023017,))

    def test_no_silent_discard_after_untracked_external_union_change(self):
        p=profile_decorators(dict(deco_ids=[999]),progress())
        p['deco_ids'].append(998)
        with self.assertRaisesRegex(ValueError,'union changed'):profile_decorators(p,progress())
        with self.assertRaisesRegex(ValueError,'identity changed'):row_overlay(p,original())

    def test_full_flying_knife_set_excludes_penetration_from_scalar_path(self):
        p=profile_decorators(dict(deco_ids=[999]),progress())
        source=original();before=copy.deepcopy(source);row=row_overlay(p,source)
        self.assertEqual(source,before)
        self.assertIn(251021110,p['deco_ids'])
        self.assertNotIn(251021110,row['_shenbing_entry_overlay']['owned'])
        self.assertTrue({22,25}<=set(entry_categories(row)))
        self.assertEqual(row['raw_hex'],source['raw_hex'])
        self.assertEqual(row_overlay(p,row),row)
        fresh=profile_decorators(dict(deco_ids=[]),progress(10,16))
        with self.assertRaisesRegex(ValueError,'selection change'):row_overlay(fresh,row)

    def test_buffed_skill_coefficient_runs_once_over_current_derived_row(self):
        p=profile_decorators(dict(deco_ids=[]),progress(16,16))
        row=original();row['group_at8']=2500600
        row['words'][25]=100
        out=row_overlay(p,row)
        self.assertEqual(out['words'][25],140)
        self.assertEqual(row_overlay(p,out)['words'][25],140)
        self.assertEqual(row['words'][25],100)

    def test_unknown_god_decorator_rejected(self):
        from unittest.mock import patch
        with patch('native_shenbing_entry.owned_decorators',return_value=(999,)):
            with self.assertRaisesRegex(ValueError,'Unreviewed'):profile_decorators(dict(deco_ids=[]),progress())

    def test_active_attachment_does_not_add_child_cast_permissions(self):
        from types import SimpleNamespace
        from native_shenbing_active import project,material
        root=202664011
        profile=project(dict(id=0,skills=[root],_shenbing_skills=[root],resources={'rows':[]}),progress(13,32))
        e=SimpleNamespace(profile=profile,rows={},data={'entries':{2101001:dict(career=0)}})
        self.assertEqual(attach_active(e),frozenset({root}))
        self.assertIn(root,e.data['entries'])
        self.assertIn(202664036,e.rows)
        self.assertNotIn(202664036,e.data['entries'])
        self.assertEqual(profile['skills'],[root])

if __name__=='__main__':unittest.main()
