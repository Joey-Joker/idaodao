"""Read-only skill resolution reuse, mutable inputs and fresh source authority."""
from pathlib import Path
import copy,pickle,sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_career_phase_sources as sources

class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.controller=SimpleNamespace(profile={'id':7,'skills':[17100001],'resources':{'rows':[]}})
        words=[0]*29;words[24]=1;words[25]=10
        self.row=dict(id=17100001,words=words,logicFunction='0x0')
        self.data={'nodes':{}}
        self.catalog=patch.object(sources,'_profile_catalog',side_effect=lambda p:pickle.dumps(self.data,protocol=5)).start()
        patch.object(sources,'catalog_from_profile',side_effect=lambda p:copy.deepcopy(self.data)).start()
        self.sister=patch('native_career_sister_combat.source_catalog',return_value=None).start()
        self.guard=patch('native_xueyi_guard_channel.source_catalog',return_value=None).start()
        self.addCleanup(patch.stopall)
    def test_reuses_only_readonly_result_and_public_catalog_stays_detached(self):
        first=sources.resolution(self.controller,self.row)
        self.assertEqual(first,((17100001,),()))
        self.assertEqual(sources.resolution(self.controller,self.row),first)
        self.assertEqual(self.catalog.call_count,1)
        public,_,_=sources.catalog(self.controller,self.row)
        public['nodes'][str(self.row['id'])]['fields']['m_nLifeDamageValue']=0
        self.assertEqual(sources.resolution(self.controller,self.row),first)
        fresh,_,_=sources.catalog(self.controller,self.row)
        self.assertEqual(fresh['nodes'][str(self.row['id'])]['fields']['m_nLifeDamageValue'],10)
        self.assertEqual(self.sister.call_count,5);self.assertEqual(self.guard.call_count,5)
    def test_row_and_inplace_profile_changes_invalidate(self):
        self.assertTrue(sources.can_damage(self.controller,self.row))
        self.row['words'][25]=0
        self.assertFalse(sources.can_damage(self.controller,self.row));self.assertEqual(self.catalog.call_count,2)
        self.controller.profile['resources']['rows'].append({'id':123,'words':[1]})
        self.assertFalse(sources.can_damage(self.controller,self.row));self.assertEqual(self.catalog.call_count,3)
    def test_scoped_profile_key_is_reused_and_revision_invalidates(self):
        self.controller._row_profile_revision=0
        self.controller._row_projection_scopes=[[0,None]]
        original=pickle.dumps
        with patch.object(sources.pickle,'dumps',wraps=original) as dumps:
            first=sources.resolution(self.controller,self.row)
            sources.resolution(self.controller,self.row)
            profile_dumps=[call for call in dumps.call_args_list if call.args[0] is self.controller.profile]
            self.assertEqual(len(profile_dumps),1)
            self.controller._row_profile_revision+=1
            sources.resolution(self.controller,self.row)
            profile_dumps=[call for call in dumps.call_args_list if call.args[0] is self.controller.profile]
            self.assertEqual(len(profile_dumps),2)
        self.assertEqual(first,((17100001,),()))
    def test_revoked_special_source_is_checked_even_with_ordinary_cache(self):
        sources.resolution(self.controller,self.row)
        self.sister.side_effect=ValueError('revoked sister owner')
        with self.assertRaisesRegex(ValueError,'revoked sister'):sources.resolution(self.controller,self.row)
        self.sister.side_effect=None;self.guard.side_effect=ValueError('revoked guard owner')
        with self.assertRaisesRegex(ValueError,'revoked guard'):sources.resolution(self.controller,self.row)
    def test_invalid_support_scope_checked_before_cache(self):
        self.controller.profile.update(id=12,skills=[11151101],_description_semantics_enabled=True)
        self.row.update(id=11151101,_career_current_support_root=11151101)
        self.assertFalse(sources.can_damage(self.controller,self.row))
        self.controller.profile['skills'].clear()
        with self.assertRaisesRegex(ValueError,'outside exact current support'):sources.can_damage(self.controller,self.row)
    def test_cache_bounded_and_controller_local(self):
        for value in range(140):
            self.row['words'][25]=value;sources.resolution(self.controller,self.row)
        self.assertEqual(len(self.controller._career_damage_resolution_cache[1]),128)
        other=SimpleNamespace(profile=copy.deepcopy(self.controller.profile))
        sources.resolution(other,self.row);self.assertEqual(self.catalog.call_count,141)

if __name__=='__main__':unittest.main()
