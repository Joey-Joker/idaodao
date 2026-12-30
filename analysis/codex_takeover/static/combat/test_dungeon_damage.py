from pathlib import Path
from dataclasses import replace
import copy,json,math,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parents[1]))
from native_dungeon_damage import *
from career_profiles import load_profiles

PLAYER=0x10000034fa033;NPC=0x2000000000049

class Rolls:
    def __init__(self,*values):self.values=iter(values)
    def random(self):return next(self.values)

def player(**stats):return Combatant(PLAYER,'player',10000,10000,level=30,stats=CombatStats(external_attack=(100,300),internal_attack=(50,150),**stats))
def npc(**stats):return Combatant(NPC,'npc',10000,10000,level=30,position=(100,0,0,0),stats=CombatStats(**stats))
def quote(a=None,b=None,skill=17105001,**kw):return quote_player_attack(skill,a or player(),b or npc(),policy=POLICY,rng=kw.pop('rng',lambda:.5),**kw)

class DungeonDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles=load_profiles(130)
        cls.bosses=json.loads((HERE.parent/'dungeons/single_longshoushan_spawns.json').read_text(encoding='utf-8'))['bosses']
    def test_authoritative_native_rate_and_typed_adapters(self):
        p=copy.deepcopy(self.profiles[5]);p['fight'][37:43]=[3140,700,250,100,1750,125];p['fight'][154]=345
        a=player_from_profile(p,PLAYER,position=(0,0,0,0))
        self.assertEqual((a.stats.hit_rate,a.stats.block_rate,a.stats.crit_rate,a.stats.tenacity,a.stats.crit_damage,a.stats.crit_resist),(3.14,.7,.25,.1,1.75,.125))
        self.assertEqual(a.stats.typed_attack[13],345)
        with self.assertRaisesRegex(DamageRejected,'stale_player_maximum_hp'):player_from_profile(p,PLAYER,(1,2))
    def test_npc_source_values_are_literal_fractions(self):
        b=npc_from_content(self.bosses[0],NPC,position=(100,0,0,0))
        self.assertEqual((b.max_hp,b.max_dingli,b.level),(9406,50250,30))
        self.assertEqual((b.stats.hit_rate,b.stats.block_rate,b.stats.block_absorb),(1.4,.4,.25))
    def test_real_wudu_child_and_param_does_not_become_internal_coefficient(self):
        a=player_from_profile(self.profiles[5],PLAYER,position=(0,0,0,0));b=npc_from_content(self.bosses[0],NPC,position=(100,0,0,0))
        q=quote(a,b,17106001)
        self.assertEqual(q['hits'][0]['source_path'],[17106001,17106501]);self.assertEqual(q['maximum_reach'],1400)
        d=catalog_from_profile(self.profiles[5]);d['nodes']['17106501']['fields']['m_fLifeDamageParam']=1000000
        changed=quote(a,b,17106001,catalog_data=d)
        self.assertEqual(q['damage'],changed['damage']);self.assertFalse(q['original_server_formula'])
    def test_attack_type_and_defenses_affect_amount_not_fixed_per_key(self):
        base=quote();high=quote(player(typed_attack={6:500}))
        defended=quote(b=npc(external_defense=5000,internal_defense=10000,typed_defense={6:2000}))
        self.assertGreater(high['damage'],base['damage']);self.assertLess(defended['damage'],base['damage'])
        self.assertGreaterEqual(defended['damage'],0)
    def test_random_hit_boundary_and_miss(self):
        # Equal levels, default accuracy -> exactly.9. Equality is a miss.
        miss=quote(rng=Rolls(.9));self.assertEqual(miss['damage'],0);self.assertFalse(miss['hits'][0]['hit'])
        hit=quote(rng=Rolls(math.nextafter(.9,0),.99,.99));self.assertGreater(hit['damage'],0)
    def test_block_and_critical_branches(self):
        normal=quote(player(crit_rate=.5,crit_damage=2),rng=Rolls(0,.9,.5))
        crit=quote(player(crit_rate=.5,crit_damage=2),rng=Rolls(0,.9,math.nextafter(.5,0)))
        blocked=quote(player(crit_rate=.5,crit_damage=2),npc(block_rate=.5,block_absorb=.75),rng=Rolls(0,0))
        self.assertTrue(crit['hits'][0]['critical']);self.assertGreater(crit['damage'],normal['damage'])
        self.assertTrue(blocked['hits'][0]['blocked']);self.assertFalse(blocked['hits'][0]['critical']);self.assertLess(blocked['damage'],normal['damage'])
    def test_tenacity_prevents_crit_and_crit_resistance_bounds(self):
        q=quote(player(crit_rate=.5,crit_damage=2),npc(tenacity=.5,crit_resist=4),rng=Rolls(0,.9,0))
        self.assertFalse(q['hits'][0]['critical'])
    def test_high_defense_nonnegative_and_dead_stays_dead(self):
        b=replace(npc(external_defense=1e15,internal_defense=1e15,typed_defense={6:INT32_MAX}),hp=1)
        q=quote(b=b,rng=Rolls(0,.99,.99));self.assertEqual((q['damage'],q['new_hp'],q['killed']),(1,(0,10000),True))
        with self.assertRaisesRegex(DamageRejected,'target_dead'):quote(b=replace(b,hp=0))
        with self.assertRaisesRegex(DamageRejected,'caster_dead'):quote(a=replace(player(),hp=0))
    def test_dingli_feedback_and_break_bonus_without_revival(self):
        b=replace(npc(),dingli=1,max_dingli=100)
        q=quote(b=b);self.assertTrue(q['dingli_broken']);self.assertEqual(q['new_dingli'],(0,100))
        self.assertEqual(q['feedback']['power_sync']['powers'][3],(0,100))
        later=quote(b=replace(b,dingli=0));self.assertGreater(later['damage'],q['damage'])
    def test_document_dingli_lock_keeps_hit_hp_and_feedback_contract(self):
        target=replace(npc(),dingli=1,max_dingli=100)
        ordinary=quote(b=target);locked=quote(b=replace(target,dingli_locked=True))
        self.assertGreater(ordinary['dingli_damage'],0);self.assertEqual(locked['damage'],ordinary['damage'])
        self.assertTrue(locked['hits'][0]['hit']);self.assertFalse(locked['dingli_broken'])
        self.assertEqual(locked['new_dingli'],(1,100));self.assertEqual(locked['dingli_damage'],0)
        self.assertEqual(locked['feedback']['power_sync']['powers'][3],(1,100))
        protected=quote(b=replace(target,dingli_locked=True,hp_floor=target.hp))
        self.assertEqual((protected['damage'],protected['dingli_damage']),(0,0));self.assertTrue(protected['hits'][0]['hit'])
    def test_original_range_and_layer_identity(self):
        quote(b=replace(npc(),position=(1400,0,0,0)),skill=17106001)
        for pos in ((1400.001,0,0,0),(0,0,1401,0),(100,0,0,1)):
            with self.assertRaisesRegex(DamageRejected,'out_of_range'):quote(b=replace(npc(),position=pos),skill=17106001)
        for b in (replace(npc(),enemy=False),replace(npc(),visible=False)):
            with self.assertRaises(DamageRejected):quote(b=b)
        with self.assertRaisesRegex(DamageRejected,'actor_kind_mismatch'):Combatant(PLAYER,'npc',1,1)
    def test_resolved_branch_prevents_variant_aggregation(self):
        a=player_from_profile(self.profiles[5],PLAYER,position=(0,0,0,0))
        q=quote(a=a,skill=17100001);self.assertEqual([h['skill_id'] for h in q['hits']],[17100101])
        combo=quote(skill=17100001);self.assertEqual([h['skill_id'] for h in combo['hits']],[17100101,17100201,17100301])
        d=catalog_from_profile();d['nodes']['17100001']['declared_subskills']=[17100101,*range(999000,999100)]
        self.assertEqual(len(quote(skill=17100001,catalog_data=d,resolved_spell=17100101)['hits']),1)
        with self.assertRaisesRegex(DamageRejected,'variant_children'):quote(skill=17100001,catalog_data=d)
    def test_cycle_and_unrelated_resolved_skill_reject(self):
        d=catalog_from_profile();d['nodes']['17106001']['functions']['LogicFunc']['frames'][0]['operations'][0]['operands'][-1]['value']='17106001'
        # Select the exact CastSkill operand by its original slot offset40.
        for op in d['nodes']['17106001']['functions']['LogicFunc']['frames'][0]['operations']:
            for v in op['operands']:
                if v['offset']==40:v['value']='17106001'
        with self.assertRaisesRegex(DamageRejected,'cyclic'):quote(skill=17106001,catalog_data=d)
        with self.assertRaisesRegex(DamageRejected,'not_descendant'):quote(skill=17106001,resolved_spell=62105)
    def test_three_real_npc_basic_skills_and_eagle_minimum_reach(self):
        raw=[]
        for row in self.bosses:
            a=npc_from_content(row,NPC,position=(0,0,0,0));sid=npc_basic_skill(row);distance=700 if sid==66601 else 100
            b=replace(player(),position=(distance,0,0,0))
            q=quote_npc_attack(sid,a,b,policy=POLICY,rng=lambda:.5);raw.append(q['hits'][0]['raw_damage'])
            self.assertFalse(q['resources_consumed'])
        self.assertEqual(raw,[65,230,465])
        with self.assertRaisesRegex(DamageRejected,'out_of_range'):quote_npc_attack(66601,a,replace(b,position=(699,0,0,0)),policy=POLICY,rng=lambda:.5)
    def test_xu_jiying_keeps_original_accuracy_and_coefficients_against_high_level_player(self):
        boss=npc_from_content(self.bosses[1],NPC,position=(0,0,0,0))
        defender=replace(player(external_defense=8000,internal_defense=6000),
                         level=130,position=(100,0,0,0))
        hit=quote_npc_attack(61001,boss,defender,policy=POLICY,rng=Rolls(.6,.99,.99))
        same_level=quote_npc_attack(61001,boss,replace(defender,level=30),policy=POLICY,rng=Rolls(.6,.99,.99))
        self.assertEqual(hit['hits'][0]['raw_damage'],230)
        self.assertEqual(hit['damage'],same_level['damage']);self.assertGreater(hit['damage'],0)
        dodging=replace(defender,stats=replace(defender.stats,evasion_rate=8))
        miss=quote_npc_attack(61001,boss,dodging,policy=POLICY,rng=Rolls(.6))
        self.assertFalse(miss['hits'][0]['hit']);self.assertEqual(miss['damage'],0)

    def test_metadata_never_fabricates_custom_resource_costs(self):
        m=skill_metadata(17106001,self.profiles[5]);self.assertEqual(m['cooldown_ms'],10000);self.assertTrue(m['mp_cost_known']);self.assertFalse(m['career_power_cost_known'])
        self.assertEqual(skill_metadata(62105)['cooldown_ms'],1500)
        missing=skill_metadata(987654321);self.assertFalse(missing['available']);self.assertFalse(missing['mp_cost_known']);self.assertEqual(missing['mp_cost'],0)
    def test_existing_native_shenwei_branch_without_captured_Logic_tree(self):
        a=player_from_profile(self.profiles[2],PLAYER,position=(0,0,0,0))
        q=quote(a=a,skill=15303001)
        self.assertEqual([h['skill_id'] for h in q['hits']],[15303101])
        self.assertEqual(q['hits'][0]['source_path'],[15303001,15303101])
        self.assertGreater(q['damage'],0)
    def test_inputs_unchanged_rng_bounds_and_policy(self):
        a,b=player(),npc();before=copy.deepcopy((a,b));quote(a,b);self.assertEqual((a,b),before)
        for value in (-.1,1,float('nan')):
            with self.assertRaisesRegex(DamageRejected,'invalid_rng'):quote(rng=lambda:value)
        with self.assertRaisesRegex(DamageRejected,'unsupported_policy'):quote_attack(17105001,a,b,policy='original')

if __name__=='__main__':unittest.main()
