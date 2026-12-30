"""检验直接段解析及带逻辑段的完整资料和隔离目录。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import copy,pickle,sys,unittest

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import native_career_phase_sources as sources
from career_profiles import load_profiles

ROOTS={0:18108001,1:16108001,2:15308001,3:13118001,4:14119001,5:17100001,
       6:11001001,7:12112001,8:19107001,9:20003001,10:11112000,11:11141018,
       12:11150001,13:11160001}


class ResolutionProfileBytesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(130)

    def controller(self,career=0,skill=None):
        profile=copy.deepcopy(self.profiles[career])
        skill=ROOTS[career] if skill is None else skill
        row=copy.deepcopy(next(row for row in profile['resources']['rows']if row['id']==skill))
        return SimpleNamespace(profile=profile),row

    def test_fourteen_real_profiles_match_independent_catalog_without_changing_sources(self):
        for career in range(14):
            with self.subTest(career=career):
                controller,row=self.controller(career)
                before=pickle.dumps((controller.profile,row),protocol=5)
                _,leaves,notes=sources.catalog(controller,row)
                self.assertEqual(sources.resolution(controller,row),(leaves,notes))
                self.assertEqual(pickle.dumps((controller.profile,row),protocol=5),before)

    def test_direct_taibai_stage_reads_issued_row_without_loading_catalog(self):
        controller,row=self.controller(1,16107001)
        no_damage=copy.deepcopy(row)
        no_damage['words'][24:29]=[0]*5
        no_damage['subSkills']={'values':[16107101]}
        expected=[sources.catalog(controller,stage)[1:] for stage in (row,no_damage)]
        self.assertEqual(expected,[((16107001,),()),((),('no_resolved_damage_coefficients:16107001',))])
        with patch.object(sources,'profile_key',side_effect=AssertionError('direct stage requested the whole profile')),\
             patch.object(sources,'_profile_catalog',side_effect=AssertionError('direct stage requested the whole catalog')):
            self.assertEqual([sources.resolution(controller,stage) for stage in (row,no_damage)],expected)

    def test_each_logic_call_serializes_full_profile_once_and_miss_uses_that_exact_bytes(self):
        controller,row=self.controller(5,17106001)
        original=pickle.dumps;expected=original(controller.profile,protocol=5);captured=[]
        def serialize(value,*args,**kwargs):
            raw=original(value,*args,**kwargs)
            if value is controller.profile:captured.append(raw)
            return raw
        with patch.object(sources.pickle,'dumps',side_effect=serialize),\
             patch.object(sources,'_profile_catalog',wraps=sources._profile_catalog)as build:
            first=sources.resolution(controller,row)
            self.assertEqual(first,((17106501,),()))
            self.assertEqual(captured,[expected])
            self.assertIs(build.call_args.args[0],captured[0])
            self.assertEqual(sources.resolution(controller,row),first)
            self.assertEqual(len(captured),2);self.assertEqual(build.call_count,1)
            row['words'][25]+=1
            sources.resolution(controller,row)
            self.assertEqual(len(captured),3);self.assertEqual(build.call_count,2)
            self.assertIs(build.call_args.args[0],captured[-1])

    def test_inplace_profile_and_row_mutations_refresh_complete_keys(self):
        controller,row=self.controller(5,17106001);sources.resolution(controller,row)
        def check(mutate):
            previous=controller._career_damage_resolution_cache
            mutate();_,leaves,notes=sources.catalog(controller,row)
            self.assertEqual(sources.resolution(controller,row),(leaves,notes))
            current=controller._career_damage_resolution_cache
            self.assertNotEqual(current[0],previous[0]);self.assertIsNot(current[1],previous[1])
            self.assertEqual(current[0],pickle.dumps(controller.profile,protocol=5))
        original=next(r for r in controller.profile['resources']['rows']if r['id']==row['id'])
        check(lambda:original['words'].__setitem__(25,original['words'][25]+13))
        check(lambda:controller.profile['fight'].__setitem__(7,controller.profile['fight'][7]+7))
        controller.profile['_bytes_contract_nested']={'owned':[1]}
        sources.resolution(controller,row)
        check(lambda:controller.profile['_bytes_contract_nested']['owned'].append(2))

    def test_overlay_mutation_cannot_leak_into_cached_bytes_or_public_catalog(self):
        controller,row=self.controller(5,17106001);expected,leaves,notes=sources.catalog(controller,row)
        original=sources._overlay;seen=[]
        def overlay(data,node):
            self.assertEqual(data['nodes'][str(row['id'])],expected['nodes'][str(row['id'])])
            result=original(data,node);seen.append(data)
            data['nodes'][str(row['id'])]['fields']['m_nLifeDamageValue']=987654321
            return result
        with patch.object(sources,'_overlay',side_effect=overlay):
            self.assertEqual(sources.resolution(controller,row),(leaves,notes))
            del controller._career_damage_resolution_cache
            self.assertEqual(sources.resolution(controller,row),(leaves,notes))
        self.assertIsNot(seen[0],seen[1]);self.assertEqual(sources.catalog(controller,row)[0],expected)


if __name__=='__main__':unittest.main()
