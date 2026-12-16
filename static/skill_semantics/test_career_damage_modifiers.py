"""Actual shared calculator; synthetic coefficients, no game or user save."""
from pathlib import Path
from dataclasses import replace
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.skill_semantics.test_incoming_pre_hp_damage import node
from native_dungeon_damage import Combatant,CombatStats,DamageRejected,POLICY,quote_player_attack
import native_career_damage_modifiers as m

A=(1<<48)+17;B=(2<<48)+19;SID=70001;SCOPE=(A,10001,'isolated',0)


class CareerDamageModifiersTests(unittest.TestCase):
    def setUp(self):
        self.a=Combatant(A,'player',1000,1000,level=10,learned_skills=(SID,),stats=CombatStats(crit_rate=2,crit_damage=2))
        self.b=Combatant(B,'npc',10000,10000,level=10,position=(100,0,0,0))
        self.data=dict(nodes={str(SID):node(100)})
    def bound(self,**values):
        return m.bind(values,actor=A,target=B,root=SID,skill=SID,scope=SCOPE,flow=1,generation=3,phase='default:1')
    def quote(self,modifier=None,**kw):
        opts=dict(policy=POLICY,rng=lambda:.85,catalog_data=self.data,career_modifiers=modifier)
        opts.update(kw)
        return quote_player_attack(SID,self.a,self.b,**opts)
    def test_force_critical_runs_after_existing_eighty_percent_clamp(self):
        self.assertFalse(self.quote()['hits'][0]['critical'])
        self.assertTrue(self.quote(self.bound(force_crit=1))['hits'][0]['critical'])
    def test_additive_critical_can_reach_one(self):
        p=self.quote(self.bound(crit_add=.2))
        self.assertEqual(p['hits'][0]['crit_chance'],1)
        self.assertTrue(p['hits'][0]['critical'])
    def test_multiplier_is_before_hp_cap_and_dingli(self):
        self.b=replace(self.b,hp=110,dingli=1000,max_dingli=1000)
        p=self.quote(self.bound(damage_multiplier=3,dingli_multiplier=2),rng=lambda:.5)
        self.assertEqual(p['damage'],110)
        self.assertEqual(p['incoming_damage'],600)
        self.assertEqual(p['dingli_damage'],600)
    def test_manor_resonance_scales_actual_hp_damage_with_existing_mitigation(self):
        from family_manor_imprints import project_combatant

        self.a=project_combatant({'_manor_imprint_resonances':2},self.a)
        self.b=replace(self.b,dingli=100,max_dingli=100,hp_damage_multiplier=.8)
        result=self.quote()
        self.assertEqual((result['damage'],result['incoming_damage'],result['dingli_damage']),(96,96,50))
    def test_zero_multiplier_never_leaks_minimum_one_damage(self):
        self.b=replace(self.b,dingli=100,max_dingli=100)
        p=self.quote(self.bound(damage_multiplier=0))
        self.assertEqual((p['damage'],p['dingli_damage'],p['incoming_damage']),(0,0,0))
    def test_force_critical_cannot_turn_a_miss_or_block_into_a_critical(self):
        self.assertFalse(self.quote(self.bound(force_crit=1),rng=lambda:.99)['hits'][0]['hit'])
        self.b=replace(self.b,stats=CombatStats(block_rate=.75))
        p=self.quote(self.bound(force_crit=1),rng=lambda:0.)
        self.assertTrue(p['hits'][0]['blocked']);self.assertFalse(p['hits'][0]['critical'])
    def test_binding_and_single_leaf_are_required(self):
        p=self.bound()
        with self.assertRaisesRegex(ValueError,'token'):m.validate_binding(p,scope=(A,10002,'isolated',0))
        self.b=replace(self.b,actor_id=B+1)
        with self.assertRaisesRegex(DamageRejected,'invalid_career'):self.quote(p)
        self.b=replace(self.b,actor_id=B)
        self.data=dict(nodes={str(SID):node(0,[70002,70003]),'70002':node(100),'70003':node(100)})
        with self.assertRaisesRegex(DamageRejected,'single leaf'):self.quote(p)
    def test_numeric_guards_and_no_context_resource_changes(self):
        for values in(dict(force_crit=2),dict(damage_multiplier=-1),dict(crit_add=float('nan')),dict(dingli_multiplier=1001)):
            with self.assertRaises(ValueError):self.bound(**values)
        self.assertEqual(self.quote(self.bound())['new_hp'],self.quote()['new_hp'])
    def test_unblockable_and_extra_critical_damage_are_real_quote_terms(self):
        self.b=replace(self.b,stats=CombatStats(block_rate=.75))
        p=self.quote(self.bound(unblockable=1,force_crit=1,crit_damage_add=.7),rng=lambda:0.)
        self.assertFalse(p['hits'][0]['blocked']);self.assertTrue(p['hits'][0]['critical'])
        self.assertEqual(p['damage'],270)
    def test_attack_and_raw_flat_additions_are_before_defense_and_integer_caps(self):
        self.a=replace(self.a,stats=CombatStats(external_attack=(100,100)))
        self.b=replace(self.b,stats=CombatStats(external_defense=600,internal_defense=600))
        self.data['nodes'][str(SID)]['fields'].update(m_nLifeDamageValue=0,m_fLifeDamageFactor=1)
        self.assertEqual(self.quote(self.bound(external_attack_multiplier=2,damage_flat_add=50))['damage'],125)
    def test_external_damage_uses_unmodified_external_share_and_preserves_dingli(self):
        self.a=replace(self.a,stats=CombatStats(external_attack=(100,100),internal_attack=(100,100)))
        self.b=replace(self.b,dingli=1000,max_dingli=1000,stats=CombatStats(external_defense=1200))
        self.data['nodes'][str(SID)]['fields'].update(m_nLifeDamageValue=100,m_fLifeDamageFactor=1)
        baseline=self.quote()
        enhanced=self.quote(self.bound(external_damage_multiplier=1.1))
        attack_only=self.quote(self.bound(external_attack_multiplier=1.1))
        self.assertEqual((baseline['damage'],enhanced['damage'],attack_only['damage']),(150,157,151))
        self.assertEqual(enhanced['dingli_damage'],baseline['dingli_damage'])
        self.assertEqual(m.caster_stats(self.a.stats,self.bound(external_damage_multiplier=1.1)),self.a.stats)
    def test_external_damage_excludes_internal_and_soul_components_for_every_weapon_type(self):
        self.a=replace(self.a,stats=CombatStats(internal_attack=(100,100),extra_attack=(100,100)))
        self.data['nodes'][str(SID)]['fields'].update(m_nLifeDamageValue=100,m_fLifeDamageFactor=1)
        for dtype in(1,6):
            with self.subTest(dtype=dtype):
                self.data['nodes'][str(SID)]['fields']['m_eLifeDamageType']=dtype
                self.assertEqual(self.quote(self.bound(external_damage_multiplier=1.1))['damage'],300)
        self.a=replace(self.a,stats=CombatStats(external_attack=(100,100),extra_attack=(100,100)))
        self.assertEqual(self.quote(self.bound(external_damage_multiplier=1.1))['damage'],320)
    def test_exact_dingli_alias_and_critical_override(self):
        self.b=replace(self.b,dingli=1000,max_dingli=1000)
        p=self.quote(self.bound(determination_multiplier=2,crit_chance=1))
        self.assertTrue(p['hits'][0]['critical']);self.assertEqual(p['dingli_damage'],200)
        with self.assertRaisesRegex(ValueError,'Ambiguous'):
            self.bound(dingli_multiplier=2,dingli_damage_multiplier=2)
        with self.assertRaises(ValueError):self.quote(replace(self.bound(),damage_factor=float('nan')))


if __name__=='__main__':unittest.main()
