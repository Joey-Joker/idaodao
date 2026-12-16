"""Isolated actual-fact event sequences, no processes/real Store/native IO."""
from pathlib import Path
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
import native_yihua_mechanics as yh
ACTOR=101;TARGET=202;ALLY=303;IMAGE=404;SCOPE=(ACTOR,10001,'isolated-yihua',0)
def actions(q,kind=None,feature=None):return [a for a in q.actions if(kind is None or a['kind']==kind)and(feature is None or a.get('feature')==feature)]

class YihuaMechanicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[9]
    def profile(self,*kids):
        p=copy.deepcopy(self.base);p['_knack_deco_groups']=[yh.KNACK[k]for k in kids];p['deco_ids']=expand_groups(p['_knack_deco_groups']);return p
    def ctx(self,root=None,now=10.,flow=1,ordinal=1,**kw):
        c=dict(scope=SCOPE,powers={0:(500,1000),1:(30,100),4:(1000,1000),9:(20,100)},now=now,root=root,flow=flow,generation=1,ordinal=ordinal,
            event_id=f'{root}:{now}:{flow}:{ordinal}',target=TARGET,position=[0,0,0,0],target_position=[100,0,0,0],accepted=True,hit=True,
            pose_verified=True,forward_motion_owner_verified=True,return_motion_owner_verified=True,controlled=False,target_is_boss=False,
            target_is_player=False,target_control_immune=False,target_dingli_broken=False,target_count=1,legacy_yuling_gain_applied=False,
            team_roster_verified=True,team=[dict(actor=ALLY,scope=SCOPE,position=[500,0,0,0],team_verified=True,alive=True)],
            hostile_roster_verified=True,hostiles=[dict(actor=TARGET,scope=SCOPE,position=[100,0,0,0],hostile_verified=True,alive=True,control_immune=False)],
            damage=20,pierces_immunity=False,pierces_control_immunity=False)
        c.update(kw);return c
    def image(self,kind='mirror',parent='20013001:1:1',**kw):
        p=dict(actor=IMAGE,source_actor=ACTOR,subject=TARGET,scope=SCOPE,identity_verified=True,pose_fresh=True,position=[100,0,0,0],alive=True,image_kind=kind,parent_cast=parent)
        p.update(kw);return p
    def apply(self,event,p,s,c):
        before=copy.deepcopy(s);powers=copy.deepcopy(c['powers']);q=yh.evaluate(event,p,s,c)
        self.assertEqual(s,before);self.assertEqual(c['powers'],powers);self.assertTrue(q.validate(p,s,c))
        out=q.install(s);updated=copy.deepcopy(c['powers']);updated.update(q.power_changes());return out,updated,q
    def cast(self,root,*kids,**kw):
        p=self.profile(*kids);s,powers,q=self.apply('cast',p,{},self.ctx(root,**kw));return p,s,powers,q
    def mingyu(self,s):return s['career_semantics']['9']['counters'].get('mingyu',{}).get('layers',0)

    def test_wuyun_five_original_phases_charge11_not_mingyu(self):
        p,s,pow,q=self.cast(20001001)
        a=actions(q,feature='wuyun.five_phases')[0];self.assertEqual(a['charge_buff'],20003032);self.assertTrue(a['charge_elapsed_proof_required']);self.assertTrue(a['not_mingyu'])
        self.assertEqual(self.mingyu(s),0)
        q=yh.evaluate('before_damage',p,s,self.ctx(20001001,powers=pow));self.assertFalse(q.modifiers);self.assertTrue(actions(q,feature='wuyun.charge_tiers'))

    def test_huasha_ten_yuling_once_and_no_double_legacy_gain(self):
        p,s,pow,q=self.cast(20002001);self.assertEqual(pow[9],(30,100))
        q=yh.evaluate('cast',p,s,self.ctx(20002001,powers=pow,event_id='changed-target-same-cast',target=999));self.assertFalse(q.power_changes())
        _,_,pow,_=self.cast(20002001,legacy_yuling_gain_applied=True);self.assertEqual(pow[9],(20,100))
        _,_,pow,q=self.cast(20002001,legacy_yuling_gain_applied=None);self.assertEqual(pow[9],(20,100));self.assertTrue(actions(q,kind='defer_mechanic'))

    def test_mingyu_ten_from_pojun_actual_ally_then_one_empowered_huasha(self):
        p,s,pow,q=self.cast(20011001,58304);self.assertEqual(self.mingyu(s),10)
        s,pow,q=self.apply('cast',p,s,self.ctx(20002001,flow=2,powers=pow));self.assertEqual(self.mingyu(s),0)
        q=yh.evaluate('before_damage',p,s,self.ctx(20002001,flow=2,powers=pow));self.assertEqual(q.modifiers['damage_multiplier'],4.)
        q=yh.evaluate('hit',p,s,self.ctx(20002001,flow=2,powers=pow));self.assertEqual(actions(q,feature='huasha.empowered_suppress')[0]['seconds'],1.5)
        s,pow,q=self.apply('cast',p,s,self.ctx(20002001,flow=3,powers=pow));q=yh.evaluate('before_damage',p,s,self.ctx(20002001,flow=3,powers=pow));self.assertNotIn('damage_multiplier',q.modifiers)

    def test_mingyu_absorption_requires_real_receipt_or_explicit_local_rng(self):
        p=self.profile();s={}
        for i in range(12):
            s,_,q=self.apply('hit',p,s,self.ctx(20001001,flow=i,absorption_proven=True,absorption_owner_verified=True,absorption_event_token=f'actual{i}',absorption_source_actor=TARGET))
        self.assertEqual(self.mingyu(s),10)
        with self.assertRaisesRegex(ValueError,'receipt'):yh.evaluate('hit',p,{},self.ctx(20001001,absorption_proven=True))
        with self.assertRaisesRegex(ValueError,'source'):yh.evaluate('hit',p,{},self.ctx(20001001,absorption_proven=True,absorption_owner_verified=True,absorption_event_token='x',absorption_source_actor=999))
        q=yh.evaluate('hit',p,{},self.ctx(20001001));self.assertFalse(actions(q,kind='career_layers'))
        s,_,q=self.apply('hit',p,{},self.ctx(20001001,absorption_policy='local20percent_one_layer',rng_roll_verified=True,rng_event_token='rng1',rng_roll=.1));self.assertEqual(self.mingyu(s),1)
        s,_,q=self.apply('hit',p,s,self.ctx(20001001,flow=2,absorption_policy='local20percent_one_layer',rng_roll_verified=True,rng_event_token='rng1',rng_roll=.1));self.assertEqual(self.mingyu(s),1)

    def test_huasha_three_knacks_actual_broken_boss_rng_and_drinking_kill(self):
        p=self.profile(57502);q=yh.evaluate('hit',p,{},self.ctx(20002001,target_dingli_broken=True));self.assertTrue(actions(q,feature='huasha.wuqu'))
        q=yh.evaluate('hit',p,{},self.ctx(20002001,target_dingli_broken=None));self.assertFalse(actions(q,feature='huasha.wuqu'))
        p=self.profile(57503);q=yh.evaluate('hit',p,{},self.ctx(20002001,target_is_boss=True,rng_roll_verified=True,rng_event_token='chance',rng_roll=.19));self.assertTrue(actions(q,kind='cooldown'))
        q=yh.evaluate('hit',p,{},self.ctx(20002001,target_is_boss=True,rng_roll_verified=True,rng_event_token='chance',rng_roll=.2));self.assertFalse(actions(q,kind='cooldown'))
        p=self.profile(57504);q=yh.evaluate('hit',p,{},self.ctx(20002001,killed=True,drinking_triggered=True,target_is_elite=True));self.assertEqual(q.power_changes()[1],(100,100));self.assertTrue(actions(q,feature='huasha.elite_heal'))
        q=yh.evaluate('hit',p,{},self.ctx(20002001,killed=True,drinking_triggered=False));self.assertFalse(q.power_changes())

    def test_huasha_elite_finisher_refresh_is_independent_of_low_health_drinking(self):
        p=self.profile(57504);c=self.ctx(20002001,killed=True,target_is_elite=True,drinking_triggered=False)
        s,_,q=self.apply('hit',p,{},c)
        cooldown,=actions(q,kind='cooldown');self.assertEqual((cooldown['skill'],cooldown['reset']),(20002001,True))
        self.assertTrue(actions(q,feature='huasha.elite_heal'));self.assertFalse(q.power_changes())
        q=yh.evaluate('hit',p,s,dict(c,event_id='same-cast-replay'));self.assertFalse(actions(q,kind='cooldown'));self.assertFalse(actions(q,feature='huasha.elite_heal'))
        for elite,killed in((False,True),(True,False),(None,True)):
            with self.subTest(elite=elite,killed=killed):
                q=yh.evaluate('hit',p,{},self.ctx(20002001,killed=killed,target_is_elite=elite,drinking_triggered=False))
                self.assertFalse(actions(q,kind='cooldown'));self.assertFalse(actions(q,feature='huasha.elite_heal'))

    def test_dayin_native_image_then_shuyu_follows_only_matching_scope_cast(self):
        p,s,pow,q=self.cast(20003001);self.assertEqual(actions(q,feature='dayin.image_pull_area')[0]['original_range_cm'],350)
        image=self.image('dayin','20003001:1:1')
        s,pow,q=self.apply('hit',p,s,self.ctx(20007001,flow=2,image=image,powers=pow));self.assertEqual(pow[9],(50,100));self.assertEqual(actions(q,feature='dayin.follow')[0]['image_actor'],IMAGE)
        bad=self.image('dayin','bad')
        with self.assertRaisesRegex(ValueError,'cast mismatch'):yh.evaluate('hit',p,s,self.ctx(20007001,flow=3,image=bad,powers=pow))
        q=yh.evaluate('hit',p,s,self.ctx(20007001,flow=3,image=self.image('dayin','20003001:1:1',source_actor=999),powers=pow));self.assertFalse(actions(q,kind='delegate_mechanic',feature='dayin.follow'))

    def test_dayin_three_forms_dingli_boss_cd_and_multi_resilience(self):
        p=self.profile(57302);q=yh.evaluate('before_damage',p,{},self.ctx(20003001));self.assertEqual(q.modifiers['dingli_damage_multiplier'],1.1)
        p=self.profile(57303);s,pow,q=self.apply('hit',p,{},self.ctx(20003001,target_is_boss=True));self.assertEqual(actions(q,kind='cooldown')[0]['delta_ms'],-1000)
        q=yh.evaluate('hit',p,s,self.ctx(20003001,target_is_boss=True,target=999,event_id='extra-target',powers=pow));self.assertFalse(actions(q,kind='cooldown'))
        p=self.profile(57304);q=yh.evaluate('hit',p,{},self.ctx(20003001,target_count=2));a=actions(q,feature='dayin.pojun')[0];self.assertEqual((a['value'],a['seconds']),(.8,10))

    def test_taxue_seven_second_return_origin_and_thirty_meter_limit(self):
        p,s,pow,q=self.cast(20004001);s,pow,q=self.apply('cast',p,s,self.ctx(20004001,now=16.9,flow=2,position=[2900,0,0,0],powers=pow))
        self.assertEqual(actions(q,feature='taxue.return7s')[-1]['destination'],[0,0,0,0]);self.assertNotIn('taxue',s['career_semantics']['9']['statuses'])
        p,s,pow,_=self.cast(20004001)
        with self.assertRaisesRegex(ValueError,'thirty'):yh.evaluate('cast',p,s,self.ctx(20004001,flow=2,position=[3001,0,0,0],powers=pow))
        with self.assertRaisesRegex(ValueError,'motion'):yh.evaluate('cast',p,s,self.ctx(20004001,flow=2,return_motion_owner_verified=False,powers=pow))

    def test_taxue_qisha_cd_overlay_and_pojun_automatic_due_once_with_actual_geometry(self):
        _,_,_,q=self.cast(20004001,57703);self.assertEqual(actions(q,feature='taxue.qisha_cd')[0]['delta_ms'],-2000)
        p,s,pow,_=self.cast(20004001,57704)
        q=yh.evaluate('tick',p,s,self.ctx(now=16.99,powers=pow));self.assertFalse(actions(q,feature='taxue.pojun_auto'))
        s,pow,q=self.apply('tick',p,s,self.ctx(now=17,powers=pow,position=[500,0,0,0]));self.assertFalse(actions(q,feature='taxue.pojun_auto'))
        self.assertEqual(s['career_semantics']['9']['counters']['taxue_auto']['at'],17) # 原前进Store/地面消费者拥有自动回返，纯规则不制造移动。
        q=yh.evaluate('tick',p,s,self.ctx(now=18,powers=pow));self.assertFalse(actions(q,feature='taxue.pojun_auto'))
        p,s,pow,_=self.cast(20004001,57704);q=yh.evaluate('tick',p,s,self.ctx(now=17,powers=pow,position=[0,0,0,2]));self.assertFalse(actions(q,kind='allow_recast'))

    def test_taxue_real_hit_arms_caiyu_local_combo_and_third_actual_stage_resets_shuyu(self):
        p=self.profile();s,pow,q=self.apply('hit',p,{},self.ctx(20004001));q=yh.evaluate('before_damage',p,s,self.ctx(20005001,powers=pow));self.assertEqual(q.modifiers['damage_multiplier'],1.5)
        q=yh.evaluate('before_damage',p,s,self.ctx(20005001,powers=pow,target=999));self.assertFalse(q.modifiers)
        q=yh.evaluate('hit',p,s,self.ctx(20005001,powers=pow,actual_skill_id=20005301));self.assertEqual(actions(q,kind='cooldown')[0]['skill'],20007001)
        q=yh.evaluate('hit',p,s,self.ctx(20005001,powers=pow,actual_skill_id=20005201));self.assertFalse(actions(q,kind='cooldown'))

    def test_guiqu_original_backward_motion_only_guard_while_actual_motion_active(self):
        p,s,pow,q=self.cast(20006001,backstep_owner_verified=True,backstep_motion_token='native-token');self.assertEqual(actions(q,feature='guiqu.huan')[0]['seconds'],2)
        q=yh.evaluate('incoming',p,s,self.ctx(now=10.5,powers=pow,motion_active=True,backstep_motion_token='native-token'));self.assertEqual(q.modifiers['damage_multiplier'],0.);self.assertTrue(actions(q,kind='prevent_control'))
        q=yh.evaluate('incoming',p,s,self.ctx(now=10.5,powers=pow,motion_active=None,backstep_motion_token='native-token'));self.assertFalse(q.modifiers)
        q=yh.evaluate('incoming',p,s,self.ctx(now=13,powers=pow,motion_active=True,backstep_motion_token='native-token'));self.assertFalse(q.modifiers)

    def test_guiqu_control_immunity_survives_zero_damage_incoming(self):
        p,s,pow,_=self.cast(20006001,backstep_owner_verified=True,backstep_motion_token='native-token')
        q=yh.evaluate('incoming',p,s,self.ctx(now=10.5,powers=pow,damage=0,motion_active=True,
            backstep_motion_token='native-token',pierces_control_immunity=False))
        self.assertTrue(actions(q,kind='prevent_control',feature='guiqu.guard'))
        self.assertFalse(actions(q,kind='prevent_damage'))

    def test_shuyu_three_forms_single_boss_count_and_gain_once(self):
        p=self.profile(57102);q=yh.evaluate('hit',p,{},self.ctx(20007001));self.assertEqual(q.power_changes()[9],(50,100));self.assertEqual(actions(q,feature='shuyu.wuqu')[0]['seconds'],1)
        p=self.profile(57103);q=yh.evaluate('before_damage',p,{},self.ctx(20007001,target_is_boss=True));self.assertEqual(q.modifiers['damage_multiplier'],2.5)
        p=self.profile(57104);q=yh.evaluate('before_damage',p,{},self.ctx(20007001,target_count=9));self.assertEqual(q.modifiers['damage_multiplier'],1.5)
        q=yh.evaluate('before_damage',p,{},self.ctx(20007001,target_count=None));self.assertFalse(q.modifiers)

    def test_tiandi_first_controlled_only_cleanses_and_unknown_never_grants(self):
        p,s,_,q=self.cast(20009001,controlled=True);self.assertNotIn('tiandi',s['career_semantics']['9']['statuses']);self.assertTrue(actions(q,kind='clear_control'))
        with self.assertRaisesRegex(ValueError,'suppressed'):self.cast(20009001,controlled=None)
        with self.assertRaisesRegex(ValueError,'roster'):self.cast(20009001,team_roster_verified=False)

    def test_tiandi_twenty_second_ramp_one_second_stage_team_and_scope(self):
        p,s,pow,q=self.cast(20009001);self.assertEqual(actions(q,kind='team_modifier')[0]['targets'],[ACTOR,ALLY])
        q=yh.evaluate('before_damage',p,s,self.ctx(20002001,now=20,powers=pow));self.assertAlmostEqual(q.modifiers['crit_damage_add'],.35)
        s,pow,q=self.apply('cast',p,s,self.ctx(20009001,flow=2,controlled=True,powers=pow));self.assertEqual(len(actions(q,feature='tiandi.second_armor')),2);self.assertEqual(actions(q,feature='tiandi.second_armor')[0]['seconds'],2)
        with self.assertRaisesRegex(ValueError,'consumed'):yh.evaluate('cast',p,s,self.ctx(20009001,flow=3,powers=pow))
        q=yh.evaluate('before_damage',p,s,self.ctx(20002001,now=30,powers=pow));self.assertNotIn('crit_damage_add',q.modifiers)

    def test_tiandi_three_forms_charge_boss_damage_and_armor_at_recast(self):
        p,s,pow,_=self.cast(20009001,57902);q=yh.evaluate('incoming',p,s,self.ctx(now=10.2,powers=pow,tiandi_native_charging=True));self.assertTrue(actions(q,kind='prevent_control'));self.assertFalse(q.modifiers)
        q=yh.evaluate('incoming',p,s,self.ctx(now=10.2,powers=pow,tiandi_native_charging=None));self.assertFalse(actions(q,kind='prevent_control'))
        p,s,pow,_=self.cast(20009001,57903)
        for boss,at,multiplier in ((True,10,1.1),(True,29.999,1.1),(True,30,1),(False,10,1),(None,10,1)):
            q=yh.evaluate('before_damage',p,s,self.ctx(20002001,powers=pow,target_is_boss=boss,now=at))
            self.assertEqual(q.modifiers.get('damage_multiplier',1),multiplier)
            self.assertNotIn('force_crit',q.modifiers)
        for distance,seconds in ((None,2),(2500,3),(2501,2)):
            with self.subTest(ally_distance_cm=distance):
                p,s,powers,_=self.cast(20009001,57904,team=[])
                context=self.ctx(20009001,flow=2,powers=powers)
                if distance is None:context['team']=[]
                else:context['team'][0]['position']=[distance,0,0,0]
                state,_,q=self.apply('cast',p,s,context)
                allies=[ALLY] if seconds==3 else []
                self.assertEqual([(a['target'],a['seconds']) for a in actions(q,feature='tiandi.second_armor')],
                                 [(actor,seconds) for actor in [ACTOR,*allies]])
                armor=state['career_semantics']['9']['statuses']['tiandi_team_armor']
                self.assertEqual((armor['allies'],armor['until']-armor['start']),(allies,seconds))

    def test_rumeng_three_forms_known_nonboss_binding_boss_damage_and_path(self):
        p,_,_,q=self.cast(20011001,58302);self.assertEqual(actions(q,feature='rumeng.bind')[0]['seconds'],4)
        p,s,pow,q=self.cast(20011001,58303,target_is_boss=True);self.assertFalse(actions(q,kind='control'));q=yh.evaluate('before_damage',p,s,self.ctx(20011001,powers=pow,target_is_boss=True));self.assertEqual(q.modifiers['damage_multiplier'],2)
        enemy=dict(actor=505,scope=SCOPE,hostile_verified=True,on_actual_path=True,alive=True,is_boss=False,control_immune=False)
        _,s,_,q=self.cast(20011001,58304,path_targets_owner_verified=True,path_targets=[enemy]);self.assertEqual(self.mingyu(s),10);self.assertEqual(actions(q,feature='rumeng.pojun_path')[0]['target'],505)
        _,s,_,q=self.cast(20011001,58304,team=[]);self.assertEqual(self.mingyu(s),0)
        for unknown in (True,None):
            with self.assertRaisesRegex(ValueError,'nonboss'):self.cast(20011001,58304,target_is_boss=unknown)

    def test_huajian_one_actual_charged_counter_immune_only_current_nonpiercing_damage(self):
        p,s,pow,_=self.cast(20012001,huajian_charge_owner_verified=True)
        with self.assertRaisesRegex(ValueError,'refresh'):yh.evaluate('cast',p,s,self.ctx(20012001,flow=2,powers=pow,huajian_charge_owner_verified=True))
        s,pow,q=self.apply('incoming',p,s,self.ctx(now=10.2,powers=pow,huajian_native_charging=True,attacker=TARGET,attacker_control_immune=False));self.assertEqual(q.modifiers['damage_multiplier'],0);self.assertEqual(actions(q,feature='huajian.counter')[0]['seconds'],2)
        q=yh.evaluate('incoming',p,s,self.ctx(now=10.3,powers=pow,huajian_native_charging=True,attacker=TARGET));self.assertFalse(q.modifiers)
        p,s,pow,_=self.cast(20012001,huajian_charge_owner_verified=True);q=yh.evaluate('incoming',p,s,self.ctx(now=10.2,powers=pow,huajian_native_charging=True,pierces_immunity=True));self.assertFalse(q.modifiers)

    def test_jieyu_one_second_player_defense_fifteen_image_five_and_expiry(self):
        p,s,pow,q=self.cast(20013001,target_is_player=True);self.assertEqual(actions(q,feature='jieyu.player_defense')[0]['seconds'],15);self.assertEqual(actions(q,feature='jieyu.suppress1')[0]['seconds'],1)
        s,pow,q=self.apply('tick',p,s,self.ctx(now=11,powers=pow,image=self.image()));self.assertEqual(s['career_semantics']['9']['statuses']['jieyu']['image'],IMAGE)
        s,pow,q=self.apply('tick',p,s,self.ctx(now=15,powers=pow));self.assertEqual(actions(q,kind='remove_owned_image')[0]['actor'],IMAGE)
        q=yh.evaluate('tick',p,s,self.ctx(now=16,powers=pow));self.assertFalse(actions(q,kind='remove_owned_image'))

    def test_mirror_damage_self_team_only_exact100_no_recursion_or_duplicate_receipt(self):
        p,s,pow,_=self.cast(20013001)
        c=self.ctx(20013001,powers=pow,target=IMAGE,image=self.image(),mirror_hit=True,damage_proven=True,derived_damage=False,actual_damage=123,damage_source_actor=ALLY,damage_event_token='hit1')
        s,pow,q=self.apply('hit',p,s,c);self.assertEqual(actions(q,kind='owned_reflected_damage')[0]['amount'],123)
        c.update(event_id='same-receipt-new-callback',flow=2);q=yh.evaluate('hit',p,s,c);self.assertFalse(actions(q,kind='owned_reflected_damage'))
        c.update(damage_event_token='hit2',derived_damage=True)
        with self.assertRaisesRegex(ValueError,'non-derived'):yh.evaluate('hit',p,s,c)
        c.update(derived_damage=False,damage_source_actor=999)
        with self.assertRaisesRegex(ValueError,'Only actual'):yh.evaluate('hit',p,s,c)

    def test_mirror_foreign_image_cast_scope_and_expired_lease_cannot_transfer(self):
        p,s,pow,_=self.cast(20013001)
        c=self.ctx(20013001,powers=pow,target=IMAGE,image=self.image(parent='bad'),mirror_hit=True,damage_proven=True,derived_damage=False,actual_damage=123,damage_source_actor=ACTOR,damage_event_token='hit')
        with self.assertRaisesRegex(ValueError,'cast'):yh.evaluate('hit',p,s,c)
        c.update(image=self.image(source_actor=999))
        with self.assertRaisesRegex(ValueError,'Foreign'):yh.evaluate('hit',p,s,c)
        c.update(image=self.image(),now=15)
        with self.assertRaisesRegex(ValueError,'No active'):yh.evaluate('hit',p,s,c)

    def test_flute_toggle_xp_and_models_remain_original_owner_only(self):
        p,s,pow,q=self.cast(20015003);self.assertTrue(actions(q,feature='flute_walk.toggle')[0]['enabled'])
        _,_,q=self.apply('cast',p,s,self.ctx(20015003,flow=2,powers=pow));self.assertFalse(actions(q,feature='flute_walk.toggle')[0]['enabled'])
        _,_,_,q=self.cast(20014001);self.assertEqual(q.power_changes()[4],(500,1000));self.assertTrue(actions(q,feature='xp.phases_cost'))
        _,_,_,q=self.cast(20010001);self.assertFalse(actions(q,kind='career_layers'))

    def test_immutable_cas_io_rollback_death_profile_scope_and_reset(self):
        p=self.profile();s={'career_semantics':{'0':{'untouched':True}}};c=self.ctx(20002001)
        q=yh.evaluate('cast',p,s,c);self.assertEqual(s,{'career_semantics':{'0':{'untouched':True}}});self.assertEqual(c['powers'][9],(20,100))
        bad=copy.deepcopy(c);bad['powers'][9]=(21,100)
        with self.assertRaisesRegex(ValueError,'resource'):q.validate(p,s,bad)
        new=q.install(s);self.assertEqual(new['career_semantics']['0'],{'untouched':True})
        c=self.ctx(20002001,powers={0:(0,1000),1:(30,100),9:(20,100)})
        with self.assertRaisesRegex(ValueError,'Dead'):yh.evaluate('cast',p,{},c)
        c=self.ctx(scope=(ACTOR,10002,'other',0))
        with self.assertRaisesRegex(ValueError,'scope changed'):yh.evaluate('tick',p,new,c)
        altered=copy.deepcopy(p);altered['level']=129
        with self.assertRaisesRegex(ValueError,'profile changed'):yh.evaluate('tick',altered,new,self.ctx())
        _,_,q=self.apply('reset',p,new,self.ctx());self.assertTrue(actions(q,kind='clear_career_mechanics'))

    def test_existing_scalar_owner_does_not_double_and_unverified_rng_never_rolls(self):
        p=self.profile(57103)
        q=yh.evaluate('before_damage',p,{},self.ctx(20007001,target_is_boss=True,already_applied_features=['shuyu.single','shuyu.qisha']))
        self.assertFalse(q.modifiers);self.assertEqual(len(actions(q,kind='delegate_mechanic')),2)
        p=self.profile(57503)
        q=yh.evaluate('hit',p,{},self.ctx(20002001,target_is_boss=True,rng_roll_verified=False,rng_roll=0))
        self.assertFalse(actions(q,kind='cooldown'))
        p=self.profile();c=self.ctx(20001001,hit=False,absorption_proven=True)
        with self.assertRaisesRegex(ValueError,'impact'):yh.evaluate('hit',p,{},c)

if __name__=='__main__':unittest.main()
