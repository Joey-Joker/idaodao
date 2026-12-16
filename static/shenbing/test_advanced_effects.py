from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_advanced import (owned_decorators,matches,decorate_node,decorate_catalog,
    supported,resources,AdvancedRejected,POLICY)
from native_dungeon_damage import Combatant,CombatStats,quote_attack,POLICY as DAMAGE_POLICY
from shenbing_state import default_progress

def node(sid=250060001):
    return dict(id=sid,fields=dict(m_eLifeDamageType=1,m_nLifeDamageValue=100,
        m_fLifeDamageFactor=2,m_fLifeDamageParam=3,m_fGongLiDamageFactor=0),
        selection=dict(distanceMin=0,distanceMax=500,range=0),declared_subskills=[],functions={},has_logic=False)

class AdvancedEffectsTests(unittest.TestCase):
    def test_current_rank_and_other_sources_union(self):
        progress=default_progress();progress['rows'][16]=dict(level=4,zhiliao={},zhuhun=0)
        self.assertEqual(set(owned_decorators(progress,base=(9001,))),{9001,251021137,251021141,251021145})
        progress['rows'][16]['level']=8
        self.assertEqual(set(owned_decorators(progress)),{251021138,251021142,251021146})
    def test_exact_original_multiplier_executes_in_damage_quote_not_cosmetic_cache(self):
        original=node();before=copy.deepcopy(original)
        decorated=decorate_node(original,[251021137],skill_group=2500600)
        caster=Combatant(0x1000000000001,'player',1000,1000,stats=CombatStats(external_attack=(100,100)),learned_skills=(250060001,))
        target=Combatant(0x2000000000001,'npc',10000,10000,position=(100,0,0,0))
        # .999 might miss in the original offline probability rule; force only
        # the hit draw to0, then no block/critical draws.
        def sure_damage(n):
            draws=iter((0.,.999,.999))
            return quote_attack(250060001,caster,target,policy=DAMAGE_POLICY,
                catalog_data=dict(nodes={'250060001':n}),rng=lambda:next(draws))['damage']
        self.assertEqual(sure_damage(original),300)
        self.assertEqual(sure_damage(decorated),330)
        self.assertEqual(original,before)
        self.assertAlmostEqual(decorated['fields']['m_fLifeDamageParam'],3.3,places=5)
    def test_wrong_group_does_not_receive_global_damage_bonus(self):
        source=node();result=decorate_node(source,[251021140],skill_group=99999)
        self.assertEqual(result['fields'],source['fields'])
        self.assertEqual(result['_shenbing_decorated']['applied'],[])
    def test_category_scope_uses_actual_category_vector_not_group_strings(self):
        row=resources()['251023017']
        self.assertEqual(row['level_group_ids'],['37'])
        self.assertEqual(row['skill_categories'],[])
        self.assertFalse(matches(row,2101001,[37]))
        changed=dict(row,skill_categories=[37]);self.assertTrue(matches(changed,2101001,[37]))
    def test_unknown_matched_precast_and_reapplication_fail_closed(self):
        self.assertTrue(supported([251021137]));self.assertFalse(supported([251021137,251021141]))
        with self.assertRaisesRegex(AdvancedRejected,'unimplemented_decorator'):
            decorate_node(node(),[251021111],skill_group=2101001)
        decorated=decorate_node(node(),[251021137],skill_group=2500600)
        with self.assertRaisesRegex(AdvancedRejected,'fresh_damage_node'):
            decorate_node(decorated,[251021137],skill_group=2500600)
    def test_catalog_requires_every_original_skill_group_and_preserves_input(self):
        data=dict(nodes={'250060001':node()});before=copy.deepcopy(data)
        with self.assertRaisesRegex(AdvancedRejected,'metadata_missing'):
            decorate_catalog(data,[251021137],metadata={})
        decorated=decorate_catalog(data,[251021137],metadata={'250060001':dict(group_id=2500600,categories=[])})
        self.assertEqual(data,before);self.assertNotEqual(decorated['nodes']['250060001']['fields'],data['nodes']['250060001']['fields'])

if __name__=='__main__':unittest.main()
