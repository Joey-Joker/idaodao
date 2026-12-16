"""道法天地在原切磋入口逐次输入，并在受方消费珑铸减防。"""
import copy
import math
import unittest

from native_dungeon_damage import player_from_profile
from native_player_combat_control import _lives
from native_player_combat_skills import DAFA, DRIVER, HEGUANG, LEAVES
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_daosheng_20261117 import test_main as daosheng_fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
from static.world_mobs.test_world_mob_runtime import request


class DafaTests(unittest.TestCase):
    def setUp(self):
        self.prepare()
        self.x.duel()

    def prepare(self, *, careers=(0, 0)):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp(careers=careers)
        self.addCleanup(self.x.doCleanups)
        daosheng_fixture.PlayerDaoshengTests.target_hp(self.x, 800000, 1000000)
        x = self.x

        def ready():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            x.a.effect.powers[9] = (0, 100)
            return x.a.c.sync_shenbing_profile(profile)

        for packet in x.a.call(ready):
            x.a.send(packet)
        x.flush(2)

    def defense(self):
        b = self.x.b

        def projections():
            caster = player_from_profile(b.e.profile, b.e.actor, hp=b.store.state.powers[0])
            current = b.e.modify_combatant(caster)
            return caster.stats.external_defense, current.stats.external_defense

        return b.call(projections)

    def test_real_three_inputs_each_award_yin_and_refresh_one_receiver_defense_lease(self):
        x = self.x
        initial = x.b.state()['hp']
        for index, leaf in enumerate(LEAVES[DAFA], 1):
            raw = request(DAFA, 1220 + index, x.b.e.actor, actor=x.a.e.actor, direction=0.)
            x.a.dispatch(raw)
            x.advance(.81)
            x.flush(2)
            jobs = list(x.service.transfers.jobs.values())
            self.assertEqual(len(jobs), index)
            job = jobs[-1]
            self.assertTrue(job.ack.accepted)
            self.assertTrue(job.target_committed)
            self.assertEqual(job.ack.value['plan']['skill_id'], leaf)
            self.assertTrue(job.ack.value['hit'])
            self.assertEqual(x.a.state()['powers'][9], (10 * index, 100))
            self.assertLess(x.b.state()['hp'][0], initial[0])
            base, current = self.defense()
            self.assertGreater(base, 0)
            self.assertAlmostEqual(current, base * .91)
        x.now += 6.01
        base, current = self.defense()
        self.assertEqual(current, base)

    def test_each_npc_aimed_input_hits_the_duel_peer_and_awards_ten_yin_once(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        x = self.x
        actor = WujiAreaTests.spawn(self, ((10200, 3000),), hp=1000000)['1']
        x.flush(2)
        before = x.a.state()['powers'][9][0]
        for index, leaf in enumerate(LEAVES[DAFA], 1):
            x.a.dispatch(request(DAFA, 1244+index, actor, actor=x.a.e.actor, direction=0.))
            x.advance(.81)
            x.flush(3)
            jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('daofa-area:')]
            self.assertEqual(len(jobs), index, x.a.events[-12:])
            self.assertTrue(jobs[-1].ack.accepted, jobs[-1].ack)
            self.assertEqual(jobs[-1].ack.value['plan']['skill_id'], leaf)
            self.assertGreater(jobs[-1].ack.value['plan']['damage'], 0)
            self.assertEqual(x.a.state()['powers'][9][0], before + 10*index)
        hits = [value['resolved'] for name, value in x.a.events if name == 'world_mob_hit' and value['actor'] == actor]
        self.assertEqual(tuple(hits), LEAVES[DAFA])
        base, current = self.defense()
        self.assertAlmostEqual(current, base * .91)

    def test_unselected_duel_peer_only_hit_awards_ten_yin(self):
        x = self.x
        before = x.a.state()['powers'][9][0]
        x.a.dispatch(request(DAFA, 1248, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        job, = x.service.transfers.jobs.values()
        self.assertTrue(job.ack.accepted, job.ack)
        self.assertTrue(job.ack.value['plan']['damage'] > 0)
        self.assertEqual(x.a.state()['powers'][9][0], before + 10)

    def xiaoye_enemies(self):
        from actor_activity_state import DAY
        import family_xiaoye as xiaoye
        from native_role_store import save_roles
        from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests

        x = self.x
        roles = [dict(x.b.role, actor_id=x.b.role['actor_id'] + i, name=name)
                 for i, name in enumerate(('道法敌方', '道法同盟'), 1)]
        save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, *roles])
        extra = tuple(fixture.ConnectionOwner(x, role, 10200 + i * 100) for i, role in enumerate(roles))
        for owner in extra:
            self.addCleanup(owner.close)
            HeguangDriverTests.set_target_health(self, owner)
        enemy, ally = extra
        week, wall = fixture.prepare_xiaoye(x, ((x.a, 5, 0), (x.b, 6, 0), (enemy, 6, 1), (ally, 5, 1)))
        for owner, offset in ((x.a, 0), (x.b, 100), (enemy, 200), (ally, 150)):
            fixture.load_xiaoye(x, owner, week, offset)
        wall[0] = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
        x.flush(3, extra=extra)
        return extra

    def test_xiaoye_three_original_inputs_each_hit_both_enemies_and_return_yin_once(self):
        x = self.x
        enemy, ally = extra = self.xiaoye_enemies()
        invalid = request(DAFA, 1260, ally.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(invalid)
        self.assertTrue(any(name == 'player_combat_preflight_rejected' and '敌对盟会' in data['reason']
                            for name, data in x.a.events))
        before = x.a.state()['powers'][9][0]
        for index, target in enumerate((0, x.b.e.actor, enemy.e.actor), 1):
            raw = request(DAFA, 1260 + index, target, actor=x.a.e.actor, direction=0.)
            x.a.dispatch(raw)
            x.advance(.81, extra=extra)
            x.flush(3, extra=extra)
            jobs = [job for job in x.service.transfers.jobs.values()
                    if job.request.payload['source']['facts']['flow'] == 1260 + index]
            self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, enemy.e.actor},
                             x.a.events[-10:])
            self.assertEqual(len(jobs), 2)
            for job in jobs:
                self.assertTrue(job.ack.accepted and job.target_committed and job.ack.value['hit'], job.ack)
                self.assertEqual(job.ack.value['plan']['skill_id'], LEAVES[DAFA][index - 1])
            self.assertEqual(x.a.state()['powers'][9][0], before + 10 * index)
        self.assertEqual(ally.state()['hp'], (800000, 1000000))
        for owner in (x.b, enemy):
            plans = [job.ack.value['plan'] for job in x.service.transfers.jobs.values()
                     if job.request.target.actor == owner.e.actor]
            self.assertEqual(800000 - owner.state()['hp'][0], sum(plan['damage'] for plan in plans))
            def defense():
                e = owner.e
                base = player_from_profile(e.profile, e.actor, hp=owner.store.state.powers[0])
                return (base.stats.external_defense, e.modify_combatant(base).stats.external_defense)
            base, current = owner.call(defense)
            self.assertGreater(base, 0)
            self.assertAlmostEqual(current, base * .91)

    def test_xiaoye_driver_hits_both_front_enemies_and_returns_one_yang(self):
        from unittest.mock import patch

        x = self.x
        enemy, ally = extra = self.xiaoye_enemies()
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        x.a.dispatch(request(DAFA, 1265, 0, actor=x.a.e.actor, direction=0.))
        x.flush(4, extra=extra)
        self.assertEqual(x.a.state()['powers'][9], (70, 100))
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, enemy, ally)}
        raw = request(DRIVER, 1266, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        failed = []
        save = enemy.store._commit

        def fail_first_hit(draft):
            if not failed and draft.powers[0][0] < enemy.store.state.powers[0][0]:
                failed.append(enemy.store.state.powers[0][0])
                raise OSError('道法驱影受方写盘失败')
            save(draft)

        with patch.object(enemy.store, '_commit', side_effect=fail_first_hit):
            x.a.dispatch(raw)
            x.flush(3, extra=extra)
            x.advance(1.21, extra=extra)
            x.flush(5, extra=extra)
            self.assertEqual(failed, [before[enemy.e.actor]], x.a.events[-15:])
            self.assertEqual(enemy.state()['hp'][0], before[enemy.e.actor])
            x.advance(.31, extra=extra)
            x.flush(5, extra=extra)
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.payload['source']['facts']['root'] == DRIVER]
        self.assertEqual(len(jobs), 2, x.a.events[-15:])
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, enemy.e.actor})
        for job in jobs:
            self.assertTrue(job.ack.accepted and job.target_committed and job.ack.value['hit'], job.ack)
            self.assertEqual(job.request.payload['driver']['parent'], DAFA)
            self.assertEqual(job.ack.value['plan']['skill_id'], 18101501)
            nodes = job.request.payload['source']['caster']['skill_catalog']['nodes']
            for field in ('m_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor'):
                self.assertEqual(nodes['18101501']['fields'][field],
                                 sum(nodes[str(leaf)]['fields'][field] for leaf in LEAVES[DAFA]) * .5)
        for owner in (x.b, enemy):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor])
            self.assertTrue(owner.call(lambda: any(row['control'] == 'knockup'
                            for _, row in _lives(owner.e, owner.e.state, owner.e.scope, owner.e.clock()))))
        self.assertEqual(ally.state()['hp'][0], before[ally.e.actor])
        lost = sum(800000 - owner.state()['hp'][0] for owner in (x.b, enemy))
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), lost)
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        x.a.dispatch(raw)
        x.flush(3, extra=extra)
        self.assertEqual(len(x.service.transfers.jobs), 4)
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))

    def test_player_aimed_input_hits_the_npc_and_preserves_the_player_driver_window(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        x = self.x
        actor = WujiAreaTests.spawn(self, ((10200, 3000),), hp=1000000)['1']
        x.flush(2)
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        x.a.dispatch(request(DAFA, 1249, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        body, = x.service.transfers.jobs.values()
        self.assertTrue(body.ack.accepted, body.ack)
        self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], 1000000)
        self.assertEqual(x.a.state()['powers'][9][0], 70)
        npc_hp = x.a.state()['mobs']['mobs'][actor]['hp'][0]
        x.a.dispatch(request(DRIVER, 1250, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        _, driver = x.service.transfers.jobs.values()
        self.assertTrue(driver.ack.accepted, driver.ack)
        self.assertEqual(driver.request.payload['driver']['parent'], DAFA)
        self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], npc_hp)
        self.assertEqual(x.a.state()['entry']['status']['career_controls'][str(actor)]['control'], 'knockup')
        self.assertEqual(x.a.state()['powers'][10][0], 1)

    def test_npc_aimed_driver_hits_both_actual_front_targets(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        x = self.x
        actor = WujiAreaTests.spawn(self, ((10200, 3000),), hp=1000000)['1']
        x.flush(2)
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        x.a.dispatch(request(DAFA, 1252, actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        hp = x.b.state()['hp'][0]
        npc_hp = x.a.state()['mobs']['mobs'][actor]['hp'][0]
        x.a.dispatch(request(DRIVER, 1253, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        _, driver = x.service.transfers.jobs.values()
        self.assertTrue(driver.ack.accepted, driver.ack)
        self.assertEqual(driver.request.payload['driver']['parent'], DAFA)
        self.assertLess(x.b.state()['hp'][0], hp)
        self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], npc_hp)
        self.assertEqual(x.a.state()['powers'][9][0], 20)
        self.assertEqual(x.a.state()['powers'][10][0], 1)

    def test_driver_still_hits_the_front_npc_if_selected_player_is_behind_the_shadow(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        x = self.x
        actor = WujiAreaTests.spawn(self, ((10200, 3000),), hp=1000000)['1']
        x.b.x = 9900
        x.advance(.1)
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        x.a.dispatch(request(DAFA, 1254, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        hp = x.b.state()['hp']
        npc_hp = x.a.state()['mobs']['mobs'][actor]['hp'][0]
        x.a.dispatch(request(DRIVER, 1255, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        self.assertEqual(len(x.service.transfers.jobs), 1)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], npc_hp)
        self.assertEqual(x.a.state()['powers'][10][0], 1)

    def test_all_three_body_hits_on_boundaries_of_their_offset_circles(self):
        x=self.x
        for index,(dx,dy) in enumerate(((264,-38),(280,-50),(320,-90)),1):
            x.b.x,x.b.y=x.a.x+dx,x.a.y+dy
            x.b.call(x.b.sample)
            x.b.call(x.b.c.fashion_youyu.publish_current)
            hp=x.b.state()['hp'][0]
            x.a.dispatch(request(DAFA,1280+index,x.b.e.actor,actor=x.a.e.actor,direction=math.pi/2))
            x.advance(.81)
            x.flush(3)
            self.assertLess(x.b.state()['hp'][0],hp,(index,dx,dy))
            self.assertEqual(x.a.state()['powers'][9],(10*index,100))

    def test_expired_combo_uses_first_range_against_selected_player(self):
        x=self.x
        x.a.dispatch(request(DAFA,1284,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        x.advance(.81)
        x.flush(3)
        deadline=x.a.call(lambda:x.a.e.state['combos'][str(DAFA)]['until'])
        x.advance(deadline-x.now+.01)
        x.b.x=x.a.x+340
        x.b.call(x.b.sample)
        x.b.call(x.b.c.fashion_youyu.publish_current)
        hp=x.b.state()['hp']
        yin=x.a.state()['powers'][9]
        x.a.dispatch(request(DAFA,1285,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        x.flush(3)
        self.assertTrue(any(name=='player_combat_preflight_rejected' and '超出原范围' in data['reason']
                            for name,data in x.a.events))
        self.assertEqual(x.b.state()['hp'],hp)
        self.assertEqual(x.a.state()['powers'][9],yin)

    def test_aimed_target_behind_the_original_offset_circle_is_untouched(self):
        x = self.x
        x.b.x = 9800
        x.advance(.1)
        hp = x.b.state()['hp']
        yin = x.a.state()['powers'][9]
        x.a.dispatch(request(DAFA, 1251, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        job, = x.service.transfers.jobs.values()
        self.assertFalse(job.ack.accepted)
        self.assertEqual(job.ack.error, '目标已离开本段技能范围')
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertEqual(x.a.state()['powers'][9], yin)

    def driver_after_body(self, direction=0., *, distance=None, height=0):
        from unittest.mock import patch

        x = self.x
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        x.a.dispatch(request(DAFA, 1230, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        body, = x.service.transfers.jobs.values()
        self.assertTrue(body.ack.accepted)
        self.assertEqual(x.a.state()['powers'][9], (70, 100))
        before = x.b.state()['hp']
        if distance is not None:
            x.b.x=x.a.x+distance
        sample=x.b.sample
        with patch.object(x.b,'sample',side_effect=lambda:sample(height=height)):
            x.b.call(x.b.sample)
            x.a.dispatch(request(DRIVER, 1231, 0, actor=x.a.e.actor, direction=direction))
            self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts.get((DRIVER, 1231), {}).get('charged')), x.a.events[-8:])
            x.advance(.81)
            x.flush(3)
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        return before, [job for job in x.service.transfers.jobs.values() if job is not body]

    def test_driver_facing_north_hits_receiver_on_east_boundary(self):
        x=self.x
        before,jobs=self.driver_after_body(direction=math.pi/2,distance=400,height=300)
        self.assertEqual(len(jobs),1)
        job,=jobs
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0],before[0])
        self.assertEqual(x.a.state()['powers'][10],(1,3))

    def test_held_inputs_in_duel_obey_each_paid_stage_interval(self):
        x=self.x
        began=x.now
        for flow,ms in enumerate((0,190,699,700,1199,1200,1390,2000,2299,2300),1290):
            x.now=began+ms/1000
            for owner in (x.a,x.b):owner.call(owner.sample)
            x.flush(2)
            x.a.dispatch(request(DAFA,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.))
            x.flush(4)
        jobs=list(x.service.transfers.jobs.values())
        observed=[(j.request.payload['source']['facts']['flow'],j.ack.value['plan']['skill_id'])
                  for j in jobs if j.target_committed and j.ack.accepted]
        self.assertEqual(observed,[(1290,18101101),(1293,18101301),(1295,18101401),(1299,18101101)])
        self.assertEqual(x.a.state()['powers'][9],(40,100))

    def test_driver_uses_half_sum_of_original_leaves_and_knocks_up_actual_receiver(self):
        x = self.x
        before, jobs = self.driver_after_body()
        job, = jobs
        self.assertTrue(job.ack.accepted)
        self.assertTrue(job.target_committed)
        self.assertEqual(job.request.payload['driver']['parent'], DAFA)
        self.assertEqual(job.ack.value['plan']['skill_id'], 18101501)
        self.assertLess(x.b.state()['hp'][0], before[0])
        nodes = job.request.payload['source']['caster']['skill_catalog']['nodes']
        for field in ('m_nLifeDamageValue', 'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor'):
            self.assertEqual(nodes['18101501']['fields'][field], sum(nodes[str(leaf)]['fields'][field] for leaf in LEAVES[DAFA]) * .5)
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        b = x.b
        self.assertTrue(b.call(lambda: any(row['control'] == 'knockup' for _, row in _lives(b.e, b.e.state, b.e.scope, b.e.clock()))))


    def test_driver_hits_raised_receiver_at_horizontal_edge(self):
        x=self.x
        before,jobs=self.driver_after_body(distance=400,height=300)
        self.assertEqual(len(jobs),1)
        job,=jobs
        self.assertTrue(job.ack.accepted,job.ack)
        self.assertTrue(job.target_committed)
        self.assertEqual(job.ack.value['plan']['skill_id'],18101501)
        self.assertLess(x.b.state()['hp'][0],before[0])
        self.assertEqual(x.a.state()['powers'][10],(1,3))
        b=x.b
        self.assertTrue(b.call(lambda:any(row['control']=='knockup'
            for _,row in _lives(b.e,b.e.state,b.e.scope,b.e.clock()))))

    def test_driver_whiffs_behind_the_shadow_and_does_not_award_yang(self):
        x = self.x
        before, jobs = self.driver_after_body(math.pi)
        self.assertEqual(jobs, [])
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(x.a.state()['powers'][10], (0, 3))

    def test_armed_chongying_allows_daofa_and_is_kept_for_the_next_heguang(self):
        x = self.x
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (3, 3)}))
        x.a.dispatch(arm_request(1240, 0, x.a.e.actor))
        x.flush(2)
        self.assertIn('chongying_armed', x.a.state()['entry']['career_semantics']['0']['statuses'])
        x.advance(.2)
        x.a.dispatch(request(DAFA, 1241, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(2)
        jobs = list(x.service.transfers.jobs.values())
        self.assertEqual([job.request.payload['source']['facts']['root'] for job in jobs], [DAFA], x.a.events[-8:])
        self.assertTrue(jobs[0].ack.accepted)
        self.assertEqual(x.a.state()['powers'][10], (3, 3))
        self.assertIn('chongying_armed', x.a.state()['entry']['career_semantics']['0']['statuses'])
        driver = x.a.call(lambda: x.a.e._career_driver_parent)
        self.assertTrue(x.a.call(driver.valid_window))
        before = x.a.state()
        marker = before['entry']['buffs'][str(x.a.e.actor)]['181091']
        packets = x.a.dispatch(request(DRIVER, 1243, 0, actor=x.a.e.actor, direction=0.))
        self.assertIn(b'\x00\x00\x01\x7d', [packet[4:8] for packet in packets])
        self.assertIsNot(x.a.call(lambda: x.a.c.world_mobs.casts.get((DRIVER, 1243), {}).get('charged')), True)
        after = x.a.state()
        for key in ('powers', 'file', 'cooldowns'):
            self.assertEqual(after[key], before[key])
        self.assertEqual(after['entry']['buffs'][str(x.a.e.actor)]['181091'], marker)
        self.assertEqual(list(x.service.transfers.jobs.values()), jobs)
        x.cast(1242)
        x.flush(3)
        x.advance(1.7)
        casts = [j.request.payload['source']['facts'] for j in x.service.transfers.jobs.values()][1:]
        self.assertEqual([(f['root'], f['ordinal'], f['zhenwu_empowered_heguang']) for f in casts],
                         [(HEGUANG, n, True) for n in range(1, 4)])
        self.assertEqual(x.a.state()['powers'][10], (0, 3))

class DafaShieldTests(unittest.TestCase):
    def test_fully_absorbed_hit_returns_yin_and_applies_longzhu_for_six_seconds(self):
        DafaTests.prepare(self, careers=(0, 5))
        x = self.x
        a, b = x.a, x.b
        x.duel()

        def fill_shield():
            b.effect.powers[9] = (100000, 100000)
            b.sample()
            b.c.fashion_youyu.publish_current()

        b.call(fill_shield)
        b.dispatch(request(17103001, 8001, 0, actor=b.e.actor))
        x.advance(2.)
        hp = b.state()['hp']
        raw = request(DAFA, 8002, b.e.actor, actor=a.e.actor, direction=0.)
        a.dispatch(raw)
        x.advance(.81)
        x.flush(3)
        job, = x.service.transfers.jobs.values()
        self.assertTrue(job.ack.accepted and job.ack.value['hit'])
        plan = job.ack.value['plan']
        self.assertGreater(plan['incoming_damage'], 0)
        self.assertEqual((plan['damage'], b.state()['hp']), (0, hp))
        self.assertLess(b.state()['powers'][9][0], 100000)
        self.assertEqual(a.state()['powers'][9][0], 10)
        a.dispatch(raw)
        self.assertEqual(a.state()['powers'][9][0], 10)
        x.now = plan['quoted_at'] + 5.999
        base, current = DafaTests.defense(self)
        self.assertAlmostEqual(current, base * .91)
        x.now = plan['quoted_at'] + 6
        self.assertEqual(DafaTests.defense(self), (base, base))


class DafaPublicWarTests(unittest.TestCase):
    def test_public_war_selected_daofa_and_driver_hit_both_front_enemies(self):
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests

        DafaTests.prepare(self)
        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        rival = GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
        x.flush(4, extra=(rival,))
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        opponents = {x.b.e.actor: x.b, rival.e.actor: rival}
        before = {actor: owner.state()['hp'][0] for actor, owner in opponents.items()}

        x.a.dispatch(request(DAFA, 1265, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81, extra=(rival,))
        x.flush(4, extra=(rival,))
        opening = dict((job.request.target.actor, job) for job in x.service.transfers.jobs.values())
        self.assertEqual(opening.keys(), opponents.keys())
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in opening.values()))
        self.assertEqual(x.a.state()['powers'][9], (70, 100))
        before_driver = {actor: owner.state()['hp'][0] for actor, owner in opponents.items()}
        for actor in opponents:
            self.assertEqual(before[actor] - before_driver[actor], opening[actor].ack.value['plan']['damage'])

        raw = request(DRIVER, 1266, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        for _ in range(18):
            x.advance(.12, extra=(rival,))
            x.flush(3, extra=(rival,))
            driver = {job.request.target.actor: job for job in x.service.transfers.jobs.values()
                      if job.request.payload['source']['facts']['root'] == DRIVER}
            if len(driver) == 2 and all(job.status == 'settled' for job in driver.values()):
                break
        self.assertEqual(driver.keys(), opponents.keys(), x.a.events[-12:])
        self.assertEqual(len(x.service.transfers.jobs), 4)
        for actor, owner in opponents.items():
            job = driver[actor]
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            self.assertEqual(job.ack.value['plan']['skill_id'], 18101501)
            self.assertEqual(before_driver[actor] - owner.state()['hp'][0], job.ack.value['plan']['damage'])
            self.assertTrue(owner.call(lambda: any(row['control'] == 'knockup' for _, row in
                                                  _lives(owner.e, owner.e.state, owner.e.scope, owner.e.clock()))))
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        after = {actor: owner.state()['hp'] for actor, owner in opponents.items()}
        x.a.dispatch(raw)
        x.flush(3, extra=(rival,))
        self.assertEqual(len(x.service.transfers.jobs), 4)
        self.assertEqual(after, {actor: owner.state()['hp'] for actor, owner in opponents.items()})
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))

    def test_public_war_daofa_uses_unselected_enemy_and_returns_yin_once_per_hit(self):
        DafaTests.prepare(self)
        x = self.x
        x.declare_public_war()
        before = x.b.state()['hp'][0]
        for index, leaf in enumerate(LEAVES[DAFA], 1):
            x.a.dispatch(request(DAFA, 1220 + index, 0, actor=x.a.e.actor, direction=0.))
            x.advance(.81)
            x.flush(3)
            jobs = tuple(x.service.transfers.jobs.values())
            self.assertEqual(len(jobs), index)
            job = jobs[-1]
            self.assertTrue(job.target_committed and job.ack.value['hit'])
            self.assertEqual(job.ack.value['plan']['skill_id'], leaf)
            self.assertEqual(x.a.state()['powers'][9][0], index * 10)
        self.assertEqual(before - x.b.state()['hp'][0], sum(job.ack.value['plan']['damage'] for job in jobs))

class DafaFrontalDriverTests(unittest.TestCase):
    def setUp(self):
        DafaTests.prepare(self)

    def public_npc(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        x = self.x
        actor = WujiAreaTests.spawn(self, ((10200, 3000),), hp=1000000)['1']
        x.flush(2)
        return actor

    def set_powers(self):
        x = self.x
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))

    def driver_jobs(self):
        return [job for job in self.x.service.transfers.jobs.values()
                if job.request.payload['source']['facts']['root'] == DRIVER]

    def test_npc_aimed_public_war_driver_knocks_up_original_front_players_and_npc(self):
        from unittest.mock import patch
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests

        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        rival = GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
        npc = self.public_npc()
        extra = (rival,)
        x.flush(4, extra=extra)
        self.set_powers()
        x.a.dispatch(request(DAFA, 1281, npc, actor=x.a.e.actor, direction=0.))
        x.advance(.81, extra=extra)
        x.flush(4, extra=extra)
        self.assertEqual(len(x.service.transfers.jobs), 2)
        self.assertEqual(x.a.state()['powers'][9], (70, 100))
        hp_before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, rival)}
        npc_before = x.a.state()['mobs']['mobs'][npc]['hp'][0]

        raw = request(DRIVER, 1282, npc, actor=x.a.e.actor, direction=0.)
        commit = rival.store._commit
        failed = []

        def fail_first_hit(draft):
            if not failed and draft.powers[0][0] < rival.store.state.powers[0][0]:
                failed.append(rival.store.state.powers[0][0])
                raise OSError('宣战道法驱影受方写盘失败')
            return commit(draft)

        with patch.object(rival.store, '_commit', side_effect=fail_first_hit):
            x.a.dispatch(raw)
            x.advance(.81, extra=extra)
            x.flush(5, extra=extra)
            self.assertEqual(failed, [hp_before[rival.e.actor]], x.a.events[-9:])
            self.assertEqual(rival.state()['hp'][0], hp_before[rival.e.actor])
            npc_after = x.a.state()['mobs']['mobs'][npc]['hp']
            self.assertLess(npc_after[0], npc_before)
            x.advance(.31, extra=extra)
            x.flush(5, extra=extra)

        jobs = self.driver_jobs()
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, rival.e.actor})
        self.assertEqual(len(jobs), 2)
        receivers = {owner.e.actor: owner for owner in (x.b, rival)}
        for job in jobs:
            owner = receivers[job.request.target.actor]
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            self.assertEqual(hp_before[owner.e.actor] - owner.state()['hp'][0], job.ack.value['plan']['damage'])
            self.assertTrue(owner.call(lambda: any(row['control'] == 'knockup'
                            for _, row in _lives(owner.e, owner.e.state, owner.e.scope, owner.e.clock()))))
        self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'], npc_after)
        self.assertEqual(x.a.state()['entry']['status']['career_controls'][str(npc)]['control'], 'knockup')
        self.assertEqual((x.a.state()['powers'][9], x.a.state()['powers'][10]), ((20, 100), (1, 3)))
        x.a.dispatch(raw)
        x.flush(3, extra=extra)
        self.assertEqual(self.driver_jobs(), jobs)
        self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'], npc_after)

    def test_unselected_public_npc_body_opens_driver_without_a_war(self):
        from native_career_motion_owner import _events

        x = self.x
        npc = self.public_npc()
        self.set_powers()
        x.a.dispatch(request(DAFA, 1281, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.81)
        x.flush(3)
        npc_before = x.a.state()['mobs']['mobs'][npc]['hp'][0]
        self.assertLess(npc_before, 1000000)
        self.assertEqual(x.a.state()['powers'][9], (70, 100))
        ally_before = x.b.state()['hp']
        a = x.a
        commands = []

        def prove_ground():
            facts = a.c.skill_facts
            a.terrain.bind(commands.append)
            a.sample()
            facts.next_at = 0
            facts.poll()
            job = facts.pending
            scope = job['scope']
            self.assertTrue(a.terrain.receive(dict(kind='npc_height_result', request_id=job['ticket'],
                scene=scope[2], actor=str(scope[0]), map_id=scope[1], points=[
                    dict(job['point'], ok=True, physical_z=3000, wire_z=1500, z_factor=2)])))
            facts.poll()
            self.assertTrue(facts.grounded(scope, job['sample']))

        a.call(prove_ground)
        start = len(x.sent[a.e.actor])
        raw = request(DRIVER, 1282, 0, actor=a.e.actor, direction=0.)
        a.dispatch(raw)
        query, = [item['payload'] for item in commands if item['type'] == 'npc_height_query'
                  and len(item['payload']['points']) == 4]
        self.assertEqual([(point['x'], point['y']) for point in query['points']],
                         [(a.x, a.y - step * 100) for step in range(4)])
        x.advance(.61)
        hp_after_shadow=a.state()['mobs']['mobs'][npc]['hp'][0]
        self.assertLess(hp_after_shadow,npc_before)
        self.assertTrue(a.call(lambda: a.terrain.receive(dict(kind='npc_height_result',
            request_id=query['request_id'], scene=query['scene'], actor=query['actor'], map_id=query['map_id'],
            points=[dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                    for point in query['points']]))))
        x.advance(.2)
        x.flush(4)
        retreat, = [packet for packet in x.sent[a.e.actor][start:]
                    if packet[4:8] == bytes.fromhex('0000015f') and int.from_bytes(packet[12:16], 'big') == 18102201]
        event, = [event for event in _events(retreat) if event[0] == 31]
        self.assertEqual((event[4], int.from_bytes(event[2:4], 'big')), (2, 15707))
        self.assertEqual(tuple(int.from_bytes(event[i:i+3], 'big') for i in (15, 18)), (a.x, a.y - 300))
        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts.get((DRIVER, 1282), {}).get('charged')),
                        x.a.events[-9:])
        self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'][0],hp_after_shadow)
        self.assertEqual(x.a.state()['entry']['status']['career_controls'][str(npc)]['control'], 'knockup')
        self.assertEqual((x.a.state()['powers'][9], x.a.state()['powers'][10]), ((20, 100), (1, 3)))
        self.assertFalse(self.driver_jobs())
        self.assertEqual(x.b.state()['hp'], ally_before)

    def test_unselected_league_body_opens_driver_and_scores_each_original_enemy(self):
        import family_league as league

        x = self.x
        rival, week, wall, instance, _, _ = x.prepare_league(third_is_opponent=True)
        wall[0] = week + league.FIRST_START
        x.flush(3, extra=(rival,))
        self.set_powers()
        x.a.dispatch(request(DAFA, 1281, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.81, extra=(rival,))
        x.flush(4, extra=(rival,))
        self.assertEqual(len(x.service.transfers.jobs), 2)
        self.assertEqual(x.a.state()['powers'][9], (70, 100))
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, rival)}
        score_before = {owner.e.actor: owner.call(
            lambda: owner.store.state.social['league_hits'][str(instance)]['sources'][f'{x.a.e.actor:016x}'][0])
            for owner in (x.b, rival)}
        x.a.dispatch(request(DRIVER, 1282, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.81, extra=(rival,))
        x.flush(6, extra=(rival,))
        jobs = self.driver_jobs()
        self.assertEqual({job.request.target.actor for job in jobs}, before.keys(), x.a.events[-10:])
        self.assertEqual(len(jobs), 2)
        receivers = {owner.e.actor: owner for owner in (x.b, rival)}
        for job in jobs:
            owner = receivers[job.request.target.actor]
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            damage = job.ack.value['plan']['damage']
            self.assertEqual(before[owner.e.actor] - owner.state()['hp'][0], damage)
            scored = owner.call(lambda: owner.store.state.social['league_hits'][str(instance)]['sources'][
                f'{x.a.e.actor:016x}'][0])
            self.assertEqual(scored - score_before[owner.e.actor], damage)
        self.assertEqual((x.a.state()['powers'][9], x.a.state()['powers'][10]), ((20, 100), (1, 3)))

