"""Defense must see mitigated damage before HP clamping; isolated math only."""
from dataclasses import replace
from pathlib import Path
import copy
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_dungeon_damage import Combatant,CombatStats,DamageRejected,POLICY,quote_npc_attack,quote_player_attack
from native_combat_effect_pipeline import quote as defense_quote,validate,committed
from native_wudu_bianfu import BianfuShield,ENTRY

PLAYER=(1<<48)+123;NPC=(2<<48)+321;SCOPE=(PLAYER,10001,'isolated-fixture',1)


def node(flat,children=()):
    # Explicit test coefficients exercise overkill and multi-leaf mechanics;
    # these IDs/numbers are not substituted for any production skill.
    return dict(fields=dict(m_eLifeDamageType=6,m_nLifeDamageValue=flat,
                            m_fLifeDamageFactor=0,m_fGongLiDamageFactor=0),
                selection=dict(distanceMin=0,distanceMax=500,range=500),
                declared_subskills=list(children),has_logic=False,functions={})


def actors(**defense):
    return (Combatant(NPC,'npc',1000,1000,level=10,position=(100,0,0,0)),
            Combatant(PLAYER,'player',100,1000,level=10,stats=CombatStats(**defense)))


def attack(data,*,incoming=False,caster=None,target=None,rng=lambda:.5):
    a,b=actors()
    return quote_npc_attack(70001,caster or a,target or b,policy=POLICY,
                            rng=rng,catalog_data=data,incoming=incoming)


def shield(powers):
    c=BianfuShield(PLAYER,clock=lambda:100.)
    c.commit(c.quote_open(SCOPE,1,dict(id=5,skills=[ENTRY]),powers),powers)
    return c


class IncomingBeforeHpTests(unittest.TestCase):
    def test_real_damage_calculator_retains_overkill_before_shield(self):
        data=dict(nodes={'70001':node(10000)})
        p=attack(data,incoming=True)
        self.assertEqual(p['damage'],100)
        self.assertEqual(p['incoming_damage'],10000)
        self.assertTrue(p['incoming_complete'])
        powers={0:(100,1000),9:(1000,1000)};c=shield(powers)
        q=defense_quote(SCOPE,'overkill',p['incoming_damage'],powers,[c])
        self.assertEqual(q.damage_remaining,9300)
        self.assertEqual(q.hp_after,(0,1000))
        self.assertEqual(q.power_changes()[9],(0,1000))
        validate(q,SCOPE,powers);committed(q)
        self.assertFalse(c.can_cancel(SCOPE))

    def test_sufficient_shield_absorbs_full_attack_not_just_missing_hp(self):
        p=attack(dict(nodes={'70001':node(10000)}),incoming=True)
        powers={0:(100,1000),9:(15000,15000)};c=shield(powers)
        q=defense_quote(SCOPE,'survive',p['incoming_damage'],powers,[c])
        self.assertEqual(q.hp_after,(100,1000))
        self.assertEqual(q.power_changes()[9],(714,15000))
        self.assertEqual(q.damage_remaining,0)

    def test_incoming_completes_selected_leaves_after_would_be_death(self):
        data=dict(nodes={'70001':node(0,[70002,70003]),
                         '70002':node(5000),'70003':node(5000)})
        old=attack(data);p=attack(data,incoming=True)
        self.assertEqual(len(old['hits']),1)
        self.assertFalse(old['incoming_complete'])
        self.assertEqual(len(p['hits']),2)
        self.assertEqual(p['incoming_damage'],10000)
        self.assertEqual(p['damage'],100)
        self.assertTrue(p['incoming_complete'])

    def test_incoming_is_after_defense_block_and_critical(self):
        data=dict(nodes={'70001':node(10000)})
        a,b=actors(external_defense=600,internal_defense=600)
        self.assertEqual(attack(data,target=b,incoming=True)['incoming_damage'],5000)
        a,b=actors(block_rate=.5,block_absorb=.75)
        self.assertEqual(attack(data,target=b,incoming=True,rng=lambda:0.)['incoming_damage'],2500)
        a,b=actors();a=replace(a,stats=CombatStats(crit_rate=1,crit_damage=2))
        self.assertEqual(attack(data,caster=a,incoming=True,rng=lambda:0.)['incoming_damage'],20000)

    def test_miss_never_debits_shield_and_data_remains_unchanged(self):
        data=dict(nodes={'70001':node(10000)});before=copy.deepcopy(data)
        p=attack(data,incoming=True,rng=lambda:.99)
        self.assertEqual(p['incoming_damage'],0)
        powers={0:(100,1000),9:(1000,1000)};c=shield(powers)
        q=defense_quote(SCOPE,'miss',p['incoming_damage'],powers,[c])
        self.assertEqual(q.power_changes(),{})
        self.assertEqual(data,before)

    def test_no_defensive_mode_retains_legacy_nonlethal_result(self):
        data=dict(nodes={'70001':node(50)})
        old=attack(data);new=attack(data,incoming=True)
        self.assertEqual(old['damage'],new['damage'])
        self.assertEqual(old['hits'],new['hits'])
        self.assertEqual(old['new_hp'],new['new_hp'])

    def test_mode_is_strict_and_cannot_change_player_attack_path(self):
        data=dict(nodes={'70001':node(50)})
        with self.assertRaisesRegex(DamageRejected,'invalid_incoming_quote_mode'):
            attack(data,incoming=1)
        a,b=actors()
        with self.assertRaisesRegex(DamageRejected,'incoming_mode_requires_npc_to_player'):
            quote_player_attack(70001,b,a,policy=POLICY,catalog_data=data,incoming=True)


if __name__=='__main__':unittest.main()
