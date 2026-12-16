"""丐帮当前门派文字：真实输入、实际属性/速度消费者和临时 Store。"""
import copy, math, random, unittest
from pathlib import Path
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from native_knack_effects import expand_groups
import native_career_phase_bridge as phase
import native_career_speed_owner as speed
import native_gaibang_mechanics as g
from native_family_npc_combat import strike as strike_family_npc
from static.skill_semantics import test_career_area_owner as public_fixture
from native_career_enhancements import enhance_profile
from native_dungeon_damage import TYPE_WIRES


class JianghuTeamTests(unittest.TestCase):
    from static.skill_semantics.test_career_team_effects import TeamEffectTests as _fixture
    peer=_fixture.peer
    ready=_fixture.ready
    advance=_fixture.advance
    cast=_fixture.cast

    @classmethod
    def setUpClass(cls):
        cls._fixture.setUpClass()
        cls.profiles=cls._fixture.profiles

    def test_qisha_zuiyin_publishes_six_percent_to_teammate_until_80s(self):
        self.ready(group=13112200,career=3,source_career=3)
        self.cast(g.ZUIYIN)
        f,r,e=self.target
        source=self.source[2].state['career_semantics']['3']['statuses']
        self.assertEqual(source['zuiyi']['layers'],8)
        self.assertEqual(source['jianghu_wine']['source'],g.ZUIYIN)
        for delta,flow,expected in ((1,5601,1.06),(79,5602,1)):
            self.advance(delta)
            observed=[];original=phase.quote_player
            def capture(p,*args,**kwargs):
                result=original(p,*args,**kwargs);observed.append(p.math.damage_factor);return result
            with patch.object(phase,'quote_player',side_effect=capture):
                raw=audit.request(g.HUWEI,flow,r.boss['actor'],actor=e.actor,direction=math.pi)
                self.assertIsNone(r.preflight(0x172,raw));r.accepted(f.skills.handle_request(0x172,raw) or [])
                self.assertTrue(e.last_result['accepted'],e.last_result)
                audit.pump(f,1)
            self.assertEqual(observed,[expected])


class GaibangDescriptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)

    def ready(self,group=None,*,roles=False):
        p=copy.deepcopy(self.profiles[3]);p['_description_semantics_enabled']=True
        p['_knack_deco_groups']=[group]if group else[];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
        f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
        if roles:
            from native_roles import Roles
            f.c.role=dict(actor_id=e.actor,career=3)
            f.c.roles=Roles(Path(__file__).resolve().parents[2]/'player_speed_candidate.dat',
                Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
        return f,f.r,e

    def speeds(self,packets):
        return [speed.decode(p)['walk']for p in packets
            if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11]

    def test_daoti_current_longzhu_grants25_and_actual1125_speed_then_restores500(self):
        f,r,e=self.ready(roles=True);f.effect.powers[9]=(0,100)
        packets=audit.route(f,g.DAOTI,5201)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.effect.powers[9],(25,100));self.assertEqual(self.speeds(packets),[1125])
        f.clock.advance(7);self.assertEqual(self.speeds(e.poll()),[500]);self.assertFalse(self.speeds(e.poll()))

    def test_jiujin_two_drinks_refresh_single_actual_attack_and_block_lease(self):
        f,r,e=self.ready();base=r._player(f.f.terrain.point).stats
        audit.route(f,g.JIANGHU,5202);self.assertTrue(e.last_result['accepted'],e.last_result)
        actual=r._player(f.f.terrain.point).stats
        self.assertEqual(actual.external_attack,tuple(v*1.04 for v in base.external_attack))
        self.assertAlmostEqual(actual.block_rate,base.block_rate+.04)
        audit.pump(f,1);f.clock.advance(1);audit.route(f,g.ZUIYIN,5203)
        self.assertTrue(e.last_result['accepted'],e.last_result);actual=r._player(f.f.terrain.point).stats
        self.assertEqual(actual.external_attack,tuple(v*1.16 for v in base.external_attack))
        self.assertAlmostEqual(actual.block_rate,base.block_rate+.16)
        leases=[v for k,v in e.state['status']['career_effect_leases'].items()if 'jiujin'in k]
        self.assertEqual(len(leases),1);f.clock.now=leases[0]['until']
        self.assertEqual(r._player(f.f.terrain.point).stats,base)

    def test_jiujin_actual_attack_is_not_multiplied_twice(self):
        quoted=[]
        for drink in(False,True):
            f,r,e=self.ready()
            if drink:audit.route(f,g.JIANGHU,5204);audit.pump(f,1);f.clock.advance(1)
            original=phase.quote_player
            def capture(p,*args,**kw):
                q=original(p,*args,**kw);quoted.append((p,q,args[2].stats));return q
            with patch.object(phase,'quote_player',side_effect=capture):
                audit.route(f,g.HUWEI,5205);audit.pump(f,4)
            self.assertTrue(e.last_result['accepted'],e.last_result)
        before,after=quoted
        self.assertEqual(after[2].external_attack,tuple(v*1.04 for v in before[2].external_attack))
        self.assertEqual(after[0].math.external_attack_factor,1)

    def test_huwei_current_longzhu_adds14crit_on_real_phase(self):
        f,r,e=self.ready();rows=[];original=phase.quote_player
        def capture(p,*args,**kw):
            q=original(p,*args,**kw);rows.append((p,q));return q
        with patch.object(phase,'quote_player',side_effect=capture):
            audit.route(f,g.HUWEI,5206);audit.pump(f,4)
        self.assertTrue(rows);self.assertAlmostEqual(rows[0][0].math.crit_add,.14)

    def test_huwei_committed_general_sprint_doubles_damage_and_launches_until_stop(self):
        from static.movement.test_native_jump_cleanup import frame
        from native_jump_cleanup import START,STOP
        for stop in (False,True):
            with self.subTest(stop=stop):
                from native_offline_learning import decorate_profile
                p=decorate_profile(copy.deepcopy(self.profiles[3]));p['_description_semantics_enabled']=True
                f=fixture.RouteCase(p);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills
                f.c.role=dict(actor_id=e.actor,career=3)
                from native_roles import Roles
                f.c.roles=Roles(Path(__file__).resolve().parents[2]/'player_speed_candidate.dat',
                    Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
                for sid in (START,STOP)if stop else (START,):
                    raw=frame(sid,e.actor,sid%100)
                    self.assertIsNone(r.preflight(0x172,raw))
                    r.accepted(f.skills.handle_request(0x172,raw))
                    self.assertTrue(e.last_result['accepted'],e.last_result)
                    f.clock.advance(1.1)
                rows=[];original=phase.quote_player
                def capture(p,*args,**kw):
                    q=original(p,*args,**kw);rows.append((p,q));return q
                with patch.object(phase,'quote_player',side_effect=capture):
                    audit.route(f,g.HUWEI,5234);audit.pump(f,2)
                self.assertTrue(rows)
                self.assertEqual(rows[0][0].facts['sprinting'],not stop)
                hit=rows[0][1]['hits'][0]
                self.assertEqual(rows[0][0].actual_leaf,13122001 if stop else 13120101)
                self.assertEqual(hit['original_fields']['m_nLifeDamageValue'],7)
                self.assertAlmostEqual(hit['original_fields']['m_fLifeDamageFactor'],.26)
                self.assertEqual(rows[0][0].math.damage_factor,1 if stop else 2)
                control=e.state['status'].get('career_controls',{}).get(str(r.boss['actor']),{})
                self.assertEqual(control.get('control'),None if stop else 'airborne')

    def test_huwei_eagle_escape_uses_real_common_buff_and_respects_absence_and_expiry(self):
        for source in('absent','active','expired'):
            with self.subTest(source=source):
                from native_offline_learning import decorate_profile
                p=decorate_profile(copy.deepcopy(self.profiles[3]));p['_description_semantics_enabled']=True
                f=fixture.RouteCase(p);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills
                expected=source=='active'
                if source!='absent':
                    context=e.authority('snapshot',dict(spell=1114001,flow=5235,target=r.boss['actor']))
                    state=e.fresh_state(context['scope'])
                    e.add_buff(state,e.actor,1004,5000,[])
                    e.state=state;e.scope=context['scope']
                    audit.route(f,1114001,5235)
                    self.assertTrue(e.last_result['accepted'],e.last_result)
                    self.assertTrue(e.members(e.state,e.actor,'ID',11004,f.clock()))
                    f.clock.advance(2.201 if source=='expired' else .121)
                rows=[];original=phase.quote_player
                def capture(p,*args,**kw):
                    q=original(p,*args,**kw);rows.append((p,q));return q
                with patch.object(phase,'quote_player',side_effect=capture):
                    audit.route(f,g.HUWEI,5236);audit.pump(f,2)
                self.assertTrue(rows)
                self.assertEqual(rows[0][0].facts.get('eagle_escape',False),expected)
                self.assertEqual(rows[0][0].facts['fact_origins'].get('eagle_escape'),
                    'committed original Common 1114001 self-buff 11004; active Entry expiry')
                self.assertEqual(rows[0][0].actual_leaf,13120101 if expected else 13122001)
                self.assertEqual(rows[0][0].math.damage_factor,2 if expected else 1)
                control=e.state['status'].get('career_controls',{}).get(str(r.boss['actor']),{})
                self.assertEqual(control.get('control'), 'airborne' if expected else None)

    def test_daoti_failed_cast_has_no_resource_speed_or_lease_then_retries_once(self):
        f,r,e=self.ready(roles=True);f.effect.powers[9]=(0,100)
        before=copy.deepcopy((e.state,f.effect.powers,r.cooldowns));disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('丐帮临时施法存档失败')):
            self.assertFalse(self.speeds(audit.route(f,g.DAOTI,5207)))
        self.assertEqual((e.state,f.effect.powers,r.cooldowns),before);self.assertEqual(f.store.path.read_bytes(),disk)
        packets=audit.route(f,g.DAOTI,5207);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.effect.powers[9],(25,100));self.assertEqual(self.speeds(packets),[1125])
        self.assertFalse(self.speeds(audit.route(f,g.DAOTI,5207)));self.assertEqual(f.effect.powers[9],(25,100))

    def test_real_drinking_parry_cancels_npc_hit_and_knocks_up_without_hp_counter(self):
        f,r,e=self.ready();r.rng.seed(1);audit.route(f,g.ZUIYIN,5208)
        hp=f.store.state.powers[0];boss_hp=r.boss['hp'];cd=r.cooldowns[g.ZUIYIN]
        r._attack(f.f.terrain.point)
        self.assertEqual(f.store.state.powers[0],hp);self.assertEqual(r.boss['hp'],boss_hp)
        control=e.state['status']['career_controls'][str(r.boss['actor'])]
        self.assertEqual(control['control'],'airborne');self.assertEqual(control['source'],g.ZUIYIN)
        self.assertEqual(r.cooldowns[g.ZUIYIN],cd-8)

    def test_real_drinking_qisha_allows_normal_boss_block_and_boosts_npc_damage_for_15s(self):
        for at,expected in ((14,1.5),(15,1)):
            with self.subTest(at=at):
                f,r,e=self.ready(13110101);r.rng.seed(1);base=r._npc().stats.block_rate
                start=f.clock();audit.route(f,g.ZUIYIN,5209);r._attack(f.f.terrain.point)
                self.assertEqual(r._npc().stats.block_rate,base)
                f.clock.now=start+at;f.effect.powers[9]=(0,100)
                rows=[];original=phase.quote_player
                def capture(proposal,*args,**kwargs):
                    result=original(proposal,*args,**kwargs);rows.append(proposal.math.damage_factor);return result
                hp=r.boss['hp'][0]
                with patch.object(phase,'quote_player',side_effect=capture):
                    audit.route(f,g.LIXIAN,5210);r.accepted(f.skills.poll_replies())
                self.assertTrue(e.last_result['accepted'],e.last_result)
                self.assertEqual(rows,[expected])
                self.assertLess(r.boss['hp'][0],hp)
                self.doCleanups()

    def test_drinking_parry_respects_facing_radius_and_real_control_immunity(self):
        for condition in('behind','outside','immune','armor','armor_alias'):
            with self.subTest(condition=condition):
                f,r,e=self.ready();r.rng.seed(1);audit.route(f,g.ZUIYIN,5230)
                origin=f.f.terrain.point;target=r.boss['physical']
                if condition=='behind':r.boss['physical']=(origin[0]+100,origin[1],origin[2],origin[3])
                elif condition=='outside':r.boss['physical']=(origin[0]-501,origin[1],origin[2],origin[3])
                else:r.boss[{'immune':'control_immune','armor':'super_armor','armor_alias':'superarmor'}[condition]]=True
                hp=f.store.state.powers[0];cd=r.cooldowns[g.ZUIYIN]
                r._attack(origin)
                self.assertEqual(f.store.state.powers[0],hp)
                self.assertEqual(r.cooldowns[g.ZUIYIN],cd)
                self.assertNotIn(str(r.boss['actor']),e.state['status'].get('career_controls',{}))

    def test_drinking_parry_expires_and_only_one_actual_attack_is_evaded(self):
        for expired in(False,True):
            with self.subTest(expired=expired):
                f,r,e=self.ready();r.rng.seed(1);audit.route(f,g.ZUIYIN,5231)
                hp=f.store.state.powers[0][0];cd=r.cooldowns[g.ZUIYIN]
                if expired:f.clock.advance(.8)
                r._attack(f.f.terrain.point)
                if expired:
                    self.assertLess(f.store.state.powers[0][0],hp);self.assertEqual(r.cooldowns[g.ZUIYIN],cd)
                else:
                    self.assertEqual(f.store.state.powers[0][0],hp);self.assertEqual(r.cooldowns[g.ZUIYIN],cd-8)
                    self.assertNotIn('drinking_parry',e.state['career_semantics']['3']['statuses'])
                    f.clock.now=max(r.boss['skill_ready'].values())+.01
                    r._attack(f.f.terrain.point)
                    self.assertLess(f.store.state.powers[0][0],hp);self.assertEqual(r.cooldowns[g.ZUIYIN],cd-8)

    def test_drinking_parry_store_failure_preserves_whole_incoming_then_retries_once(self):
        f,r,e=self.ready(13110101);r.rng.seed(1);audit.route(f,g.ZUIYIN,5232)
        before=copy.deepcopy((f.store.state,e.state,r.boss,r.flow,r.cooldowns,f.effect.powers));rng=r.rng.getstate()
        disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('格反真实受击事务失败')):
            with self.assertRaises(OSError):r._attack(f.f.terrain.point)
        self.assertEqual((f.store.state,e.state,r.boss,r.flow,r.cooldowns,f.effect.powers),before)
        self.assertEqual(r.rng.getstate(),rng);self.assertEqual(f.store.path.read_bytes(),disk)
        with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:r._attack(f.f.terrain.point)
        self.assertEqual(saves.call_count,1);self.assertEqual(r.cooldowns[g.ZUIYIN],before[4][g.ZUIYIN]-8)
        self.assertEqual(f.store.state.powers[0],before[0].powers[0])

    def test_jianghu_direct_spray_reuses_normal_cd_until_80s_then_drinks(self):
        for group in (13112200,13112300):
            with self.subTest(group=group):
                f,r,e=self.ready(group);r.rng.seed(1);start=f.clock();accuracy=r._player(f.f.terrain.point).stats.hit_rate
                for i,(at,branch,layers) in enumerate(((0,'drink',2),(2,'spray',6),(20,'spray',10),(79,'spray',4),(90,'drink',6))):
                    f.clock.now=start+at
                    audit.route(f,g.JIANGHU,5550+i);self.assertTrue(e.last_result['accepted'],e.last_result)
                    statuses=e.state['career_semantics']['3']['statuses']
                    cast=next(v for k,v in statuses.items() if k.startswith(f'cast:{g.JIANGHU}:{5550+i}:'))
                    self.assertEqual(cast['branch'],branch)
                    self.assertEqual(statuses['jianghu_wine']['until'],start+(80 if i<4 else 170))
                    dp=r.boss['dingli'][0];audit.pump(f,1.2)
                    statuses=e.state['career_semantics']['3']['statuses']
                    self.assertEqual(statuses['zuiyi']['layers'],layers)
                    self.assertEqual(statuses['jiujin']['layers'],layers)
                    self.assertEqual(dp-r.boss['dingli'][0],50 if branch=='spray' else 0)
                    stats=r._player(f.f.terrain.point).stats
                    self.assertAlmostEqual(stats.hit_rate,accuracy)
                    self.assertEqual(stats.internal_avoid_level,145 if group==13112300 and i!=3 else 100)
                self.doCleanups()

    def test_jianghu_original1000_charge_wuqu500_spray_dingli_without_hp(self):
        for group,delay in((None,1000),(13112100,500)):
            with self.subTest(group=group):
                f,r,e=self.ready(group);audit.route(f,g.JIANGHU,5294)
                self.assertEqual(e.pending['plan']['stages'][0]['delay'],delay);audit.pump(f,3)
                hp=r.boss['hp'];dp=r.boss['dingli'];cd=r.cooldowns[g.JIANGHU]
                audit.route(f,g.JIANGHU,5295);self.assertTrue(e.last_result['accepted'],e.last_result)
                self.assertEqual(e.pending['plan']['stages'][0]['delay'],delay)
                r.accepted(f.skills.poll_replies());self.assertEqual(r.boss['dingli'],dp)
                audit.pump(f,3);self.assertEqual(r.boss['dingli'],(dp[0]-50,dp[1]))
                self.assertEqual(r.boss['hp'],hp);self.assertEqual(r.cooldowns[g.JIANGHU],cd)

    def test_lixian_initial_actual_hit_launches_eligible_npc(self):
        f,r,e=self.ready();f.effect.powers[9]=(0,100);audit.route(f,g.LIXIAN,5211)
        for _ in range(100):
            r.accepted(f.skills.poll_replies())
            if any(k=='dungeon_player_hit'for k,v in f.events):break
            f.clock.advance(.05)
        self.assertTrue(any(k=='dungeon_player_hit'and v['damage']>0 for k,v in f.events))
        self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'airborne')

    def test_lixian_wuqu_airborne_suppression_and_second_disorder_expire_independently(self):
        from native_career_target_conditions import restrictions
        for group in (None,13103010):
            with self.subTest(group=group):
                f,r,e=self.ready(group);f.effect.powers[9]=(0,100)
                actor=r.boss['actor']
                audit.route(f,g.LIXIAN,5231);r.accepted(f.skills.poll_replies())
                landed=f.clock()
                control=e.state['status']['career_controls'][str(actor)]
                self.assertEqual(control['control'],'airborne')
                self.assertAlmostEqual(control['until'],landed+.8)
                self.assertFalse(restrictions(e,actor)['deny_qinggong'])
                f.clock.now=control['until']
                self.assertEqual(e.controlled(actor),group is not None)
                if group:
                    self.assertAlmostEqual(r.boss['lixian_suppression_until'],landed+1.2)
                    f.clock.now=r.boss['lixian_suppression_until']
                    self.assertFalse(e.controlled(actor))
                f.clock.now=landed+1.6
                audit.route(f,g.LIXIAN,5232)
                self.assertEqual(e.pending['plan']['stages'][0]['delay'],800)
                r.accepted(f.skills.poll_replies())
                f.clock.advance(.799);r.accepted(f.skills.poll_replies())
                self.assertFalse(restrictions(e,actor)['deny_qinggong'])
                f.clock.advance(.002);r.accepted(f.skills.poll_replies())
                self.assertEqual(restrictions(e,actor)['deny_qinggong'],group is not None)
                if group:
                    end=f.clock()+3
                    f.clock.now=end-.001;self.assertTrue(restrictions(e,actor)['deny_qinggong'])
                    f.clock.now=end;self.assertFalse(restrictions(e,actor)['deny_qinggong'])
                self.doCleanups()

    def test_huwei_recognizes_actual_lixian_airborne_and_doubles_followup_damage(self):
        for hit_delay,expected in ((0,False),(.2,True)):
            with self.subTest(hit_delay=hit_delay):
                f,r,e=self.ready();f.effect.powers[9]=(0,100);start=f.clock()
                audit.route(f,g.LIXIAN,5221)
                f.clock.advance(hit_delay);r.accepted(f.skills.poll_replies())
                control=e.state['status']['career_controls'][str(r.boss['actor'])]
                self.assertEqual(control['control'],'airborne')
                self.assertAlmostEqual(control['until'],start+hit_delay+.8)
                f.clock.advance(start+.901-f.clock())
                rows=[];original=phase.quote_player
                def capture(proposal,*args,**kwargs):
                    result=original(proposal,*args,**kwargs);rows.append(proposal);return result
                with patch.object(phase,'quote_player',side_effect=capture):
                    audit.route(f,g.HUWEI,5222);audit.pump(f,2)
                self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(rows),1)
                self.assertEqual(bool(rows[0].facts.get('target_airborne')),expected)
                self.assertEqual(rows[0].math.damage_factor,2 if expected else 1)
                self.doCleanups()

    def test_lixian_second_actual_charge_and_qisha_normal_followup(self):
        for group,delay,count in((None,800,1),(13103010,800,1),(13103020,800,1)):
            with self.subTest(group=group):
                f,r,e=self.ready(group);f.effect.powers[9]=(0,100)
                start=f.clock();audit.route(f,g.LIXIAN,5241);audit.pump(f,2);before=f.effect.powers[9]
                f.clock.advance(max(0,start+1.5-f.clock()));audit.route(f,g.LIXIAN,5242);self.assertTrue(e.last_result['accepted'],e.last_result)
                stages=e.pending['plan']['stages'];self.assertEqual(len(stages),count)
                self.assertEqual(stages[0]['delay'],delay)
                self.assertEqual(sum(s.get('career_damage_multiplier',1)for s in stages),1)
                audit.pump(f,4);self.assertEqual(f.effect.powers[9],before)

    def test_actual_ten_drunk_layers_enable_split_fist_and_expiry_restores_normal(self):
        f,r,e=self.ready()
        for root,flow in((g.ZUIYIN,5251),(g.JIANGHU,5252),(g.JIANGHU,5253)):
            audit.route(f,root,flow);audit.pump(f,1)
        f.clock.now=r.cooldowns[g.JIANGHU]+.01
        audit.route(f,g.JIANGHU,5254);audit.pump(f,1)
        lease=e.state['career_semantics']['3']['statuses']['landrunk'];self.assertEqual(e.state['career_semantics']['3']['statuses']['zuiyi']['layers'],10)
        audit.route(f,g.BENLEI,5255);self.assertTrue(e.last_result['accepted'],e.last_result)
        stages=e.pending['plan']['stages'];self.assertEqual([s['skill']for s in stages],[13118101,13118101])
        self.assertEqual([s['career_damage_multiplier']for s in stages],[.5,.5])
        self.assertEqual(stages[0]['hold'],.18);rows=[];original=phase.quote_player
        def capture(p,*args,**kw):
            q=original(p,*args,**kw);rows.append((p,q));return q
        with patch.object(phase,'quote_player',side_effect=capture):audit.pump(f,2)
        self.assertEqual(len(rows),2);self.assertTrue(all(p.math.damage_factor==.5 for p,q in rows))
        f.clock.now=lease['until'];audit.route(f,g.BENLEI,5256)
        self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[13118101])

    def test_full_longyin_real_first_phase_pulls_registered_npc_after_ground_and_store(self):
        from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
        import native_career_target_motion_bridge as target_bridge
        f,r,e=self.ready();origin=f.f.terrain.point;f.effect.powers[9]=(100,100)
        r.boss['physical']=(origin[0]-180,origin[1],origin[2],origin[3])
        r.boss['wire']=(origin[0]-180,origin[1],math.trunc(origin[2]/2),origin[3])
        hp=r.boss['hp'];audit.route(f,g.LONGYIN,5261);self.assertTrue(e.last_result['accepted'],e.last_result)
        for _ in range(30):
            r.accepted(f.skills.poll_replies())
            pending=[v['pending']for bridge in getattr(e,target_bridge.ATTR,{}).values()for v in bridge.rows.values()]
            if pending:break
            f.clock.advance(.05)
        self.assertEqual(len(pending),1);self.assertEqual(r.boss['hp'],hp)
        p=pending[0];TargetBridgeTests().answer(r,p);raw=e.poll();self.assertEqual(raw,[p.raw])
        before=copy.deepcopy((f.store.state,e.state,r.boss,r.rng.getstate()))
        with patch.object(f.store,'_commit',side_effect=OSError('龙吟拉近联合事务失败')):r.accepted(raw)
        self.assertEqual((f.store.state,e.state,r.boss,r.rng.getstate()),before)
        f.clock.advance(.26)
        r.accepted(raw);self.assertLess(r.boss['hp'][0],hp[0],f.events[-8:]);self.assertEqual(f.effect.powers[9],(25,100))
        svc=p.bridge.service;self.assertIn(r.boss['actor'],svc.active)
        f.clock.advance(1);target_bridge.tick(e,owner=r)
        self.assertAlmostEqual(math.dist(origin[:3],r.boss['physical'][:3]),100)
        self.assertFalse(svc.active);self.assertEqual(r.accepted(raw),[])

    def test_pishan_wuqu_immunity_begins_at_real_cast_and_ends_with_schedule(self):
        from native_career_sequence_immunity import active
        f,r,e=self.ready(13102110);f.effect.powers[10]=(0,100)
        audit.route(f,g.PISHAN,5271);self.assertTrue(e.last_result['accepted'],e.last_result)
        leases=[v for v in e.state['status']['career_effect_leases'].values()if v.get('source')==g.PISHAN and v.get('sequence_owner')]
        self.assertEqual(len(leases),1);self.assertTrue(active(e,leases[0],f.clock()))
        audit.pump(f,5);self.assertFalse(active(e,leases[0],f.clock()))

    def test_pishan_wuqu_real_knockdown_preserves_grab_and_ten_second_cd(self):
        for expired in(False,True):
            with self.subTest(expired=expired):
                f,r,e=self.ready(13102110);f.effect.powers[10]=(0,100)
                audit.route(f,g.ZHUIFENG,5281);audit.pump(f,1)
                control=e.state['status']['career_controls'][str(r.boss['actor'])]
                self.assertEqual(control['control'],'knockdown')
                if expired:f.clock.now=control['until']
                now=f.clock();audit.route(f,g.PISHAN,5282)
                self.assertTrue(e.last_result['accepted'],e.last_result)
                stages=e.pending['plan']['stages']
                self.assertEqual([s['skill']for s in stages],[13102301,13102201,13102501])
                self.assertAlmostEqual(r.cooldowns[g.PISHAN]-now,10)
                hp=r.boss['hp'][0];audit.pump(f,4)
                self.assertLess(r.boss['hp'][0],hp);self.assertEqual(f.effect.powers[10],(50,100))
                self.assertAlmostEqual(r.cooldowns[g.PISHAN]-now,10)

    def test_pishan_variant_cast_failure_rolls_back_and_real_superarmor_is_single_heavy_hit(self):
        f,r,e=self.ready();r.boss['super_armor']=True;f.effect.powers[10]=(0,100)
        before=copy.deepcopy((f.store.state,e.state,r.boss,r.cooldowns,f.effect.powers))
        with patch.object(f.store,'_commit',side_effect=OSError('劈山变招施放失败')):audit.route(f,g.PISHAN,5283)
        self.assertEqual((f.store.state,e.state,r.boss,r.cooldowns,f.effect.powers),before)
        rows=[];original=phase.quote_player
        def capture(p,*args,**kw):
            q=original(p,*args,**kw);rows.append((p,q));return q
        with patch.object(phase,'quote_player',side_effect=capture):
            audit.route(f,g.PISHAN,5283);self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[13102501])
            audit.pump(f,2)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0][0].math.damage_factor,2)
        self.assertEqual(f.effect.powers[10],(50,100))

    def test_lixian_unlaunchable_target_emits_grounded_backward_motion_with_hit(self):
        import native_career_motion_bridge as motion
        from static.skill_semantics.test_career_motion_bridge import MotionBridgeTests
        from native_dungeon_packets import _cast_layout
        f,r,e=self.ready();r.boss['super_armor']=True;f.effect.powers[9]=(0,100)
        audit.route(f,g.LIXIAN,5272)
        for _ in range(30):
            r.accepted(f.skills.poll_replies())
            bridge=getattr(e,motion.ATTR,None);pending=[v['pending']for v in bridge.rows.values()]if bridge else[]
            if pending:break
            f.clock.advance(.05)
        self.assertEqual(len(pending),1,f.events[-6:]);p=pending[0]
        self.assertGreater(p.job.points[-1]['x'],p.job.points[0]['x'])
        hp=r.boss['hp'];MotionBridgeTests().answer(f,p)
        out=r.accepted(e.poll())
        self.assertLess(r.boss['hp'][0],hp[0]);self.assertEqual(f.effect.powers[9],(10,100))
        self.assertTrue(any(31 in _cast_layout(raw)[3]for raw in out if int.from_bytes(raw[4:8],'big')==0x15f))
        self.assertNotIn(str(r.boss['actor']),e.state['status'].get('career_controls',{}))

    def test_nusao_guard_expires_after_third_damaging_stage_for_all_forms(self):
        from native_career_sequence_immunity import active
        for group,elapsed,protected in((group,elapsed,protected) for group in (None,13108100,13108200,13108300) for elapsed,protected in ((3.199,True),(3.2,False))):
            with self.subTest(group=group,elapsed=elapsed):
                f,r,e=self.ready(group);r.rng.seed(1);start=f.clock()
                audit.route(f,g.NUSAO,5291);self.assertTrue(e.last_result['accepted'],e.last_result)
                lease=next(v for v in e.state['status']['career_effect_leases'].values()if v['source']==g.NUSAO)
                self.assertAlmostEqual(lease['until']-start,3.2)
                self.assertAlmostEqual(e.state['career_semantics']['3']['statuses']['nusao_channel']['until']-start,6.26)
                f.clock.now=start+elapsed
                self.assertEqual(active(e,lease,f.clock()),protected)
                rows=[];original=g.evaluate
                def capture(event,*args,**kwargs):
                    p=original(event,*args,**kwargs)
                    if event=='incoming':rows.append(p)
                    return p
                with patch.object(g,'evaluate',side_effect=capture):r._attack(f.f.terrain.point)
                self.assertTrue(rows);self.assertEqual(rows[-1].modifiers.get('damage_multiplier',1),.8 if protected else 1)

    def test_nusao_paid_flow_preserves_six_strikes_and_applies_each_modifier_once(self):
        leaves=list(range(13108201,13108702,100))
        observations={}
        for group in (None,13108100,13108200,13108300):
            f,r,e=self.ready(group)
            f.effect.powers[10]=(0,100)
            r.rng.seed(1)
            hp=r.boss['hp'][0]
            rows=[]
            original=phase.quote_player
            def capture(p,*args,**kwargs):
                quote=original(p,*args,**kwargs)
                rows.append((p.issued['skill'],p.math.damage_factor,p.math.dingli_factor,quote['damage'],quote['dingli_damage']))
                return quote
            with patch.object(phase,'quote_player',side_effect=capture):
                audit.route(f,g.NUSAO,5292)
                self.assertEqual([s['skill'] for s in e.pending['plan']['stages']],[13108101,*leaves])
                audit.pump(f,.9)
                if group==13108100:
                    audit.route(f,g.NUSAO,5293)
                    self.assertTrue(any(k=='dungeon_cast_rejected' and v['flow']==5293 for k,v in f.events))
                    self.assertEqual(e.pending['plan']['flow'],5292)
                audit.pump(f,7)
            self.assertEqual([row[0] for row in rows],leaves)
            self.assertEqual([row[1] for row in rows],[2 if group==13108200 else 1]*6)
            self.assertEqual([row[2] for row in rows],[1]*5+[1.5 if group==13108100 else 1])
            self.assertEqual(hp-r.boss['hp'][0],sum(row[3] for row in rows))
            self.assertEqual(f.effect.powers[10],(60,100))
            self.assertEqual([v['flow'] for k,v in f.events if k=='career_entry_cost_committed'],[5292])
            observations[group]=rows
        self.assertEqual([r[3] for r in observations[None]],[r[3] for r in observations[13108100]])
        self.assertEqual(observations[13108100][-1][4],round(observations[None][-1][4]*1.5))
        self.assertEqual(observations[13108300],observations[None])

    def test_bailie_qisha_first_hit_refreshes_nusao_and_unlocks_fast_followup(self):
        for miss in (False,True):
            with self.subTest(miss=miss):
                f,r,e=self.ready(13115200)
                audit.route(f,g.NUSAO,5381);audit.pump(f,7)
                cooldown=r.cooldowns[g.NUSAO]
                f.effect.powers[10]=(0,100)
                origin=r.boss['physical']
                audit.route(f,g.BAILIE,5382)
                self.assertEqual([stage['hold'] for stage in e.pending['plan']['stages']],[.05,.55])
                if miss:
                    x,y,z,layer=origin;r.boss['physical']=(x+2000,y,z,layer)
                start=f.clock()
                r.accepted(f.skills.poll_replies())
                self.assertEqual(r.cooldowns[g.NUSAO],cooldown if miss else start)
                r.boss['physical']=origin
                f.clock.advance(.049)
                r.accepted(f.skills.poll_replies())
                def hits():
                    return [v['resolved'] for k,v in f.events if k=='dungeon_player_hit' and v['spell']==g.BAILIE]
                self.assertEqual(hits(),[] if miss else [13115101])
                f.clock.advance(.001);r.accepted(f.skills.poll_replies())
                self.assertEqual(hits(),[] if miss else [13115101,13115201])
                self.assertEqual(f.effect.powers[10],(0 if miss else 50,100))

    def test_bailie_actual_followup_only_full_or_qisha_and_wuqu_only_single_final_doubles(self):
        for group,ji,expected in((None,0,[13115101]),(None,100,[13115101,13115201]),
                (13115200,0,[13115101,13115201]),(13115100,100,[13115101,13115201]),(13115300,100,[13115101,13115201])):
            with self.subTest(group=group,ji=ji):
                f,r,e=self.ready(group);f.effect.powers[10]=(ji,100);rows=[];original=phase.quote_player
                def capture(p,*args,**kw):
                    q=original(p,*args,**kw);rows.append((p,q));return q
                with patch.object(phase,'quote_player',side_effect=capture):
                    audit.route(f,g.BAILIE,5212)
                    self.assertEqual([s['skill']for s in e.pending['plan']['stages']],expected)
                    if len(expected)==2:
                        first,extra=e.pending['plan']['stages']
                        self.assertEqual(extra['row']['words'][24:27],first['row']['words'][24:27])
                        self.assertEqual(extra['row']['_local_career_damage_source']['skill'],13115101)
                    audit.pump(f,6)
                self.assertEqual([p.issued['skill']for p,q in rows],expected)
                if group in (13115100,13115300):
                    self.assertEqual(rows[0][0].math.damage_factor,1)
                    self.assertEqual(rows[1][0].math.damage_factor,2 if group==13115100 else 1)
                self.assertEqual(f.effect.powers[10],(50,100))


class GaibangAreaDescriptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):public_fixture.ActualOwnerTests.setUpClass()

    def ready(self,group=None,*,ji=0):
        helper=public_fixture.ActualOwnerTests();self.addCleanup(helper.doCleanups)
        f,w,e=helper.world(3)
        p=copy.deepcopy(helper.profiles[3]);p['_description_semantics_enabled']=True
        p['_knack_deco_groups']=[group]if group else[];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
        for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):p['fight'][index]=1
        p=enhance_profile(p);f.c.profile=p;f.skills.update_profile(p)
        w.scene=f.c.npcs.scene='d'*32;w.state['scene']=w.scene
        for node in w.state['mobs'].values():node['scene']=w.scene
        a,b=helper.mobs(w)
        helper.place(w,a,f.f.terrain.pos,200,0);helper.place(w,b,f.f.terrain.pos,200,350)
        draft=copy.deepcopy(w.store.state)
        for index in(0,1):draft.powers[index]=(p['powers'][index],p['powers'][index]);f.effect.powers[index]=draft.powers[index]
        w.store._commit(draft);f.effect.powers[9]=(0,100);f.effect.powers[10]=(ji,100)
        return helper,f,w,e,a,b

    def test_pishan_current_area_and18percent_hits_both_and_gains50_once(self):
        h,f,w,e,a,b=self.ready();before={k:v['hp'][0]for k,v in w.state['mobs'].items()}
        f.route(g.PISHAN,5301);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(5)
        self.assertTrue(all(w.state['mobs'][k]['hp'][0]<hp for k,hp in before.items()))
        self.assertEqual(f.effect.powers[10],(50,100))
        self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])

    def test_pishan_full_technique_each_target_gets_half_extra_and_single50_gain(self):
        h,f,w,e,a,b=self.ready(ji=100);quotes=[];original=phase.finish
        def capture(*args,**kw):
            result=original(*args,**kw)
            if result:quotes.extend(result.action.quotes)
            return result
        with patch.object(phase,'finish',side_effect=capture):
            f.route(g.PISHAN,5302);f.drain(5)
        self.assertEqual({v['target']for v in quotes},{a,b});self.assertEqual(len(quotes),2)
        self.assertEqual(f.effect.powers[10],(50,100))

    def test_bailie_nonfull_has_no_full_resource_suppression(self):
        h,f,w,e,a,b=self.ready();f.route(g.BAILIE,5303)
        for _ in range(100):
            w.accepted(f.skills.poll_replies())
            if any(k=='world_mob_hit'for k,v in f.events):break
            f.f.clock.now+=.05
        self.assertTrue(any(k=='world_mob_hit'and v['damage']>0 for k,v in f.events))
        self.assertFalse(e.state['status']['career_controls'])

    def test_zuiyin_real_second_cast_hits_front_targets_and_scales_with_actual_count(self):
        h,f,w,e,a,b=self.ready();h.place(w,b,f.f.terrain.pos,200,100)
        f.route(g.ZUIYIN,5311);f.drain(1)
        before={k:v['hp'][0]for k,v in w.state['mobs'].items()};rows=[];original=phase.quote_player
        def capture(p,*args,**kw):
            q=original(p,*args,**kw);rows.append((p,q));return q
        with patch.object(phase,'quote_player',side_effect=capture):
            f.route(g.ZUIYIN,5312)
            for _ in range(60):
                w.accepted(f.skills.poll_replies())
                if len(rows)>=2:break
                f.f.clock.now+=.05
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual({q['target']for p,q in rows},{a,b})
        self.assertTrue(all(w.state['mobs'][k]['hp'][0]<hp for k,hp in before.items()))
        self.assertTrue(all(abs(p.math.damage_factor-1.1)<1e-9 for p,q in rows))
        self.assertTrue(all(e.state['status']['career_controls'][str(k)]['control']=='airborne'for k in(a,b)))

    def test_real_public_npc_hit_resolves_normal_gaibang_parry_against_three_targets(self):
        h,f,w,e,a,b=self.ready()
        third=b+1
        node=copy.deepcopy(w.state['mobs'][b]);node.update(actor=third,point_id=3)
        w.state['mobs'][third]=node;w.visible.add(third)
        for actor,x,y in((a,200,0),(b,400,100),(third,450,-100)):
            h.place(w,actor,f.f.terrain.pos,x,y)
        f.route(g.ZUIYIN,5313)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        hp=w.store.state.powers[0]
        cooldown=w.cooldowns[g.ZUIYIN]
        w.c.shenbing_combat=None
        rng=random.Random(1)
        result=strike_family_npc(w,w._sample(),a,62105,f.f.clock(),1,rng,
            event='family_xiaoye',encounter='gaibang-public-parry-test',confirm=lambda:True)
        self.assertIsNotNone(result)
        self.assertEqual(w.store.state.powers[0],hp)
        self.assertEqual(w.cooldowns[g.ZUIYIN],cooldown-14)
        semantics=e.state['career_semantics']['3']
        self.assertNotIn('drinking_parry',semantics['statuses'])
        controls=e.state['status']['career_controls']
        self.assertEqual({actor for actor,row in controls.items()if row['source']==g.ZUIYIN},{str(a),str(b),str(third)})
        sprint=[row for row in e.state['status']['career_effect_leases'].values()
            if row.get('source')==g.ZUIYIN and row.get('modifiers',{}).get('speed_multiplier')==2]
        self.assertEqual(len(sprint),0)

    def test_jianghu_pojun_counts_front_npc_contacts_once_and_caps_cd_at_five(self):
        for inside in (1,2,6):
            with self.subTest(inside=inside):
                h,f,w,e,a,b=self.ready(13112300)
                actors=[a,b]
                for i in range(2,6):
                    actor=b+i
                    node=copy.deepcopy(w.state['mobs'][b]);node.update(actor=actor,point_id=i+1)
                    w.state['mobs'][actor]=node;w.visible.add(actor);actors.append(actor)
                for i,actor in enumerate(actors):
                    h.place(w,actor,f.f.terrain.pos,180 if i<inside else -180,20*i)
                for root,flow in ((g.ZUIYIN,5571),(g.JIANGHU,5572)):
                    f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(3)
                cd=w.cooldowns[g.ZUIYIN];before=[w.state['mobs'][actor]['dingli'][0] for actor in actors]
                f.route(g.JIANGHU,5573);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(3)
                self.assertEqual(cd-w.cooldowns[g.ZUIYIN],min(inside,5))
                self.assertEqual([v-w.state['mobs'][actor]['dingli'][0] for v,actor in zip(before,actors)],
                                 [50]*inside+[0]*(len(actors)-inside))
                self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
                self.doCleanups()

    def test_pishan_area18_boundary_and_departed_original_grab_target(self):
        for mode in('radius','layer','height','escaped'):
            with self.subTest(mode=mode):
                h,f,w,e,a,b=self.ready()
                h.place(w,b,f.f.terrain.pos,200,355 if mode=='radius'else 100,
                        z=301 if mode=='height'else 0,layer=1 if mode=='layer'else None)
                hp={k:v['hp'][0]for k,v in w.state['mobs'].items()}
                f.route(g.PISHAN,5321);self.assertTrue(e.last_result['accepted'],e.last_result)
                if mode=='escaped':h.place(w,a,f.f.terrain.pos,301,0)
                f.drain(5)
                self.assertEqual(w.state['mobs'][b]['hp'][0],hp[b])
                if mode=='escaped':
                    self.assertEqual(w.state['mobs'][a]['hp'][0],hp[a]);self.assertEqual(f.effect.powers[10],(0,100))
                else:self.assertLess(w.state['mobs'][a]['hp'][0],hp[a])



if __name__=='__main__':unittest.main()
