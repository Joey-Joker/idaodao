"""Shenwei description event sequences; no client or real Store access."""
from pathlib import Path
import copy
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
from native_shenwei_mechanics import evaluate,profile_effects

ACTOR=(1<<48)+123;TARGET=(2<<48)+55;SCOPE=(ACTOR,10001,'a'*32,0)


class ShenweiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[2]
    def setUp(self):
        self.profile=copy.deepcopy(self.base);self.state={'other_owner':{'keep':True}}
        self.powers={0:(1000,1000),1:(100,100),3:(50,100),4:(500,1000),9:(100,100)}
        self.now=100.;self.serial=0
    def select(self,gid):
        self.profile['_knack_deco_groups']=[gid]if gid else[]
        self.profile['deco_ids']=expand_groups([gid])if gid else[]
    def context(self,root,**kw):
        self.serial+=1
        context=dict(scope=SCOPE,powers=copy.deepcopy(self.powers),now=self.now,root=root,phase=root,
                     flow=self.serial,generation=1,ordinal=1,event_id=str(self.serial),target=TARGET,
                     target_is_player=False,target_is_boss=True)
        context.update(kw)
        return context
    def event(self,event,root,*,install=True,context=None,**kw):
        c=context or self.context(root,**kw);q=evaluate(event,self.profile,self.state,c)
        if install:
            q.validate(self.profile,self.state,c);self.state=q.install(self.state);self.powers.update(q.power_changes())
        return q,c
    def actions(self,q,kind):return [a for a in q.actions if a['kind']==kind]
    def status(self,tag):return self.state[NAMESPACE]['2']['statuses'].get(tag)

    def test_proposals_do_not_mutate_inputs_and_duplicate_has_no_gain(self):
        c=self.context(15311001);before=copy.deepcopy((self.state,c,self.profile));self.powers[9]=(5,100);c['powers']=copy.deepcopy(self.powers)
        before=copy.deepcopy((self.state,c,self.profile));q,_=self.event('cast',15311001,install=False,context=c)
        self.assertEqual((self.state,c,self.profile),before)
        q.validate(self.profile,self.state,c);self.state=q.install(self.state);self.powers.update(q.power_changes())
        duplicate,_=self.event('cast',15311001,context=dict(c,powers=copy.deepcopy(self.powers)))
        self.assertTrue(duplicate.duplicate);self.assertEqual(duplicate.actions,[]);self.assertEqual(duplicate.power_changes(),{})
        self.assertEqual(self.state['other_owner'],{'keep':True})

    def test_scope_resource_and_profile_cas(self):
        q,c=self.event('cast',15311001,install=False)
        with self.assertRaises(ValueError):q.validate(self.profile,self.state,dict(c,scope=(ACTOR,10001,'b'*32,0)))
        with self.assertRaises(ValueError):q.validate(self.profile,self.state,dict(c,powers=dict(self.powers,**{} )|{9:(99,100)}))
        changed=copy.deepcopy(self.profile);changed['level']=129
        with self.assertRaises(ValueError):q.validate(changed,self.state,c)

    def test_backwater_duration_thresholds_and_fill(self):
        for hp,seconds,instant in ((500,17,False),(490,25,True),(450,28,True),(200,40,True),(10,40,True)):
            with self.subTest(hp=hp):
                self.setUp();self.powers[0]=(hp,1000);self.powers[9]=(1,100)
                self.event('cast',15311001);s=self.status('backwater')
                self.assertAlmostEqual(s['until'],100+seconds)
                self.assertEqual(s['instant_sky'],instant);self.assertEqual(self.powers[9],(100,100))

    def test_backwater_pojun_ignores_low_hp_and_damage_hit_does_not_invent_control_count(self):
        self.select(15311201);self.powers[0]=(10,1000);q,c=self.event('cast',15311001)
        self.assertEqual(self.status('backwater')['until'],117);self.assertFalse(self.status('backwater')['instant_sky'])
        self.assertEqual(self.actions(q,'control')[0]['radius_cm'],1000)
        self.assertEqual(self.actions(q,'control')[0]['control'],'suppress')
        h,_=self.event('hit',15311001,hit=True,damage=1,target_count=10)
        self.assertEqual(self.status('backwater')['until'],117)
        self.assertFalse(self.actions(h,'cooldown'))

    def test_backwater_wuqu_absorbs_by_explicit_local_full_hp_capacity(self):
        self.select(15311001);self.event('cast',15311001)
        q,_=self.event('incoming',0,damage=250,attacker=TARGET,attacker_is_player=False)
        self.assertEqual(q.modifiers['incoming_damage_override'],0)
        self.assertEqual(self.powers[9],(75,100))
        q,_=self.event('incoming',0,damage=1000,attacker=TARGET,attacker_is_player=False)
        self.assertEqual(q.modifiers['incoming_damage_override'],250)
        self.assertEqual(self.powers[9],(0,100))

    def test_backwater_qisha_damage_and_npc_threat_expire_at_25_seconds(self):
        self.select(15311101);self.event('cast',15311001)
        self.now=124.999
        for player in (False,True):
            q,_=self.event('before_damage',15308001,target_is_player=player)
            self.assertEqual(q.modifiers['damage_multiplier'],1.2)
            self.assertEqual([a['factor'] for a in self.actions(q,'threat_multiplier')],[] if player else [1.2])
            q,_=self.event('incoming',0,damage=100,attacker_is_player=player)
            self.assertEqual(q.modifiers['incoming_damage_multiplier'],.9)
        self.now=125
        q,_=self.event('before_damage',15308001)
        self.assertNotIn('damage_multiplier',q.modifiers)
        self.assertFalse(self.actions(q,'threat_multiplier'))
        q,_=self.event('incoming',0,damage=100,attacker_is_player=False)
        self.assertNotIn('incoming_damage_multiplier',q.modifiers)

    def test_expired_backwater_no_longer_grants_damage_or_blocks_rage(self):
        self.event('cast',15311001);self.now=117.001;self.powers[9]=(1,100)
        self.event('hit',15304001,hit=True,damage=10)
        self.assertEqual(self.powers[9],(3,100));self.assertIsNone(self.status('backwater'))

    def test_dragon_fallback_cost_and_backwater_nonlethal_hp_threshold(self):
        self.event('cast',15303001);self.assertEqual(self.powers[9],(80,100))
        self.event('cast',15311001);self.event('cast',15303001)
        self.assertEqual(self.powers[9],(85,100));self.assertEqual(self.powers[0],(985,1000))
        self.powers[0]=(199,1000);self.event('cast',15303001)
        self.assertEqual(self.powers[0],(199,1000))

    def test_liefeng_cross_spear_wuqu_damage_and_double_rage_threshold(self):
        for target_wuqu,rage,expected_rage,expected_factor in (
            (False,40,20,2),
            (True,39,19,3),
            (True,40,0,6),
        ):
            with self.subTest(target_wuqu=target_wuqu,rage=rage):
                self.setUp();self.powers[9]=(rage,100)
                self.event('cast',15314001)
                _,dragon=self.event('cast',15303001,target_backwater_wuqu=target_wuqu,
                                    target_is_player=True)
                self.assertEqual(self.powers[9],(expected_rage,100))
                dragon['event_id']='liefeng-damage'
                quote,_=self.event('before_damage',15303001,context=dragon)
                self.assertEqual(quote.modifiers.get('damage_multiplier',1),expected_factor)

    def test_pojun_player_rewards_use_distinct_applied_ack_count_once(self):
        from native_career_mechanic_dispatch import Builder
        from native_player_combat_shenwei_pojun import damage_factor
        from native_shenwei_fusion import POJUN

        self.profile['skills'] = list(self.profile['skills']) + [POJUN]
        actors = tuple((1 << 48) + 200 + index for index in range(3))
        self.assertEqual([damage_factor(count) for count in (1, 2, 3, 6)],
                         [1., 1.1, 1.2, 1.5])

        for count, backwater, immunity, team, cooldown in (
                (0, 5, 0, 0, 0), (1, 5, 0, 0, 0),
                (2, 15, 5, 10, -1000), (3, 25, 10, 15, -2000)):
            with self.subTest(count=count):
                self.setUp()
                self.profile['skills'] = list(self.profile['skills']) + [POJUN]
                context = self.context(POJUN, shenwei_pojun_reward=True,
                    player_hit_actors=actors[:count], actual_hit_count=count,
                    player_target_count=count, target_player_count=count,
                    hit=True, damage=0, killed=False, critical=False, blocked=False)
                builder = Builder(self.profile, self.state, context)
                builder.add('hit', **{key: value for key, value in context.items()
                    if key not in ('scope', 'powers', 'now', 'root', 'phase', 'flow',
                                   'generation', 'event_id')})
                batch = builder.finish()
                own = builder.state['career_semantics']['2']
                self.assertEqual(own['statuses']['backwater']['until'], 100 + backwater)
                self.assertEqual(own['statuses'].get('no_control', {}).get('until', 100),
                                 100 + immunity)
                self.assertEqual(own['statuses'].get('longgang_team', {}).get('until', 100),
                                 100 + team)
                self.assertEqual([action['delta_ms'] for action in batch.actions
                                  if action['kind'] == 'cooldown'],
                                 [] if not cooldown else [cooldown])
                duplicate = Builder(self.profile, builder.state, context)
                duplicate.add('hit', **{key: value for key, value in context.items()
                    if key not in ('scope', 'powers', 'now', 'root', 'phase', 'flow',
                                   'generation', 'event_id')})
                self.assertEqual(duplicate.finish().actions, [])

    def test_recovered_original_dragon_cost_is_not_charged_again(self):
        self.event('cast',15311001);before=self.powers[9]
        q,_=self.event('cast',15303001,custom0_cost_owner='original')
        self.assertEqual(self.powers[9],before)
        self.assertTrue(self.actions(q,'custom_cost_adjustment'))

    def test_fulong_real_two_input_steps_grant_two_and_four_percent_only_after_hit(self):
        self.powers[9]=(0,100)
        a,c=self.event('cast',15306001);c.update(hit=True,damage=1,event_id='hit1')
        self.event('hit',15306001,context=c)
        self.assertEqual(self.powers[9],(2,100))
        a,c=self.event('cast',15306001);c.update(hit=True,damage=1,event_id='hit2',powers=copy.deepcopy(self.powers))
        self.event('hit',15306001,context=c)
        self.assertEqual(self.powers[9],(6,100))
        self.assertEqual(self.actions(a,'select_stage')[0]['stage_index'],2)

    def test_cloud_five_inputs_original_vector_and_only_last_superarmor_bonus(self):
        expected=next(r for r in self.profile['resources']['rows']if r['id']==15301001)['subSkills']['values']
        for i in range(5):
            q,c=self.event('cast',15301001)
            self.assertEqual(self.actions(q,'select_stage')[0]['skill'],expected[i])
            self.assertEqual(bool(self.actions(q,'owned_recast')),i>0)
            c.update(target_super_armor=True,powers=copy.deepcopy(self.powers),event_id='damage'+str(i))
            m,_=self.event('before_damage',15301001,context=c)
            self.assertEqual(m.modifiers.get('damage_multiplier',1),2 if i==4 else 1)
        self.assertIsNone(self.status('cloud_combo'))

    def test_cloud_interruption_and_timeout_restore_original_cd(self):
        self.event('cast',15301001);q,_=self.event('cast',15308001)
        self.assertTrue(self.actions(q,'restore_skill_cooldown'));self.assertIsNone(self.status('cloud_combo'))
        self.event('cast',15301001);self.now+=3.1;q,_=self.event('cast',15301001)
        self.assertFalse(self.actions(q,'owned_recast'));self.assertEqual(self.actions(q,'select_stage')[0]['stage_index'],1)

    def test_unselected_target_never_grants_targeted_cloud_or_tiger(self):
        for root in(15301001,15305001,15314001):
            c=self.context(root);c['target']=0;before=copy.deepcopy(self.state)
            with self.assertRaises(ValueError):self.event('cast',root,context=c)
            self.assertEqual(self.state,before)

    def test_sky_has_only_one_followup_and_second_hit_knocks_down(self):
        q,c=self.event('cast',15307001);c.update(hit=True,damage=1,event_id='sky-hit')
        h,_=self.event('hit',15307001,context=c);self.assertTrue(self.actions(h,'expose_recast'))
        q,c=self.event('cast',15307001);self.assertTrue(self.actions(q,'owned_recast'))
        self.assertEqual(q.modifiers['reading_time_ms'],0)
        c.update(hit=True,damage=1,event_id='sky-repeat-hit')
        h,_=self.event('hit',15307001,context=c)
        self.assertFalse(self.actions(h,'expose_recast'));self.assertEqual(self.actions(h,'control')[0]['control'],'knockdown')
        q,_=self.event('cast',15307001);self.assertFalse(self.actions(q,'owned_recast'))

    def test_arrow_qisha_second_cast_two_damage_five_threat(self):
        self.select(15308200);self.event('cast',15308001);q,c=self.event('cast',15308001)
        self.assertTrue(self.actions(q,'owned_recast'))
        c.update(event_id='arrow-damage',powers=copy.deepcopy(self.powers))
        h,_=self.event('before_damage',15308001,context=c)
        self.assertEqual(h.modifiers['damage_multiplier'],2)
        self.assertEqual(self.actions(h,'threat_multiplier')[0]['factor'],5)
        q,_=self.event('cast',15308001);self.assertFalse(self.actions(q,'owned_recast'))

    def test_arrow_wuqu_three_seconds_and_instant(self):
        self.select(15308100);q,_=self.event('hit',15308001,hit=True,damage=1)
        self.assertEqual([(a['skill'],a['delta_ms'])for a in self.actions(q,'cooldown')],[(15305001,-3000)])
        self.now+=30
        q,_=self.event('cast',15307001);self.assertEqual(q.modifiers['reading_time_ms'],0)
        q,_=self.event('cast',15307001);self.assertNotIn('reading_time_ms',q.modifiers)

    def test_five_player_armor_is_required_for_arrow_pojun_triple_and_removal(self):
        self.select(15308300);c=self.context(15305001,hit=True,damage=1);c['target_is_player']=True
        self.event('hit',15305001,context=c)
        q,_=self.event('before_damage',15308001)
        self.assertEqual(q.modifiers['damage_multiplier'],3)
        self.event('hit',15308001,hit=True,damage=1)
        self.assertIsNone(self.status('armor:'+str(TARGET)))
        q,_=self.event('before_damage',15308001);self.assertNotIn('damage_multiplier',q.modifiers)

    def test_tiger_qisha_paid_self_rating_is_independent_of_attacker(self):
        self.select(15305200);self.event('cast',15305001)
        for actor in (TARGET,TARGET+1):
            q,_=self.event('incoming',0,damage=100,attacker=actor)
            self.assertEqual(q.modifiers['internal_avoid_level_multiplier'],1.45)
            self.assertNotIn('incoming_damage_multiplier',q.modifiers)

    def test_tiger_qisha_twenty_five_second_instant_survives_other_instant_sources(self):
        for source in (15301001,15308001):
            with self.subTest(source=source):
                self.setUp();self.select(15305200)
                self.profile['_knack_deco_groups'].append(15308100)
                self.profile['deco_ids']=expand_groups(self.profile['_knack_deco_groups'])
                self.event('cast',15305001);self.now=101;self.event('hit',source,hit=True,damage=1)
                self.assertEqual(self.status('tiger_qisha_instant_sky')['until'],125)
                for now in (102,108,124.999):
                    self.now=now;quote,_=self.event('cast',15307001)
                    self.assertEqual(quote.modifiers['reading_time_ms'],0)
                self.now=125;quote,_=self.event('cast',15307001)
                self.assertNotIn('reading_time_ms',quote.modifiers)
                self.assertIsNone(self.status('tiger_qisha_instant_sky'))

    def test_tiger_qisha_refreshes_on_cast_and_hit_only_changes_npc_threat(self):
        self.select(15305200);self.event('cast',15305001)
        for now,is_player in ((103,True),(107,False),(110,None)):
            self.now=now;q,_=self.event('hit',15305001,hit=True,damage=1,target_is_player=is_player)
            self.assertEqual(bool(self.actions(q,'threat_multiplier')),is_player is False)
            self.assertEqual(self.status('tiger_qisha_instant_sky')['until'],125)
            self.assertIsNone(self.status('weaken:'+str(TARGET)))
        self.now=115;self.event('cast',15305001)
        self.assertEqual(self.status('tiger_qisha_instant_sky')['until'],140)

    def test_tiger_qisha_expiry_keeps_later_cloud_instant_single_use(self):
        self.select(15305200);self.event('cast',15305001)
        self.now=124;self.event('hit',15301001,hit=True,damage=1)
        self.now=125;quote,_=self.event('cast',15307001)
        self.assertEqual(quote.modifiers['reading_time_ms'],0)
        quote,_=self.event('cast',15307001)
        self.assertNotIn('reading_time_ms',quote.modifiers)

    def test_backwater_wuqu_guard_extends_once_per_hit_flow_to_three_and_stops_at_expiry(self):
        self.select(15311001);self.event('cast',15311001)
        for flow in range(5):
            self.now+=.15
            for target in (TARGET,TARGET+1):
                self.event('hit',15303001,flow=401+flow,hit=True,damage=10,target=target)
        guard=self.status('backwater_wuqu_guard')
        self.assertEqual((guard['until'],guard['extensions']),(104,3))
        self.now=104
        q,_=self.event('hit',15303001,flow=420,hit=True,damage=10)
        self.assertIsNone(self.status('backwater_wuqu_guard'));self.assertFalse(self.actions(q,'control_immunity'))

    def test_no_control_extends_at_most_three_actual_dragon_hits(self):
        self.event('cast',15310001)
        for i in range(5):self.event('hit',15303001,hit=True,damage=1)
        self.assertEqual(self.status('no_control')['extensions'],3)
        self.assertEqual(self.status('no_control')['until'],107)

    def test_qisha_channel_original_extra_two_seconds_and_bounded_ramp(self):
        self.select(15304200);q,_=self.event('cast',15304001)
        self.assertEqual(self.actions(q,'channel_schedule')[0]['seconds'],5)
        q,c=self.event('before_damage',15304001,install=False);c['ordinal']=100
        q=evaluate('before_damage',self.profile,self.state,c)
        self.assertEqual(q.modifiers['damage_multiplier'],2)
        for target_is_player in (True,None):
            q=evaluate('before_damage',self.profile,self.state,dict(c,target_is_player=target_is_player))
            self.assertEqual(q.modifiers.get('damage_multiplier',1),1)

    def test_pojun_bleed_only_critical_and_each_stack_adds_ten_percent_dragon_crit(self):
        self.select(15304300)
        self.event('hit',15304001,hit=True,damage=100,critical=False)
        self.assertIsNone(self.status('bleed:'+str(TARGET)))
        self.event('hit',15304001,hit=True,damage=100,critical=True)
        self.event('hit',15304001,hit=True,damage=100,critical=True)
        self.event('cast',15304001);self.now+=.5;q,c=self.event('cast',15303001)
        c.update(event_id='dragon-crit',powers=copy.deepcopy(self.powers))
        q,_=self.event('before_damage',15303001,context=c)
        self.assertEqual(q.modifiers['crit_add'],.2)
        self.now+=1;q,_=self.event('tick',0)
        self.assertEqual(self.actions(q,'periodic_damage')[0]['amount'],20)

    def test_tiger_pojun_crit_and_bleed_require_its_actual_followup(self):
        for previous in(None,15304001,15306001,15314001,15305001):
            with self.subTest(previous=previous):
                self.setUp();self.select(15305300)
                if previous is not None:self.event('cast',previous);self.now+=.5
                _,cast=self.event('cast',15303001)
                cast.update(event_id='tiger-pojun-damage',powers=copy.deepcopy(self.powers))
                quote,_=self.event('before_damage',15303001,context=cast)
                self.assertEqual(quote.modifiers.get('crit_add',0),.5 if previous==15305001 else 0)
                cast.update(event_id='tiger-pojun-hit',hit=True,damage=100,critical=True,
                            powers=copy.deepcopy(self.powers))
                self.event('hit',15303001,context=cast)
                self.assertEqual(self.status('bleed:'+str(TARGET))is not None,previous==15305001)

    def test_kuanglong_qisha_only_adds_damage_to_nonplayers(self):
        self.select(15309200)
        for player in (True,False,None):
            q,_=self.event('before_damage',15309001,target_is_player=player,target_count=1)
            self.assertEqual(q.modifiers.get('damage_multiplier',1),1.5 if player is False else 1)
            self.assertNotIn('crit_add',q.modifiers)

    def test_already_owned_scalar_does_not_double_kuanglong(self):
        self.select(15309300);q,_=self.event('before_damage',15309001,phase_scalar_groups=[15309300])
        self.assertNotIn('damage_multiplier',q.modifiers)
        q,_=self.event('before_damage',15309001)
        self.assertAlmostEqual(q.modifiers['damage_multiplier'],1.15)

    def test_low_hp_execute_and_actual_elite_kill_recovery(self):
        self.powers[0]=(500,1000);self.powers[9]=(1,100)
        q,_=self.event('before_damage',15314001,target_powers={0:(20,100)})
        self.assertEqual(q.modifiers['damage_multiplier'],2);self.assertEqual(q.modifiers['force_crit'],1)
        q,_=self.event('hit',15314001,hit=True,damage=1,killed=True,target_is_elite=False)
        self.assertEqual(q.power_changes(),{})
        q,_=self.event('hit',15314001,hit=True,damage=1,killed=True,target_is_elite=True)
        self.assertEqual(self.powers[0],(750,1000));self.assertEqual(self.powers[9],(26,100));self.assertEqual(self.powers[4],(550,1000))

    def test_missing_drinking_hp_does_not_invent_execute(self):
        q,_=self.event('before_damage',15314001)
        self.assertNotIn('damage_multiplier',q.modifiers)

    def test_existing_drinking_owner_is_not_multiplied_again(self):
        q,_=self.event('before_damage',15314001,target_powers={0:(1,100)},effect_owners={'drinking':'existing'})
        self.assertNotIn('damage_multiplier',q.modifiers)

    def test_passive_requests_exact_twenty_percent_without_mutating_profile(self):
        before=copy.deepcopy(self.profile);effects=profile_effects(self.profile)
        self.assertEqual(effects[0]['value'],1.2);self.assertEqual(self.profile,before)


if __name__=='__main__':unittest.main()
