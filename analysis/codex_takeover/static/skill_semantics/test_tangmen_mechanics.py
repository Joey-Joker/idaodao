"""Isolated career4 event-sequence/quote tests;no model/Store/process calls."""
from pathlib import Path
import copy,json,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
import native_tangmen_mechanics as tm

ACTOR=101;TARGET=202;PUPPET=0x1f000000000065;SCOPE=(ACTOR,10001,'tangmen-test',0)


def actions(q,kind=None,feature=None):
    return [x for x in q.actions if(kind is None or x['kind']==kind)and(feature is None or x.get('feature')==feature)]


class TangmenMechanicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[4]
    def profile(self,*kids):
        p=copy.deepcopy(self.base);p['_knack_deco_groups']=[tm.KNACK[k]for k in kids]
        p['deco_ids']=expand_groups(p['_knack_deco_groups']);return p
    def state(self):return dict(career_semantics={})
    def puppet(self,**updates):
        p=dict(actor=PUPPET,owner=ACTOR,scope=SCOPE,identity_verified=True,pose_fresh=True,
            state_verified=True,revision_kind='state_transition',revision=1,mode='placed',
            position=[200,0,0,0],ground_verified=True,arrived=True,displayed=False)
        p.update(updates);return p
    def ctx(self,root=None,*,now=10.,flow=1,ordinal=1,**values):
        c=dict(scope=SCOPE,powers={0:(100,1000),1:(50,100),3:(0,100),9:(100,200)},
            now=now,root=root,phase='actual-owned-phase',flow=flow,generation=1,ordinal=ordinal,
            event_id=f'{root}:{now}:{flow}:{ordinal}',target=TARGET,target_position=[200,0,0,0],
            position=[0,0,0,0],accepted=True,hit=True,damage=20,target_count=1,
            target_is_player=False,target_is_elite=False,target_control_immune=False,controlled=False,
            moving=False,in_battle=True,puppet=self.puppet(),jiqiao_restore_owner='existing',
            qianji_cost_owner='local',explicit_local_qianji_cost_per_tick=5,
            baotianxing_cost_owner='local',explicit_local_baotianxing_cost=40,
            explicit_local_injury_cap=5,explicit_local_injury_seconds=5)
        c.update(values);return c
    def install(self,q,p,state,ctx):
        self.assertTrue(q.validate(p,state,ctx));new=q.install(state)
        powers=copy.deepcopy(ctx['powers']);powers.update(q.power_changes());return new,powers
    def cast(self,root,*kids,**values):
        p=self.profile(*kids);state=self.state();ctx=self.ctx(root,**values)
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx);return p,state,powers,q
    def ready(self,*kids):
        p=self.profile(*kids);state=self.state();ctx=self.ctx(now=0.)
        q=tm.evaluate('tick',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        ctx=self.ctx(now=7.,powers=powers);q=tm.evaluate('tick',p,state,ctx)
        state,powers=self.install(q,p,state,ctx);return p,state,powers

    def test_placement_waits_for_original_owner_ground_and_actual_arrival(self):
        p,state,powers,q=self.cast(14110001,placement_owner_verified=True,requested_puppet_position=[300,0,0,0])
        self.assertNotIn('puppet_placed',state['career_semantics']['4']['statuses'])
        self.assertTrue(actions(q,'delegate_mechanic','puppet.place'))
        ctx=self.ctx(now=10.2,powers=powers,puppet=self.puppet(revision=2,position=[300,0,0,0]))
        q=tm.evaluate('tick',p,state,ctx)
        self.assertIn('puppet_placed',q.install(state)['career_semantics']['4']['statuses'])
        self.assertIn('puppet.arrived',q.handled)

    def test_no_guessed_position_old_revision_or_fake_ground_can_place(self):
        p=self.profile();state=self.state()
        for patch in [dict(placement_owner_verified=None),dict(placement_owner_verified=True,requested_puppet_position=[2300,0,0,0])]:
            with self.assertRaises(ValueError):tm.evaluate('cast',p,state,self.ctx(14110001,**patch))
        p,state,powers,_=self.cast(14110001,placement_owner_verified=True,requested_puppet_position=[300,0,0,0])
        for puppet in [self.puppet(position=[300,0,0,0]),self.puppet(revision=2,position=[900,0,0,0]),
                       self.puppet(revision=2,position=[300,0,0,0],ground_verified=False)]:
            q=tm.evaluate('tick',p,state,self.ctx(now=10.2,powers=powers,puppet=puppet))
            self.assertNotIn('puppet_placed',q.install(state)['career_semantics']['4']['statuses'])

    def test_placed_skills_reject_following_missing_or_unverified_native_state(self):
        for root in (14112001,14113001,14122001):
            for puppet in (self.puppet(mode='following'),self.puppet(mode='missing'),self.puppet(state_verified=False)):
                with self.subTest(root=root,mode=puppet['mode']):
                    with self.assertRaises(ValueError):tm.evaluate('cast',self.profile(),self.state(),self.ctx(root,puppet=puppet))

    def test_shape_twenty_seconds_three_uses_restore_forty_and_original_cd_reset(self):
        p,state,powers,q=self.cast(14109001)
        shape=state['career_semantics']['4']['statuses']['xingshen']
        self.assertEqual((shape['uses'],shape['until']),(3,30.))
        self.assertEqual(powers[9],(140,200));self.assertTrue(actions(q,'cooldown')[0]['reset'])
        replay=tm.evaluate('cast',p,state,self.ctx(14109001,now=10.1,powers=powers,target=303,event_id='same-owned-cast-new-target'))
        self.assertNotIn(9,replay.power_changes())

    def test_shape_uses_only_three_owned_coattacks_and_never_refreshes_duration(self):
        p,state,powers,_=self.cast(14109001)
        for index,root in enumerate((14101001,14103001,14114001,14119001),2):
            ctx=self.ctx(root,now=10+index*.1,flow=index,powers=powers,coattack_owner_admitted=True)
            q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
            self.assertEqual(bool(actions(q,'delegate_mechanic','shape.coattack')),index<5)
        self.assertNotIn('xingshen',state['career_semantics']['4']['statuses'])

    def test_unknown_coattack_admission_does_not_consume_or_reposition(self):
        p,state,powers,_=self.cast(14109001)
        q=tm.evaluate('cast',p,state,self.ctx(14101001,now=11,flow=2,powers=powers))
        self.assertEqual(q.install(state)['career_semantics']['4']['statuses']['xingshen']['uses'],3)
        self.assertFalse(actions(q,'delegate_mechanic','shape.reposition'))

    def test_star_rain_first_original_phase_injures_player_only_when_actual_coattack(self):
        p,state,powers,_=self.cast(14109001)
        ctx=self.ctx(14101001,now=11,flow=2,powers=powers,coattack_owner_admitted=True)
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        hit=self.ctx(14101001,now=11.1,flow=2,powers=powers,actual_skill_id=14101101,target_is_player=True)
        q=tm.evaluate('hit',p,state,hit)
        self.assertEqual(actions(q,'internal_injury')[0]['layers'],1)
        other=tm.evaluate('hit',p,state,dict(hit,target_is_player=False))
        self.assertFalse(actions(other,'internal_injury'))
        stage2=tm.evaluate('hit',p,state,dict(hit,actual_skill_id=14101201))
        self.assertFalse(actions(stage2,'internal_injury'))

    def test_baoyu_four_seconds_and_single_recast_requires_original_backward_motion(self):
        p,state,powers,q=self.cast(14103001)
        self.assertEqual(actions(q,'delegate_mechanic','baoyu.channel')[0]['interval_ms'],600)
        self.assertEqual(state['career_semantics']['4']['statuses']['baoyu']['until'],14.)
        with self.assertRaisesRegex(ValueError,'backward-jump'):
            tm.evaluate('cast',p,state,self.ctx(14103001,now=11,flow=2,powers=powers))
        ctx=self.ctx(14103001,now=11,flow=2,powers=powers,backstep_owner_verified=True,backstep_motion_token='original-owner-motion')
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertNotIn('baoyu',state['career_semantics']['4']['statuses'])
        damage=tm.evaluate('before_damage',p,state,self.ctx(14103001,now=11.1,flow=2,powers=powers,is_baoyu_recast_finisher=True))
        self.assertEqual(damage.modifiers['damage_multiplier'],1.5)

    def test_baoyu_qisha_and_pojun_request_only_puppet_with_qisha_npc_bonus(self):
        for kid,mode in ((43003,'puppet_only'),(43004,'puppet_only')):
            p,state,powers,q=self.cast(14103001,kid)
            self.assertEqual(actions(q,'delegate_mechanic','baoyu.channel')[0]['mode'],mode)
            ctx=self.ctx(14103001,now=10.1,powers=powers,damage_source='puppet',puppet_attack_proven=True)
            q=tm.evaluate('before_damage',p,state,ctx)
            self.assertEqual(q.modifiers.get('damage_multiplier',1),3 if kid==43003 else 1)
            if mode=='puppet_only':
                with self.assertRaisesRegex(ValueError,'body no longer'):tm.evaluate('before_damage',p,state,dict(ctx,damage_source='owner'))

    def test_baoyu_wuqu_blocks_one_incoming_then_transfers_without_rearming_immunity(self):
        p,state,powers,q=self.cast(14103001,43002)
        self.assertEqual(actions(q,'set_cooldown')[0]['total_ms'],15000)
        ctx=self.ctx(now=10.1,powers=powers,pierces_immunity=False,attacker=TARGET,attacker_control_immune=False)
        q=tm.evaluate('incoming',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(q.modifiers['damage_multiplier'],0)
        self.assertEqual(actions(q,'control','baoyu.wuqu_suppress')[0]['seconds'],1.5)
        self.assertEqual(actions(q,'internal_injury')[0]['layers'],2)
        again=tm.evaluate('incoming',p,state,self.ctx(now=10.2,powers=powers,pierces_immunity=False,attacker=TARGET))
        self.assertNotIn('damage_multiplier',again.modifiers)

    def test_baoyu_counter_missing_puppet_or_attacker_immunity_never_defaults_true(self):
        p,state,powers,_=self.cast(14103001,43002)
        missing=tm.evaluate('incoming',p,state,self.ctx(now=10.1,powers=powers,pierces_immunity=False,attacker=TARGET,puppet=None))
        self.assertNotIn('damage_multiplier',missing.modifiers)
        unknown=tm.evaluate('incoming',p,state,self.ctx(now=10.1,powers=powers,pierces_immunity=False,
            attacker=TARGET,attacker_control_immune=None,target_control_immune=False))
        self.assertFalse(actions(unknown,'control','baoyu.wuqu_suppress'))

    def test_qianji_initial_and_half_second_cost_are_one_resource_proposal_and_pay_receipts(self):
        p,state,powers,q=self.cast(14122001)
        self.assertEqual(powers[9],(95,200))
        token=actions(q,'delegate_mechanic','qianji.channel')[0]['initial_paid_tick_event_id']
        ctx=self.ctx(14122001,now=10.1,powers=powers,puppet_attack_proven=True,qianji_paid_tick_event_id=token)
        q=tm.evaluate('before_damage',p,state,ctx);self.assertFalse(q.modifiers)
        ctx=self.ctx(now=10.5,powers=powers);q=tm.evaluate('tick',p,state,ctx)
        self.assertEqual(q.power_changes()[9],(90,200));self.assertTrue(actions(q,'delegate_mechanic','qianji.tick'))
        state,powers=self.install(q,p,state,ctx)
        repeat=tm.evaluate('tick',p,state,dict(ctx,powers=powers))
        self.assertTrue(repeat.duplicate);self.assertNotIn(9,repeat.power_changes())

    def test_zero_or_unknown_resources_cannot_open_free_qianji_teleport(self):
        p=self.profile();ctx=self.ctx(14122001);ctx['powers'][9]=(0,200)
        with self.assertRaisesRegex(ValueError,'Insufficient'):tm.evaluate('cast',p,self.state(),ctx)
        with self.assertRaisesRegex(ValueError,'initial Qianji cost'):tm.evaluate('cast',p,self.state(),self.ctx(14122001,qianji_cost_owner=None))

    def test_qianji_counter_teleport_only_uses_fresh_puppet_destination_and_has_twentyfive_cd(self):
        p,state,powers,_=self.cast(14122001)
        ctx=self.ctx(14122001,now=10.2,flow=2,powers=powers,swap_owner_verified=True,swap_destination=[200,0,0,0])
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(actions(q,'set_cooldown')[0]['total_ms'],25000)
        self.assertEqual(actions(q,'delegate_mechanic','qianji.teleport')[0]['destination'],[200,0,0,0])
        self.assertTrue(actions(q,'allow_controlled_cast'))
        with self.assertRaisesRegex(ValueError,'post-teleport'):tm.evaluate('cast',p,state,self.ctx(14122001,now=11,flow=3,powers=powers))
        p,state,powers,_=self.cast(14122001)
        with self.assertRaisesRegex(ValueError,'destination differs'):
            tm.evaluate('cast',p,state,self.ctx(14122001,now=10.2,flow=2,powers=powers,swap_owner_verified=True,swap_destination=[999,0,0,0]))

    def test_qianji_insufficient_tick_stops_and_no_unpaid_or_wrong_cast_damage_is_admitted(self):
        p,state,powers,_=self.cast(14122001)
        powers[9]=(4,200);ctx=self.ctx(now=10.5,powers=powers)
        q=tm.evaluate('tick',p,state,ctx);self.assertNotIn('qianji',q.install(state)['career_semantics']['4']['statuses'])
        self.assertTrue(actions(q,'stop_owned_channel','qianji.empty'))
        with self.assertRaisesRegex(ValueError,'receipt'):
            tm.evaluate('before_damage',p,state,self.ctx(14122001,now=10.2,powers=powers,puppet_attack_proven=True))

    def test_display_is_noncombat_only_and_entering_combat_recalls_display_once(self):
        p=self.profile();state=self.state()
        with self.assertRaisesRegex(ValueError,'nonbattle'):tm.evaluate('cast',p,state,self.ctx(14108001))
        ctx=self.ctx(14108001,in_battle=False);q=tm.evaluate('cast',p,state,ctx)
        self.assertTrue(actions(q,'delegate_mechanic','puppet.display')[0]['show'])
        state,powers=self.install(q,p,state,ctx);ctx=self.ctx(now=11,powers=powers,puppet=self.puppet(displayed=True))
        q=tm.evaluate('tick',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertFalse(actions(q,'delegate_mechanic','puppet.battle_display_recall')[0]['show'])
        again=tm.evaluate('tick',p,state,self.ctx(now=11.1,powers=powers,puppet=self.puppet(displayed=True)))
        self.assertFalse(actions(again,'delegate_mechanic','puppet.battle_display_recall'))

    def test_substitute_two_seconds_original_cd_and_missing_puppet_never_refresh_immunity(self):
        p,state,powers,_=self.cast(14111001)
        self.assertEqual(state['career_semantics']['4']['statuses']['self_substitute']['until'],12.)
        q=tm.evaluate('incoming',p,state,self.ctx(now=11,powers=powers,pierces_immunity=False))
        self.assertEqual(q.modifiers['damage_multiplier'],0);self.assertTrue(actions(q,'prevent_control'))
        ctx=self.ctx(now=11.5,powers=powers,puppet=self.puppet(mode='missing'))
        q=tm.evaluate('tick',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(state['career_semantics']['4']['counters']['self_sub_ready_at'],44.)
        self.assertEqual(state['career_semantics']['4']['statuses']['self_substitute']['until'],12.)
        q=tm.evaluate('incoming',p,state,self.ctx(now=12,powers=powers,pierces_immunity=False))
        self.assertNotIn('damage_multiplier',q.modifiers)
        with self.assertRaisesRegex(ValueError,'cooldown'):tm.evaluate('cast',p,state,self.ctx(14111001,now=13,flow=2,powers=powers))

    def test_substitute_wuqu_and_pojun_cd_and_actual_control_fact(self):
        p,state,powers,q=self.cast(14111001,42902)
        self.assertEqual(actions(q,'set_cooldown')[0]['total_ms'],32000);self.assertEqual(powers[3],(0,100))
        self.assertTrue(actions(q,'clear_control','substitute.wuqu')[0]['remove_dingli_break'])
        p,state,powers,q=self.cast(14111001,42904,controlled=False)
        self.assertEqual(actions(q,'set_cooldown')[0]['total_ms'],19000)
        p,state,powers,q=self.cast(14111001,42904,controlled=None)
        self.assertEqual(actions(q,'set_cooldown')[0]['total_ms'],34000)

    def test_substitute_qisha_interrupts_body_baoyu_without_transfer_or_damage_bonus(self):
        p,state,powers,_=self.cast(14103001,42903)
        ctx=self.ctx(14111001,now=11,flow=2,powers=powers,baoyu_native_channel_active=True)
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertNotIn('baoyu',state['career_semantics']['4']['statuses'])
        self.assertTrue(actions(q,'stop_owned_channel','baoyu.substitute_interrupt'))
        self.assertFalse(actions(q,'delegate_mechanic','substitute.qisha'))
        self.assertTrue(actions(q,'delegate_motion','substitute.qisha_backstep'))
        with self.assertRaisesRegex(ValueError,'channel unavailable'):
            tm.evaluate('before_damage',p,state,self.ctx(14103001,now=11.1,powers=powers,damage_source='puppet',puppet_attack_proven=True))

    def test_substitute_pojun_auto_explosion_is_once_after_original_end_and_requires_actual_admission(self):
        p,state,powers,_=self.cast(14111001,42904)
        unknown=tm.evaluate('tick',p,state,self.ctx(now=12,powers=powers))
        self.assertFalse(actions(unknown,'delegate_mechanic','substitute.pojun_auto'))
        ctx=self.ctx(now=12,powers=powers,automatic_baotianxing_owner_admitted=True)
        q=tm.evaluate('tick',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(q.power_changes()[9],(60,200))
        self.assertTrue(actions(q,'delegate_mechanic','substitute.pojun_auto'))
        again=tm.evaluate('tick',p,state,self.ctx(now=12.1,powers=powers,automatic_baotianxing_owner_admitted=True))
        self.assertFalse(actions(again,'delegate_mechanic','substitute.pojun_auto'));self.assertNotIn(9,again.power_changes())

    def test_bind_five_seconds_and_original_thirty_meter_tether(self):
        p,state,powers,q=self.cast(14112001)
        self.assertEqual(actions(q,'control','bind.start')[0]['seconds'],5)
        self.assertEqual(actions(q,'control','bind.start')[0]['control'],'bind_no_movement_or_skills')
        q=tm.evaluate('tick',p,state,self.ctx(now=11,powers=powers,position=[-3001,0,0,0]))
        self.assertNotIn('bind',q.install(state)['career_semantics']['4']['statuses'])
        self.assertTrue(actions(q,'clear_owned_control','bind.cancel'))

    def test_binding_cancels_on_actual_puppet_or_coattack_skill_not_ordinary_dark_skill(self):
        p,state,powers,_=self.cast(14112001)
        ctx=self.ctx(14111001,now=11,flow=2,powers=powers)
        q=tm.evaluate('cast',p,state,ctx);self.assertTrue(actions(q,'clear_owned_control','bind.cancel'))
        normal=tm.evaluate('cast',p,state,self.ctx(14101001,now=11,flow=2,powers=powers))
        self.assertIn('bind',normal.install(state)['career_semantics']['4']['statuses'])

    def test_bind_wuqu_cd_delegated_and_actual_original_target_knocked_down_at_end(self):
        p,state,powers,q=self.cast(14112001,42702)
        self.assertEqual(actions(q,'delegate_mechanic','bind.wuqu_cd')[0]['delta_ms'],-3000)
        q=tm.evaluate('tick',p,state,self.ctx(now=15,powers=powers))
        self.assertTrue(actions(q,'control','bind.wuqu_end'))
        other=tm.evaluate('tick',p,state,self.ctx(now=15,powers=powers,target=303))
        self.assertFalse(actions(other,'control','bind.wuqu_end'))

    def test_bind_qisha_increases_actual_bound_target_damage_thirty_percent(self):
        p,state,powers,_=self.cast(14112001,42703,target_generation=11)
        q=tm.evaluate('before_damage',p,state,self.ctx(14119001,now=11,powers=powers,target_count=2,target_generation=11))
        self.assertEqual(q.modifiers['damage_multiplier'],1.2*1.3)
        other=tm.evaluate('before_damage',p,state,self.ctx(14119001,now=11,powers=powers,target=303,target_count=2,target_generation=11))
        self.assertEqual(other.modifiers['damage_multiplier'],1.2)

    def test_bind_pojun_spreads_after_one_second_to_actual_nonimmune_nearby_enemies_only(self):
        p,state,powers,_=self.cast(14112001,42704)
        enemies=[dict(actor=301,position=[250,0,0,0],alive=True,control_immune=False),
            dict(actor=302,position=[900,0,0,0],alive=True,control_immune=False),
            dict(actor=303,position=[250,0,0,0],alive=True,control_immune=None)]
        ctx=self.ctx(now=11,powers=powers,owned_enemies_verified=True,owned_nearby_enemies=enemies,explicit_local_bind_dot_damage=7)
        q=tm.evaluate('tick',p,state,ctx)
        self.assertEqual([a['target']for a in actions(q,'control','bind.pojun_spread')],[301])
        self.assertEqual({a['target']for a in actions(q,'owned_periodic_damage')},{TARGET,301})
        self.assertTrue(actions(q,'defer_mechanic','bind.pojun_spread'))

    def test_explosion_wuqu_cost_reduced_twenty_second_earlier_and_launch(self):
        p,state,powers,q=self.cast(14113001,42502)
        self.assertEqual(powers[9],(80,200))
        self.assertTrue(actions(q,'delegate_mechanic','explosion.phases')[0]['second_phase_earlier'])
        q=tm.evaluate('hit',p,state,self.ctx(14113001,now=10.2,powers=powers,is_second_phase=True))
        self.assertTrue(actions(q,'control','explosion.wuqu_launch'))

    def test_explosion_qisha_single_damage_requires_actual_accepted_puppet_lease(self):
        p,state,powers,_=self.cast(14113001,42503)
        ctx=self.ctx(14113001,now=10.1,powers=powers,puppet_attack_proven=True)
        q=tm.evaluate('before_damage',p,state,ctx);self.assertEqual(q.modifiers['damage_multiplier'],2.)
        with self.assertRaisesRegex(ValueError,'owned explosive'):
            tm.evaluate('before_damage',p,self.state(),ctx)

    def test_explosion_pojun_keeps_placement_and_reduces_ready_twice_per_actual_second_phase_target(self):
        p,state,powers,_=self.cast(14113001,42504)
        self.assertNotIn('placement_invalid_revision',state['career_semantics']['4']['counters'])
        ctx=self.ctx(14113001,now=10.1,powers=powers,is_second_phase=True)
        q=tm.evaluate('hit',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(state['career_semantics']['4']['counters']['ruyan_ready_at'],15.)
        again=tm.evaluate('hit',p,state,dict(ctx,powers=powers,event_id='repeated-same-target'))
        self.assertEqual(again.install(state)['career_semantics']['4']['counters']['ruyan_ready_at'],15.)
        other=tm.evaluate('hit',p,state,dict(ctx,powers=powers,target=303,event_id='other-target'))
        self.assertEqual(other.install(state)['career_semantics']['4']['counters']['ruyan_ready_at'],13.)

    def test_default_explosion_recall_blocks_stale_placed_snapshot_reuse(self):
        p,state,powers,_=self.cast(14113001)
        with self.assertRaisesRegex(ValueError,'awaiting actual recall'):
            tm.evaluate('cast',p,state,self.ctx(14112001,now=10.2,flow=2,powers=powers))

    def test_ruyan_seven_second_single_ready_and_enhanced_crit_single_target_double(self):
        p,state,powers=self.ready()
        ctx=self.ctx(14119001,now=7.1,flow=2,powers=powers)
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(state['career_semantics']['4']['counters']['ruyan_ready_at'],14.1)
        q=tm.evaluate('before_damage',p,state,self.ctx(14119001,now=7.2,flow=2,powers=powers))
        self.assertEqual(q.modifiers['crit_add'],.5);self.assertEqual(q.modifiers['damage_multiplier'],2.2)
        launch=tm.evaluate('hit',p,state,self.ctx(14119001,now=7.2,flow=2,powers=powers))
        self.assertTrue(actions(launch,'control','ruyan.enhanced_launch'))

    def test_ruyan_wuqu_six_seconds_preserves_root_enhanced_launch(self):
        p,state,powers=self.ready(42102)
        ctx=self.ctx(14119001,now=7.1,flow=2,powers=powers);q=tm.evaluate('cast',p,state,ctx)
        state,powers=self.install(q,p,state,ctx)
        self.assertEqual(state['career_semantics']['4']['counters']['ruyan_ready_at'],13.1)
        for count in (1,2):
            for broken in (True,False,None):
                q=tm.evaluate('hit',p,state,self.ctx(14119001,now=7.2,flow=2,powers=powers,
                    target_count=count,target_dingli_broken=broken))
                self.assertTrue(actions(q,'control','ruyan.enhanced_launch'))
        immune=tm.evaluate('hit',p,state,self.ctx(14119001,now=7.2,flow=2,powers=powers,target_control_immune=True))
        self.assertFalse(actions(immune,'control'));self.assertTrue(actions(immune,'control_resisted'))

    def test_ruyan_wuqu_initial_ready_boundary_is_six_seconds_without_accumulating_charges(self):
        p=self.profile(42102);state=self.state();ctx=self.ctx(now=0.)
        q=tm.evaluate('tick',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(state['career_semantics']['4']['counters']['ruyan_ready_at'],6)
        ctx=self.ctx(now=5.999,powers=powers);q=tm.evaluate('tick',p,state,ctx)
        state,powers=self.install(q,p,state,ctx)
        self.assertNotIn('ruyan_ready',state['career_semantics']['4']['statuses'])
        ctx=self.ctx(now=6.,powers=powers);q=tm.evaluate('tick',p,state,ctx)
        state,powers=self.install(q,p,state,ctx)
        self.assertIn('ruyan_ready',state['career_semantics']['4']['statuses'])
        ctx=self.ctx(now=60.,powers=powers);q=tm.evaluate('tick',p,state,ctx)
        state,powers=self.install(q,p,state,ctx)
        self.assertFalse(actions(q,'skill_ready'))
        ctx=self.ctx(14119001,now=60.1,flow=2,powers=powers)
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(state['career_semantics']['4']['counters']['ruyan_ready_at'],66.1)
        self.assertNotIn('ruyan_ready',state['career_semantics']['4']['statuses'])
        q=tm.evaluate('cast',p,state,self.ctx(14119001,now=60.2,flow=3,powers=powers))
        self.assertFalse(actions(q,'delegate_mechanic','ruyan.enhanced'))

    def test_ruyan_qisha_hit_reduces_timer_once_not_once_per_aoe_target(self):
        p,state,powers=self.ready(42103);ctx=self.ctx(14119001,now=7.1,flow=2,powers=powers)
        q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        ctx=self.ctx(14119001,now=7.2,flow=2,powers=powers);q=tm.evaluate('hit',p,state,ctx)
        state,powers=self.install(q,p,state,ctx)
        self.assertEqual(state['career_semantics']['4']['counters']['ruyan_ready_at'],11.1)
        again=tm.evaluate('hit',p,state,dict(ctx,powers=powers,target=303,event_id='new-target'))
        self.assertEqual(again.install(state)['career_semantics']['4']['counters']['ruyan_ready_at'],11.1)

    def test_ruyan_qisha_player_or_unknown_hit_does_not_consume_nonplayer_reduction(self):
        for kind in (True,None,0):
            with self.subTest(target_is_player=kind):
                p,state,powers=self.ready(42103)
                ctx=self.ctx(14119001,now=7.1,flow=2,powers=powers)
                q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
                ctx=self.ctx(14119001,now=7.2,flow=2,powers=powers,target_is_player=kind)
                q=tm.evaluate('hit',p,state,ctx);state,powers=self.install(q,p,state,ctx)
                self.assertEqual(state['career_semantics']['4']['counters']['ruyan_ready_at'],14.1)
                q=tm.evaluate('hit',p,state,dict(ctx,target=303,target_is_player=False,event_id='actual-npc'))
                self.assertEqual(q.install(state)['career_semantics']['4']['counters']['ruyan_ready_at'],11.1)

    def test_ruyan_pojun_six_per_unique_target_caps_thirty(self):
        p,state,powers=self.ready(42104);powers[9]=(0,200)
        ctx=self.ctx(14119001,now=7.1,flow=2,powers=powers);q=tm.evaluate('cast',p,state,ctx)
        state,powers=self.install(q,p,state,ctx)
        for target in range(201,208):
            ctx=self.ctx(14119001,now=7.2,flow=2,powers=powers,target=target,target_count=7)
            q=tm.evaluate('hit',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(powers[9],(30,200))
        replay=tm.evaluate('hit',p,state,dict(ctx,event_id='same-target-replay'))
        self.assertNotIn(9,replay.power_changes())

    def test_ruyan_pojun_requires_enhanced_multiple_actual_hits(self):
        for enhanced,count in ((False,2),(True,1),(True,0),(True,None),(True,True)):
            with self.subTest(enhanced=enhanced,target_count=count):
                p,state,powers=self.ready(42104)
                if not enhanced:
                    state['career_semantics']['4']['statuses'].pop('ruyan_ready')
                    state['career_semantics']['4']['counters']['ruyan_ready_at']=14.1
                ctx=self.ctx(14119001,now=7.1,flow=2,powers=powers)
                q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
                q=tm.evaluate('hit',p,state,self.ctx(14119001,now=7.2,flow=2,powers=powers,target_count=count))
                self.assertNotIn(9,q.power_changes())
                self.assertNotIn('ruyan.pojun_restore',q.handled)

    def test_fenghua_wuqu_crit_third_hit_readiness_and_pojun_drinking_refill(self):
        p=self.profile(42302);q=tm.evaluate('before_damage',p,self.state(),self.ctx(14114001))
        self.assertEqual(q.modifiers.get('damage_multiplier',1),1)
        self.assertEqual(q.modifiers['crit_add'],.25)
        for ordinal in (1,2):
            early=tm.evaluate('hit',p,self.state(),self.ctx(14114001,ordinal=ordinal))
            self.assertNotIn('ruyan_ready',early.install(self.state())['career_semantics']['4']['statuses'])
        q=tm.evaluate('hit',p,self.state(),self.ctx(14114001,ordinal=3))
        self.assertIn('ruyan_ready',q.install(self.state())['career_semantics']['4']['statuses'])
        p=self.profile(42304);q=tm.evaluate('before_damage',p,self.state(),self.ctx(14114001))
        self.assertEqual(q.modifiers['damage_multiplier'],1.5)
        q=tm.evaluate('hit',p,self.state(),self.ctx(14114001,drinking_triggered=True))
        self.assertEqual(q.power_changes()[9],(200,200))
        self.assertEqual({x['skill']for x in actions(q,'cooldown')},{14101001,14109001})

    def test_fenghua_wuqu_native_crit_owner_prevents_duplicate_bonus(self):
        p=self.profile(42302)
        q=tm.evaluate('before_damage',p,self.state(),self.ctx(14114001,
            already_applied_features=['fenghua.wuqu_crit']))
        self.assertNotIn('crit_add',q.modifiers)
        self.assertNotIn('damage_multiplier',q.modifiers)
        delegated=actions(q,'delegate_mechanic','fenghua.wuqu_crit')
        self.assertEqual(len(delegated),1);self.assertIs(delegated[0]['duplicate_apply'],False)

    def test_five_longtips_bind_exact_physical_rows_without_multiplying_repeated_text(self):
        rows=json.loads((CORE/'static/skill_semantics/knack_tail_material.json').read_bytes())['rows']
        groups=json.loads((CORE/'static/knack/deco_groups.json').read_bytes())['groups']
        expected=(
            (42102,[14119100,14119101],'武曲：强化·乳燕归巢准备所需时间降低1秒'),
            (42103,[14119200],'七杀：乳燕归巢命中非玩家目标后降低强化准备时间3秒'),
            (42104,[14119300],'破军：强化·乳燕归巢命中多个目标时恢复机巧（每命中一个目标，恢复6点，最多恢复30点）。'),
            (42302,[14114100,14114101,14114102],'武曲：风花饮月会心几率提高25%，第三击令乳燕归巢立刻获得强化'),
            (42303,[14114200,14114201,14114202],'七杀：风花饮月命中非玩家目标时会重置调息时间，但是无法再于移动中使用'))
        for kid,physical,tip in expected:
            with self.subTest(knack_id=kid):
                self.assertEqual(tm.KNACK[kid],physical[0])
                self.assertEqual(groups[str(physical[0])],physical)
                self.assertEqual(len(expand_groups([physical[0]])),len(physical))
                for sid in physical:
                    self.assertEqual(rows[str(sid)]['tail']['tips'],tip)
                    self.assertTrue(rows[str(sid)]['sources'])
        roots=json.loads((CORE/'static/skills/description_lua_audit.json').read_bytes())['rows']
        root,=[r for r in roots if r['id']==14119001]
        self.assertIn('该技能每7秒会被强化一次',root['detailed'])
        self.assertIn('会心一击几率提升50%，命中目标时造成击飞效果',root['detailed'])

    def test_fenghua_qisha_npc_hit_resets_cd_and_forbids_unknown_or_actual_movement(self):
        p=self.profile(42303);state=self.state()
        for moving in (True,None):
            with self.assertRaisesRegex(ValueError,'forbids'):tm.evaluate('cast',p,state,self.ctx(14114001,moving=moving))
        ctx=self.ctx(14114001);q=tm.evaluate('cast',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertFalse(actions(q,'set_cooldown'));self.assertFalse(actions(q,'cooldown'))
        hitctx=self.ctx(14114001,now=10.1,powers=powers)
        hit=tm.evaluate('hit',p,state,hitctx)
        self.assertEqual(actions(hit,'cooldown'),[dict(kind='cooldown',source_root=14114001,
            skill=14114001,reset=True,trigger_root=14114001)])
        q=tm.evaluate('tick',p,state,self.ctx(now=10.2,powers=powers,moving=True,fenghua_native_active=True))
        self.assertTrue(actions(q,'stop_owned_channel','fenghua.qisha_move_cancel'))

    def test_fenghua_qisha_each_npc_phase_resets_once_and_player_or_unknown_never_resets(self):
        p,state,powers,_=self.cast(14114001,42303)
        for kind in (True,None,0):
            q=tm.evaluate('hit',p,state,self.ctx(14114001,now=10.1,powers=powers,target_is_player=kind))
            self.assertFalse(actions(q,'cooldown'))
        for ordinal in (1,2,3):
            ctx=self.ctx(14114001,now=10+ordinal*.1,powers=powers,ordinal=ordinal)
            q=tm.evaluate('hit',p,state,ctx);state,powers=self.install(q,p,state,ctx)
            self.assertEqual(len(actions(q,'cooldown')),1)
            replay=tm.evaluate('hit',p,state,dict(ctx,event_id='replay:'+str(ordinal)))
            self.assertFalse(actions(replay,'cooldown'))

    def test_optional_natural_restore_uses_original_twentyfive_local_twosecond_without_catchup(self):
        p=self.profile();state=self.state();ctx=self.ctx(now=0)
        q=tm.evaluate('tick',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        ctx=self.ctx(now=20,powers=powers,jiqiao_restore_owner='local')
        q=tm.evaluate('tick',p,state,ctx);state,powers=self.install(q,p,state,ctx)
        self.assertEqual(powers[9],(125,200))
        q=tm.evaluate('tick',p,state,self.ctx(now=20.1,powers=powers,jiqiao_restore_owner='local'))
        self.assertNotIn(9,q.power_changes())

    def test_xp_parallel_and_all_models_stay_with_existing_owner(self):
        p=self.profile();q=tm.evaluate('cast',p,self.state(),self.ctx(14400001))
        self.assertEqual(q.power_changes(),{});self.assertTrue(actions(q,'delegate_mechanic','xp.existing'))
        q=tm.evaluate('cast',p,self.state(),self.ctx(14110001,placement_owner_verified=True,
            requested_puppet_position=[300,0,0,0],dark_skill_active=True))
        self.assertTrue(actions(q,'delegate_mechanic','konghe.parallel'))
        self.assertFalse(actions(q,'spawn_puppet'));self.assertFalse(actions(q,'grant_skill'))

    def test_io_failure_stale_profile_scope_death_and_other_namespace_are_safe(self):
        p=self.profile();state=self.state();ctx=self.ctx(14109001);before=copy.deepcopy((state,ctx,p))
        q=tm.evaluate('cast',p,state,ctx)
        with self.assertRaises(OSError):
            q.validate(p,state,ctx);raise OSError('isolated owner commit failure')
        self.assertEqual((state,ctx,p),before)
        state,powers=self.install(q,p,state,ctx)
        with self.assertRaisesRegex(ValueError,'scope changed'):
            tm.evaluate('tick',p,state,self.ctx(now=11,powers=powers,scope=(ACTOR,10002,'new',0)))
        with self.assertRaisesRegex(ValueError,'profile changed'):
            tm.evaluate('tick',self.profile(42102),state,self.ctx(now=11,powers=powers))
        state['career_semantics']['0']=dict(statuses={'kept':dict(until=99)},once=[],counters={})
        reset=tm.evaluate('reset',p,state,self.ctx(now=11,powers=powers))
        self.assertEqual(reset.install(state)['career_semantics']['0'],state['career_semantics']['0'])
        dead=self.ctx(14109001);dead['powers'][0]=(0,1000)
        with self.assertRaisesRegex(ValueError,'Dead'):tm.evaluate('cast',p,self.state(),dead)


if __name__=='__main__':unittest.main()
