import copy
import unittest
from unittest.mock import patch

from native_taibai_mechanics import FENGLEI, WUHEN
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class FengleiPlayerTests(unittest.TestCase):
    def ready(self, *, group=16107100, dingli=1, distance=700, health=800000, defender=0, duel=True, auto_ground=True):
        x=session.PlayerCombatSessionTests()
        x.setUp(careers=(1,defender))
        self.addCleanup(x.doCleanups)
        if group:
            select_knack(x,{16107100:36502,16107200:36503,16107300:36504}[group],group)
        def source():
            profile=copy.deepcopy(x.a.c.profile)
            profile['fight'][37]=100000
            packets=x.a.c.sync_shenbing_profile(profile)
            x.a.effect.powers[9]=(0,5)
            return packets
        for packet in x.a.call(source):
            x.a.send(packet)
        def target():
            profile=copy.deepcopy(x.b.c.profile)
            profile['fight'][0]=profile['powers'][0]=1000000
            packets=x.b.c.sync_shenbing_profile(profile)
            draft=copy.deepcopy(x.b.store.state)
            values={0:(health,1000000),3:(dingli,100000)}
            draft.powers[0]=values[0]
            x.b.store._commit(draft)
            x.b.effect.powers.update(values)
            return packets
        if duel:x.duel()
        for packet in x.b.call(target):
            x.b.send(packet)
        x.b.x=x.a.x+distance
        x.b.call(x.b.sample)
        x.flush(4)
        if auto_ground:
            def bind_ground():
                sender=x.a.terrain.sender
                def answer(command):
                    sender(command)
                    if command['type']!='npc_height_query':return
                    payload=command['payload']
                    if not all(p['key'].startswith(f'career-motion:{FENGLEI}:')for p in payload['points']):return
                    self.assertTrue(x.a.terrain.receive(dict(payload,kind='npc_height_result',points=[
                        dict(p,ok=True,physical_z=3000,wire_z=1500,z_factor=2)for p in payload['points']])))
                x.a.terrain.bind(answer)
                x.a.sample()
            x.a.call(bind_ground)
            x.flush(2)
        return x

    def dispatch(self,x,flow):
        raw=request(FENGLEI,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.)
        x.a.dispatch(raw)
        return raw

    def settled(self,x,flow):
        x.advance(.9)
        x.flush(6)
        jobs=[j for j in x.service.transfers.jobs.values() if j.request.key.startswith(f'player:{FENGLEI}:{flow}:')]
        errors=[(k,v.get('reason',v.get('error'))) for k,v in x.a.events[-20:] if 'reject' in k or 'exception' in k]
        self.assertEqual(len(jobs),1,errors)
        job=jobs[0]
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],
                        (job.status,job.error,job.ack.error if job.ack else None,errors))
        return job.ack.value

    def test_wuqu_breaks_dingli_at_seven_meters_then_suppresses_once(self):
        x=self.ready()
        hp=x.b.state()['hp'][0]
        raw=self.dispatch(x,4101)
        result=self.settled(x,4101)
        self.assertEqual(x.b.state()['hp'][0],hp-result['plan']['damage'])
        self.assertGreater(result['plan']['damage'],0)
        self.assertEqual(result['plan']['new_dingli'][0],0)
        row=x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual(row['control'],'suppression')
        self.assertAlmostEqual(row['until']-result['plan']['quoted_at'],2)
        self.assertEqual(x.a.state()['powers'][9],(1,5))
        after=x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.b.state()['hp'],after)
        self.assertEqual(x.a.state()['powers'][9],(1,5))

    def test_wuqu_unbroken_dingli_does_not_suppress(self):
        x=self.ready(dingli=100000)
        self.dispatch(x,4102)
        result=self.settled(x,4102)
        self.assertGreater(result['plan']['new_dingli'][0],0)
        layers=x.b.state()['entry']['status']['player_control_layers']
        self.assertEqual([r['control'] for r in layers.values()],['bind'])
        self.assertFalse(x.b.call(lambda:x.b.e.controlled(x.b.e.actor)))

    def test_range_rejection_precedes_payment_for_ordinary_and_wuqu(self):
        for group,reach in ((None,500),(16107100,700)):
            x=self.ready(group=group,distance=reach+1)
            self.dispatch(x,4103)
            x.flush(3)
            self.assertEqual(x.a.state()['powers'][9],(0,5))
            self.assertFalse(x.service.transfers.jobs)
            self.assertTrue(any(k=='player_combat_preflight_rejected' and '超出原范围' in v['reason']
                                for k,v in x.a.events))
            x.b.x=x.a.x+reach
            x.b.call(x.b.sample)
            x.flush(3)
            self.dispatch(x,4104)
            self.settled(x,4104)
            self.assertEqual(x.a.state()['powers'][9],(1,5))
            if not group:
                layers=x.b.state()['entry']['status']['player_control_layers']
                self.assertEqual([r['control'] for r in layers.values()],['bind'])
                self.assertFalse(x.b.call(lambda:x.b.e.controlled(x.b.e.actor)))
            self.doCleanups()

    def test_empowered_wuqu_at_twelve_meters_suppresses_unbroken_player(self):
        x=self.ready(dingli=100000,distance=1200)
        x.a.dispatch(request(WUHEN,4110,0,actor=x.a.e.actor,direction=0.))
        x.flush(3)
        until=x.a.call(lambda:x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)])
        x.advance(max(0,until-x.now)+.01)
        self.assertIn('wuhen',x.a.state()['entry']['career_semantics']['1']['statuses'])
        self.dispatch(x,4111)
        result=self.settled(x,4111)
        self.assertGreater(result['plan']['new_dingli'][0],0)
        self.assertEqual(x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]['control'],'suppression')
        self.assertNotIn('wuhen',x.a.state()['entry']['career_semantics']['1']['statuses'])

    def test_store_retry_and_control_immunity_preserve_one_paid_drinking_hit(self):
        x=self.ready(health=200000)
        def immune():
            x.b.e.state['status'].setdefault('career_effect_leases',{})['fenglei_test_immunity']=dict(
                target=x.b.e.actor,until=x.now+30,scope=x.b.e.scope,kind='stats',modifiers={'immune_control':True})
        x.b.call(immune)
        x.flush(3)
        hp=x.b.state()['hp']
        with patch.object(x.b.store,'_commit',side_effect=OSError('风雷受方写入暂缓')):
            self.dispatch(x,4112)
            x.advance(.9)
            x.flush(4)
            self.assertEqual(x.b.state()['hp'],hp)
            self.assertFalse(any(job.target_committed for job in x.service.transfers.jobs.values()))
        result=self.settled(x,4112)
        self.assertEqual(result['source_modifiers']['damage_factor'],2.)
        self.assertTrue(result['plan']['hits'][0]['critical'])
        self.assertEqual(x.b.state()['hp'][0],hp[0]-result['plan']['damage'])
        self.assertEqual(x.a.state()['powers'][9],(1,5))
        self.assertNotIn(str(x.b.e.actor),x.b.state()['entry']['status'].get('career_controls',{}))

    def test_conglong_ordinary_control_defense_resists_a_wuqu_break(self):
        x=self.ready(defender=10)
        def protect():
            statuses=x.b.e.state['career_semantics']['10']['statuses']
            statuses['taotie_armor']=dict(until=x.now+2,source=11124001)
        x.b.call(protect)
        x.flush(2)
        self.dispatch(x,4115)
        result=self.settled(x,4115)
        self.assertEqual(result['plan']['new_dingli'][0],0)
        self.assertGreater(result['plan']['damage'],0)
        self.assertTrue(result['target_facts']['target_control_immune'])
        controls=x.b.state()['entry']['status'].get('career_controls',{})
        self.assertNotIn(str(x.b.e.actor),controls)

    def test_qisha_hit_on_superarmor_allows_one_extra_cast_on_original_cooldown(self):
        x=self.ready(group=16107200,distance=500)
        def armor():
            x.b.e.state['status'].setdefault('career_effect_leases',{})['fenglei_test_armor']=dict(
                target=x.b.e.actor,until=x.now+30,scope=x.b.e.scope,kind='superarmor',modifiers={})
        x.b.call(armor)
        x.flush(3)
        self.dispatch(x,4120)
        first=self.settled(x,4120)
        self.assertTrue(first['target_facts']['target_super_armor'])
        deadline=x.a.state()['cooldowns'][FENGLEI]
        self.assertIn('fenglei_recast',x.a.state()['entry']['career_semantics']['1']['statuses'])
        until=x.a.call(lambda:x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)])
        x.advance(max(0,until-x.now)+.01)
        self.dispatch(x,4121)
        self.settled(x,4121)
        self.assertNotIn('fenglei_recast',x.a.state()['entry']['career_semantics']['1']['statuses'])
        self.assertEqual(x.a.state()['cooldowns'][FENGLEI],deadline)
        hp=x.b.state()['hp']
        self.dispatch(x,4122)
        x.advance(.9)
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertEqual(x.a.state()['powers'][9],(2,5))


