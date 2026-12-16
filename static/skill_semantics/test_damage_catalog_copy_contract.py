"""目录复制优化保持各门派数据、可变对象隔离和角色变更失效。"""
from pathlib import Path
import copy,pickle,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import native_dungeon_damage as damage
from career_profiles import load_profiles


def original_build(profile):
    data=copy.deepcopy(damage.original_catalog())
    from native_shenbing_entry import damage_row_overlay
    for row in profile.get('resources',{}).get('rows',[]):
        node=damage._raw_node(damage_row_overlay(profile,row))
        if node is None:continue
        prior=data['nodes'].get(str(row['id']),{})
        if node['has_logic']:node['functions']=copy.deepcopy(prior.get('functions',{}))
        data['nodes'][str(row['id'])]=node
    return data


class CatalogCopyContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(130)

    def test_all_fourteen_profiles_match_original_catalog_and_contain_only_data(self):
        def plain(value):
            if type(value)in(type(None),bool,int,float,str,bytes):return
            self.assertIn(type(value),(dict,list,tuple))
            if type(value)is dict:
                for key,item in value.items():plain(key);plain(item)
            else:
                for item in value:plain(item)
        for career,profile in self.profiles.items():
            with self.subTest(career=career):
                result=damage.catalog_from_profile(profile)
                self.assertEqual(result,original_build(profile));plain(result)

    def test_nested_mutations_do_not_leak_to_another_caster_or_cache(self):
        profile=self.profiles[0];expected=damage.catalog_from_profile(profile)
        changed=damage.catalog_from_profile(profile)
        node=changed['nodes']['18105001'];node['selection']['distanceMax']=1
        node['fields']['m_fLifeDamageFactor']=98765
        node['functions']['caller_marker']={'values':[9]}
        changed['nodes'].pop('18101001')
        self.assertEqual(damage.catalog_from_profile(profile),expected)

    def test_single_nodes_equal_full_catalog_for_every_career_and_detach(self):
        for career,profile in self.profiles.items():
            nodes=damage.catalog_from_profile(profile)['nodes']
            for key,expected in nodes.items():
                with self.subTest(career=career,spell=key):
                    node=damage.node_from_profile(profile,int(key))
                    self.assertEqual(node,expected)
                    node['functions']['caller_only']=True
                    self.assertNotIn('caller_only',damage.node_from_profile(profile,int(key))['functions'])

    def test_single_node_respects_row_updates_duplicates_and_missing_skills(self):
        profile=copy.deepcopy(self.profiles[0])
        skill=18105001
        rows=profile['resources']['rows']
        source=next(row for row in rows if row['id']==skill)
        rows.extend((dict(id=skill,words=[]),copy.deepcopy(source)))
        rows[-1]['words'][25]+=13
        expected=damage.catalog_from_profile(profile)['nodes'][str(skill)]
        self.assertEqual(damage.node_from_profile(profile,skill),expected)
        source['words'][25]+=29
        rows.pop()
        self.assertEqual(damage.node_from_profile(profile,skill),
                         damage.catalog_from_profile(profile)['nodes'][str(skill)])
        with self.assertRaises(KeyError):
            damage.node_from_profile(profile,-42)

    def test_inplace_original_row_and_profile_overlay_changes_are_not_stale(self):
        profile=copy.deepcopy(self.profiles[0]);first=damage.catalog_from_profile(profile)
        row=next(row for row in profile['resources']['rows']if row['id']==18105001)
        row['words'][25]+=13
        changed=damage.catalog_from_profile(profile)
        self.assertEqual(changed['nodes']['18105001']['fields']['m_nLifeDamageValue'],
            first['nodes']['18105001']['fields']['m_nLifeDamageValue']+13)
        from native_shenbing_entry import damage_row_overlay
        def overlay(current,source):
            result=copy.deepcopy(damage_row_overlay(current,source))
            if source['id']==18105001:result['words'][25]+=current['_latency_overlay_contract']
            return result
        profile['_latency_overlay_contract']=7
        with patch('native_shenbing_entry.damage_row_overlay',side_effect=overlay):
            first_overlay=damage.catalog_from_profile(profile)
            self.assertEqual(damage.node_from_profile(profile,18105001),first_overlay['nodes']['18105001'])
            profile['_latency_overlay_contract']=19
            second_overlay=damage.catalog_from_profile(profile)
            self.assertEqual(damage.node_from_profile(profile,18105001),second_overlay['nodes']['18105001'])
        self.assertEqual(second_overlay['nodes']['18105001']['fields']['m_nLifeDamageValue'],
            first_overlay['nodes']['18105001']['fields']['m_nLifeDamageValue']+12)

    def test_catalog_copy_does_not_change_input_or_original_source(self):
        profile=copy.deepcopy(self.profiles[0]);before=pickle.dumps(profile,protocol=5)
        original=copy.deepcopy(damage.original_catalog())
        for _ in range(3):damage.catalog_from_profile(profile)
        self.assertEqual(pickle.dumps(profile,protocol=5),before)
        self.assertEqual(damage.original_catalog(),original)


if __name__=='__main__':unittest.main()
