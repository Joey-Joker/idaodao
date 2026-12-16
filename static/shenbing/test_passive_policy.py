"""No live game: completed-chapter, timing, CAS and real PvP gate tests."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from shenbing_state import default_progress
from native_shenbing_passives import (POLICY,PassiveRejected,resources,supports_skill,
    completed_chapters,effects,new_ledger,quote_after_cast,install_ledger,
    damage_terms,adjusted_xp_cost,original_concentrate_cost,apply_attack_terms,original_drinking_quote)

ACTOR=0x1000000001234;PLAYER=ACTOR+1;NPC=0x2000000001234
SCOPE=(ACTOR,10001,'a'*32,0);DRINK=17121901

def progress(rose=0,black=0):
    data=default_progress()
    for sid,level in ((11,rose),(12,black)):
        data['rows'][sid]=dict(level=level,zhuhun=int(level>16),zhiliao={})
    return data

def cast(ledger,*,data=None,serial=1,root=DRINK,hp=(100,1000),now=100.,scope=SCOPE):
    return quote_after_cast(progress(rose=4)if data is None else data,ledger,
        scope=scope,cast_serial=serial,root_skill=root,learned_skills=[root],hp=hp,now=now)

class PassivePolicyTests(unittest.TestCase):
    def test_original_identity_and_source_hashes(self):
        data=resources();self.assertFalse(data['original_server_rules_recovered'])
        self.assertEqual(len(data['passive_skill_ids']),32)
        self.assertEqual(len(data['drinking_roots']),14)
        self.assertTrue(supports_skill(122501869));self.assertTrue(supports_skill(122501900))
        self.assertFalse(supports_skill(202665001));self.assertFalse(supports_skill(True))
        self.assertTrue(data['concentrate']['player_only']);self.assertFalse(data['concentrate']['cost_extra_null'])
        self.assertEqual(data['concentrate']['original_cost_values'],[500,425,350,275,200])
    def test_all_original_chapter_boundaries_and_no_guessed_inner_tier_bonus(self):
        for level in range(33):
            with self.subTest(level=level):
                self.assertEqual(completed_chapters(progress(rose=level),11),level//4)
                self.assertEqual(completed_chapters(progress(black=level),12),level//4)
        self.assertEqual(effects(progress(rose=3))['heal'],0)
        self.assertEqual(effects(progress(rose=4))['heal'],500)
    def test_healing_replaces_old_tier_and_high_levels_keep_it(self):
        expected=[0,500,800,1200,1500,1800,2100,2100,2100]
        for chapter,heal in enumerate(expected):
            self.assertEqual(effects(progress(rose=chapter*4))['heal'],heal)
        self.assertEqual(effects(progress(rose=17))['heal'],1500)
        self.assertEqual(effects(progress(rose=28))['execute_bonus_bp'],400)
        self.assertEqual(effects(progress(rose=32))['execute_bonus_bp'],1000)
    def test_local_black_stacking_is_explicit_and_bounded(self):
        for chapter,bonus in enumerate((0,400,1200,2400,4000,5000,6000,7000,8000)):
            spec=effects(progress(black=chapter*4))
            self.assertEqual(spec['description_only_damage_bp'],bonus)
            self.assertEqual(spec['concentrate_damage_bp'],0)
            self.assertEqual(spec['concentrate_xp_reduction'],max(0,chapter-4)*75)
    def test_accepted_drinking_heals_once_and_cooldown_boundary(self):
        ledger=new_ledger(SCOPE);old=copy.deepcopy(ledger)
        q=cast(ledger);self.assertEqual(q['heal'],500);self.assertEqual(q['new_hp'],(600,1000))
        self.assertEqual(ledger,old) # quoting never installs, including failed Store commits
        current=install_ledger(ledger,q);self.assertEqual(current['rose_ready_at'],130.)
        with self.assertRaisesRegex(PassiveRejected,'duplicate'):
            cast(current,serial=1,now=131)
        q2=cast(current,serial=2,now=129.999);self.assertEqual(q2['heal'],0)
        current=install_ledger(current,q2)
        q3=cast(current,serial=3,now=130.);self.assertEqual(q3['heal'],500)
    def test_full_hp_caps_heal_and_starts_internal_clock(self):
        ledger=new_ledger(SCOPE);q=cast(ledger,hp=(1000,1000))
        self.assertEqual(q['heal'],0);self.assertTrue(q['triggered'])
        self.assertEqual(q['ledger']['rose_ready_at'],130.)
        q=cast(ledger,hp=(990,1000));self.assertEqual(q['heal'],10)
    def test_non_drinking_and_incomplete_chapter_cannot_trigger_healing(self):
        ledger=new_ledger(SCOPE)
        for data,root in ((progress(rose=3),DRINK),(progress(rose=32),17101001)):
            q=cast(ledger,data=data,root=root)
            self.assertFalse(q['triggered']);self.assertEqual(q['new_hp'],(100,1000))
            self.assertEqual(q['ledger']['rose_ready_at'],0.)
    def test_source_qualified_fourteen_drinking_roots_only(self):
        ledger=new_ledger(SCOPE)
        for row in resources()['drinking_roots']:
            q=cast(ledger,root=row['skill_id']);self.assertTrue(q['triggered'])
    def test_scene_role_dead_unlearned_and_stale_commit_fail_closed(self):
        ledger=new_ledger(SCOPE)
        with self.assertRaisesRegex(PassiveRejected,'scope'):cast(ledger,scope=(ACTOR,10002,'b'*32,0))
        with self.assertRaisesRegex(PassiveRejected,'caster_dead'):cast(ledger,hp=(0,1000))
        with self.assertRaisesRegex(PassiveRejected,'root_not_learned'):
            quote_after_cast(progress(rose=4),ledger,scope=SCOPE,cast_serial=1,
                root_skill=DRINK,learned_skills=[],hp=(100,1000),now=100)
        q=cast(ledger);installed=install_ledger(ledger,q)
        with self.assertRaisesRegex(PassiveRejected,'stale'):install_ledger(installed,q)
        self.assertEqual(ledger,new_ledger(SCOPE))
    def test_same_role_scene_change_keeps_running_internal_cooldown(self):
        old=install_ledger(new_ledger(SCOPE),cast(new_ledger(SCOPE)))
        scene=(ACTOR,10002,'b'*32,1);fresh=new_ledger(scene,previous=old)
        self.assertEqual(fresh['rose_ready_at'],130.);self.assertEqual(fresh['last_cast_serial'],0)
        other=new_ledger((ACTOR+1,10002,'b'*32,1),previous=old)
        self.assertEqual(other['rose_ready_at'],0.)
    def terms(self,**kw):
        args=dict(root_skill=DRINK,learned_skills=[DRINK],target=PLAYER,target_kind='player',
                  target_hp=(240,1000),now=100.,caster_actor=ACTOR,
                  concentrate=dict(target=PLAYER,until=115.,target_is_player=True,target_is_boss=False))
        args.update(kw);return damage_terms(progress(rose=28,black=32),**args)
    def test_real_concentrate_player_target_gets_bonus_but_npc_never_does(self):
        q=self.terms();self.assertEqual((q['damage_numerator'],q['damage_denominator']),(10000,10000))
        self.assertEqual(q['conditional_attack_add'],dict(WaigongAtkMin=8000,WaigongAtkMax=8000,NeigongAtkMin=4000,NeigongAtkMax=4000))
        q=self.terms(target=NPC,target_kind='npc',concentrate=dict(target=NPC,until=115.,target_is_player=True,target_is_boss=False))
        self.assertEqual(q['damage_numerator'],10000)
        self.assertEqual(q['conditional_attack_add'],{})
        for change in ({'concentrate':None},{'now':115.},{'concentrate':dict(target=PLAYER+1,until=115.,target_is_player=True,target_is_boss=False)},
                       {'concentrate':dict(target=PLAYER,until=115.,target_is_player=True,target_is_boss=True)}):
            self.assertEqual(self.terms(**change)['damage_numerator'],10000)
    def test_execute_extension_is_a_threshold_not_forced_death(self):
        q=self.terms();self.assertEqual(q['blood_threshold_bp'],2400);self.assertTrue(q['blood_threshold_qualified'])
        self.assertNotIn('new_hp',q);self.assertNotIn('killed',q)
        q=self.terms(target_hp=(241,1000));self.assertFalse(q['blood_threshold_qualified'])
        q=self.terms(root_skill=17101001,learned_skills=[17101001]);self.assertEqual(q['threshold_extension_bp'],0)
        with self.assertRaisesRegex(PassiveRejected,'target_dead'):self.terms(target_hp=(0,1000))
    def test_xp_cost_reduces_only_real_existing_cost_and_never_refunds(self):
        for before,after in ((500,200),(300,0),(75,0),(0,0)):
            q=adjusted_xp_cost(progress(black=32),before,root_skill=2110001,target_is_player=True,target_is_boss=False)
            self.assertEqual(q['after'],after);self.assertEqual(q['reduction'],before-after)
        q=adjusted_xp_cost(progress(black=32),500,root_skill=13400001,target_is_player=True,target_is_boss=False)
        self.assertEqual(q['after'],500)

    def drink(self,level=0,root=DRINK,**changes):
        args=dict(root_skill=root,learned_skills=[root],target=NPC,target_hp=(200,1000))
        args.update(changes);return original_drinking_quote(progress(rose=level),**args)
    def test_original_drinking_thresholds_are_twenty_twentyfour_and_thirty(self):
        for level,threshold,deco in((0,200,None),(27,200,None),(28,240,251023017),(31,240,251023017),(32,300,251023018)):
            q=self.drink(level,target_hp=(threshold,1000));ops=q['precast_operations']
            self.assertEqual([(o['function'],o['arguments'][:3])for o in ops],
                [('ModifyEventSkill',['CritRatio','Add','999']),('ModifyEventSkill',['TotalDamage','Mul','1'])])
            self.assertEqual(q['owned_decorators'],[]if deco is None else[deco])
            self.assertEqual(self.drink(level,target_hp=(threshold+1,1000))['precast_operations'],[])
        #032 is the original30% gate, not the prose-derived26% approximation.
        self.assertTrue(self.drink(32,target_hp=(299,1000))['precast_operations'])
    def test_original_drinking_target_group_exclusions_are_preserved(self):
        self.assertEqual(self.drink(32,target_buff_groups=[151110])['precast_operations'],[])
        for excluded in(151110,153068,153070):
            q=self.drink(32,root=15314001,target_buff_groups=[excluded])
            self.assertEqual(q['precast_operations'],[])
    def test_original_drinking_rage_branch_needs_real_rage_not_unknown_zero(self):
        args=dict(resolved_skill=11160902,target_buff_groups=[151110],target_hp=(900,1000))
        self.assertEqual(self.drink(32,root=11160901,**args)['precast_operations'],[])
        q=self.drink(32,root=11160901,target_rage=(20,100),**args)
        self.assertEqual(len(q['precast_operations']),2)
        self.assertEqual(self.drink(32,root=11160901,target_rage=(21,100),**args)['precast_operations'],[])
    def test_original_drinking_child_selection_does_not_sum_siblings(self):
        self.assertEqual(self.drink(32,root=11118001)['precast_operations'],[])
        q=self.drink(32,root=11118001,resolved_skill=11118101)
        self.assertEqual(len(q['precast_operations']),2)
        self.assertEqual(self.drink(32,root=11118001,resolved_skill=11118411)['precast_operations'],[])
        with self.assertRaisesRegex(PassiveRejected,'foreign'):
            self.drink(32,root=11118001,resolved_skill=17121901)
    def test_original_drinking_conditional_logic_remains_separate_damage_operations(self):
        q=self.drink(32,root=20002001)
        self.assertEqual(len(q['precast_operations']),1)
        self.assertEqual(q['logic_operations'][0]['function'],'DoDamage')
        self.assertEqual(q['logic_operations'][0]['arguments'][:3],['ROD','0.46','16'])
        self.assertNotIn('damage_multiplier',q);self.assertNotIn('new_hp',q)
        self.assertEqual(self.drink(32,root=20002001,target_hp=(301,1000))['logic_operations'],[])
    def test_original_drinking_mutually_exclusive_decorators_and_unlearned_reject(self):
        with self.assertRaisesRegex(PassiveRejected,'conflicting'):
            self.drink(32,owned_decorators=[251023017])
        with self.assertRaisesRegex(PassiveRejected,'root_not_learned'):self.drink(32,learned_skills=[])
        with self.assertRaisesRegex(PassiveRejected,'not_original_drinking'):self.drink(32,root=17101001)
    def test_all_original_drinking_definitions_evaluate_bounded_predicates(self):
        roots=[r['skill_id']for r in resources()['drinking_roots']]
        edges=resources()['drinking_native']['edges'];covered=set()
        for root in roots:
            descendants={root}
            for _ in range(8):descendants|={e['child']for e in edges if e['parent']in descendants}
            for skill in descendants:
                for level in(0,28,32):
                    q=self.drink(level,root=root,resolved_skill=skill)
                    self.assertTrue(q['original_operations'])
                covered.add(skill)
        self.assertEqual(len(covered),28)
    def test_original_concentrate_cost_bands_evaluate_once_without_double_reduction(self):
        self.assertEqual(original_concentrate_cost([])['cost'],500)
        for sid in range(20268201,20268217):
            cost=500-75*max(0,(sid-20268200)//4)
            self.assertEqual(original_concentrate_cost([sid])['cost'],cost)
        with self.assertRaisesRegex(PassiveRejected,'conflicting'):
            original_concentrate_cost([20268204,20268208])
    def test_native_black_persist_attack_is_exact_per_rank_and_applied_only_once(self):
        from native_dungeon_damage import Combatant,CombatStats
        for level,outer,inner in((1,1000,500),(16,4000,2000),(17,4250,2125),(32,8000,4000)):
            data=progress(black=level);spec=effects(data)
            self.assertEqual(spec['concentrate_attack_add']['WaigongAtkMin'],outer)
            self.assertEqual(spec['concentrate_attack_add']['NeigongAtkMax'],inner)
        caster=Combatant(ACTOR,'player',500,1000,stats=CombatStats(external_attack=(100,200),internal_attack=(50,100)))
        target=Combatant(PLAYER,'player',240,1000)
        terms=self.terms();result=apply_attack_terms(caster,target,terms)
        self.assertEqual(result.stats.external_attack,(8100,8200));self.assertEqual(result.stats.internal_attack,(4050,4100))
        self.assertEqual(caster.stats.external_attack,(100,200))
        with self.assertRaisesRegex(PassiveRejected,'already_applied'):apply_attack_terms(result,target,terms)
        with self.assertRaisesRegex(PassiveRejected,'foreign'):apply_attack_terms(caster,Combatant(NPC,'npc',240,1000),terms)
        q=adjusted_xp_cost(progress(black=32),500,root_skill=2110001,target_is_player=False,target_is_boss=False)
        self.assertEqual(q['after'],500)

if __name__=='__main__':unittest.main()
