"""Actual original tables, source separation and fresh-profile composition."""
import copy,sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from career_profiles import load_profiles
from native_growth_profile import compose_profile,derived,lingshi_power
from additional_attributes import level_primary_source
from native_lingshi_catalog import forge_plan

class GrowthTests(unittest.TestCase):
    def state(self,cultivation=None):return SimpleNamespace(cultivation=cultivation or {},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},equipped=[])
    def test_original_level110_primary_and_secondary_once(self):
        base=load_profiles(110)[5];before=copy.deepcopy(base);source=level_primary_source(5,110)
        profile=compose_profile(base,self.state())
        self.assertEqual(profile['primary'],[990]*5+[0]);self.assertEqual(base,before)
        d=derived(base,[990]*5+[0])
        self.assertEqual(profile['fight'][0],int(base['fight'][0]+21262+d[0]))
        again=compose_profile(base,self.state());self.assertEqual(again,profile)
        with self.assertRaises(ValueError):compose_profile(profile,self.state())
    def test_actual_meridian_node_changes_shenfa_and_preserves_base(self):
        base=load_profiles(130)[5];plain=compose_profile(base,self.state())
        state=self.state({'jingmai':{'nodes':[{'channel':1,'position':0,'level':1},{'channel':1,'position':5,'level':1}]}})
        grown=compose_profile(base,state)
        self.assertEqual(grown['primary'][3]-plain['primary'][3],6)
        self.assertGreater(grown['fight'][91],0)
    def test_original_forge_attributes_compute_real_item_score(self):
        base=load_profiles(130)[5]
        role={'actor_id':1,'level':130,'lingshi_seed':b'fixture','lingshi_power_for_skills':lambda ids:lingshi_power(base,ids)}
        plan=forge_plan(role,111,b'fixture')
        equipment=[g for g in plan['grants'] if 'lingshi' in g]
        self.assertEqual(len(equipment),1);self.assertGreater(equipment[0]['lingshi']['lingli'],0)
    def test_heart_skill_decorator_merges_base_sources_without_learning_or_stat_grants(self):
        from native_longzhu import normalize
        from deco_protocol import build_deco_sync,decode_deco_sync
        base=load_profiles(130)[1];base['deco_ids']=[123456]
        plain=compose_profile(base,self.state())
        heart=normalize({},1);heart['slots'][5]['teji_id']=21601
        grown=compose_profile(base,self.state({'longzhu':heart}))
        self.assertEqual(grown['deco_ids'],[123456,16200357])
        self.assertEqual(grown['fight'],plain['fight'])
        self.assertNotIn(16200357,grown['skills'])
        self.assertEqual(decode_deco_sync(build_deco_sync(0x10000034fa033,grown['deco_ids']))[1],(123456,16200357))
    def test_knack_decorators_merge_with_heart_and_base_without_stat_or_learning_changes(self):
        from native_longzhu import normalize
        from knack_state import new_page,active_deco_ids
        from native_knack_effects import expand_groups
        base=load_profiles(130)[1];base['deco_ids']=[123456]
        heart=normalize({},1);heart['slots'][5]['teji_id']=21601
        old=compose_profile(base,self.state({'longzhu':heart}))
        knack={'active':0,'pages':[new_page(1,'话本配置',1)]}
        new=compose_profile(base,self.state({'longzhu':heart,'knack':knack}))
        self.assertEqual(set(new['deco_ids']),set(old['deco_ids'])|set(expand_groups(active_deco_ids(knack,1,130))))
        self.assertEqual(new['skills'],old['skills']);self.assertEqual(new['fight'],old['fight'])

if __name__=='__main__':unittest.main()
