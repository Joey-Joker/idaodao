"""Pure sister-version facts/transaction tests;no game or true Store."""
from pathlib import Path
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
import native_xueyi_mechanics as xy
A=101;T=202;S=303;SCOPE=(A,10001,'xueyi-isolated',0)
def acts(q,kind=None,feature=None):return [r for r in q.actions if(kind is None or r['kind']==kind)and(feature is None or r.get('feature')==feature)]
class XueyiMechanicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[11]
    def profile(self,*kids):
        p=copy.deepcopy(self.base);p['_knack_deco_groups']=[xy.KNACK[k]for k in kids];p['deco_ids']=expand_groups(p['_knack_deco_groups']);return p
    def sister(self,**kw):
        p=dict(actor=S,owner=A,scope=SCOPE,identity_verified=True,state_verified=True,pose_fresh=True,revision_kind='presence_transition',revision=1,
            exists=True,summoned_at=-40,hp=[400,1000],position=[50,0,0,0]);p.update(kw);return p
    def ctx(self,root=None,now=10.,flow=1,ordinal=1,**kw):
        c=dict(scope=SCOPE,powers={0:(500,1000),1:(50,100),3:(0,100),9:(0,100),10:(0,100)},now=now,root=root,flow=flow,generation=1,ordinal=ordinal,
            event_id=f'{root}:{now}:{flow}:{ordinal}',accepted=True,hit=True,target=T,position=[0,0,0,0],target_position=[100,0,0,0],
            target_is_player=False,target_super_armor=False,target_count=1,player_target_count=1,target_control_immune=False,controlled=False,
            damage_source_actor=A,sister=self.sister(),forward_motion_owner_verified=True,in_house=False,rest_ready_owner_verified=True,
            summon_ground_owner_verified=True,summon_position=[50,0,0,0],damage=20,pierces_immunity=False,pierces_control_immunity=False,
            xueyi_resource_mapping=dict(owner=A,scope=SCOPE,light=9,shadow=10,policy='offline_explicit_custom0_light_custom1_shadow'),
            hostiles_verified=True,hostiles=[dict(actor=T,generation=1,scope=SCOPE,hostile_verified=True,alive=True,position=[100,0,0,0],control_immune=False)])
        if kw.get('sister_attack_proven')is True:c['event_id']+=':actual-sister-hit'
        c.update(kw);return c
    def apply(self,event,p,s,c):
        before=copy.deepcopy(s);cp=copy.deepcopy(c);q=xy.evaluate(event,p,s,c);self.assertEqual(s,before);self.assertEqual(c,cp)
        q.validate(p,s,c);ns=q.install(s);powers=copy.deepcopy(c['powers']);powers.update(q.power_changes());return ns,powers,q
    def cast(self,root,*kids,**kw):
        p=self.profile(*kids);s,pow,q=self.apply('cast',p,{},self.ctx(root,**kw));return p,s,pow,q
    def sibling(self,root,**kw):
        c=dict(sister_attack_proven=True,damage_source_actor=S,sister_parent_root=root,sister_parent_flow=1,sister_parent_generation=1);c.update(kw);return c

    def test_recall_requires_original_thirtyfive_seconds_and_actual_transition_rest30(self):
        with self.assertRaisesRegex(ValueError,'thirty-five'):self.cast(11141006,sister=self.sister(summoned_at=-24))
        p,s,pow,q=self.cast(11141006);self.assertTrue(acts(q,feature='sister.recall'))
        with self.assertRaisesRegex(ValueError,'pending'):xy.evaluate('cast',p,s,self.ctx(11141006,flow=2,powers=pow))
        missing=self.sister(exists=False,revision=2)
        s,pow,q=self.apply('tick',p,s,self.ctx(now=11,powers=pow,sister=missing,sister_exit_owner_verified=True))
        self.assertEqual(s['career_semantics']['11']['counters']['sister_ready_at'],41);self.assertTrue(acts(q,feature='passive.sister_exit'))
        with self.assertRaisesRegex(ValueError,'rest'):xy.evaluate('cast',p,s,self.ctx(11141068,now=40,flow=3,powers=pow,sister=missing))
        q=xy.evaluate('cast',p,s,self.ctx(11141068,now=41,flow=3,powers=pow,sister=missing));self.assertTrue(acts(q,feature='summon.native_landing'))

    def test_summon_requires_missing_original_ground_nonhouse_and_rest_proof(self):
        with self.assertRaisesRegex(ValueError,'already present'):self.cast(11141068)
        for kw in [dict(in_house=None),dict(rest_ready_owner_verified=False),dict(summon_ground_owner_verified=False),dict(summon_position=[2501,0,0,0])]:
            with self.assertRaises(ValueError):self.cast(11141068,sister=self.sister(exists=False),**kw)
        p,s,pow,q=self.cast(11141068,sister=self.sister(exists=False));self.assertNotIn('birth_qisha',s['career_semantics']['11']['counters']);self.assertTrue(acts(q,feature='summon.native_landing'))

    def test_hold_hands_only_actual_sister_within_one_meter_and_toggle(self):
        p,s,pow,q=self.cast(11141007,target=S);self.assertTrue(acts(q,feature='sister.hands')[0]['enabled'])
        _,_,q=self.apply('cast',p,s,self.ctx(11141007,flow=2,target=S,powers=pow));self.assertFalse(acts(q,feature='sister.hands')[0]['enabled'])
        for kw in [dict(target=T),dict(target=S,sister=self.sister(position=[101,0,0,0]))]:
            with self.assertRaisesRegex(ValueError,'Hold hands'):self.cast(11141007,**kw)

    def test_basic_and_five_actual_body_and_sister_resource_per_phase_not_aoe(self):
        p=self.profile();s,pow,q=self.apply('hit',p,{},self.ctx(11141018));self.assertEqual(pow[9][0],2)
        s,pow,q=self.apply('hit',p,s,self.ctx(11141018,target=999,event_id='extra-target',powers=pow));self.assertEqual(pow[9][0],2)
        s,pow,q=self.apply('hit',p,s,self.ctx(11141026,ordinal=2,powers=pow));self.assertEqual(pow[9][0],7)
        s,pow,q=self.apply('hit',p,s,self.ctx(11141026,ordinal=2,powers=pow,**self.sibling(11141026)));self.assertEqual(pow[10][0],10)
        with self.assertRaisesRegex(ValueError,'impact actor'):xy.evaluate('hit',p,s,self.ctx(11141018,powers=pow,damage_source_actor=None,event_id='new-unknown-source'))

    def test_jingang_is_two_original_strikes_restores_twenty_without_sister_coattack(self):
        p,s,pow,q=self.cast(11141026,target_super_armor=True);self.assertEqual(pow[9][0],20);self.assertEqual(acts(q,feature='five.jingang_two')[0]['phases'],2)
        q=xy.evaluate('before_damage',p,s,self.ctx(11141026,powers=pow));self.assertFalse(q.modifiers)
        with self.assertRaisesRegex(ValueError,'no sister'):xy.evaluate('hit',p,s,self.ctx(11141026,powers=pow,**self.sibling(11141026)))
        p,s,pow,_=self.cast(11141026,target_super_armor=True,sister=self.sister(exists=False));self.assertEqual(pow[9][0],20)
        with self.assertRaisesRegex(ValueError,'superarmor'):self.cast(11141026,target_super_armor=None)

    def test_sister_presence_damage_local_bonus_and_missing_sister_does_not_help(self):
        p=self.profile();q=xy.evaluate('before_damage',p,{},self.ctx(11141026));self.assertEqual(q.modifiers['damage_multiplier'],1.2)
        q=xy.evaluate('before_damage',p,{},self.ctx(11141026,sister=self.sister(exists=False)));self.assertFalse(q.modifiers)
        with self.assertRaisesRegex(ValueError,'present'):self.cast(11141045,sister=self.sister(exists=False))

    def test_light100_shadow100_local_consume_once_ten_second_stats_fifteen_second_enhance(self):
        p=self.profile();powers=self.ctx()['powers'];powers[9]=(98,100)
        s,pow,q=self.apply('hit',p,{},self.ctx(11141018,powers=powers));self.assertEqual(pow[9][0],0)
        self.assertEqual(acts(q,feature='passive.light100')[0]['seconds'],10)
        powers=copy.deepcopy(pow);powers[10]=(90,100)
        s,pow,q=self.apply('hit',p,s,self.ctx(11141026,powers=powers,**self.sibling(11141026)))
        self.assertEqual(pow[10][0],0);self.assertEqual(s['career_semantics']['11']['statuses']['weiman_ready']['until'],25)
        s,pow,q=self.apply('cast',p,s,self.ctx(11141022,flow=2,powers=pow));self.assertNotIn('weiman_ready',s['career_semantics']['11']['statuses'])
        q=xy.evaluate('before_damage',p,s,self.ctx(11141022,flow=2,powers=pow,last_phase=True));self.assertEqual(q.modifiers['damage_multiplier'],1.5);self.assertEqual(acts(q,feature='weiman.last_range')[0]['cm'],200)
        s,pow,q=self.apply('cast',p,s,self.ctx(11141022,flow=3,powers=pow));q=xy.evaluate('before_damage',p,s,self.ctx(11141022,flow=3,powers=pow));self.assertFalse(q.modifiers)

    def test_resource_mapping_requires_original_proof_or_explicit_local_and_no_shared_state_pollution(self):
        p=self.profile()
        for mapping in (None,dict(owner=A,scope=SCOPE,light=9,shadow=10),dict(owner=A,scope=SCOPE,light=9,shadow=9,source_verified=True)):
            with self.assertRaises(ValueError):xy.evaluate('hit',p,{},self.ctx(11141018,xueyi_resource_mapping=mapping))
        q=xy.evaluate('hit',p,{},self.ctx(11141018,xueyi_resource_mapping=dict(owner=A,scope=SCOPE,light=9,shadow=10,source_verified=True)));self.assertEqual(q.power_changes()[9][0],2)

    def test_weiman_three_forms_enhanced_single_player_control_and_nonplayer_bonus(self):
        p=self.profile(61702);powers=self.ctx()['powers'];powers[10]=(90,100)
        s,pow,_=self.apply('hit',p,{},self.ctx(11141026,powers=powers,**self.sibling(11141026)))
        s,pow,_=self.apply('cast',p,s,self.ctx(11141022,powers=pow,flow=2))
        for player,count,expected in ((True,1,True),(True,2,False),(False,1,False),(None,1,False)):
            q=xy.evaluate('hit',p,s,self.ctx(11141022,powers=pow,flow=2,target_count=count,target_is_player=player))
            self.assertEqual(bool(acts(q,feature='weiman.wuqu')),expected)
        p=self.profile(61703);q=xy.evaluate('before_damage',p,{},self.ctx(11141022));self.assertEqual(q.modifiers['damage_multiplier'],1.5)
        q=xy.evaluate('before_damage',p,{},self.ctx(11141022,target_is_player=True));self.assertFalse(q.modifiers)
        q=xy.evaluate('before_damage',p,{},self.ctx(11141022,target_is_player=None));self.assertFalse(q.modifiers)
        p=self.profile(61704);q=xy.evaluate('before_damage',p,{},self.ctx(11141022,player_target_count=9));self.assertEqual(q.modifiers['damage_multiplier'],1.5)

    def test_weiman_actual_channel_only_control_immunity(self):
        p,s,pow,_=self.cast(11141022)
        q=xy.evaluate('incoming',p,s,self.ctx(powers=pow,weiman_channel_active=True,weiman_cast_token='11141022:1:1'));self.assertTrue(acts(q,feature='weiman.channel_armor'));self.assertFalse(q.modifiers)
        q=xy.evaluate('incoming',p,s,self.ctx(powers=pow,weiman_channel_active=True,weiman_cast_token='wrong'));self.assertFalse(acts(q,feature='weiman.channel_armor'))

    def test_guard_periodic_actual_block_opens_one_ten_meter_counter_and_no_refresh(self):
        p,s,pow,q=self.cast(11141032,guard_owner_verified=True);self.assertEqual(acts(q,feature='guard.periodic')[0]['cadence_ms'],500)
        with self.assertRaisesRegex(ValueError,'refresh'):xy.evaluate('cast',p,s,self.ctx(11141032,flow=2,powers=pow,guard_owner_verified=True))
        s,pow,q=self.apply('incoming',p,s,self.ctx(now=10.2,powers=pow,guard_native_active=True,block_success_proven=True,legacy_block_applied=False));self.assertEqual(q.modifiers['damage_multiplier'],.5)
        with self.assertRaisesRegex(ValueError,'ten meters'):xy.evaluate('cast',p,s,self.ctx(11141032,flow=2,powers=pow,target_position=[1001,0,0,0]))
        s,pow,q=self.apply('cast',p,s,self.ctx(11141032,flow=2,powers=pow));self.assertTrue(acts(q,kind='allow_recast'));self.assertNotIn('guard_follow',s['career_semantics']['11']['statuses'])
        q=xy.evaluate('incoming',p,s,self.ctx(now=10.3,powers=pow,guard_native_active=True,block_success_proven=True,legacy_block_applied=False));self.assertFalse(q.modifiers)

    def test_guard_group_damage_and_gains_once_per_actual_phase(self):
        p=self.profile();q=xy.evaluate('before_damage',p,{},self.ctx(11141032,target_count=4));self.assertEqual(q.modifiers['damage_multiplier'],1.3)
        s,pow,q=self.apply('hit',p,{},self.ctx(11141032,target_count=4));self.assertEqual((pow[9][0],pow[10][0]),(20,20))
        q=xy.evaluate('hit',p,s,self.ctx(11141032,target_count=4,target=999,event_id='next-aoe-target',powers=pow));self.assertFalse(q.power_changes())

    def test_dash_forms_exact_wuqu_child_qisha_real_nonplayer_reset_and_pojun_path(self):
        p=self.profile(62102);q=xy.evaluate('before_damage',p,{},self.ctx(11141034,actual_skill_id=111410351));self.assertEqual(q.modifiers['dingli_damage_multiplier'],1.5)
        q=xy.evaluate('before_damage',p,{},self.ctx(11141034,actual_skill_id=11141034));self.assertFalse(q.modifiers)
        p=self.profile(62103);q=xy.evaluate('hit',p,{},self.ctx(11141034));self.assertFalse(acts(q,kind='cooldown'))
        for leaf,player,expected in ((11141019,False,False),(11141020,False,False),(11141021,False,True),(11141021,True,False)):
            q=xy.evaluate('hit',p,{},self.ctx(11141018,actual_skill_id=leaf,target_is_player=player))
            cds=acts(q,kind='cooldown')
            self.assertEqual(bool(cds),expected)
            if cds:self.assertEqual((cds[0]['skill'],cds[0]['delta_ms']),(11141032,-4000))
        p,s,pow,q=self.cast(11141034,62104);self.assertTrue(acts(q,feature='dash.pojun_path'));q=xy.evaluate('before_damage',p,s,self.ctx(11141034,powers=pow,actual_travel_hit=True,target_count=4));self.assertEqual(q.modifiers['damage_multiplier'],1.3)

    def test_assist_original_sister_required_actual_hit_shadow10_wuqu_extra30(self):
        p,s,pow,q=self.cast(11141037,62302);self.assertTrue(acts(q,kind='clear_control'))
        s,pow,q=self.apply('hit',p,s,self.ctx(11141037,powers=pow,**self.sibling(11141037)));self.assertEqual(pow[10][0],40);self.assertTrue(acts(q,feature='assist.launch'))
        with self.assertRaisesRegex(ValueError,'parent'):xy.evaluate('hit',p,s,self.ctx(11141037,powers=pow,event_id='new-invalid-parent-receipt',**self.sibling(11141037,sister_parent_flow=2)))

    def test_assist_qisha_nonplayer3x_pojun_uncontrolled_cd25(self):
        p=self.profile(62303);q=xy.evaluate('before_damage',p,{},self.ctx(11141037,**self.sibling(11141037)));self.assertEqual(q.modifiers['damage_multiplier'],3)
        q=xy.evaluate('before_damage',p,{},self.ctx(11141037,target_is_player=True,**self.sibling(11141037)));self.assertFalse(q.modifiers)
        _,_,_,q=self.cast(11141037,62304,controlled=False);self.assertEqual(acts(q,kind='set_cooldown')[0]['total_ms'],25000)
        _,_,_,q=self.cast(11141037,62304,controlled=True);self.assertFalse(acts(q,kind='set_cooldown'))
        _,_,_,q=self.cast(11141037,62304,controlled=None);self.assertFalse(acts(q,kind='set_cooldown'))

    def test_inverse_two_original_seconds_wuqu3_qisha_no_control_pojun_explicit_area(self):
        for kids,seconds in [((),2),((61902,),3)]:
            p=self.profile(*kids);q=xy.evaluate('hit',p,{},self.ctx(11141045,**self.sibling(11141045)));self.assertEqual(acts(q,feature='inverse.suppress')[0]['seconds'],seconds)
        p=self.profile(61903);q=xy.evaluate('before_damage',p,{},self.ctx(11141045,**self.sibling(11141045)));self.assertEqual(q.modifiers['damage_multiplier'],4)
        q=xy.evaluate('hit',p,{},self.ctx(11141045,**self.sibling(11141045)));self.assertFalse(acts(q,kind='control'))
        p=self.profile(61904);q=xy.evaluate('hit',p,{},self.ctx(11141045,target_is_player=True,existing_offline_area_damage_amount=70,**self.sibling(11141045)));self.assertFalse(acts(q,kind='control'));self.assertEqual(acts(q,feature='inverse.pojun_area')[0]['amount'],70)

    def summon_landed(self,*kids,**kw):
        p,s,pow,q=self.cast(11141068,*kids,sister=self.sister(exists=False))
        p2=self.sister(revision=2,summoned_at=10)
        c=self.ctx(now=10.1,powers=pow,sister=p2,sister_landing_owner_verified=True,sister_landing_parent='11141068:1:1',**kw)
        s,pow,q=self.apply('tick',p,s,c);return p,s,pow,q

    def test_summon_wuqu_actual_landing_only_knockup_qisha_lifetime_actor_bound(self):
        p,s,pow,q=self.summon_landed(62402);self.assertTrue(acts(q,feature='summon.wuqu_launch'))
        p,s,pow,q=self.summon_landed(62403)
        c=self.ctx(11141026,powers=pow,sister=self.sister(revision=2,summoned_at=10),**self.sibling(11141026))
        q=xy.evaluate('before_damage',p,s,c);self.assertEqual(q.modifiers['damage_multiplier'],2.8)
        c.update(target_is_player=True);q=xy.evaluate('before_damage',p,s,c);self.assertEqual(q.modifiers['damage_multiplier'],0)
        q=xy.evaluate('hit',p,s,c);self.assertFalse(q.power_changes());self.assertFalse(acts(q,'control'));self.assertFalse(acts(q,'heal_owned_sister'))
        c.update(sister=self.sister(revision=2,summoned_at=9))
        with self.assertRaisesRegex(ValueError,'identity/birth'):xy.evaluate('before_damage',p,s,c)

    def test_summon_pojun_actual_two_distinct_player_hits_shadow100_not_count_hint(self):
        victims=[dict(actor=n,scope=SCOPE,actual_landing_hit=True,is_player=True,hostile_verified=True)for n in(202,404)]
        p,s,pow,q=self.summon_landed(62404,landing_player_hits_verified=True,landing_player_hits=victims)
        self.assertTrue(acts(q,feature='passive.shadow100'));self.assertEqual(pow[10][0],0);self.assertIn('weiman_ready',s['career_semantics']['11']['statuses'])
        _,_,pow,q=self.summon_landed(62404,landing_player_hits_verified=True,landing_player_hits=[victims[0],victims[0]]);self.assertFalse(q.power_changes())
        _,_,pow,q=self.summon_landed(62404,player_target_count=10);self.assertFalse(q.power_changes())

    def test_rebirth_hp_below_ten_percent_transfer_capped_half_sister_and_180s_lock(self):
        p=self.profile();powers=self.ctx()['powers'];powers[0]=(90,1000)
        s,pow,q=self.apply('tick',p,{},self.ctx(powers=powers,sister=self.sister(hp=[800,1000]),sister_sacrifice_owner_admitted=True))
        self.assertEqual(pow[0],(640,1000));self.assertEqual(acts(q,kind='sacrifice_owned_sister')[0]['transfer'],500);self.assertEqual(acts(q,kind='sacrifice_owned_sister')[0]['longzhu_heal'],50)
        powers=copy.deepcopy(pow);powers[0]=(80,1000)
        q=xy.evaluate('tick',p,s,self.ctx(now=189,powers=powers,sister_sacrifice_owner_admitted=True));self.assertFalse(q.power_changes())
        q=xy.evaluate('tick',p,s,self.ctx(now=190,powers=powers,sister_sacrifice_owner_admitted=True));self.assertFalse(q.power_changes())
        s,_,_=self.apply('tick',p,s,self.ctx(now=190,powers=powers,sister=self.sister(exists=False,revision=2),sister_exit_owner_verified=True))
        q=xy.evaluate('tick',p,s,self.ctx(now=221,powers=powers,sister=self.sister(summoned_at=220,revision=3),sister_sacrifice_owner_admitted=True));self.assertEqual(q.power_changes()[0][0],530)
        powers[0]=(100,1000);q=xy.evaluate('tick',p,{},self.ctx(powers=powers,sister_sacrifice_owner_admitted=True));self.assertFalse(q.power_changes())
        powers[0]=(90,1000);q=xy.evaluate('tick',p,{},self.ctx(powers=powers,sister_sacrifice_owner_admitted=None));self.assertFalse(q.power_changes())

    def test_sister_area_incoming_local_reduction_only_actual_sister_and_area_fact(self):
        p=self.profile();q=xy.evaluate('incoming',p,{},self.ctx(damage_target_actor=S,is_area_damage=True));self.assertEqual(q.modifiers['damage_multiplier'],.2)
        q=xy.evaluate('incoming',p,{},self.ctx(damage_target_actor=S,is_area_damage=None));self.assertFalse(q.modifiers)
        with self.assertRaisesRegex(ValueError,'Foreign'):xy.evaluate('incoming',p,{},self.ctx(damage_target_actor=999,is_area_damage=True))

    def test_drinking_elite_reset_restore_sister_and_conflicting615_forms_never_invent_conglong(self):
        p=self.profile();s,pow,q=self.apply('hit',p,{},self.ctx(11141047,killed=True,target_is_elite=True,drinking_triggered=True));self.assertEqual(pow[9][0],15);self.assertTrue(acts(q,kind='restore_owned_sister'));self.assertTrue(acts(q,kind='cooldown'))
        for kid in (61502,61503,61504):
            p,s,pow,q=self.cast(11141047,kid);self.assertTrue(acts(q,feature='huanxue.knack_text_conflict'));self.assertFalse(acts(q,kind='cooldown'));self.assertFalse(q.modifiers)

    def test_cleanse_restores_full_dingli_only_actual_original_motion_is_immune(self):
        p,s,pow,q=self.cast(11141076,backstep_owner_verified=True,backstep_motion_token='native-backstep');self.assertEqual(pow[3],(100,100));self.assertTrue(acts(q,kind='clear_control'))
        q=xy.evaluate('incoming',p,s,self.ctx(now=10.5,powers=pow,motion_active=True,backstep_motion_token='native-backstep'));self.assertEqual(q.modifiers['damage_multiplier'],0)
        q=xy.evaluate('incoming',p,s,self.ctx(now=12,powers=pow,motion_active=True,backstep_motion_token='native-backstep'));self.assertFalse(q.modifiers)

    def test_unknown_source_broadening_and_existing_scalars_events_do_not_double(self):
        p=self.profile(62103);q=xy.evaluate('hit',p,{},self.ctx(11141034,already_applied_features=['dash.qisha_cd']));self.assertFalse(acts(q,kind='cooldown'))
        p=self.profile(61703);q=xy.evaluate('before_damage',p,{},self.ctx(11141022,already_applied_features=['weiman.qisha']));self.assertFalse(q.modifiers)
        with self.assertRaisesRegex(ValueError,'parent'):xy.evaluate('before_damage',p,{},self.ctx(11141022,**self.sibling(11141022,sister_parent_generation=99)))

    def test_xp_500_and_passive_leave_native_visual_phase_and_cost_owner_sole(self):
        _,_,_,q=self.cast(11141070);self.assertFalse(q.power_changes());self.assertTrue(acts(q,feature='xp.cost_phases'))
        _,_,_,q=self.cast(11141017);self.assertTrue(acts(q,feature='passive.owner'))

    def test_transaction_cas_rollback_scope_profile_dead_reset_other_namespace(self):
        p=self.profile();s={'career_semantics':{'0':{'keep':True}}};c=self.ctx(11141018);q=xy.evaluate('hit',p,s,c)
        self.assertEqual(c['powers'][9][0],0);self.assertEqual(s,{'career_semantics':{'0':{'keep':True}}})
        bad=copy.deepcopy(c);bad['powers'][9]=(1,100)
        with self.assertRaisesRegex(ValueError,'resource'):q.validate(p,s,bad)
        ns=q.install(s);self.assertTrue(ns['career_semantics']['0']['keep'])
        with self.assertRaisesRegex(ValueError,'scope changed'):xy.evaluate('tick',p,ns,self.ctx(scope=(A,10002,'other',0)))
        changed=copy.deepcopy(p);changed['level']=129
        with self.assertRaisesRegex(ValueError,'profile changed'):xy.evaluate('tick',changed,ns,self.ctx())
        powers=self.ctx()['powers'];powers[0]=(0,1000)
        with self.assertRaisesRegex(ValueError,'Dead'):xy.evaluate('tick',p,{},self.ctx(powers=powers))
        _,_,q=self.apply('reset',p,ns,self.ctx());self.assertTrue(acts(q,kind='clear_career_mechanics'))

    def test_scene_and_knack_reset_does_not_reset_same_owner_180_second_rebirth_or_rest(self):
        p=self.profile();powers=self.ctx()['powers'];powers[0]=(90,1000)
        s,pow,_=self.apply('tick',p,{},self.ctx(powers=powers,sister_sacrifice_owner_admitted=True))
        new_scope=(A,10002,'next-map',0)
        s,pow,q=self.apply('reset',p,s,self.ctx(now=20,scope=new_scope,powers=pow))
        counters=s['career_semantics']['11']['counters'];self.assertEqual(counters['rebirth_ready_at'],190);self.assertEqual(counters['sister_ready_at'],50)
        self.assertNotIn('sister',counters)
if __name__=='__main__':unittest.main()
