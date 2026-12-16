"""Description-bound ShenDao contracts on isolated state, never game/Store."""
import copy
from dataclasses import FrozenInstanceError
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_shendao_mechanics as s
ACTOR=0x10000034fa033;NPC=0x2000000000049


class ShenDaoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[8]
    def setUp(self):self.make()
    def make(self,*groups,daoyi=100):
        p=copy.deepcopy(self.base);p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
        self.profile=enhance_profile(p);self.state={NAMESPACE:{'1':{'statuses':{},'once':[],'counters':{}}},'kept':9}
        self.context=dict(scope=(ACTOR,10001,'s'*32,0),now=100.,root=0,flow=1,generation=1,ordinal=1,
             phase=0,target=NPC,powers={0:(500,1000),1:(300,758),3:(10,100),4:(500,1000),9:(daoyi,100),10:(0,3)},
             in_combat=True,target_is_player=False,target_is_boss=False,target_is_elite=False,target_superarmor=False,
             target_flaw_stacks=0,target_count=1,target_powers={0:(1000,1000)},controlled=False,hit=True,
             damage=100,damage_attempt=True,attack_distance=100,counterable=True,attack_has_control=False,
             effect_owners={'drinking':'shendao','kuang_canghai_crit':'shendao','missing_damage':'shendao'})
        self.serial=0
    def quote(self,event,root,**kw):
        self.serial+=1;c=copy.deepcopy(self.context);c.update(root=root,event_id='event'+str(self.serial));c.update(kw)
        return s.evaluate(event,self.profile,self.state,c),c
    def commit(self,event,root,**kw):
        p,c=self.quote(event,root,**kw)
        if p:p.validate(self.profile,self.state,c);self.state=p.install(self.state);self.context['powers'].update(p.power_changes())
        return p
    def actions(self,p,kind):return [a for a in p.actions if a['kind']==kind]
    def own(self):return self.state[NAMESPACE]['8']
    def stance(self,*groups,daoyi=0):
        self.make(*groups,daoyi=daoyi);self.commit('cast',s.CANGHAI)
        return self.commit('tick',0,now=101)
    def parry(self,*groups):
        self.make(*groups,daoyi=0);self.commit('cast',s.TIANJIANG)
        return self.commit('incoming',99,flow=77)

    def test_pure_immutable_and_simulated_io_failure_keeps_all_inputs(self):
        before=copy.deepcopy((self.state,self.context,self.profile));p,c=self.quote('cast',s.DUAN)
        self.assertEqual((self.state,self.context,self.profile),before)
        with self.assertRaises(FrozenInstanceError):p.event_key='mutate'
        try:raise OSError('owning writer failed')
        except OSError:pass
        self.assertEqual((self.state,self.context,self.profile),before);self.assertTrue(p.validate(self.profile,self.state,c))
    def test_same_flow_renamed_event_and_target_do_not_double_cost(self):
        self.commit('cast',s.DUAN,event_id='first')
        p=self.commit('cast',s.DUAN,event_id='different',target=NPC+1)
        self.assertTrue(p.duplicate);self.assertEqual(self.context['powers'][9][0],40)
        self.assertFalse(p.actions)
    def test_duplicate_phase_no_spin_gain_or_modifiers(self):
        self.make(daoyi=0);self.commit('cast',s.FENGHUO)
        self.commit('before_damage',s.FENGHUO,phase=19130201,event_id='x')
        p=self.commit('before_damage',s.FENGHUO,phase=19130201,event_id='x')
        self.assertTrue(p.duplicate);self.assertEqual(self.context['powers'][9][0],10)
    def test_cas_pool_scope_profile_and_namespace_reject(self):
        p,c=self.quote('cast',s.DUAN)
        for key,value in [('scope',(ACTOR,10002,'s'*32,0)),('powers',{**c['powers'],9:(99,100)})]:
            with self.assertRaises(ValueError):p.validate(self.profile,self.state,{**c,key:value})
        with self.assertRaises(ValueError):p.validate({**self.profile,'level':129},self.state,c)
        with self.assertRaises(ValueError):p.install({NAMESPACE:{}})
    def test_wrong_career_unknown_root_event_passive_and_dead(self):
        self.assertIsNone(s.evaluate('cast',{**self.profile,'id':1},self.state,self.context))
        self.assertIsNone(s.evaluate('unknown',self.profile,self.state,self.context))
        self.assertIsNone(self.quote('cast',42)[0])
        with self.assertRaisesRegex(ValueError,'passive'):self.quote('cast',s.PASSIVE)
        with self.assertRaisesRegex(ValueError,'Dead'):self.quote('cast',s.DUAN,powers={**self.context['powers'],0:(0,1000)})
    def test_original_resource_max100_and_no_own10_as_targetflaw(self):
        with self.assertRaisesRegex(ValueError,'maximum100'):self.quote('cast',s.DUAN,powers={**self.context['powers'],9:(100,101)})
        p=self.commit('cast',s.DUAN);self.assertEqual(self.actions(p,'resource_owner_claim')[0]['pools'],[9])
        self.assertEqual(self.context['powers'][10],(0,3))
    def test_selected_group_must_have_committed_ids(self):
        self.make(19107200);self.profile['deco_ids']=[]
        with self.assertRaisesRegex(ValueError,'Uncommitted'):self.quote('cast',s.XIAO)
    def test_root_target_requirements(self):
        for root in(s.XIAO,s.ZHUO,s.ZHAN):
            with self.assertRaisesRegex(ValueError,'selected target'):self.quote('cast',root,target=0)
    def test_profile_page_switch_clears_only_own_transients(self):
        self.stance(19030101);p=copy.deepcopy(self.profile)
        p.update(_knack_deco_groups=[],deco_ids=[]);self.profile=enhance_profile(p)
        out=self.commit('before_damage',s.YINGJI,now=102,target_flaw_stacks=3)
        self.assertNotIn('damage_multiplier',out.modifiers);self.assertNotIn('canghai',self.own()['statuses'])
        self.assertIn('1',self.state[NAMESPACE]);self.assertEqual(self.state['kept'],9)
    def test_scope_change_and_reset_remove_all_transients(self):
        self.stance();self.commit('tick',0,now=102,scope=(ACTOR,10002,'s'*32,0))
        self.assertNotIn('canghai',self.own()['statuses'])
        self.commit('reset',0);self.assertFalse(self.own()['statuses']);self.assertFalse(self.own()['counters'])

    def test_langzi_three_real_segments_hit10_once_each_and_aoe_not_extra(self):
        self.make(daoyi=0)
        for n,phase in enumerate((19107101,19107201,19107301),1):
            self.commit('hit',s.LANGZI,phase=phase,ordinal=n,combo_id='real')
            self.commit('hit',s.LANGZI,phase=phase,ordinal=n,combo_id='real',target=NPC+1)
        self.assertEqual(self.context['powers'][9][0],30)
        self.commit('hit',s.LANGZI,phase=0);self.assertEqual(self.context['powers'][9][0],30)

    def test_authoritative_zero_damage_hit_still_counts_but_real_miss_does_not(self):
        self.make(daoyi=0)
        self.commit('hit',s.YINGJI,hit=False,damage=0);self.assertEqual(self.context['powers'][9][0],0)
        self.commit('hit',s.YINGJI,hit=True,damage=0);self.assertEqual(self.context['powers'][9][0],20)
    def test_langzi_canghai_speed_and_original_inputs(self):
        self.stance();p=self.commit('cast',s.LANGZI,flow=2,now=102)
        self.assertEqual(self.actions(p,'delegate_sequence')[0]['original_input_groups'],[[19107101],[19107201],[19107301]])
        self.assertEqual(self.actions(p,'action_hold_adjustment')[0]['multiplier'],.7)
    def test_yingji_base20_once_and_canghai_faster(self):
        self.stance();p=self.commit('cast',s.YINGJI,flow=2,now=102)
        self.assertTrue(self.actions(p,'action_hold_adjustment'))
        self.commit('hit',s.YINGJI,flow=2);self.commit('hit',s.YINGJI,flow=2,target=NPC+1)
        self.assertEqual(self.context['powers'][9][0],40)
    def test_yingji_wuqu_bonus_single_player_only(self):
        self.make(19108100)
        for player,count,expected in((True,1,1.25),(True,2,1),(False,1,1),(None,1,1),(True,None,1)):
            quote=self.commit('before_damage',s.YINGJI,target_is_player=player,target_count=count)
            self.assertEqual(quote.modifiers.get('damage_multiplier',1),expected)
    def test_yingji_qisha_long_tip_only_known_nonplayer50percent(self):
        for groups in((),(19108200,)):
            for player in(True,False,None):
                with self.subTest(groups=groups,player=player):
                    self.make(*groups)
                    p=self.commit('before_damage',s.YINGJI,target_is_player=player)
                    self.assertEqual(p.modifiers.get('damage_multiplier'),1.5 if groups and player is False else None)
                    self.assertFalse(self.actions(p,'contract_source_difference'))
    def test_yingji_pojun_damage_counts_players(self):
        self.make(19108300)
        for players,expected in((0,1),(1,1),(2,1.1),(6,1.5),(None,1)):
            p=self.commit('before_damage',s.YINGJI,target_count=8,target_player_count=players)
            self.assertEqual(p.modifiers.get('damage_multiplier',1),expected)
        self.assertFalse(self.actions(self.commit('hit',s.YINGJI),'cooldown'))
    def test_duan_cost60_and_single_target50percent(self):
        self.commit('cast',s.DUAN);self.assertEqual(self.context['powers'][9][0],40)
        for count,factor in[(1,1.5),(2,None),(0,None),(None,None)]:
            p=self.commit('before_damage',s.DUAN,target_count=count)
            self.assertEqual(p.modifiers.get('damage_multiplier'),factor)
    def test_duan_low_resource_reject_and_original_paid_receipt_no_double(self):
        self.make(daoyi=59)
        with self.assertRaisesRegex(ValueError,'Insufficient'):self.quote('cast',s.DUAN)
        self.make();self.commit('cast',s.DUAN,paid_costs={9:60})
        self.assertEqual(self.context['powers'][9][0],100)
        with self.assertRaisesRegex(ValueError,'receipt'):self.quote('cast',s.DUAN,flow=2,paid_costs={9:61})
    def test_duan_miss_refund_only_true_complete_zero_batch(self):
        self.commit('cast',s.DUAN)
        self.commit('hit',s.DUAN,hit=False,target_count=0);self.assertEqual(self.context['powers'][9][0],40)
        self.commit('hit',s.DUAN,hit=False,damage=0,target_count=0,sequence_complete=True);self.assertEqual(self.context['powers'][9][0],70)
        self.commit('hit',s.DUAN,hit=False,damage=0,target_count=0,sequence_complete=True);self.assertEqual(self.context['powers'][9][0],70)
    def test_duan_during_fenghuo_cost_refunded_only_actual_hit(self):
        self.commit('cast',s.FENGHUO)
        p=self.commit('cast',s.DUAN,flow=2);self.assertEqual(self.context['powers'][9][0],40)
        self.assertTrue(self.actions(p,'entry_branch')[0]['preserve_fenghuo_sequence'])
        self.commit('hit',s.DUAN,flow=2);self.assertEqual(self.context['powers'][9][0],100)
        self.assertIn('fenghuo',self.own()['statuses'])
    def test_zhan_four_original_inputs_canghai_range20m_and_missing_fourth_fallback(self):
        self.stance();p=self.commit('cast',s.ZHAN,flow=2)
        self.assertEqual(len(self.actions(p,'delegate_sequence')[0]['original_input_groups']),4)
        self.assertEqual(self.actions(p,'range_add_request')[0]['centimeters'],2000)
        p=self.commit('before_damage',s.ZHAN,flow=2,input_segment=4,phase=19101401)
        self.assertEqual(self.actions(p,'damage_source_override')[0]['coefficient_leaf'],19101301)
    def test_talang_original_forward15m_hit_airborne_hongchen3sec(self):
        p=self.commit('cast',s.TALANG);self.assertEqual(self.actions(p,'delegate_motion')[0]['centimeters'],1500)
        self.commit('hit',s.TALANG)
        p=self.commit('cast',s.XIAO,flow=2,now=102)
        self.assertEqual(self.actions(p,'range_add_request')[0]['centimeters'],500)
        p=self.commit('hit',s.XIAO,flow=2,now=102);self.assertEqual(self.actions(p,'control')[0]['control'],'suppression')
        p=self.commit('cast',s.XIAO,flow=3,now=104);self.assertFalse(self.actions(p,'range_add_request'))
    def test_talang_longzhu_closecrit_known_distance_and_earned_only(self):
        self.assertNotIn('crit_add',self.commit('before_damage',s.TALANG).modifiers)
        p=self.commit('before_damage',s.TALANG,longzhu_roots=[s.TALANG],attack_distance=500)
        self.assertEqual(p.modifiers['crit_add'],.5)
        for dist in(501,None):self.assertNotIn('crit_add',self.commit('before_damage',s.TALANG,longzhu_roots=[s.TALANG],attack_distance=dist).modifiers)

    def test_xiao_drinking_current_hp20_total2_forcecritical_after_basecap(self):
        self.commit('cast',s.XIAO);p=self.commit('before_damage',s.XIAO,target_powers={0:(200,1000)})
        self.assertEqual(p.modifiers['damage_multiplier'],2);self.assertEqual(p.modifiers['force_crit'],1)
        from native_career_damage_modifiers import bind,critical_chance
        mod=bind(p.modifiers,actor=ACTOR,target=NPC,root=s.XIAO,skill=s.XIAO,scope=self.context['scope'],flow=1,generation=1,phase='actual')
        self.assertEqual(critical_chance(.8,mod),1)
    def test_xiao_drinking_unknown_owner_or_hp_not_granted_existing_not_double(self):
        self.commit('cast',s.XIAO)
        for kw in[{'target_powers':{}},{'effect_owners':{}},{'target_powers':{0:(201,1000)}}]:
            p=self.commit('before_damage',s.XIAO,**kw);self.assertNotIn('force_crit',p.modifiers)
        p=self.commit('before_damage',s.XIAO,target_powers={0:(200,1000)},effect_owners={'drinking':'existing'})
        self.assertNotIn('damage_multiplier',p.modifiers)
    def test_xiao_actual_elite_drinking_kill_only_heal10_daoyi20_xp50_cd(self):
        self.make(daoyi=0);self.commit('cast',s.XIAO)
        self.commit('before_damage',s.XIAO,target_powers={0:(100,1000)})
        p=self.commit('hit',s.XIAO,killed=True,target_is_elite=True)
        self.assertEqual(self.context['powers'][0][0],600);self.assertEqual(self.context['powers'][9][0],20)
        self.assertEqual(self.context['powers'][4][0],550);self.assertTrue(self.actions(p,'cooldown')[0]['reset'])
        self.commit('hit',s.XIAO,killed=True,target_is_elite=True);self.assertEqual(self.context['powers'][0][0],600)
    def test_xiao_elite_finish_above_drinking_threshold_rewards_once_without_spin_reset(self):
        self.make(19107300,daoyi=0);self.commit('cast',s.XIAO)
        p=self.commit('before_damage',s.XIAO,target_powers={0:(201,1000)},phase=s.XIAO)
        self.assertNotIn('force_crit',p.modifiers)
        p=self.commit('hit',s.XIAO,killed=True,target_is_elite=True,drinking_triggered=False)
        self.assertEqual(self.context['powers'][0],(600,1000))
        self.assertEqual(self.context['powers'][9],(20,100))
        self.assertEqual(self.context['powers'][4],(550,1000))
        self.assertEqual([(a['skill'],a.get('reset'))for a in self.actions(p,'cooldown')],[(s.XIAO,True)])
        before=copy.deepcopy(self.context['powers'])
        p=self.commit('hit',s.XIAO,killed=True,target_is_elite=True,drinking_triggered=False)
        self.assertEqual(self.context['powers'],before);self.assertFalse(self.actions(p,'cooldown'))
    def test_xiao_elite_finish_requires_actual_hit_kill_and_known_elite(self):
        for hit,killed,elite in((False,True,True),(True,False,True),(True,True,False),(True,True,None)):
            with self.subTest(hit=hit,killed=killed,elite=elite):
                self.make(daoyi=0);self.commit('cast',s.XIAO)
                before=copy.deepcopy(self.context['powers'])
                p=self.commit('hit',s.XIAO,hit=hit,killed=killed,target_is_elite=elite,drinking_triggered=False)
                self.assertEqual(self.context['powers'],before);self.assertFalse(self.actions(p,'cooldown'))
    def test_xiao_wuqu_range_delegated_original800_not_extra200(self):
        self.make(19107100);row=next(r for r in self.profile['resources']['rows']if r['id']==s.XIAO)
        self.assertEqual(row['selection']['distanceMax'],800)
        self.assertFalse(self.actions(self.commit('cast',s.XIAO),'range_add_request'))
    def test_xiao_qisha_nonplayer_cast_fills_once_before_hit_and_damage_is_1point5(self):
        for initial in(0,13,99,100):
            with self.subTest(initial=initial):
                self.make(19107200,daoyi=initial);self.commit('cast',s.XIAO)
                self.assertEqual(self.context['powers'][9],(100,100))
                self.assertNotIn('next_critical',self.own()['statuses'])
                self.context['powers'][9]=(40,100)
                self.commit('cast',s.XIAO,event_id='replay')
                self.assertEqual(self.context['powers'][9],(40,100))
                p=self.commit('before_damage',s.XIAO)
                self.assertEqual(p.modifiers['damage_multiplier'],1.5)
                self.assertNotIn('force_crit',p.modifiers)
                self.commit('hit',s.XIAO,hit=False,damage=0)
                self.assertEqual(self.context['powers'][9],(40,100))
                p=self.commit('before_damage',s.YINGJI,flow=2)
                self.assertNotIn('force_crit',p.modifiers);self.assertNotIn('damage_multiplier',p.modifiers)
    def test_xiao_qisha_player_or_unknown_has_no_fill_or_bonus(self):
        for target_is_player in(True,None):
            with self.subTest(target_is_player=target_is_player):
                self.make(19107200,daoyi=13)
                self.commit('cast',s.XIAO,target_is_player=target_is_player)
                self.assertEqual(self.context['powers'][9],(13,100))
                p=self.commit('before_damage',s.XIAO,target_is_player=target_is_player)
                self.assertNotIn('damage_multiplier',p.modifiers);self.assertNotIn('force_crit',p.modifiers)
    def test_old_xiao_nextcritical_state_does_not_force_following_attack(self):
        self.make(19107200);self.commit('cast',s.XIAO)
        self.own()['statuses']['next_critical']=dict(after_cast='19104001:1:1',source=s.XIAO,until=115)
        p=self.commit('before_damage',s.YINGJI,flow=2,now=101)
        self.assertNotIn('force_crit',p.modifiers)
    def test_xiao_qisha_preserves_drinking_and_only_bonuses_nonplayer_damage(self):
        for target_is_player,factor in((False,3),(True,2)):
            self.make(19107200,daoyi=0)
            self.commit('cast',s.XIAO,target_is_player=target_is_player)
            p=self.commit('before_damage',s.XIAO,target_is_player=target_is_player,target_powers={0:(200,1000)})
            self.assertEqual(p.modifiers['damage_multiplier'],factor)
            self.assertEqual(p.modifiers['force_crit'],1)
    def test_xiao_pojun_original_scalar25_not_doubled_and_drinking_resets_spin(self):
        self.make(19107300);self.commit('cast',s.XIAO)
        p=self.commit('before_damage',s.XIAO,phase=s.XIAO)
        self.assertNotIn('damage_multiplier',p.modifiers)
        p=self.commit('before_damage',s.XIAO,phase=s.XIAO,target_powers={0:(100,1000)})
        self.assertEqual(p.modifiers['damage_multiplier'],2)
        p=self.commit('hit',s.XIAO);self.assertEqual(self.actions(p,'cooldown')[0]['skill'],s.FENGHUO)

    def test_fenghuo_eight375ms_true_issued_ticks10_even_miss_not_aoe_repeat(self):
        self.make(daoyi=0);p=self.commit('cast',s.FENGHUO)
        req=self.actions(p,'channel_schedule')[0];self.assertEqual((req['ticks'],req['interval_seconds']),(8,.375))
        for n in range(1,9):
            self.commit('before_damage',s.FENGHUO,phase=19130201,ordinal=n,hit=False)
            self.commit('before_damage',s.FENGHUO,phase=19130201,ordinal=n,target=NPC+1)
        self.assertEqual(self.context['powers'][9][0],80)
        self.commit('before_damage',s.FENGHUO,phase=19130201,ordinal=9);self.assertEqual(self.context['powers'][9][0],80)
    def test_fenghuo_no_cast_no_tick_gain(self):
        self.make(daoyi=0);self.commit('before_damage',s.FENGHUO,phase=19130201)
        self.assertEqual(self.context['powers'][9][0],0)
    def test_fenghuo_armor_longzhu_only10reduction_during_channel(self):
        p=self.commit('cast',s.FENGHUO);self.assertEqual(self.actions(p,'control_immunity')[0]['seconds'],3)
        self.assertNotIn('damage_multiplier',self.commit('incoming',99).modifiers)
        self.assertEqual(self.commit('incoming',99,longzhu_roots=[s.FENGHUO]).modifiers['damage_multiplier'],.9)
        self.assertNotIn('damage_multiplier',self.commit('incoming',99,now=103.1,longzhu_roots=[s.FENGHUO]).modifiers)
    def test_fenghuo_actual_end_interruption_and_expiry_cleanup(self):
        self.commit('cast',s.FENGHUO)
        p=self.commit('hit',s.FENGHUO,last_phase=True);self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
        self.commit('cast',s.FENGHUO,flow=2)
        p=self.commit('cast',s.YINGJI,flow=3);self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
        self.commit('cast',s.FENGHUO,flow=4)
        p=self.commit('tick',0,now=104);self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
    def test_canghai_pojun_multi_hit_pull_scaling_known_count_not_each_target_stacked(self):
        self.stance(19030201);self.commit('cast',s.FENGHUO,flow=2,now=102)
        p=self.commit('hit',s.FENGHUO,flow=2,now=102,target_count=3)
        boon=self.actions(p,'stat_lease')[0];self.assertEqual(boon['modifiers']['external_attack_multiplier'],1.1)
        self.assertTrue(self.actions(p,'target_displacement_request'))
        p=self.commit('hit',s.FENGHUO,flow=2,now=102,target_count=3,target=NPC+1)
        self.assertTrue(self.actions(p,'target_displacement_request'));self.assertFalse(self.actions(p,'stat_lease'))
    def test_canghai_pojun_missing_or_single_count_no_boon_and_cap25(self):
        self.stance(19030201);self.commit('cast',s.FENGHUO,flow=2,now=102)
        for count in(None,1):self.assertFalse(self.actions(self.commit('hit',s.FENGHUO,flow=2,now=102,target_count=count),'stat_lease'))
        p=self.commit('hit',s.FENGHUO,flow=2,now=102,target_count=100)
        self.assertEqual(self.actions(p,'stat_lease')[0]['modifiers']['movement_speed_multiplier'],1.25)

    def test_kuang_original_two_positive_leafs_repeated200ms_explicit_local_counts(self):
        p=self.commit('cast',s.KUANG);req=self.actions(p,'channel_schedule')[0]
        self.assertEqual((req['repeat_leaf'],req['ticks'],req['original_end_leaf'],req['interval_seconds']),(19108201,5,19108301,.2))
    def test_kuang_canghai_crit25_owner_prevents_double_original_precast(self):
        self.stance();self.commit('cast',s.KUANG,flow=2,now=102)
        p=self.commit('before_damage',s.KUANG,flow=2,now=102);self.assertEqual(p.modifiers['crit_add'],.25)
        p=self.commit('before_damage',s.KUANG,flow=2,now=102,effect_owners={'kuang_canghai_crit':'existing'})
        self.assertNotIn('crit_add',p.modifiers)
    def test_kuang_longzhu_incoming10_only_with_earned_root(self):
        self.commit('cast',s.KUANG)
        self.assertEqual(self.commit('incoming',99,longzhu_roots=[s.KUANG]).modifiers['damage_multiplier'],.9)
        self.assertNotIn('damage_multiplier',self.commit('incoming',99,longzhu_roots=[s.KUANG],now=103).modifiers)
    def test_kuang_wuqu_consumes_real_target_flaw_once_per_target_not_own10(self):
        self.make(19113100);self.commit('cast',s.KUANG)
        self.context['powers'][10]=(3,3)
        p=self.commit('hit',s.KUANG,target_flaw_stacks=0);self.assertFalse(self.actions(p,'control'))
        p=self.commit('hit',s.KUANG,target_flaw_stacks=3)
        self.assertEqual(self.actions(p,'target_status_change')[0]['consumed_layers'],1)
        self.assertEqual(self.actions(p,'control')[0]['control'],'suppression')
        self.assertEqual(self.context['powers'][10],(3,3))
        p=self.commit('hit',s.KUANG,target_flaw_stacks=2,ordinal=2);self.assertFalse(self.actions(p,'target_status_change'))
    def test_kuang_qisha_long_tip300ms_and_known_superarmor3point5(self):
        self.make(19113200);p=self.commit('cast',s.KUANG)
        self.assertEqual(p.modifiers['reading_time_ms'],300);self.assertEqual(self.actions(p,'channel_schedule')[0]['ticks'],3)
        for groups in((),(19113200,)):
            for armor in(True,False,None):
                with self.subTest(groups=groups,armor=armor):
                    self.make(*groups)
                    p=self.commit('before_damage',s.KUANG,target_superarmor=armor)
                    self.assertEqual(p.modifiers.get('damage_multiplier'),3.5 if groups and armor is True else None)
    def test_kuang_pojun_actual_final_scalar2_and_range1point2_delegated_once(self):
        self.make(19113300);self.commit('cast',s.KUANG)
        phase=next(r for r in self.profile['resources']['rows']if r['id']==19108301)
        self.assertAlmostEqual(phase['selection']['range'],1200,places=3)
        p=self.commit('before_damage',s.KUANG,phase=19108301)
        self.assertNotIn('damage_multiplier',p.modifiers)
        p=self.commit('before_damage',s.KUANG,phase=19108301,phase_scalar_groups=[])
        self.assertEqual(p.modifiers['damage_multiplier'],2)

    def test_jiekong_cleanses1point5armor_hongchen_and_actual_hits_restore_dingli(self):
        p=self.commit('cast',s.JIEKONG)
        self.assertEqual(self.actions(p,'control_immunity')[0]['seconds'],1.5)
        self.assertTrue(self.actions(p,'clear_control')[0]['remove_dingli_break'])
        self.commit('hit',s.YINGJI,flow=2);self.commit('hit',s.YINGJI,flow=2,target=NPC+1)
        self.assertEqual(self.context['powers'][3][0],20)
        self.commit('hit',s.YINGJI,flow=3,now=111);self.assertEqual(self.context['powers'][3][0],20)
    def test_parry_true_near_hit_only_once_no_cd_or_daoyi_before_counter_hit(self):
        p=self.parry();self.assertTrue(self.actions(p,'cancel_incoming_damage'))
        self.assertEqual(self.context['powers'][9][0],0);self.assertFalse(self.actions(p,'cooldown'))
        p=self.commit('incoming',99,flow=78);self.assertFalse(self.actions(p,'cancel_incoming_damage'))
        p=self.commit('hit',s.TIANJIANG,flow=1,branch='eagle_counter')
        self.assertEqual(self.context['powers'][9][0],20);self.assertEqual(self.actions(p,'cooldown')[0]['skill'],s.TALANG)
    def test_parry_unknown_distance_counterable_miss_zero_no_control_and_expiry_failclosed(self):
        cases=[dict(attack_distance=None),dict(attack_distance=501),dict(counterable=None),dict(hit=False),dict(damage=0,attack_has_control=False),dict(now=103)]
        for changes in cases:
            self.make();self.commit('cast',s.TIANJIANG)
            p=self.commit('incoming',99,**changes);self.assertFalse(self.actions(p,'cancel_incoming_damage'))
    def test_tianjiang_wuqu_current_suppression_not_oldblind1500ms(self):
        self.parry(19103010);p=self.commit('hit',s.TIANJIANG,branch='eagle_counter')
        self.assertEqual(self.actions(p,'control')[0]['control'],'suppression')
        self.assertEqual(self.actions(p,'control')[0]['seconds'],1.5)
    def test_tianjiang_qisha_directcounter_no_parry_and_actualhit_force20(self):
        self.make(19103020,daoyi=0);p=self.commit('cast',s.TIANJIANG)
        self.assertEqual(self.actions(p,'entry_branch')[0]['stage'],'eagle_counter')
        self.assertNotIn('parry',self.own()['statuses']);self.assertEqual(self.context['powers'][9][0],0)
        p=self.commit('hit',s.TIANJIANG);self.assertEqual(self.context['powers'][9][0],20)
        self.assertTrue(self.actions(p,'cooldown'))
    def test_tianjiang_pojun_actualcounter_area_fresh_targets_excludes_primary(self):
        self.parry(19103030);p=self.commit('hit',s.TIANJIANG,branch='eagle_counter')
        self.assertTrue(self.actions(p,'area_damage_request')[0]['exclude_primary_target'])
        self.assertTrue(self.actions(p,'area_damage_request')[0]['quote_each_owned_target'])

    def test_eagle_show_toggle_requires_verified_peace_and_combat_autohide(self):
        for combat in(True,None):
            with self.assertRaisesRegex(ValueError,'out-of-combat'):self.quote('cast',s.EAGLE,in_combat=combat)
        p=self.commit('cast',s.EAGLE,in_combat=False);self.assertTrue(self.actions(p,'pet_visibility')[0]['visible'])
        p=self.commit('cast',s.EAGLE,in_combat=False,flow=2);self.assertFalse(self.actions(p,'pet_visibility')[0]['visible'])
        self.commit('cast',s.EAGLE,in_combat=False,flow=3)
        p=self.commit('tick',0,in_combat=True);self.assertFalse(self.actions(p,'pet_visibility')[0]['visible'])
    def test_zhuo_cost50_target_blind1000cm3sec_and_far_min1(self):
        self.commit('cast',s.ZHUO);self.assertEqual(self.context['powers'][9][0],50)
        for dist,seconds in[(1000,3),(2000,2),(4000,1)]:
            p=self.commit('hit',s.ZHUO,attack_distance=dist)
            self.assertEqual(self.actions(p,'control')[0]['seconds'],seconds)
    def test_zhuo_only_players_armor10_known_distance_forblind(self):
        self.commit('cast',s.ZHUO)
        p=self.commit('hit',s.ZHUO,target_is_player=True,attack_distance=None)
        self.assertFalse(self.actions(p,'control'));self.assertEqual(self.actions(p,'stat_lease')[0]['modifiers']['external_defense_multiplier'],.9)
        self.assertFalse(self.actions(self.commit('hit',s.ZHUO,target_is_player=None),'stat_lease'))
    def test_zhuo_wuqu_clears_suppression_and_waives_cost_within_ten_meters(self):
        for distance,cost in ((100,0),(1000,0),(1001,50)):
            self.make(19112100);p=self.commit('cast',s.ZHUO,attack_distance=distance)
            self.assertEqual(self.actions(p,'clear_control')[0]['kinds'],['suppression'])
            self.assertNotIn('all_removable_negative',self.actions(p,'clear_control')[0])
            self.assertEqual(self.context['powers'][9][0],100-cost)
    def test_zhuo_qisha_free_cd13_nonplayer_x4_and_no_blind_armor_or_team_crit(self):
        self.make(19112200,daoyi=0);p=self.commit('cast',s.ZHUO)
        self.assertEqual(self.context['powers'][9][0],0)
        self.assertFalse(self.actions(p,'stat_lease'))
        self.assertEqual(self.actions(p,'cooldown_policy')[0]['length_ms'],13000)
        for player,factor in((False,4),(True,1),(None,1)):
            p,_=self.quote('before_damage',s.ZHUO,target_is_player=player)
            self.assertEqual(p.modifiers.get('damage_multiplier',1),factor)
            p,_=self.quote('hit',s.ZHUO,target_is_player=player)
            self.assertFalse(self.actions(p,'control'));self.assertFalse(self.actions(p,'stat_lease'))
    def test_zhuo_pojun_area_once_regardless_of_control_at_cast(self):
        for controlled in(True,False,None):
            self.make(19112300);self.commit('cast',s.ZHUO,controlled=controlled)
            self.assertTrue(self.actions(self.commit('hit',s.ZHUO,controlled=False),'area_damage_request'))
            p=self.commit('hit',s.ZHUO,controlled=True,target=NPC+1)
            self.assertFalse(self.actions(p,'area_damage_request'))

    def test_spin_late_issued_tick_and_miss_final_end_do_not_leak(self):
        self.make(daoyi=0);self.commit('cast',s.FENGHUO)
        p=self.commit('before_damage',s.FENGHUO,phase=19130201,now=104)
        self.assertEqual(self.context['powers'][9][0],0)
        self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
        self.make(daoyi=0);self.commit('cast',s.FENGHUO)
        p=self.commit('hit',s.FENGHUO,hit=False,damage=0,last_phase=True,now=102)
        self.assertTrue(self.actions(p,'end_sequence_control_immunity'))

    def test_charge_interruption_does_not_activate_after_another_accepted_skill(self):
        self.make(daoyi=0);self.commit('cast',s.CANGHAI)
        p=self.commit('cast',s.XIAO,flow=2,now=100.5)
        self.assertEqual(self.actions(p,'entry_branch')[0]['stage'],'cancel_canghai_charge')
        self.commit('tick',0,now=101)
        self.assertEqual(self.context['powers'][9][0],0);self.assertNotIn('canghai',self.own()['statuses'])

    def test_windfire_later_larger_real_batch_upgrades_without_per_target_stacking(self):
        self.stance(19030201);self.commit('cast',s.FENGHUO,flow=2,now=102)
        self.commit('hit',s.FENGHUO,flow=2,now=102,target_count=2)
        p=self.commit('hit',s.FENGHUO,flow=2,now=102.375,target_count=4,ordinal=2)
        self.assertEqual(self.actions(p,'stat_lease')[0]['modifiers']['external_attack_multiplier'],1.15)
        p=self.commit('hit',s.FENGHUO,flow=2,now=102.375,target_count=4,ordinal=2,target=NPC+1)
        self.assertFalse(self.actions(p,'stat_lease'))

    def test_contradictory_miss_summary_never_refunds(self):
        self.commit('cast',s.DUAN)
        self.commit('hit',s.DUAN,hit=True,damage=100,target_count=0,sequence_complete=True)
        self.assertEqual(self.context['powers'][9][0],40)
    def test_missing_eagle_damage_fallback_explicit_owner_no_synthetic_original(self):
        self.commit('cast',s.ZHUO);p=self.commit('before_damage',s.ZHUO)
        self.assertTrue(self.actions(p,'damage_source_override')[0]['local_rule'])
        for owner in('existing',None):
            p=self.commit('before_damage',s.ZHUO,effect_owners={'missing_damage':owner})
            self.assertFalse(self.actions(p,'damage_source_override'))

    def test_canghai_initial_delay_activation20_armor3point5_teamcrit(self):
        self.make(daoyi=0);p=self.commit('cast',s.CANGHAI)
        self.assertEqual(self.context['powers'][9][0],0);self.assertEqual(p.modifiers['reading_time_ms'],1000)
        p=self.commit('tick',0,now=101)
        self.assertEqual(self.context['powers'][9][0],20);self.assertEqual(self.actions(p,'control_immunity')[0]['seconds'],3.5)
        self.assertTrue(self.actions(p,'stat_lease')[0]['fresh_owned_party_members_required'])
        self.assertEqual(self.actions(p,'stat_lease')[0]['modifiers']['crit_damage_add'],.1)

    def test_due_canghai_settles_atomically_if_phase_precedes_poll(self):
        self.make(daoyi=0);self.commit('cast',s.CANGHAI)
        p,c=self.quote('before_damage',s.YINGJI,flow=2,now=101)
        self.assertEqual(self.context['powers'][9][0],0)
        self.assertEqual(p.power_changes()[9][0],20)
        self.assertTrue(self.actions(p,'control_immunity'))
        p.validate(self.profile,self.state,c);self.state=p.install(self.state);self.context['powers'].update(p.power_changes())
        self.commit('tick',0,now=101.1);self.assertEqual(self.context['powers'][9][0],20)
    def test_canghai_wuqu_minus3_originalcd57sec_early_once_and_third_no_bypass(self):
        self.make(19030001,daoyi=0)
        row=next(r for r in self.profile['resources']['rows']if r['id']==s.CANGHAI);self.assertEqual(row['cdLength'],57000)
        self.commit('cast',s.CANGHAI);p=self.commit('cast',s.CANGHAI,flow=2,now=100.5)
        self.assertEqual(self.context['powers'][9][0],20);self.assertTrue(self.actions(p,'allow_recast')[0]['preserve_initial_cooldown'])
        p,c=self.quote('cast',s.CANGHAI,flow=3,now=100.6);self.assertFalse(self.actions(p,'allow_recast'))
        self.commit('tick',0,now=101);self.assertEqual(self.context['powers'][9][0],20)
    def test_canghai_qisha_long_tip_nonplayer20percent_at_any_flaw_count(self):
        self.stance(19030101)
        for player in(False,True,None):
            for flaws in(0,1,2,3,None):
                with self.subTest(player=player,flaws=flaws):
                    p=self.commit('before_damage',s.YINGJI,now=102,target_is_player=player,target_flaw_stacks=flaws)
                    self.assertEqual(p.modifiers.get('damage_multiplier'),1.2 if player is False else None)
                    self.assertFalse(any(a.get('fact')=='target_flaw_stacks'for a in self.actions(p,'requires_fact')))
    def test_canghai_qisha_requires_selected_form_and_active_stance(self):
        self.make(19030101)
        self.assertNotIn('damage_multiplier',self.commit('before_damage',s.YINGJI).modifiers)
        self.stance()
        self.assertNotIn('damage_multiplier',self.commit('before_damage',s.YINGJI,now=102).modifiers)
        self.stance(19030101);until=self.own()['statuses']['canghai']['until']
        self.assertNotIn('damage_multiplier',self.commit('before_damage',s.YINGJI,now=until).modifiers)
    def test_canghai_qisha_composes_once_with_yingji_nonplayer_bonus(self):
        self.stance(19030101,19108200)
        p=self.commit('before_damage',s.YINGJI,now=102,target_flaw_stacks=0)
        self.assertAlmostEqual(p.modifiers['damage_multiplier'],1.8)
    def test_canghai_latepoll_expired_no_stale_immunity_or_stats_and_gain_once(self):
        self.make(daoyi=0);self.commit('cast',s.CANGHAI)
        p=self.commit('tick',0,now=120)
        self.assertEqual(self.context['powers'][9][0],20);self.assertFalse(self.actions(p,'control_immunity'));self.assertFalse(self.actions(p,'stat_lease'))
        self.commit('tick',0,now=121);self.assertEqual(self.context['powers'][9][0],23)
    def test_passive_external_component5percent_canghai10_not_whole_damage(self):
        p=self.commit('before_damage',s.YINGJI)
        self.assertEqual(self.actions(p,'combat_stat_modifier')[0]['external_attack_multiplier'],1.05)
        self.assertNotIn('damage_multiplier',p.modifiers)
        self.stance();p=self.commit('before_damage',s.YINGJI,now=102)
        self.assertEqual(self.actions(p,'combat_stat_modifier')[0]['external_attack_multiplier'],1.1)
    def test_passive_regen3per_combatsecond6_stance_no_fraction_loss(self):
        self.make(daoyi=0);self.commit('tick',0,now=100)
        self.commit('tick',0,now=100.6);self.assertEqual(self.context['powers'][9][0],0)
        self.commit('tick',0,now=101.2);self.assertEqual(self.context['powers'][9][0],3)
        self.commit('cast',s.CANGHAI,now=101.2)
        self.commit('tick',0,now=102.2);self.assertEqual(self.context['powers'][9][0],26)
        self.commit('tick',0,now=103.2);self.assertEqual(self.context['powers'][9][0],32)
    def test_passive_regen_no_outcombat_unknown_catchup_and_bounded_huge_elapsed(self):
        self.make(daoyi=0);self.commit('tick',0,now=100,in_combat=False)
        self.commit('tick',0,now=200,in_combat=True);self.assertEqual(self.context['powers'][9][0],0)
        self.commit('tick',0,now=201,in_combat=None)
        self.commit('tick',0,now=220,in_combat=True);self.assertEqual(self.context['powers'][9][0],0)
        self.commit('tick',0,now=10**10,in_combat=True);self.assertEqual(self.context['powers'][9][0],100)
        with self.assertRaisesRegex(ValueError,'backwards'):self.quote('tick',0,now=219)
    def test_passive_regen_stance_expiry_split_exact_ticks(self):
        self.stance(daoyi=0);self.context['powers'][9]=(0,100)
        self.commit('tick',0,now=115);self.assertEqual(self.context['powers'][9][0],84)
        self.commit('tick',0,now=118);self.assertEqual(self.context['powers'][9][0],96)
    def test_xp_original500_cost_delegated_three_zero_sources_localtotal6(self):
        p=self.commit('cast',s.XP);self.assertTrue(self.actions(p,'delegate_effect')[0]['do_not_charge_again'])
        self.assertEqual(self.context['powers'][4][0],500)
        total=0
        for phase in(19140002,19140003,19140004):
            p=self.commit('before_damage',s.XP,phase=phase);total+=self.actions(p,'damage_source_override')[0]['multiplier']
        self.assertEqual(total,6)

if __name__=='__main__':unittest.main()