class FengleiPojunPlayerTests(unittest.TestCase):
    dispatch = FengleiPlayerTests.dispatch

    def ready(self, *, health=200000, duel=True, defender=0):
        from native_taibai_mechanics import YANHUI
        x = FengleiPlayerTests.ready(self, group=16107300, distance=500, health=health, duel=duel, defender=defender)
        self.x = x
        self.reward_cooldowns = (WUHEN, YANHUI)
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({skill: x.now+30 for skill in self.reward_cooldowns}))
        return x

    def jobs(self, *, area=False):
        prefix = 'fenglei-area:' if area else f'player:{FENGLEI}:'
        return [job for job in self.x.service.transfers.jobs.values() if job.request.key.startswith(prefix)]

    def rewards(self):
        x = self.x
        self.assertEqual(x.a.state()['powers'][9], (5, 5))
        for skill in self.reward_cooldowns:
            self.assertLessEqual(x.a.state()['cooldowns'][skill], x.now)

    def assert_area_passive(self, job):
        modifiers = job.ack.value['source_modifiers']
        self.assertEqual((modifiers['external_attack_factor'], modifiers['internal_attack_factor'],
                          modifiers['crit_rate_add'], modifiers['damage_factor'], modifiers['force_crit']),
                         (1.1, 1., .05, 1., False))

    def public(self, *, exclusions=False):
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests
        from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests
        x = self.ready(duel=False)
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        rival = GuixuanPublicWarTests.member(self, x.b.e.actor+1, x.b, guilds[1], 1000)
        extra = (rival,)
        if exclusions:
            outside = GuixuanPublicWarTests.member(self, x.b.e.actor+2, x.b, guilds[1], 1001)
            ally = GuixuanPublicWarTests.member(self, x.b.e.actor+3, x.a, guilds[0], 600)
            extra += (outside, ally)
        for owner in extra:
            HeguangDriverTests().set_target_health(owner)
        x.flush(4, extra=extra)
        return x, extra

    def test_duel_drinking_fills_sword_resets_two_cooldowns_and_adds_one_hit(self):
        x = self.ready()
        hp = x.b.state()['hp'][0]
        raw = self.dispatch(x, 4210)
        x.advance(.9)
        x.flush(8)
        main, = self.jobs()
        extra, = self.jobs(area=True)
        self.assertEqual((main.status, extra.status), ('settled', 'settled'))
        self.assertTrue(main.ack.value['hit'] and extra.ack.value['hit'])
        buffs=[p for p in x.sent[x.b.e.actor] if int.from_bytes(p[4:8],'big')==0x161
               and int.from_bytes(p[12:20],'big')==x.b.e.actor and int.from_bytes(p[24:28],'big')==1002]
        self.assertEqual(len(buffs),1)
        bind=x.b.state()['entry']['status']['player_control_layers']['taibai_fenglei_bind']
        self.assertEqual(bind['source_event'],main.request.token)
        self.assertEqual(main.ack.value['source_modifiers']['damage_factor'], 2.)
        self.assert_area_passive(extra)
        self.assertEqual(x.b.state()['hp'][0], hp-main.ack.value['plan']['damage']-extra.ack.value['plan']['damage'])
        self.rewards()
        after = x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns']), after)
        self.assertEqual(len(self.jobs(area=True)), 1)

    def test_above_twenty_percent_and_miss_do_not_grant_drinking_rewards(self):
        for health, miss in ((200001, False), (200000, True)):
            with self.subTest(health=health, miss=miss):
                x = self.ready(health=health)
                if miss:
                    def evasive():
                        x.b.e.state['status'].setdefault('career_effect_leases', {})['fenglei-evasion'] = dict(
                            target=x.b.e.actor, scope=x.b.e.scope, source=FENGLEI, kind='stats',
                            until=x.now+20, modifiers={'evasion_add': 1000}, generation=None)
                    x.b.call(evasive)
                    x.flush(2)
                self.dispatch(x, 4211)
                x.advance(.9)
                x.flush(6)
                main, = self.jobs()
                self.assertEqual(main.ack.value['hit'], not miss)
                if miss:
                    self.assertNotIn('1002',x.b.state()['entry']['buffs'].get(str(x.b.e.actor),{}))
                self.assertFalse(self.jobs(area=True))
                self.assertEqual(x.a.state()['powers'][9], (1, 5))
                for skill in self.reward_cooldowns:
                    self.assertGreater(x.a.state()['cooldowns'][skill], x.now)
                self.doCleanups()

    def test_public_area_includes_boundary_enemy_excludes_ally_and_outside(self):
        x, extra = self.public(exclusions=True)
        rival, outside, ally = extra
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, *extra)}
        self.dispatch(x, 4212)
        x.advance(.9, extra=extra)
        x.flush(12, extra=extra)
        jobs = self.jobs(area=True)
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, rival.e.actor})
        self.assertTrue(all(job.status == 'settled' and job.ack.accepted and job.ack.value['hit'] for job in jobs))
        for owner in (x.b, rival):
            damage = sum(job.ack.value['plan']['damage'] for job in (*self.jobs(), *jobs)
                         if job.request.target.actor == owner.e.actor)
            self.assertEqual(owner.state()['hp'][0], before[owner.e.actor]-damage)
        for owner in (outside, ally):
            self.assertEqual(owner.state()['hp'][0], before[owner.e.actor])
        self.rewards()

    def test_primary_store_failure_holds_rewards_then_retry_is_once(self):
        x = self.ready()
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('破军主击写盘暂缓')):
            raw = self.dispatch(x, 4213)
            x.advance(.9)
            x.flush(4)
            self.assertEqual(x.b.state()['hp'], before)
            self.assertEqual(x.a.state()['powers'][9], (1, 5))
            self.assertFalse(self.jobs(area=True))
            for skill in self.reward_cooldowns:
                self.assertGreater(x.a.state()['cooldowns'][skill], x.now)
        x.advance(.3)
        x.flush(8)
        self.rewards()
        self.assertEqual(len(self.jobs(area=True)), 1)
        hp = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.b.state()['hp'], hp)

    def test_secondary_store_failure_keeps_primary_and_rewards_then_retries_once(self):
        x, extra = self.public()
        rival, = extra
        before = rival.state()['hp']
        with patch.object(rival.store, '_commit', side_effect=OSError('破军邻敌写盘暂缓')):
            raw = self.dispatch(x, 4214)
            x.advance(.9, extra=extra)
            x.flush(10, extra=extra)
            self.rewards()
            self.assertEqual(rival.state()['hp'], before)
            self.assertEqual(self.jobs()[0].status, 'settled')
            self.assertTrue(any(j.request.target.actor == rival.e.actor and not j.target_committed
                                for j in self.jobs(area=True)))
        primary_hp = x.b.state()['hp']
        x.advance(.3, extra=extra)
        x.flush(8, extra=extra)
        target, = [j for j in self.jobs(area=True) if j.request.target.actor == rival.e.actor]
        self.assertEqual(target.status, 'settled')
        self.assertEqual(rival.state()['hp'][0], before[0]-target.ack.value['plan']['damage'])
        self.assertEqual(x.b.state()['hp'], primary_hp)
        after = rival.state()['hp'], x.a.state()['cooldowns']
        x.a.dispatch(raw)
        x.flush(4, extra=extra)
        self.assertEqual((rival.state()['hp'], x.a.state()['cooldowns']), after)

    def test_primary_duel_defeat_grants_rewards_without_hitting_after_duel(self):
        x = self.ready(health=1)
        self.dispatch(x, 4215)
        x.advance(.9)
        x.flush(8)
        main, = self.jobs()
        self.assertTrue(main.ack.value['plan']['duel_defeat'])
        self.assertEqual(x.b.state()['hp'][0], 1)
        self.rewards()
        self.assertFalse(self.jobs(area=True))
        self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))

    def test_secondary_leaves_radius_during_store_retry(self):
        x, extra = self.public()
        rival, = extra
        before = rival.state()['hp']
        with patch.object(rival.store, '_commit', side_effect=OSError('等待目标范围复核')):
            self.dispatch(x, 4216)
            x.advance(.9, extra=extra)
            x.flush(10, extra=extra)
            target, = [j for j in self.jobs(area=True) if j.request.target.actor == rival.e.actor]
            self.assertFalse(target.target_committed)
        rival.x += 1
        x.advance(.3, extra=extra)
        x.flush(6, extra=extra)
        self.assertEqual(target.status, 'settled')
        self.assertFalse(target.ack.accepted)
        self.assertIn('范围', target.ack.error)
        self.assertEqual(rival.state()['hp'], before)
        self.rewards()

    def test_pending_area_requires_original_relation_and_expires_with_original_phase(self):
        for cancel in ('duel', 'expiry'):
            with self.subTest(cancel=cancel):
                x = self.ready()
                with patch('native_player_combat_fenglei_area.poll'):
                    self.dispatch(x, 4217)
                    x.advance(.9)
                    x.flush(6)
                    self.assertTrue(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
                    self.rewards()
                    hp = x.b.state()['hp']
                    if cancel == 'duel':
                        x.a.call(lambda: x.service.relations.finish(x.a.c.player_combat.lease, 'fixture_end'))
                    else:
                        until = x.a.call(lambda: next(iter(x.a.c.player_combat.fenglei_areas.values())).body.phase['expires'])
                        x.advance(until-x.now+.01)
                x.flush(5)
                self.assertFalse(self.jobs(area=True))
                self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
                self.assertEqual(x.b.state()['hp'], hp)
                self.doCleanups()
