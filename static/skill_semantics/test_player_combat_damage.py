"""真实双owner切磋授权接入原计算器；不代替施法/受击Store集成测试。"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import native_dungeon_damage as calculator
import native_player_combat_damage as damage
from native_career_damage_modifiers import bind,bind_incoming
from native_player_combat_heguang import CAST_HEIGHT_CM
from static.skill_semantics import test_player_combat_relation as relation_tests


class PlayerCombatDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):relation_tests.PlayerCombatRelationTests.setUpClass()

    def setUp(self):
        self.w=relation_tests.PlayerCombatRelationTests();self.w.setUp();self.addCleanup(self.w.doCleanups)
        for owner in(self.w.a,self.w.b):
            profile=owner.e.profile
            powers={0:(profile['fight'][0],profile['fight'][0]),1:(100,100),3:(7,110),9:(20,100)}
            owner.current=replace(owner.current,powers=tuple(sorted(powers.items())))
            self.w.refresh(owner)
        self.w.active();self.grant=self.w.authorize()
        self.caster=self.actor(self.grant.source_snapshot);self.target=self.actor(self.grant.target_snapshot)
        catalog=copy.deepcopy(self.caster.skill_catalog)
        catalog['nodes'][str(damage.ROOT)]['selection']['heightMax']=CAST_HEIGHT_CM
        self.caster=replace(self.caster,skill_catalog=catalog)

    def actor(self,snapshot):
        return calculator.player_from_profile(snapshot.profile,snapshot.lease.actor,
            hp=snapshot.context['powers'][0],dingli=snapshot.context['powers'][3],position=snapshot.context['position'])

    def quote(self,**kwargs):
        grant=kwargs.pop('relation',self.grant);lease=kwargs.pop('lease',self.w.b.lease)
        caster=kwargs.pop('caster',self.caster);target=kwargs.pop('target',self.target)
        skill=kwargs.pop('skill',damage.ROOT)
        return self.w.b.call(lambda:damage.quote(grant,lease,skill,caster,target,rng=lambda:.5,**kwargs))

    def career(self,**values):
        return bind(values,actor=self.caster.actor_id,target=self.target.actor_id,root=damage.ROOT,
            skill=damage.ROOT,scope=self.grant.source_snapshot.context['scope'],flow=self.grant.flow,
            generation=self.grant.source_snapshot.generation,phase='default:1')

    def incoming(self,**changes):
        token=bind_incoming(dict(block_chance_override=1),attacker=self.caster.actor_id,
            defender=self.target.actor_id,skill=damage.ROOT,scope=self.grant.target_snapshot.context['scope'],
            flow=self.grant.flow,generation=1)
        return replace(token,**changes)

    def permit(self):
        captured=[];original=damage.quote_attack
        def record(*args,**kwargs):
            captured.append(kwargs['player_combat']);return original(*args,**kwargs)
        with patch.object(damage,'quote_attack',side_effect=record):self.quote()
        return captured[0]

    def direct(self,permit,**changes):
        values=dict(policy=calculator.POLICY,rng=lambda:.5,resolved_spell=damage.ROOT,
            aggregate_combo=False,incoming=True,player_combat=permit)
        values.update(changes)
        return self.w.b.call(lambda:calculator.quote_attack(damage.ROOT,self.caster,self.target,**values))

    def test_real_players_original_row_and_current_pools_have_complete_single_hit(self):
        before=copy.deepcopy((self.w.a.e.state,self.w.b.e.state))
        plan=self.quote()
        self.assertEqual((self.caster.kind,self.target.kind),('player','player'))
        self.assertEqual((plan['caster'],plan['target']),(self.caster.actor_id,self.target.actor_id))
        self.assertTrue(plan['incoming_complete']);self.assertTrue(plan['incoming_quote_mode'])
        self.assertEqual([x['skill_id']for x in plan['hits']],[damage.ROOT])
        self.assertEqual(plan['expected_dingli'],(7,110));self.assertGreater(plan['damage'],0)
        self.assertEqual(plan['hits'][0]['original_fields']['m_nLifeDamageValue'],14)
        self.assertAlmostEqual(plan['hits'][0]['original_fields']['m_fLifeDamageFactor'],.43875)
        self.assertFalse(plan['original_server_formula']);self.assertFalse(plan['resources_consumed'])
        self.assertEqual((self.w.a.e.state,self.w.b.e.state),before)

    def test_prequote_defender_stats_and_sealed_incoming_block_are_retained(self):
        base=self.quote()
        protected=replace(self.target,stats=replace(self.target.stats,
            external_defense=self.target.stats.external_defense+100000,internal_defense=self.target.stats.internal_defense+100000))
        defended=self.quote(target=protected);blocked=self.quote(incoming_modifiers=self.incoming())
        self.assertLess(defended['damage'],base['damage']);self.assertTrue(blocked['hits'][0]['blocked'])
        zero=self.quote(target=replace(self.target,hp_damage_multiplier=0))
        self.assertTrue(zero['hits'][0]['hit']);self.assertEqual(zero['damage'],0)

    def test_town_crit_difference_applies_to_authorized_player_combat(self):
        caster=replace(self.caster,stats=replace(self.caster.stats,crit_rate=1,crit_damage=1.5,
            town_crit_points=240))
        target=replace(self.target,stats=replace(self.target.stats,tenacity=0,block_rate=0,
            crit_resist=.2,town_crit_points=240))
        equal=self.quote(caster=caster,target=target)
        ahead=self.quote(caster=caster,target=replace(target,stats=replace(target.stats,town_crit_points=0)))
        behind=self.quote(caster=caster,target=replace(target,stats=replace(target.stats,town_crit_points=480)))
        self.assertTrue(all(plan['hits'][0]['critical'] for plan in (equal,ahead,behind)))
        self.assertGreater(ahead['incoming_damage'],equal['incoming_damage'])
        self.assertAlmostEqual(ahead['incoming_damage']/equal['incoming_damage'],1.8/1.6,delta=.01)
        self.assertEqual(behind['incoming_damage'],equal['incoming_damage'])

    def test_source_career_phase_bindings_and_unblockable_survive(self):
        plan=self.quote(career_modifiers=self.career(unblockable=True),incoming_modifiers=self.incoming())
        self.assertFalse(plan['hits'][0]['blocked'])
        for key,value in(('flow',self.grant.flow+1),('generation',1),('phase','driver:1')):
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.quote(career_modifiers=replace(self.career(),**{key:value}))

    def test_bare_player_pair_and_fake_permit_stay_rejected(self):
        for incoming in(False,True):
            with self.subTest(incoming=incoming),self.assertRaisesRegex(calculator.DamageRejected,'invalid_target_kind'):
                calculator.quote_attack(damage.ROOT,self.caster,self.target,policy=calculator.POLICY,incoming=incoming)
        with self.assertRaisesRegex(calculator.DamageRejected,'invalid_player_combat'):
            self.direct(NS())
        with self.assertRaisesRegex(calculator.DamageRejected,'invalid_player_attack_roles'):
            calculator.quote_player_attack(damage.ROOT,self.caster,self.target,policy=calculator.POLICY)

    def test_relation_owner_player_identity_and_other_root_reject(self):
        for changes in(dict(relation=NS(service=NS(validate=lambda *_:True))),dict(skill=18108101),
            dict(caster=replace(self.caster,actor_id=self.caster.actor_id+22)),dict(lease=self.w.a.lease)):
            with self.subTest(changes=tuple(changes)),self.assertRaises(ValueError):self.quote(**changes)
        with self.assertRaisesRegex(ValueError,'驱影'):
            self.quote(caster=replace(self.caster,attack_source_actor=self.caster.actor_id+1))

    def test_stale_hp_dingli_pose_level_and_altered_original_row_reject(self):
        for side in('caster','target'):
            actor=getattr(self,side)
            for key,value in(('hp',actor.hp-1),('dingli',6),('position',(1000,2001,100,0)),('level',129)):
                with self.subTest(side=side,key=key),self.assertRaisesRegex(ValueError,'快照'):
                    self.quote(**{side:replace(actor,**{key:value})})
        changed=copy.deepcopy(self.caster.skill_catalog)
        changed['nodes'][str(damage.ROOT)]['fields']['m_nLifeDamageValue']+=1
        with self.assertRaisesRegex(ValueError,'系数'):
            self.quote(caster=replace(self.caster,skill_catalog=changed))
        with self.assertRaisesRegex(ValueError,'单leaf'):
            self.quote(caster=replace(self.caster,branches={damage.ROOT:18108101}))

    def test_permit_cannot_switch_input_mode_catalog_modifiers_or_signature(self):
        permit=self.permit()
        for changes in(dict(incoming=False),dict(aggregate_combo=True),dict(resolved_spell=None),
            dict(catalog_data=self.caster.skill_catalog),dict(career_modifiers=self.career())):
            with self.subTest(changes=tuple(changes)),self.assertRaisesRegex(calculator.DamageRejected,'invalid_player_combat'):
                self.direct(permit,**changes)
        with self.assertRaisesRegex(calculator.DamageRejected,'密封'):
            self.direct(replace(permit,skill=18108101))
        permit.caster.skill_catalog['nodes'][str(damage.ROOT)]['fields']['m_nLifeDamageValue']+=1
        with self.assertRaisesRegex(calculator.DamageRejected,'密封'):self.direct(permit)

    def test_wrong_incoming_binding_and_retracted_duel_reject(self):
        for token in(NS(),self.incoming(flow=10),self.incoming(attacker=self.caster.actor_id+1)):
            with self.subTest(token=type(token).__name__),self.assertRaises(ValueError):
                self.quote(incoming_modifiers=token)
        permit=self.permit();self.w.a.call(lambda:self.w.relations.finish(self.w.a.lease))
        with self.assertRaises(ValueError):self.quote()
        with self.assertRaisesRegex(calculator.DamageRejected,'invalid_player_combat'):self.direct(permit)


if __name__=='__main__':unittest.main()
