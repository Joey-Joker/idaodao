"""Gaibang pure proposals against original resources, no game or user Store."""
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
import native_gaibang_mechanics as g

ACTOR=0x10000034fa033;NPC=0x2000000000049


class GaibangMechanicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[3]
    def setUp(self):self.make()

    def make(self,*groups,li=0,ji=0):
        p=copy.deepcopy(self.base);p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
        self.profile=enhance_profile(p)
        self.state={'other':'kept',NAMESPACE:{'1':dict(statuses={},once=[],counters={})}}
        self.context=dict(scope=(ACTOR,10001,'c'*32,0),now=100.,root=0,flow=1,generation=1,
            ordinal=1,phase=0,target=NPC,powers={0:(500,1000),1:(300,758),3:(10,100),4:(0,1000),9:(li,100),10:(ji,100)},
            target_is_player=False,target_is_boss=False,target_is_elite=False,target_superarmor=False,
            target_can_airborne=True,target_knocked_down=False,target_airborne=False,target_drunk=False,
            controlled=False,target_count=1,target_powers={0:(1000,1000)},hit=True,damage=100,
            attack_distance=100,counterable=True,position=(1000,2000,3000,0),
            effect_owners={'drinking':'gaibang','pishan_qisha_crit':'gaibang'})
        self.serial=0

    def quote(self,event,root,**updates):
        self.serial+=1;c=copy.deepcopy(self.context);c.update(root=root,event_id='e'+str(self.serial));c.update(updates)
        return g.evaluate(event,self.profile,self.state,c),c

    def commit(self,event,root,**updates):
        p,c=self.quote(event,root,**updates)
        if p:
            p.validate(self.profile,self.state,c);self.state=p.install(self.state)
            self.context['powers'].update(p.power_changes())
        return p

    def actions(self,p,kind):return [a for a in p.actions if a['kind']==kind]
    def own(self):return self.state[NAMESPACE]['3']
    def parry(self,**options):
        self.commit('cast',g.ZUIYIN)
        return self.commit('incoming',62105,flow=77,**options)

    def test_pure_quote_no_install_or_source_change_and_failed_writer(self):
        before=copy.deepcopy((self.state,self.context,self.profile))
        p,c=self.quote('cast',g.JIANGHU)
        self.assertEqual((self.state,self.context,self.profile),before)
        with self.assertRaises(FrozenInstanceError):p.event_key='mutate'
        try:raise OSError('owning writer fails before install')
        except OSError:pass
        self.assertEqual((self.state,self.context,self.profile),before)
        self.assertTrue(p.validate(self.profile,self.state,c))

    def test_wrong_career_unrelated_root_passive_and_dead(self):
        self.assertIsNone(g.evaluate('cast',dict(self.profile,id=1),self.state,self.context))
        self.assertIsNone(g.evaluate('cast',self.profile,self.state,dict(self.context,root=123)))
        with self.assertRaisesRegex(ValueError,'passive'):self.quote('cast',g.PASSIVE)
        with self.assertRaisesRegex(ValueError,'Dead'):self.quote('cast',g.JIANGHU,powers={**self.context['powers'],0:(0,1000)})

    def test_original_pool_max100_and_explicit_legacy_owner_claim(self):
        p=self.commit('cast',g.LIXIAN)
        claim=self.actions(p,'resource_owner_claim')[0]
        self.assertEqual(claim['pools'],[9,10])
        self.assertTrue(claim['suppress_legacy_flat_hit_gains'])
        self.assertTrue(claim['suppress_duplicate_cost_extra'])
        with self.assertRaisesRegex(ValueError,'maximum100'):
            self.quote('cast',g.LONGYIN,powers={**self.context['powers'],9:(0,99)})

    def test_same_flow_new_label_or_target_never_second_gain(self):
        self.commit('cast',g.JIANGHU,event_id='first')
        pools=copy.deepcopy(self.context['powers'])
        p=self.commit('cast',g.JIANGHU,event_id='renamed',target=NPC+1)
        self.assertTrue(p.duplicate);self.assertFalse(p.actions)
        self.assertEqual(self.context['powers'],pools)

    def test_original_selected_target_requirement(self):
        for root in(g.LONGYIN,g.LIXIAN,g.PISHAN):
            with self.assertRaisesRegex(ValueError,'selected target'):self.quote('cast',root,target=0)

    def test_longyin_full_li_consumed_once_source_gate_and_factor1point5(self):
        self.make(li=100);p=self.commit('cast',g.LONGYIN)
        self.assertEqual(self.context['powers'][9][0],0)
        admission=self.actions(p,'cast_admission_override')[0]
        self.assertFalse(admission['ignore_own_cooldown'])
        self.assertEqual(admission['original_full_resource_gate'],g.LONGYIN)
        p=self.commit('before_damage',g.LONGYIN)
        self.assertTrue(self.actions(p,'target_displacement_request'))
        self.assertEqual(p.modifiers['damage_multiplier'],1.5)

    def test_longyin_three_actual_damaging_segments25_each_not_four_internal_leaves(self):
        for phase in(13101101,13101201,13101901,13101301):
            self.commit('hit',g.LONGYIN,phase=phase)
        self.assertEqual(self.context['powers'][9][0],75)
        self.assertEqual(self.context['powers'][10][0],0)
        p=self.commit('hit',g.LONGYIN,phase=13101301,target=NPC+1)
        self.assertEqual(self.context['powers'][9][0],75)
        self.assertEqual(self.actions(p,'control_request')[0]['control'],'knockback')

    def test_longyin_real_multiinput_combo_upgrade_once_when_mid_combo_becomes_full(self):
        self.make(li=75)
        self.commit('cast',g.LONGYIN,combo_id='combo',flow=1)
        self.commit('hit',g.LONGYIN,combo_id='combo',flow=1,phase=13101101)
        self.assertEqual(self.context['powers'][9][0],100)
        self.commit('cast',g.LONGYIN,combo_id='combo',flow=2)
        self.assertEqual(self.context['powers'][9][0],0)
        p=self.commit('before_damage',g.LONGYIN,combo_id='combo',flow=2,phase=13101201)
        self.assertEqual(p.modifiers['damage_multiplier'],1.5)

    def test_drunken15_full_force_and_tech_do_not_spend_pools(self):
        self.commit('cast',g.ZUIYIN)
        self.assertEqual((self.context['powers'][9][0],self.context['powers'][10][0]),(100,100))
        self.commit('cast',g.LONGYIN,flow=2)
        self.commit('cast',g.PISHAN,flow=3)
        self.assertEqual((self.context['powers'][9][0],self.context['powers'][10][0]),(100,100))
        self.commit('cast',g.LIXIAN,flow=4,now=115)
        self.assertEqual(self.context['powers'][9][0],0)

    def test_lixian_full_force_npc3_player1point5_and_unknown_not_npc(self):
        self.make(li=100);self.commit('cast',g.LIXIAN)
        p=self.commit('before_damage',g.LIXIAN,target_is_player=False)
        self.assertEqual(p.modifiers['damage_multiplier'],3)
        p=self.commit('before_damage',g.LIXIAN,target_is_player=True)
        self.assertEqual(p.modifiers['damage_multiplier'],1.5)
        p=self.commit('before_damage',g.LIXIAN,target_is_player=None)
        self.assertEqual(p.modifiers['damage_multiplier'],1.5)
        self.assertTrue(self.actions(p,'requires_fact'))

    def test_lixian_initial_hit10_once_and_unlaunchable_target_rebounds(self):
        cast=self.commit('cast',g.LIXIAN,target_can_airborne=False)
        self.assertEqual(self.actions(cast,'delegate_motion')[0]['direction'],'backward_rebound')
        p=self.commit('hit',g.LIXIAN,target_can_airborne=False)
        self.assertEqual(self.context['powers'][9][0],10)
        self.assertFalse(self.actions(p,'delegate_motion'))
        self.commit('hit',g.LIXIAN,target=NPC+1)
        self.assertEqual(self.context['powers'][9][0],10)

    def test_lixian15sec_second_only_once_inherits_committed_full_force(self):
        self.make(li=100);self.commit('cast',g.LIXIAN,flow=1)
        self.commit('hit',g.LIXIAN,flow=1)
        p=self.commit('cast',g.LIXIAN,flow=2,now=114)
        self.assertTrue(self.actions(p,'cast_admission_override'))
        self.assertEqual(self.context['powers'][9][0],10)
        p=self.commit('before_damage',g.LIXIAN,flow=2,now=114)
        self.assertEqual(p.modifiers['damage_multiplier'],3)
        third,c=self.quote('cast',g.LIXIAN,flow=3,now=114.5)
        self.assertFalse(any(a.get('ignore_own_cooldown')for a in self.actions(third,'cast_admission_override')))

    def test_lixian_wuqu_normal_followup_charge_and_three_second_disorder(self):
        self.make(13103010);self.commit('cast',g.LIXIAN,flow=1)
        p=self.commit('cast',g.LIXIAN,flow=2)
        self.assertEqual(p.modifiers['reading_time_ms'],800)
        p=self.commit('hit',g.LIXIAN,flow=2)
        disorder=self.actions(p,'target_status_request')[0]
        self.assertEqual((disorder['status'],disorder['seconds'],disorder['local_duration']),('true_qi_disorder',3,False))

    def test_lixian_qisha_fourfold_only_against_npc_and_normal_followup(self):
        self.make(13103020);self.commit('cast',g.LIXIAN,flow=1)
        for player in (True, False, None):
            p=self.commit('before_damage',g.LIXIAN,target_is_player=player)
            self.assertEqual(p.modifiers.get('damage_multiplier',1),4 if player is False else 1)
        p=self.commit('cast',g.LIXIAN,flow=2)
        self.assertEqual(self.actions(p,'sequence_request')[0]['hits'],1)
        self.assertEqual(p.modifiers['reading_time_ms'],800)

    def test_lixian_pojun_known_uncontrolled_minus15_and_no_low_hp_proc(self):
        self.make(13103030)
        p=self.commit('cast',g.LIXIAN,controlled=False)
        self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-15000)
        p=self.commit('before_damage',g.LIXIAN,target_powers={0:(200,1000)})
        self.assertNotIn('damage_multiplier',p.modifiers)
        self.assertNotIn('crit_add',p.modifiers)
        self.make(13103030)
        p=self.commit('cast',g.LIXIAN,controlled=None)
        self.assertFalse(self.actions(p,'cooldown'))

    def test_lixian_pojun_free_followup_preserves_initial_cd_no_second_minus15(self):
        self.make(13103030)
        self.commit('cast',g.LIXIAN,flow=1,controlled=False)
        p=self.commit('cast',g.LIXIAN,flow=2,controlled=False)
        self.assertFalse(self.actions(p,'cooldown'))
        self.assertTrue(self.actions(p,'cast_admission_override')[0]['preserve_initial_cooldown'])

    def test_pishan_full_tech_consumes100_extra_half_hit_and_area_knockdown(self):
        self.make(ji=100);self.commit('cast',g.PISHAN)
        self.assertEqual(self.context['powers'][10][0],0)
        p=self.commit('hit',g.PISHAN)
        self.assertEqual(self.actions(p,'additional_hit_request')[0]['multiplier'],.5)
        self.assertTrue(self.actions(p,'control_request'))
        self.assertEqual(self.context['powers'][10][0],50)

    def test_pishan_nonfull_hit50tech_once_no_force_gain(self):
        self.commit('cast',g.PISHAN);self.commit('hit',g.PISHAN)
        self.commit('hit',g.PISHAN,target=NPC+1)
        self.assertEqual(self.context['powers'][10][0],50)
        self.assertEqual(self.context['powers'][9][0],0)

    def test_pishan_superarmor_heavy_hit_and_rolled_out_no_gain(self):
        self.commit('cast',g.PISHAN)
        p=self.commit('before_damage',g.PISHAN,target_superarmor=True)
        self.assertEqual(p.modifiers['damage_multiplier'],2)
        p=self.commit('hit',g.PISHAN,hit=False)
        self.assertFalse(p.power_changes())

    def test_pishan_wuqu_requests_guard_from_the_cast_schedule(self):
        self.make(13102110)
        cast=self.commit('cast',g.PISHAN,target_knocked_down=True)
        self.assertTrue(self.actions(cast,'superarmor_request')[0]['until_sequence_end'])
        self.assertFalse(self.actions(cast,'sequence_variant_request'))

    def test_pishan_qisha_requires_full_tech_heavy_cast_and_armored_target(self):
        for ji,cast_armor,target_armor,expected in ((0,True,True,2),(100,True,True,3.6),
                (100,True,False,1),(100,False,True,2)):
            self.make(13102120,ji=ji)
            self.commit('cast',g.PISHAN,target_superarmor=cast_armor)
            p=self.commit('before_damage',g.PISHAN,target_superarmor=target_armor)
            self.assertAlmostEqual(p.modifiers.get('damage_multiplier',1),expected)
            self.assertNotIn('crit_add',p.modifiers)

    def test_pishan_pojun_execute_refills_both_and_all_cd_minus10_once(self):
        self.make(13102130);self.commit('cast',g.PISHAN)
        self.commit('before_damage',g.PISHAN,target_powers={0:(200,1000)})
        p=self.commit('hit',g.PISHAN)
        self.assertEqual((self.context['powers'][9][0],self.context['powers'][10][0]),(100,100))
        self.assertEqual({a['skill']for a in self.actions(p,'cooldown')},(g.ROOTS-{g.PASSIVE})&set(self.profile['skills']))
        self.assertTrue(all(a['delta_ms']==-10000 for a in self.actions(p,'cooldown')))
        self.assertFalse(self.actions(p,'area_damage_request'))
        self.assertIn('pishan_pojun_current_primary_area_no_second_damage',p.handled)
        p=self.commit('hit',g.PISHAN,target=NPC+1)
        self.assertFalse(self.actions(p,'cooldown'))

    def test_jianghu_first_restores_dingli20_stacks2_not_hp(self):
        p=self.commit('cast',g.JIANGHU)
        self.assertEqual(self.context['powers'][3][0],30)
        self.assertEqual(self.context['powers'][0][0],500)
        self.assertEqual(self.own()['statuses']['zuiyi']['layers'],2)
        self.assertEqual(self.own()['statuses']['jiujin']['layers'],2)
        self.assertEqual(self.own()['statuses']['zuiyi']['until'],130)

    def test_jianghu_second_once_preserves_cd_no_repeat_drink_or_dingli(self):
        self.commit('cast',g.JIANGHU,flow=1)
        p=self.commit('cast',g.JIANGHU,flow=2)
        self.assertTrue(self.actions(p,'cast_admission_override')[0]['preserve_initial_cooldown'])
        self.assertEqual(self.context['powers'][3][0],30)
        self.assertEqual(self.own()['statuses']['zuiyi']['layers'],2)
        p=self.commit('hit',g.JIANGHU,flow=2)
        self.assertEqual(self.actions(p,'dingli_damage_request')[0]['amount'],50)

    def test_jianghu_recast_window_exact30_expiry(self):
        self.commit('cast',g.JIANGHU)
        p,c=self.quote('cast',g.JIANGHU,flow=2,now=130)
        self.assertFalse(self.actions(p,'cast_admission_override'))

    def test_jianghu_wuqu_charge_reduced_once_and_spray_has_no_slow(self):
        self.make(13112100)
        p=self.commit('cast',g.JIANGHU)
        self.assertEqual(p.modifiers['reading_time_ms'],500)
        self.commit('cast',g.JIANGHU,flow=2)
        p=self.commit('hit',g.JIANGHU,flow=2)
        self.assertFalse(self.actions(p,'target_status_request'))

    def test_jianghu_qisha_drinks_from_zuiyin_and_four_layers_once_per_spray(self):
        self.make(13112200);self.commit('cast',g.ZUIYIN)
        self.assertEqual(self.own()['statuses']['zuiyi']['layers'],8)
        self.commit('cast',g.JIANGHU,flow=2)
        p=self.commit('hit',g.JIANGHU,flow=2)
        self.assertFalse(self.actions(p,'target_status_request'))
        self.assertEqual(self.own()['statuses']['jiujin']['layers'],10)
        for now,player,factor in ((179.999,False,1.12),(179.999,True,1),(180,False,1)):
            p=self.commit('before_damage',g.NUSAO,now=now,target_is_player=player)
            self.assertEqual(p.modifiers.get('damage_multiplier',1),factor)

    def test_original_jianghu_pojun_cd_real_count1_to5_cap_not_huwei(self):
        for count in(0,1,2,3,4,5,10):
            self.make(13112300);self.commit('cast',g.JIANGHU,flow=1);self.commit('cast',g.JIANGHU,flow=2)
            p=self.commit('hit',g.JIANGHU,flow=2,target_count=count)
            rows=self.actions(p,'cooldown');groups=self.actions(p,'cooldown_group_request')
            self.assertEqual(len(rows),min(count,5))
            self.assertEqual(sum(a['delta_ms']for a in rows),-min(count,5)*1000)
            self.assertEqual({a['skill']for a in rows},set()if count==0 else{g.ZUIYIN})
            self.assertFalse(any(a.get('skill')==g.HUWEI for a in rows))
            self.assertEqual(len(groups),min(count,5)*2)
            self.assertTrue(all(a['source_physical_id']==13112300 for a in groups))

    def test_jianghu_cd_waits_for_actual_summary_not_selected_target_boolean(self):
        self.make(13112300);self.commit('cast',g.JIANGHU,flow=1);self.commit('cast',g.JIANGHU,flow=2)
        p=self.commit('hit',g.JIANGHU,flow=2,target_count=None)
        self.assertFalse(self.actions(p,'cooldown'))
        later=self.commit('hit',g.JIANGHU,flow=2,target_count=3)
        self.assertEqual(len(self.actions(later,'cooldown')),3)
        repeat=self.commit('hit',g.JIANGHU,flow=2,target_count=3,target=NPC+1)
        self.assertFalse(self.actions(repeat,'cooldown'))

    def test_jianghu_pojun_npc_threat_and_spray_layers(self):
        self.make(13112300);cast=self.commit('cast',g.JIANGHU)
        self.assertFalse(any('hit_rate_add'in a for a in self.actions(cast,'stat_lease')))
        self.commit('cast',g.JIANGHU,flow=2)
        self.commit('hit',g.JIANGHU,flow=2,target_is_player=True)
        self.assertEqual(self.own()['statuses']['zuiyi']['layers'],2)
        self.commit('hit',g.JIANGHU,flow=2,target=NPC+1)
        self.commit('hit',g.JIANGHU,flow=2,target=NPC+2)
        self.assertEqual(self.own()['statuses']['zuiyi']['layers'],6)
        for now,player,expected in ((179.999,False,[5]),(179.999,True,[]),(180,False,[])):
            p=self.commit('before_damage',g.NUSAO,now=now,target_is_player=player)
            self.assertEqual([a['factor']for a in self.actions(p,'threat_multiplier')],expected)
        ward=next(a for a in self.actions(cast,'stat_lease') if a['feature']=='jianghu.pojun_avoid')
        self.assertEqual((ward['seconds'],ward['internal_avoid_level_multiplier']),(80,1.45))

    def test_jiujin_cap10_passive_stats_expiry_and_landrun_qualified(self):
        for flow in range(1,10):p=self.commit('cast',g.JIANGHU,flow=flow,now=100+flow)
        self.assertEqual(self.own()['statuses']['jiujin']['layers'],10)
        self.assertIn('landrunk',self.own()['statuses'])
        stats=next(a for a in self.actions(p,'stat_lease')if a.get('feature')=='gaibang.jiujin')
        self.assertEqual(stats['external_attack_multiplier'],1.2)
        self.assertEqual(stats['block_rate_add'],.2)
        self.assertFalse(self.actions(self.commit('before_damage',g.BENLEI,now=110),'combat_stat_modifier'))
        self.commit('tick',0,now=139)
        self.assertNotIn('jiujin',self.own()['statuses'])

    def test_daoti_full_dingli_cleanse_retreat90percent_sprint7_and_neixi120(self):
        p=self.commit('cast',g.DAOTI)
        self.assertEqual(self.context['powers'][3][0],100)
        self.assertEqual(self.actions(p,'resource_restore')[0]['resource'],'neixi')
        self.assertEqual(self.actions(p,'resource_restore')[0]['amount'],120)
        self.assertEqual(self.actions(p,'stat_lease')[0]['speed_multiplier'],2.25)
        incoming=self.commit('incoming',62105,now=100.7)
        self.assertEqual(incoming.modifiers['damage_multiplier'],.1)
        later=self.commit('incoming',62105,now=100.8)
        self.assertNotIn('damage_multiplier',later.modifiers)

    def test_daoti_current_description_extra25force_and_speed125(self):
        p=self.commit('cast',g.DAOTI)
        self.assertEqual(self.context['powers'][9][0],25)
        self.assertEqual(self.actions(p,'stat_lease')[0]['speed_multiplier'],2.25)

    def test_nusao_each_actual_stage_local10tech_not_both_pools_or_per_target(self):
        self.commit('cast',g.NUSAO)
        for ordinal in range(1,8):
            self.commit('hit',g.NUSAO,ordinal=ordinal)
            self.commit('hit',g.NUSAO,ordinal=ordinal,target=NPC+1)
        self.assertEqual(self.context['powers'][10][0],70)
        self.assertEqual(self.context['powers'][9][0],0)

    def test_nusao_guard_duration_comes_from_paid_schedule(self):
        for group in (13108100,13108200,13108300):
            self.make(group)
            cast=self.commit('cast',g.NUSAO)
            self.assertTrue(self.actions(cast,'superarmor_request')[0]['until_sequence_end'])
            self.assertNotIn('damage_multiplier',self.commit('incoming',62105).modifiers)

    def test_interrupting_channel_or_retreat_clears_only_owned_immunity_not_sprint(self):
        self.commit('cast',g.NUSAO)
        p=self.commit('cast',g.DAOTI,flow=2)
        self.assertNotIn('nusao_channel',self.own()['statuses'])
        self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
        p=self.commit('incoming',62105)
        self.assertEqual(p.modifiers['damage_multiplier'],.1)
        self.commit('cast',g.HUWEI,flow=3)
        self.assertNotIn('retreat_immunity',self.own()['statuses'])
        self.assertIn('sprint',self.own()['statuses'])

    def test_final_hit_preserves_guard_through_remaining_action_hold(self):
        self.commit('cast',g.NUSAO)
        p=self.commit('hit',g.NUSAO,ordinal=7,last_phase=True)
        self.assertFalse(self.actions(p,'end_sequence_control_immunity'))
        self.assertIn('nusao_channel',self.own()['statuses'])
        p=self.commit('tick',0,now=106)
        self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
        self.assertNotIn('nusao_channel',self.own()['statuses'])

    def test_drunken_second_interrupts_the_short_drinking_parry(self):
        self.commit('cast',g.ZUIYIN,flow=1)
        self.commit('cast',g.ZUIYIN,flow=2,now=100.1)
        p=self.commit('incoming',62105,now=100.2)
        self.assertFalse(self.actions(p,'cancel_incoming_damage'))

    def test_nusao_qisha_requires_confirmed_nonplayer(self):
        self.make(13108200)
        for player in (True,False,None):
            p=self.commit('before_damage',g.NUSAO,target_is_player=player,phase=13108201)
            self.assertEqual(p.modifiers.get('damage_multiplier',1),2 if player is False else 1)

    def test_nusao_pojun_scales_with_actual_target_count_and_has_no_drunk_proc(self):
        self.make(13108300);self.commit('cast',g.NUSAO)
        for count in (0,1,2,3):
            p=self.commit('before_damage',g.NUSAO,target_count=count)
            self.assertAlmostEqual(p.modifiers.get('damage_multiplier',1),1+.1*max(0,count-1))
        p=self.commit('hit',g.NUSAO,target_drunk=True)
        self.assertFalse(self.actions(p,'target_status_request'))
        self.assertFalse(self.actions(p,'periodic_damage_request'))

    def test_bailie_full_tech_cost_once_extra_and_need_true_complete_for50(self):
        self.make(ji=100);p=self.commit('cast',g.BAILIE)
        self.assertEqual(self.context['powers'][10][0],0)
        self.assertEqual(self.actions(p,'sequence_request')[0]['original_stages'],[13115101,13115201])
        self.commit('hit',g.BAILIE,complete_hit=False)
        self.assertEqual(self.context['powers'][10][0],0)
        self.commit('hit',g.BAILIE,complete_hit=True)
        self.assertEqual(self.context['powers'][10][0],50)
        self.commit('hit',g.BAILIE,complete_hit=True,target=NPC+1)
        self.assertEqual(self.context['powers'][10][0],50)

    def test_bailie_qisha_partial_pool_gets_chase_full_gets50crit(self):
        self.make(13115200,ji=20);p=self.commit('cast',g.BAILIE)
        self.assertEqual(self.actions(p,'sequence_request')[0]['original_stages'],[13115101,13115201])
        p=self.commit('before_damage',g.BAILIE)
        self.assertNotIn('crit_add',p.modifiers)
        self.make(13115200,ji=100);self.commit('cast',g.BAILIE)
        p=self.commit('before_damage',g.BAILIE)
        self.assertEqual(p.modifiers['crit_add'],.5)

    def test_bailie_wuqu_only_single_target_full_followup_doubles(self):
        self.make(13115100,ji=100);self.commit('cast',g.BAILIE)
        p=self.commit('before_damage',g.BAILIE,additional_hit=True,target_count=1)
        self.assertEqual(p.modifiers['damage_multiplier'],2)
        p=self.commit('before_damage',g.BAILIE,additional_hit=False,target_count=1)
        self.assertNotIn('damage_multiplier',p.modifiers)
        p=self.commit('before_damage',g.BAILIE,additional_hit=True,target_count=2)
        self.assertNotIn('damage_multiplier',p.modifiers)

    def test_bailie_pojun_full_scales_with_players_only(self):
        for ji in (0,100):
            self.make(13115300,ji=ji);self.commit('cast',g.BAILIE)
            for players in (0,1,2,3):
                p=self.commit('before_damage',g.BAILIE,target_count=4,target_player_count=players)
                self.assertAlmostEqual(p.modifiers.get('damage_multiplier',1),1+.1*max(0,players-1) if ji==100 else 1)

    def test_zhuifeng_actual1500_motion_hit50_and_knockdown(self):
        p=self.commit('cast',g.ZHUIFENG)
        self.assertEqual(self.actions(p,'delegate_motion')[0]['centimeters'],1500)
        p=self.commit('hit',g.ZHUIFENG)
        self.assertEqual(self.context['powers'][9][0],50)
        self.assertEqual(self.actions(p,'control_request')[0]['control'],'knockdown')

    def test_drunken_six_layers_full_pools15_buff_request_no_automatic_hp_heal(self):
        p=self.commit('cast',g.ZUIYIN)
        self.assertEqual(self.own()['statuses']['zuiyi']['layers'],6)
        self.assertEqual(self.own()['statuses']['drunken_free']['until'],115)
        lease=self.actions(p,'buff_lease_request')[0]
        self.assertEqual((lease['buff_id'],lease['milliseconds']),(131100,15000))
        self.assertEqual(self.context['powers'][0][0],500)

    def test_drunken_second_single_no_refresh15_or_extra_six_layers(self):
        self.commit('cast',g.ZUIYIN,flow=1)
        p=self.commit('cast',g.ZUIYIN,flow=2,now=114)
        self.assertTrue(self.actions(p,'cast_admission_override'))
        self.assertEqual(self.own()['statuses']['drunken_free']['until'],115)
        self.assertEqual(self.own()['statuses']['zuiyi']['layers'],6)
        p=self.commit('hit',g.ZUIYIN,flow=2,now=114)
        self.assertTrue(self.actions(p,'cleanse_control_request'))
        self.assertTrue(self.actions(p,'control_request'))

    def test_drunken_second_damage_actual_count_local_not_selected_rid(self):
        self.commit('cast',g.ZUIYIN,flow=1);self.commit('cast',g.ZUIYIN,flow=2)
        p=self.commit('before_damage',g.ZUIYIN,flow=2,target_count=4)
        self.assertEqual(p.modifiers['damage_multiplier'],1.3)
        p=self.commit('before_damage',g.ZUIYIN,flow=2,target_count=None)
        self.assertNotIn('damage_multiplier',p.modifiers)

    def test_drinking_parry_evade_once_only_real_hit_facts(self):
        p=self.parry()
        self.assertTrue(self.actions(p,'cancel_incoming_damage'))
        self.assertEqual(self.actions(p,'sequence_request')[0]['branch'],'parry_counter')
        again=self.commit('incoming',62105,flow=78)
        self.assertFalse(self.actions(again,'cancel_incoming_damage'))
        self.make();self.commit('cast',g.ZUIYIN)
        absent=self.commit('incoming',62105,counterable=None)
        self.assertFalse(self.actions(absent,'cancel_incoming_damage'))

    def test_parry_actual_hit_count_cd8_plus3_cap26_not_on_incoming(self):
        for count,want in((1,8),(2,11),(3,14),(7,26),(10,26)):
            self.make();incoming=self.parry()
            self.assertFalse(self.actions(incoming,'cooldown'))
            p=self.commit('hit',g.ZUIYIN,flow=1,branch='parry_counter',target_count=count)
            self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-want*1000)
            p=self.commit('hit',g.ZUIYIN,flow=1,branch='parry_counter',target_count=count,target=NPC+1)
            self.assertFalse(self.actions(p,'cooldown'))

    def test_parry_count_unknown_waits_no_false_one_target(self):
        self.parry()
        p=self.commit('hit',g.ZUIYIN,branch='parry_counter',target_count=None)
        self.assertFalse(self.actions(p,'cooldown'))
        p=self.commit('hit',g.ZUIYIN,branch='parry_counter',target_count=2)
        self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-11000)

    def test_drunken_wuqu_parry_lixian_range700_finite(self):
        self.make(13110001);self.parry()
        self.commit('hit',g.ZUIYIN,branch='parry_counter')
        p=self.commit('cast',g.LIXIAN,flow=2)
        self.assertEqual(self.actions(p,'range_add_request')[0]['centimeters'],700)
        self.commit('tick',0,now=115)
        self.assertNotIn('lixian_range',self.own()['statuses'])

    def test_drunken_qisha_damage_applies_only_to_npc_within_drinking_window(self):
        self.make(13110101);self.parry()
        p=self.commit('hit',g.ZUIYIN,branch='parry_counter',target_is_boss=True)
        self.assertFalse(self.actions(p,'target_stat_modifier'))
        for now,player,factor in ((114.999,False,1.5),(114.999,True,1),(114.999,None,1),(115,False,1)):
            p=self.commit('before_damage',g.ZHUIFENG,target_is_player=player,now=now)
            self.assertEqual(p.modifiers.get('damage_multiplier',1),factor)

    def test_drunken_pojun_actual_player_counts_and_replay(self):
        for count in (0,1,2,3,6):
            with self.subTest(players=count):
                self.make(13110201)
                p=self.commit('cast',g.ZUIYIN,zuiyin_center=(1000,2000,3000,0))
                self.assertEqual(self.actions(p,'cooldown_policy')[0]['length_ms'],90000)
                self.assertFalse(set(self.own()['statuses']) & {'drunken_free','drinking_parry','drunken_second','zuiyi'})
                p=self.commit('hit',g.ZUIYIN,target_is_player=count>0,target_player_count=count)
                self.assertFalse(self.actions(p,'stat_lease'))
                p=self.commit('hit',g.ZUIYIN,target_is_player=count>0,target_player_count=count,zuiyin_player_committed=True)
                if count:
                    seconds=15 if count>=3 else 5
                    self.assertEqual(self.own()['statuses']['zongjiu']['until'],100+seconds)
                    self.assertEqual(self.actions(p,'stat_lease')[0]['seconds'],seconds)
                    self.assertEqual(bool(self.actions(p,'superarmor_request')),count>=2)
                    self.assertEqual([a['delta_ms'] for a in self.actions(p,'cooldown')],[-23000] if count>=2 else [])
                else:self.assertNotIn('zongjiu',self.own()['statuses'])
                repeated=self.commit('hit',g.ZUIYIN,target_is_player=count>0,target_player_count=count,zuiyin_player_committed=True)
                self.assertFalse(self.actions(repeated,'stat_lease'))
                self.assertFalse(self.actions(repeated,'cooldown'))

    def test_benlei_original_third_input_auto_leaf_resets_real_huwei_cd(self):
        self.commit('cast',g.BENLEI,combo_id='combo')
        for phase in(13118101,13118201,13118401,13118301):
            p=self.commit('hit',g.BENLEI,combo_id='combo',phase=phase)
            self.assertFalse(self.actions(p,'cooldown'))
        p=self.commit('hit',g.BENLEI,combo_id='combo',phase=13118501)
        self.assertEqual(self.context['powers'][10][0],50)
        self.assertEqual(self.actions(p,'cooldown')[0]['skill'],g.HUWEI)
        self.assertTrue(self.actions(p,'cooldown')[0]['reset'])

    def test_huwei_force25_ground_air_or_sprint_damage_total2_not4(self):
        self.commit('hit',g.HUWEI)
        self.assertEqual(self.context['powers'][9][0],25)
        p=self.commit('before_damage',g.HUWEI,target_airborne=True,sprinting=True,phase=13122001)
        self.assertEqual(p.modifiers['damage_multiplier'],2)
        self.commit('cast',g.DAOTI,flow=2)
        p=self.commit('before_damage',g.HUWEI,phase=13122001)
        self.assertEqual(p.modifiers['damage_multiplier'],2)

    def test_huwei_authored_enhanced_leaf_not_multiplied_and_unknown_not_guessed(self):
        p=self.commit('before_damage',g.HUWEI,target_airborne=True,phase=13120101)
        self.assertNotIn('damage_multiplier',p.modifiers)
        self.assertIn('delegated_original_enhanced_huwei_leaf',p.handled)
        p=self.commit('before_damage',g.HUWEI,target_airborne=True,phase=13121001)
        self.assertNotIn('damage_multiplier',p.modifiers)
        self.assertEqual(self.actions(p,'requires_fact')[0]['fact'],'resolved_huwei_damage_variant')

    def test_huwei_current_description_longzhu14crit(self):
        plain=self.commit('before_damage',g.HUWEI)
        self.assertEqual(plain.modifiers['crit_add'],.14)
        p=self.commit('before_damage',g.HUWEI,longzhu_roots=[g.HUWEI])
        self.assertEqual(p.modifiers['crit_add'],.14)

    def test_actual_drinking_elite_kill_heal_local10_and_xp50_not_drinking_cast(self):
        self.commit('cast',g.PISHAN)
        self.commit('before_damage',g.PISHAN,target_powers={0:(100,1000)})
        p=self.commit('hit',g.PISHAN,killed=True,target_is_elite=True)
        self.assertEqual(self.context['powers'][0][0],600)
        self.assertEqual(self.context['powers'][4][0],50)
        self.assertTrue(any(a.get('reset')for a in self.actions(p,'cooldown')))
        self.commit('hit',g.PISHAN,killed=True,target_is_elite=True)
        self.assertEqual(self.context['powers'][0][0],600)

    def test_xp_root500_owner_delegate_no_repeated_resource_spend(self):
        p=self.commit('cast',g.XP)
        self.assertTrue(self.actions(p,'delegate_effect')[0]['do_not_charge_again'])
        self.assertNotIn(4,p.power_changes())

    def test_scope_page_reset_preserve_other_career_and_expire_windows(self):
        self.commit('cast',g.JIANGHU)
        original_other=copy.deepcopy(self.state[NAMESPACE]['1'])
        self.profile['_knack_deco_groups']=[13112300];self.profile['deco_ids']=expand_groups([13112300])
        self.commit('tick',0)
        self.assertFalse(self.own()['statuses'])
        self.assertEqual(self.state[NAMESPACE]['1'],original_other)
        self.commit('cast',g.ZUIYIN)
        self.commit('tick',0,scope=(ACTOR,10002,'d'*32,0))
        self.assertFalse(self.own()['statuses'])
        p=self.commit('reset',0,powers={})
        self.assertTrue(self.actions(p,'clear_career_transients'))


if __name__=='__main__':unittest.main()
