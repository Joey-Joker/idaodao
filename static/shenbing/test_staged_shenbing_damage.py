"""The actual ordinary damage catalog consumes original God16 multipliers."""
from pathlib import Path
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
ROOT=Path(__file__).resolve().parents[2]

class StagedDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.shenbing.stage_next_runtime import load_for_tests
        load_for_tests(['native_dungeon_damage.py'])
    def test_original_group2500600_coefficients_reach_non_entry_catalog_once(self):
        from native_dungeon_damage import catalog_from_profile,Combatant,CombatStats,quote_player_attack
        from native_shenbing_entry import profile_decorators
        from shenbing_state import default_progress
        capture=json.loads((ROOT/'static/shenbing/a54e965d470840f1848b279d865fed46_combat_resources_elevated.json').read_bytes())
        row=next(r for r in capture['active']['rows']if r['id']==2500600)
        original=copy.deepcopy(row);p=default_progress();p['rows'][16]=dict(level=16,zhiliao={},zhuhun=0)
        profile=profile_decorators(dict(deco_ids=[999],resources={'rows':[row]}),p)
        data=catalog_from_profile(profile);f=data['nodes']['2500600']['fields']
        self.assertAlmostEqual(f['m_fLifeDamageFactor'],.56,places=6)
        self.assertEqual(row,original)
        self.assertEqual(catalog_from_profile(profile)['nodes']['2500600']['fields'],f)
        # Learned permission is a controlled fixture;this does not grant it in
        # production. Trigger/ownership of the optional source is separate.
        stats=CombatStats(external_attack=(1000,1000),internal_attack=(1000,1000))
        caster=Combatant((1<<48)|1,'player',100,100,learned_skills=(2500600,),stats=stats,skill_catalog=data)
        target=Combatant((2<<48)|2,'npc',10000,10000,position=(100,0,0,0))
        enhanced=quote_player_attack(2500600,caster,target,policy='offline-dungeon-combat-v1',rng=lambda:.5)
        base=catalog_from_profile(dict(resources={'rows':[row]}))
        from dataclasses import replace
        normal=quote_player_attack(2500600,replace(caster,skill_catalog=base),target,policy='offline-dungeon-combat-v1',rng=lambda:.5)
        self.assertGreater(enhanced['damage'],normal['damage'])
        self.assertAlmostEqual(enhanced['damage']/normal['damage'],1.4,places=2)

if __name__=='__main__':unittest.main()
