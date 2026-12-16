"""Pure career0 behavior quotes; no game/process/Store effects."""
from pathlib import Path
import copy
import json
import sys
import unittest

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
import native_zhenwu_mechanics as zw

ACTOR=101;TARGET=202;SCOPE=(ACTOR,10001,'zhenwu-test',0)


def actions(plan,kind=None,feature=None):
    return [r for r in plan.actions if (kind is None or r['kind']==kind)and(feature is None or r.get('feature')==feature)]


class ZhenwuMechanicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[0]

    def profile(self,*kids):
        p=copy.deepcopy(self.base);p['_knack_deco_groups']=[zw.KNACK[k]for k in kids]
        p['deco_ids']=expand_groups(p['_knack_deco_groups']);return p

    def state(self):return dict(career_semantics={})

    def context(self,root=18109001,*,now=10.,flow=1,ordinal=1,**values):
        out=dict(scope=SCOPE,powers={0:(200,1000),1:(20,100),3:(0,100),9:(0,100),10:(0,3)},
            root=root,phase='actual-owned-phase',flow=flow,generation=1,ordinal=ordinal,
            event_id=f'{root}:{now}:{flow}:{ordinal}',target=TARGET,position=[0,0,0,0],killed=False,
            target_position=[100,0,0,0],now=now,accepted=True,hit=True,damage=20,
            target_count=1,target_is_player=False,target_is_boss=False,target_control_immune=False,
            attack_distance=100.,controlled=False,target_airborne=True,legacy_yin_gain_applied=True)
        out.update(values);return out

    def installed(self,plan,state,context,profile):
        self.assertTrue(plan.validate(profile,state,context))
        new=plan.install(state);powers=copy.deepcopy(context['powers']);powers.update(plan.power_changes())
        return new,powers

    def arm(self,profile=None):
        p=profile or self.profile();state=self.state();ctx=self.context();ctx['powers'][10]=(3,3)
        q=zw.evaluate('cast',p,state,ctx);new,powers=self.installed(q,state,ctx,p)
        return p,new,powers

    def array(self,*kids):
        p=self.profile(*kids);state=self.state();ctx=self.context(18109501)
        q=zw.evaluate('cast',p,state,ctx);new,powers=self.installed(q,state,ctx,p)
        return p,new,powers,q

    def guard(self,*kids,state=None,powers=None):
        p=self.profile(*kids);state=self.state()if state is None else state
        ctx=self.context(18110001)
        if powers is not None:ctx['powers']=powers
        q=zw.evaluate('cast',p,state,ctx);new,powers=self.installed(q,state,ctx,p)
        return p,new,powers,q

    def incoming(self,*,now=10.1,**values):
        defaults=dict(attacker=TARGET,attack_is_ranged=False,attacker_super_armor=False,
                      attacker_control_immune=False,pierces_immunity=False,counterable=True)
        defaults.update(values)
        return self.context(None,now=now,**defaults)

    def test_chongying_requires_three_yang_and_does_not_spend_until_next_skill(self):
        p=self.profile();state=self.state();ctx=self.context()
        with self.assertRaisesRegex(ValueError,'three'):zw.evaluate('cast',p,state,ctx)
        ctx['powers'][10]=(3,3);q=zw.evaluate('cast',p,state,ctx)
        self.assertEqual(q.power_changes(),{});self.assertEqual(state,self.state())
        self.assertIn('chongying_armed',q.install(state)['career_semantics']['0']['statuses'])

    def test_each_of_three_next_roots_consumes_exactly_three_and_removes_arm(self):
        for root in (18105001,18103001,18108001):
            with self.subTest(root=root):
                p,state,powers=self.arm();ctx=self.context(root,now=10.1,flow=2,powers=powers)
                q=zw.evaluate('cast',p,state,ctx);new,powers=self.installed(q,state,ctx,p)
                self.assertEqual(q.power_changes()[10],(0,3))
                self.assertNotIn('chongying_armed',new['career_semantics']['0']['statuses'])
                self.assertTrue(actions(q,'delegate_mechanic','chongying.delegate'))
                duplicate=zw.evaluate('cast',p,new,dict(ctx,powers=powers))
                self.assertTrue(duplicate.duplicate);self.assertEqual(duplicate.power_changes(),{})
                later=zw.evaluate('cast',p,new,self.context(root,now=11,flow=3,powers=powers))
                self.assertNotIn(10,later.power_changes())

    def test_chongying_daosheng_range_add_is_original_five_meters(self):
        p,state,powers=self.arm();q=zw.evaluate('cast',p,state,self.context(18105001,now=10.1,flow=2,powers=powers))
        self.assertEqual(actions(q,'selection_range_add')[0]['distance_cm'],500)

    def test_empowered_daosheng_suppresses_even_if_target_dingli_was_not_broken(self):
        p,state,powers=self.arm();ctx=self.context(18105001,now=10.1,flow=2,powers=powers)
        q=zw.evaluate('cast',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        q=zw.evaluate('hit',p,state,self.context(18105001,now=10.2,flow=2,powers=powers,target_dingli_broken=False))
        self.assertTrue(actions(q,'control','chongying.daosheng_suppress'))

    def test_empowered_weiming_only_modifies_actual_owned_shadow_coattack(self):
        p,state,powers=self.arm();ctx=self.context(18103001,now=10.1,flow=2,powers=powers)
        cast=zw.evaluate('cast',p,state,ctx);state,powers=self.installed(cast,state,ctx,p)
        hit=self.context(18102001,now=10.2,flow=3,powers=powers,driver_parent_root=18103001,
            driver_parent_flow=2,driver_parent_generation=1,shadow_hit=True)
        q=zw.evaluate('before_damage',p,state,hit)
        self.assertEqual(q.modifiers['damage_multiplier'],2.)
        bad=dict(hit,shadow_hit=False)
        with self.assertRaisesRegex(ValueError,'owned shadow'):zw.evaluate('before_damage',p,state,bad)

    def test_empowered_heguang_distance_bonus_is_bounded_explicit_local_formula(self):
        p,state,powers=self.arm();ctx=self.context(18108001,now=10.1,flow=2,powers=powers)
        cast=zw.evaluate('cast',p,state,ctx);state,powers=self.installed(cast,state,ctx,p)
        from native_player_combat_heguang import EMPOWERED_IMPACT_RANGE_CM
        maximum=EMPOWERED_IMPACT_RANGE_CM
        ctx=self.context(18108001,now=10.2,flow=2,powers=powers,attack_distance=maximum/2)
        q=zw.evaluate('before_damage',p,state,ctx)
        self.assertAlmostEqual(q.modifiers['damage_multiplier'],1.5)
        self.assertIn('offline_distance_linear_1_to_2;not_original_formula',q.handled)
        with self.assertRaisesRegex(ValueError,'distance'):zw.evaluate('before_damage',p,state,dict(ctx,attack_distance=None))

    def test_empowered_last_phase_knockup_requires_actual_last_fact(self):
        p,state,powers=self.arm();ctx=self.context(18108001,now=10.1,flow=2,powers=powers)
        q=zw.evaluate('cast',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        q=zw.evaluate('hit',p,state,self.context(18108001,now=10.2,flow=2,powers=powers,last_phase=True))
        launch,=actions(q,'control','chongying.heguang_last')
        self.assertEqual((launch['control'],launch['seconds']),('knockup',1.2))

    def test_array_original_ten_second_charge_twenty_second_wait_and_full_yin_yang(self):
        p,state,powers,q=self.array()
        self.assertEqual(actions(q,'cooldown')[0]['delta_ms'],-7000)
        status=state['career_semantics']['0']['statuses']['shouzhong_array']
        self.assertEqual((status['ready_at'],status['until']),(20.,40.))
        ctx=self.context(None,now=20.,powers=powers)
        q=zw.evaluate('tick',p,state,ctx)
        self.assertEqual(q.power_changes()[9],(100,100));self.assertEqual(q.power_changes()[10],(3,3))
        self.assertNotIn('shouzhong_array',q.install(state)['career_semantics']['0']['statuses'])

    def test_array_wait_expiry_and_unknown_or_different_layer_geometry_do_not_refill(self):
        p,state,powers,_=self.array()
        for position in (None,[0,0,0,1],[401,0,0,0]):
            q=zw.evaluate('tick',p,state,self.context(None,now=20,powers=powers,position=position))
            self.assertNotIn(9,q.power_changes());self.assertNotIn(10,q.power_changes())
        q=zw.evaluate('tick',p,state,self.context(None,now=40,powers=powers))
        self.assertNotIn(9,q.power_changes());self.assertTrue(actions(q,'remove_area_marker'))

    def test_base_and_all_array_forms_can_finish_early_and_get_twenty_seconds(self):
        for kids in ((),(45002,),(45003,),(45004,)):
            with self.subTest(kids=kids):
                p,state,powers,_=self.array(*kids)
                q=zw.evaluate('cast',p,state,self.context(18109501,now=12,flow=2,powers=powers))
                status=q.install(state)['career_semantics']['0']['statuses']['shouzhong_array']
                self.assertEqual((status['ready_at'],status['until']),(12,32))
                self.assertTrue(actions(q,'allow_recast','shouzhong.early'))

    def test_fast_dingli_only_ticks_once_observed_second_without_catchup(self):
        for kids,expected in (((),10),((45002,),13)):
            with self.subTest(kids=kids):
                p,state,powers,_=self.array(*kids);powers[3]=(0,100)
                ctx=self.context(None,now=15.,powers=powers)
                q=zw.evaluate('tick',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
                self.assertEqual(q.power_changes()[3],(expected,100))
                if kids:self.assertIn('LOCAL:shouzhong.wuqu_dingli_rate=base*1.33',q.handled)
                q=zw.evaluate('tick',p,state,self.context(None,now=15.2,powers=powers))
                self.assertNotIn(3,q.power_changes())

    def test_array_qisha_disables_dingli_and_requests_original_damage_range(self):
        p,state,powers,_=self.array(45003)
        ctx=self.context(None,now=11.,powers=powers)
        q=zw.evaluate('tick',p,state,ctx)
        self.assertNotIn(3,q.power_changes())
        a=actions(q,'periodic_area_damage')[0]
        self.assertEqual((a['coefficient_from_root'],a['multiplier'],a['radius_cm']),(18109501,.2,800))
        self.assertEqual(a['determination_multiplier'],0)
        self.assertEqual(a['shouzhong_cast'],state['career_semantics']['0']['statuses']['shouzhong_array']['cast_key'])

    def test_injury_reversal_requires_actual_presence_amount_and_has_expiry(self):
        p=self.profile();state=self.state();ctx=self.context(18109501,internal_injury_present=True,
            internal_injury_attack_delta=20,internal_injury_buff_id=999)
        q=zw.evaluate('cast',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        self.assertEqual(actions(q,'remove_owned_debuff')[0]['buff_id'],999)
        active=zw.evaluate('before_damage',p,state,self.context(18101001,now=11,powers=powers))
        self.assertEqual(active.modifiers['internal_attack_add'],20)
        expired=zw.evaluate('before_damage',p,state,self.context(18101001,now=16,powers=powers))
        self.assertNotIn('internal_attack_add',expired.modifiers)

    def test_near_counter_absorbs_restores_once_and_opens_one_pursuit(self):
        p,state,powers,_=self.guard();ctx=self.incoming(powers=powers)
        q=zw.evaluate('incoming',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        self.assertEqual(q.modifiers['damage_multiplier'],0)
        self.assertTrue(actions(q,'prevent_damage','shangshan.guard')[0]['owner_must_bypass_minimum_damage_floor'])
        self.assertEqual(q.power_changes()[3],(50,100))
        self.assertTrue(actions(q,'delegate_mechanic','shangshan.counter'))
        self.assertTrue(actions(q,'control','shangshan.counter_control'))
        later=zw.evaluate('incoming',p,state,self.incoming(now=10.2,powers=powers,event_id='second-attacker-event'))
        self.assertNotIn(3,later.power_changes());self.assertFalse(actions(later,'delegate_mechanic','shangshan.counter'))
        ctx=self.context(18110001,now=11,flow=2,powers=powers,pursuit_owner_eligible=True)
        pursue=zw.evaluate('cast',p,state,ctx)
        self.assertEqual(pursue.power_changes()[3],(100,100))
        self.assertNotIn('shangshan_pursuit',pursue.install(state)['career_semantics']['0']['statuses'])

    def test_ranged_counter_opens_pursuit_without_faking_near_counter(self):
        p,state,powers,_=self.guard()
        q=zw.evaluate('incoming',p,state,self.incoming(powers=powers,attack_is_ranged=True,attack_distance=2000))
        self.assertTrue(actions(q,'allow_recast','shangshan.pursuit_window'))
        self.assertFalse(actions(q,'delegate_mechanic','shangshan.counter'))

    def test_missing_or_false_counterability_never_grants_near_counter_or_pursuit(self):
        p,state,powers,_=self.guard()
        for counterable in (None,False):
            with self.subTest(counterable=counterable):
                q=zw.evaluate('incoming',p,state,self.incoming(powers=powers,counterable=counterable))
                self.assertFalse(actions(q,'delegate_mechanic','shangshan.counter'))
                self.assertFalse(actions(q,'allow_recast','shangshan.pursuit_window'))
                self.assertEqual(q.modifiers['damage_multiplier'],0)

    def test_superarmor_counter_has_two_times_damage_and_delegated_original_backstep(self):
        p,state,powers,_=self.guard();ctx=self.incoming(powers=powers,attacker_super_armor=True,attacker_control_immune=True)
        q=zw.evaluate('incoming',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        self.assertTrue(actions(q,'delegate_mechanic','shangshan.jingangsui_backstep'))
        q=zw.evaluate('before_damage',p,state,self.context(18110001,now=10.2,powers=powers,is_counterattack=True))
        self.assertEqual(q.modifiers['damage_multiplier'],2.)

    def test_counter_and_pursuit_expiry_or_missing_owner_facts_never_grant_effects(self):
        p,state,powers,_=self.guard()
        q=zw.evaluate('incoming',p,state,self.incoming(now=11,powers=powers))
        self.assertNotIn('damage_multiplier',q.modifiers)
        q=zw.evaluate('incoming',p,state,self.incoming(powers=powers,pierces_immunity=None))
        self.assertNotIn('damage_multiplier',q.modifiers);self.assertTrue(actions(q,'defer_mechanic'))
        q=zw.evaluate('incoming',p,state,self.incoming(powers=powers))
        state,powers=self.installed(q,state,self.incoming(powers=powers),p)
        with self.assertRaisesRegex(ValueError,'geometry/admission'):
            zw.evaluate('cast',p,state,self.context(18110001,now=11,flow=2,powers=powers))

    def test_inside_array_counter_clears_suppression_and_does_not_offer_second_stage(self):
        p,state,powers,_=self.array()
        ctx=self.context(18110001,now=10.1,flow=2,powers=powers,controlled=True)
        q=zw.evaluate('cast',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        self.assertTrue(actions(q,'clear_control','shangshan.array'))
        self.assertTrue(actions(q,'control_area','shangshan.array'))
        q=zw.evaluate('incoming',p,state,self.incoming(now=10.2,powers=powers))
        self.assertFalse(actions(q,'allow_recast','shangshan.pursuit_window'))
        self.assertNotIn('shangshan_pursuit',q.install(state)['career_semantics']['0']['statuses'])

    def test_actual_queyin_hit_gains_ten_once_per_phase_not_per_aoe_target(self):
        for root in (18101001,18105001,18108001):
            with self.subTest(root=root):
                p=self.profile();state=self.state();ctx=self.context(root)
                q=zw.evaluate('hit',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
                self.assertEqual(q.power_changes()[9],(10,100))
                same=zw.evaluate('hit',p,state,dict(ctx,powers=powers,target=303,event_id='another-target'))
                self.assertNotIn(9,same.power_changes())
                with self.assertRaisesRegex(ValueError,'actual'):zw.evaluate('hit',p,self.state(),dict(ctx,hit=False))

    def test_wuji_old_cost_gain_is_not_duplicated_and_explicit_owner_transfer_can_use_hit_gate(self):
        p=self.profile();state=self.state();ctx=self.context(18114001)
        q=zw.evaluate('hit',p,state,ctx);self.assertNotIn(9,q.power_changes())
        q=zw.evaluate('hit',p,state,dict(ctx,legacy_yin_gain_applied=False))
        self.assertEqual(q.power_changes()[9],(10,100))

    def test_heguang_shadow_imparts_dingli_and_leaves_yang_to_launch_owner(self):
        p=self.profile();state=self.state();ctx=self.context(18102001,driver_parent_root=18108001)
        q=zw.evaluate('cast',p,state,ctx)
        self.assertTrue(actions(q,'delegate_mechanic','driver.existing'))
        for ordinal in range(1,7):
            ctx=self.context(18102001,now=10+ordinal*.1,ordinal=ordinal,driver_parent_root=18108001,shadow_hit=True)
            if ordinal>1:ctx['powers']=powers
            q=zw.evaluate('hit',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
            self.assertNotIn(10,q.power_changes())
            self.assertEqual(powers[3],(ordinal*5,ctx['powers'][3][1]))
        self.assertEqual(powers[10],(0,3))

    def test_driver_other_parents_gain_only_one_yang_per_actual_cast(self):
        for parent in (18101001,18103001,18105001):
            p=self.profile();state=self.state();ctx=self.context(18102001,driver_parent_root=parent,shadow_hit=True)
            q=zw.evaluate('hit',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
            self.assertEqual(q.power_changes()[10],(1,3))
            later=zw.evaluate('hit',p,state,dict(ctx,powers=powers,ordinal=2,event_id='next-impact'))
            self.assertNotIn(10,later.power_changes())

    def test_driver_explicit_local_cost_or_existing_cost_is_not_duplicated(self):
        p=self.profile();state=self.state();ctx=self.context(18102001,driver_parent_root=18101001,
            legacy_driver_yin_cost_applied=False,explicit_local_driver_yin_cost=20)
        with self.assertRaisesRegex(ValueError,'Insufficient'):zw.evaluate('cast',p,state,ctx)
        ctx['powers'][9]=(50,100)
        q=zw.evaluate('cast',p,state,ctx);self.assertEqual(q.power_changes()[9],(30,100))
        existing=zw.evaluate('cast',p,state,dict(ctx,legacy_driver_yin_cost_applied=True))
        self.assertNotIn(9,existing.power_changes())
        self.assertTrue(actions(existing,'delegate_mechanic','driver.yin_cost'))

    def test_base_heguang_first_actual_shadow_strike_knocks_down_without_inventing_hits(self):
        p=self.profile();q=zw.evaluate('hit',p,self.state(),self.context(18102001,
            driver_parent_root=18108001,shadow_hit=True,ordinal=1))
        self.assertTrue(actions(q,'control','heguang.first'))
        self.assertNotIn(10,q.power_changes())

    def test_heguang_wuqu_nine_and_qisha_bonus_only_on_npc_shadows(self):
        for kid,count in ((44902,9),(44903,6),(44904,1)):
            p=self.profile(kid)
            q=zw.evaluate('cast',p,self.state(),self.context(18102001,driver_parent_root=18108001))
            self.assertEqual(actions(q,'delegate_mechanic','heguang.driver_count')[0]['count'],count)
        pojun=self.profile(44904)
        q=zw.evaluate('cast',pojun,self.state(),self.context(
            18102001,driver_parent_root=18108001,heguang_driver_empowered=True))
        self.assertEqual(actions(q,'delegate_mechanic','heguang.driver_count')[0]['count'],9)
        p=self.profile(44903)
        for player,expected in ((False,2.),(True,None),(None,None)):
            ctx=self.context(18102001,driver_parent_root=18108001,shadow_hit=True,target_is_player=player)
            q=zw.evaluate('before_damage',p,self.state(),ctx)
            self.assertEqual(q.modifiers.get('hp_damage_multiplier'),expected)

    def test_daosheng_three_forms_no_block_wuji_eligibility_and_twenty_second_block(self):
        p=self.profile(44502);state=self.state();ctx=self.context(18105001)
        q=zw.evaluate('hit',p,state,ctx)
        self.assertEqual(actions(q,'debuff','daosheng.wuqu')[0]['seconds'],3)
        p=self.profile(44503);ctx=self.context(18102001,driver_parent_root=18105001,shadow_hit=True,target_super_armor=True,target_generation=7)
        q=zw.evaluate('hit',p,self.state(),ctx);state,powers=self.installed(q,self.state(),ctx,p)
        valid=zw.evaluate('cast',p,state,self.context(18114001,now=11,flow=2,powers=powers,target_airborne=False,target_generation=7))
        self.assertTrue(actions(valid,'delegate_mechanic','wuji.legacy_yin'))
        for now,generation in ((16,7),(11,8)):
            with self.assertRaisesRegex(ValueError,'airborne'):
                zw.evaluate('cast',p,state,self.context(18114001,now=now,flow=2,powers=powers,target_airborne=False,target_generation=generation))
        p=self.profile(44504);state=self.state();ctx=self.context(18105001,drinking_triggered=True)
        q=zw.evaluate('hit',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        q=zw.evaluate('incoming',p,state,self.incoming(now=29,powers=powers))
        self.assertEqual(q.modifiers['block_chance_override'],1)
        expired=zw.evaluate('incoming',p,state,self.incoming(now=30,powers=powers))
        self.assertNotIn('block_chance_override',expired.modifiers)

    def test_daosheng_broken_target_suppression_and_actual_elite_kill_reset(self):
        p=self.profile();ctx=self.context(18105001,target_dingli_broken=True,killed=True,target_is_elite=True)
        q=zw.evaluate('hit',p,self.state(),ctx)
        self.assertTrue(actions(q,'control','daosheng.suppress'))
        self.assertEqual(actions(q,'cooldown')[0]['skill'],18105001)
        self.assertTrue(actions(q,'cooldown')[0]['reset'])
        self.assertTrue(actions(q,'delegate_mechanic','daosheng.drinking_kill')[0]['amounts_not_invented'])
        unknown=zw.evaluate('hit',p,self.state(),dict(ctx,target_is_elite=None,target_dingli_broken=False))
        self.assertFalse(actions(unknown,'cooldown'))
        self.assertTrue(actions(unknown,'defer_mechanic','daosheng.drinking_kill'))

    def test_current_description_longzhu_does_not_grant_unproved_air_admission(self):
        p=self.profile()
        for root in (18101001,18112101):
            with self.subTest(root=root):
                q=zw.evaluate('hit',p,self.state(),self.context(root,last_phase=False))
                lease=actions(q,'target_stat_modifier','longzhu.external_defense')[0]
                self.assertEqual(lease['modifiers'],{'external_defense_multiplier':.91})
                self.assertEqual(lease['seconds'],6)
        q=zw.evaluate('hit',p,self.state(),self.context(18103001))
        lease=actions(q,'stat_lease','longzhu.hit_rate')[0]
        self.assertEqual(lease['modifiers'],{'hit_rate_add':.09});self.assertEqual(lease['seconds'],2)
        q=zw.evaluate('hit',p,self.state(),self.context(18108001))
        self.assertEqual(q.power_changes()[3],(5,100))
        q=zw.evaluate('cast',p,self.state(),self.context(18103001,target_airborne=True))
        self.assertFalse(actions(q,'add_buff'));self.assertFalse(actions(q,'allow_air_cast'))

    def test_wuji_three_forms_and_base_airborne_guard(self):
        for kid in (44702,44703,44704):
            p=self.profile(kid);q=zw.evaluate('before_damage',p,self.state(),self.context(18114001))
            if kid==44702:
                self.assertNotIn('dingli_damage_multiplier',q.modifiers)
                cast=zw.evaluate('cast',p,self.state(),self.context(18114001,target_airborne=True))
                own=cast.install(self.state())['career_semantics']['0']['statuses']
                self.assertEqual(own[zw.WUJI_WEIMING_RANGE_STATUS],dict(started=10.,until=12.5,source=18114001))
            elif kid==44703:
                self.assertFalse(actions(q,'delegate_mechanic','wuji.qisha'))
                self.assertEqual(q.modifiers['hp_damage_multiplier'],2.)
                self.assertIn('LOCAL:wuji.qisha_npc_hp_damage=2x;not-original-coefficient',q.handled)
                player=zw.evaluate('before_damage',p,self.state(),self.context(18114001,target_is_player=True))
                self.assertNotIn('hp_damage_multiplier',player.modifiers)
                unknown=zw.evaluate('before_damage',p,self.state(),self.context(18114001,target_is_player=None))
                self.assertNotIn('hp_damage_multiplier',unknown.modifiers)
                self.assertTrue(actions(unknown,'defer_mechanic','wuji.qisha_npc_damage'))
            else:
                self.assertNotIn('damage_multiplier',q.modifiers)
                self.assertTrue(actions(q,'delegate_mechanic','wuji.pojun_drinking'))
        with self.assertRaisesRegex(ValueError,'airborne'):
            zw.evaluate('cast',self.profile(),self.state(),self.context(18114001,target_airborne=None))

    def test_guixuan_three_forms_reading_control_motion_duration_and_damage(self):
        p=self.profile(44102);q=zw.evaluate('before_damage',p,self.state(),self.context(18112101,
            reading_time_scalar_applied=False,reading_time_base_ms=1000))
        self.assertEqual(q.modifiers['reading_time_ms'],700)
        q=zw.evaluate('before_damage',p,self.state(),self.context(18112101,reading_time_scalar_applied=True))
        self.assertNotIn('reading_time_ms',q.modifiers)
        q=zw.evaluate('hit',p,self.state(),self.context(18112101))
        self.assertEqual(actions(q,'control','guixuan.wuqu_first')[0]['control'],'suppression')
        p=self.profile(44103);q=zw.evaluate('cast',p,self.state(),self.context(18112101))
        self.assertTrue(actions(q,'delegate_mechanic','guixuan.qisha_motion'))
        p=self.profile(44104);q=zw.evaluate('cast',p,self.state(),self.context(18112101))
        self.assertEqual(actions(q,'authorized_effect_duration')[0]['seconds'],4)
        q=zw.evaluate('before_damage',p,self.state(),self.context(18112101))
        self.assertEqual(q.modifiers['damage_multiplier'],1)
        q=zw.evaluate('hit',p,self.state(),self.context(18112101))
        self.assertFalse(actions(q,'control'))

    def test_guixuan_pojun_damage_uses_only_authorized_local_player_tiers(self):
        p=self.profile(44104)
        for players,expected in ((0,1),(1,1),(2,1.1),(3,1.3),(4,1.4),(5,1.6),
                                 (6,1.7),(7,2.1),(8,2.2),(9,2.3),(10,2.4),(11,2.5),(12,2.5)):
            with self.subTest(players=players):
                self.assertAlmostEqual(zw.guixuan_pojun_multiplier(players),expected)
                q=zw.evaluate('before_damage',p,self.state(),self.context(18112101,target_player_count=players))
                self.assertAlmostEqual(q.modifiers['damage_multiplier'],expected)
                self.assertIn('LOCAL:guixuan.pojun_player_count=fusion_pojun_tiers;not-original-coefficient',q.handled)

    def test_guixuan_pojun_preserves_physical_charge_and_extended_duration(self):
        from native_career_description_selection import guixuan_wave_count
        data=json.loads((CORE/'static/knack/deco_groups.json').read_text(encoding='utf8'))
        self.assertEqual(data['groups']['18112300'],[18112300,18112301,18112302,18112303,18112304])
        duration=data['definitions']['18112301'];charge=data['definitions']['18112302']
        for row,group,value in ((duration,'18112401',1000),(charge,'18112201',-300)):
            self.assertEqual((row['fields'],row['type'],row['level_group_ids'],row['numeric_prefix']['cast_length']),
                             ([1],0,[group],value))
        for kids,waves in (((),4),((44102,),4),((44103,),5),((44104,),5)):
            with self.subTest(kids=kids):
                p=self.profile(*kids)
                self.assertEqual(guixuan_wave_count(p),waves)
                q=zw.evaluate('cast',p,self.state(),self.context(18112101))
                self.assertEqual(actions(q,'authorized_effect_duration')[0]['seconds'],waves-1)

    def test_passive_three_current_knacks_and_per_yang_five_percent_outer_defense(self):
        p=self.profile();ctx=self.incoming();ctx['powers'][10]=(3,3)
        q=zw.evaluate('incoming',p,self.state(),ctx)
        self.assertAlmostEqual(q.modifiers['physical_def_multiplier'],1.15)
        attack=self.context(18101001);attack['powers'][10]=(1,3)
        q=zw.evaluate('before_damage',self.profile(44302),self.state(),attack)
        self.assertEqual(q.modifiers['internal_attack_multiplier'],1.08)
        q=zw.evaluate('before_damage',self.profile(44303),self.state(),attack)
        self.assertEqual(q.modifiers['crit_add'],.08)
        q=zw.evaluate('incoming',self.profile(44304),self.state(),ctx)
        self.assertEqual(q.modifiers['neigong_def_multiplier'],1.03)

    def test_liyuan_original_four_second_control_inner_ten_tick_and_untriggered_ward(self):
        p=self.profile();state=self.state();ctx=self.context(18106001)
        q=zw.evaluate('cast',p,state,ctx);state,powers=self.installed(q,state,ctx,p)
        self.assertEqual(actions(q,'control_area','liyuan.control')[0]['seconds'],4)
        self.assertTrue(actions(q,'control_area','liyuan.control')[0]['disable_qinggong'])
        q=zw.evaluate('incoming',p,state,self.incoming(powers=powers,liyuan_guard_owned_active=True))
        self.assertEqual(q.modifiers['damage_multiplier'],0)
        q=zw.evaluate('tick',p,state,self.context(None,now=11,powers=powers))
        self.assertEqual(q.power_changes()[1],(30,100))
        q=zw.evaluate('tick',p,state,self.context(None,now=14,powers=powers))
        self.assertTrue(actions(q,'control_area','liyuan.finish'))
        self.assertNotIn(1,q.power_changes())

    def test_missing_immunity_never_implicitly_controls_and_existing_modifiers_do_not_double(self):
        ctx=self.context(18112101,target_control_immune=None)
        q=zw.evaluate('hit',self.profile(),self.state(),ctx)
        self.assertFalse(actions(q,'control'));self.assertTrue(actions(q,'defer_mechanic','guixuan.single'))
        q=zw.evaluate('before_damage',self.profile(44104),self.state(),dict(ctx,already_applied_features=['guixuan.pojun_damage']))
        self.assertNotIn('damage_multiplier',q.modifiers)
        q=zw.evaluate('hit',self.profile(),self.state(),dict(ctx,target_control_immune=False,target_count=True))
        self.assertFalse(actions(q,'control','guixuan.single'))

    def test_all_xp_costs_driver_packets_directions_and_base_damage_remain_delegated(self):
        p=self.profile();q=zw.evaluate('cast',p,self.state(),self.context(18117001))
        self.assertEqual(q.power_changes(),{});self.assertFalse(actions(q,'cast_skill'))
        self.assertTrue(actions(q,'delegate_mechanic','tiandi.xp'))
        q=zw.evaluate('cast',p,self.state(),self.context(18102001,driver_parent_root=18101001))
        item=actions(q,'delegate_mechanic','driver.existing')[0]
        self.assertTrue(item['keep_owned_direction']);self.assertTrue(item['keep_damage_owner'])
        self.assertFalse(item['new_child_permission'])

    def test_failure_quote_staleness_scope_profile_and_reset_are_safe(self):
        p=self.profile();state=self.state();ctx=self.context();ctx['powers'][10]=(3,3)
        before=copy.deepcopy((state,ctx,p));q=zw.evaluate('cast',p,state,ctx)
        self.assertEqual((state,ctx,p),before)
        changed=copy.deepcopy(ctx);changed['powers'][10]=(2,3)
        with self.assertRaises(ValueError):q.validate(p,state,changed)
        state,powers=self.installed(q,state,ctx,p)
        with self.assertRaisesRegex(ValueError,'scope changed'):
            zw.evaluate('tick',p,state,self.context(None,now=11,powers=powers,scope=(ACTOR,10002,'other',0)))
        other=self.profile(44302)
        with self.assertRaisesRegex(ValueError,'profile changed'):zw.evaluate('tick',other,state,self.context(None,now=11,powers=powers))
        state['career_semantics']['5']=dict(statuses={'foreign':dict(until=99)},once=[],counters={})
        q=zw.evaluate('reset',other,state,self.context(None,now=11,powers=powers))
        cleared=q.install(state)
        self.assertFalse(cleared['career_semantics']['0']['statuses'])
        self.assertEqual(cleared['career_semantics']['5'],state['career_semantics']['5'])
        self.assertEqual(q.power_changes(),{})

    def test_failed_existing_owner_io_does_not_install_armed_or_spent_state(self):
        p,state,powers=self.arm();before=copy.deepcopy((state,powers))
        ctx=self.context(18103001,now=10.1,flow=2,powers=powers)
        q=zw.evaluate('cast',p,state,ctx)
        def failed_owner_commit():
            q.validate(p,state,ctx)
            raise OSError('isolated owner durable commit failed')
        with self.assertRaises(OSError):failed_owner_commit()
        self.assertEqual((state,powers),before)
        retry=zw.evaluate('cast',p,state,ctx)
        self.assertFalse(retry.duplicate);self.assertEqual(retry.power_changes()[10],(0,3))

    def test_full_matrix_retains_thirteen_roots_eighteen_current_forms_and_partial_boundaries(self):
        matrix=json.loads((CORE/'static/skill_semantics/zhenwu_feature_matrix.json').read_text('utf8'))
        from native_fusion import options
        fusion_roots={r['target']for r in options(0)}
        self.assertEqual({r['root']for r in matrix['roots']},set(zw.ROOTS)-fusion_roots)
        self.assertEqual({r['knack_id']for r in matrix['knack_options']},set(zw.KNACK))
        self.assertEqual((matrix['root_count'],matrix['knack_count']),(13,18))
        for row in matrix['roots']:
            self.assertTrue(row['original_description']);self.assertTrue(row['features'])
            self.assertTrue(all(not f['live_validated']for f in row['features']))
        self.assertTrue(all(not r['live_validated']for r in matrix['knack_options']))
        daosheng={r['knack_id']:r for r in matrix['knack_options'] if r['knack_id'] in (44502,44503,44504)}
        self.assertEqual(set(daosheng),{44502,44503,44504})
        self.assertTrue(all(r['implementation']=='offline_validated' and not r['owner_materialization_required']
                            for r in daosheng.values()))
        rows=next(row['features'] for row in matrix['roots'] if row['root']==18109501)
        early=next(row for row in rows if row['feature']=='early_second_use')
        self.assertFalse(early['owner_materialization_required'])
        self.assertIn('PublicZhenwuArraySessionTests',early['behavior_test'])

    def test_dead_unlearned_wrong_career_or_unknown_hit_facts_do_not_grant_resources(self):
        p=self.profile();ctx=self.context();ctx['powers'][0]=(0,1000)
        with self.assertRaisesRegex(ValueError,'Dead'):zw.evaluate('cast',p,self.state(),ctx)
        p=self.profile();p['id']=5
        with self.assertRaisesRegex(ValueError,'career0'):zw.evaluate('cast',p,self.state(),self.context())
        p=self.profile();p['skills']=[]
        with self.assertRaisesRegex(ValueError,'Learned'):zw.evaluate('hit',p,self.state(),self.context(18101001))
        with self.assertRaisesRegex(ValueError,'actual'):zw.evaluate('hit',self.profile(),self.state(),self.context(18101001,hit=None))


if __name__=='__main__':unittest.main()
