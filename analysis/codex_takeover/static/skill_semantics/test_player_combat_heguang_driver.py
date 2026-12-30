"""和光本体与驱影经过真实双 Coordinator 的切磋与临时 Store。"""
import copy
import concurrent.futures
import threading
import unittest
from unittest.mock import patch

from native_player_combat_control import _lives
from native_player_combat_skills import DRIVER, HEGUANG
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics import test_player_combat_weiming_driver as driver_fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
from static.world_mobs.test_world_mob_runtime import request


class HeguangDriverTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)

    def set_target_health(self,owner):
        def prepare_target():
            profile = copy.deepcopy(owner.c.profile)
            profile['fight'][0] = profile['powers'][0] = 1000000
            packets = owner.c.sync_shenbing_profile(profile)
            draft = copy.deepcopy(owner.store.state)
            draft.powers[0] = (800000, 1000000)
            owner.store._commit(draft)
            owner.effect.powers.update({0: draft.powers[0], 3: (10000, 10000)})
            return packets

        for packet in owner.call(prepare_target):
            owner.send(packet)

    def lower_target_health(self, owner):
        def install():
            draft = copy.deepcopy(owner.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            owner.store._commit(draft)
            owner.c.active[2]._restore()

        owner.call(install)

    def start(self, group=None, *, accuracy=100000, empowered=False, npc=None, battlefield=None):
        x = self.x
        if group is not None:
            select_knack(x, {18108100: 44902, 18108200: 44903, 18108300: 44904}[group], group)

        def prepare_source():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = accuracy
            packets = x.a.c.sync_shenbing_profile(profile)
            x.a.effect.powers.update({9: (70, 100), 10: (0, 3)})
            return packets

        for packet in x.a.call(prepare_source):
            x.a.send(packet)

        self.set_target_health(x.b)
        x.flush(2)
        if battlefield is not None:
            battlefield(x)
        else:
            x.duel()
        if empowered:
            x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
            x.a.dispatch(arm_request(1199, 0, x.a.e.actor))
            x.flush(2)
            x.advance(.2)  # 冲盈原公共调息。
        if npc is None:
            x.cast(1200)
        else:
            x.a.dispatch(request(HEGUANG, 1200, npc, actor=x.a.e.actor, direction=0.))
        # 普通破军先确认接触，再提交伤害和本体收益。
        x.flush(10 if group == 18108300 and not empowered else 3)
        if empowered:
            for _ in range(2):
                x.advance(.81)
                x.flush(3)
            self.assertEqual(len(x.service.transfers.jobs), 3)
            self.assertEqual(x.a.state()['powers'][10], (0, 3))
        if npc is None:
            parent = next(job for job in x.service.transfers.jobs.values() if not job.request.payload.get('pojun_probe'))
            self.assertTrue(parent.target_committed and parent.ack.accepted)
            self.assertEqual(parent.request.payload['source']['facts']['root'], HEGUANG)
        else:
            self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-12:])
            self.assertFalse(x.service.transfers.jobs)
        yin = x.a.state()['powers'][9][0]
        raw, _ = driver_fixture.PlayerWeimingDriverTests.driver(x, flow=1201, target=0)
        self.assertEqual(x.a.state()['powers'][9][0], yin - 50)
        return raw

    def jobs(self):
        return [job for job in driver_fixture.PlayerWeimingDriverTests.driver_jobs(self.x)
                if job.request.payload.get('pojun_probe') is not True]

    def next_hit(self, ordinal, *, extra=()):
        x = self.x
        for _ in range(10):
            x.advance(.2, extra=extra)
            x.flush(2, extra=extra)
            jobs = self.jobs()
            if len(jobs) >= ordinal and jobs[ordinal - 1].status == 'settled':
                job = jobs[ordinal - 1]
                self.assertTrue(job.ack.accepted, job.ack.error)
                self.assertTrue(job.target_committed)
                self.assertEqual(job.request.payload['driver']['parent'], HEGUANG)
                self.assertEqual(job.ack.value['plan']['skill_id'], HEGUANG)
                return job
        self.fail(([(j.status, j.ack and j.ack.error) for j in self.jobs()], x.a.events[-8:]))

    def knockdown(self):
        b = self.x.b
        return b.call(lambda: any(row['control'] == 'knockdown' for _, row in _lives(b.e, b.e.state, b.e.scope, b.e.clock())))

    def test_base_six_launches_first_knockdown_and_fifth_yang_once(self):
        raw = self.start()
        self.x.a.call(lambda: self.x.a.effect.powers.update({3: (40, 100)}))
        for ordinal in range(1, 7):
            job = self.next_hit(ordinal)
            self.assertTrue(job.ack.value['hit'])
            self.assertEqual(self.x.a.state()['powers'][3], (40 + 5 * ordinal, 100))
            if ordinal == 1:
                self.assertTrue(self.knockdown())
            self.assertEqual(self.x.a.state()['powers'][10], (int(ordinal >= 5), 3))
        before_hp = self.x.b.state()['hp']
        before_powers = self.x.a.state()['powers']
        self.x.a.dispatch(raw)
        self.x.advance(1)
        self.assertEqual(len(self.jobs()), 6)
        after_powers = self.x.a.state()['powers']
        self.assertEqual(self.x.b.state()['hp'], before_hp)
        self.assertEqual({i: after_powers[i] for i in (3, 9, 10)},
                         {i: before_powers[i] for i in (3, 9, 10)})

    def test_xiaoye_empowered_heguang_and_six_driver_slashes_score_effective_damage(self):
        x = self.x
        raw = self.start(18108200, empowered=True, battlefield=fixture.start_xiaoye)
        for ordinal in range(1, 7):
            job = self.next_hit(ordinal)
            self.assertTrue(job.ack.value['hit'])
        self.assertEqual(len(self.jobs()), 6)
        hp = x.b.state()['hp'][0]
        self.assertLess(hp, 800000)
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), 800000 - hp)
        x.a.dispatch(raw)
        x.advance(.4)
        self.assertEqual(x.b.state()['hp'][0], hp)

    def test_xiaoye_heguang_driver_draws_from_multiple_enemy_players(self):
        from actor_activity_state import DAY
        import family_xiaoye as xiaoye
        from native_role_store import save_roles

        x = self.x
        roles = [dict(x.b.role, actor_id=x.b.role['actor_id'] + i, name=name)
                 for i, name in enumerate(('决战另一对手', '决战同盟', '另一决战地图'), 1)]
        save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, *roles])
        extra = tuple(fixture.ConnectionOwner(x, role, 10200 + i * 100) for i, role in enumerate(roles))
        for owner in extra:
            self.addCleanup(owner.close)
            self.set_target_health(owner)
        opponent, ally, outsider = extra

        def enter(context):
            week, wall = fixture.prepare_xiaoye(context, (
                (x.a, 5, 0), (x.b, 6, 0), (opponent, 6, 1), (ally, 5, 1), (outsider, 6, 2)),
                moon_maps=(402001, 407001))
            for owner, offset in ((x.a, 0), (x.b, 100), (opponent, 180), (ally, 220)):
                fixture.load_xiaoye(context, owner, week, offset)
            fixture.load_xiaoye(context, outsider, week, 0, final_map=407002)
            outsider.x, outsider.y = x.b.x + 160, x.b.y
            outsider.call(outsider.sample)
            wall[0] = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
            context.flush(3, extra=extra)

        raw = self.start(battlefield=enter)
        jobs = [self.next_hit(ordinal, extra=extra) for ordinal in range(1, 5)]
        week = outsider.call(lambda: outsider.c.instances.context['created'])
        fixture.load_xiaoye(x, outsider, week, 700)
        x.flush(2, extra=extra)
        shown = x.peers.shown[x.a.c.team.lease.token]
        self.assertIn(outsider.e.actor, {lease.actor for lease, _ in shown.values()})
        jobs += [self.next_hit(ordinal, extra=extra) for ordinal in (5, 6)]
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, opponent.e.actor})
        losses = [800000 - owner.state()['hp'][0] for owner in (x.b, *extra)]
        self.assertGreater(losses[0], 0)
        self.assertGreater(losses[1], 0)
        self.assertEqual(losses[2:], [0, 0])
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), sum(losses))
        x.a.dispatch(raw)
        x.advance(.4, extra=extra)
        self.assertEqual(len(self.jobs()), 6)
        self.assertEqual([800000 - owner.state()['hp'][0] for owner in (x.b, *extra)], losses)

    def test_public_war_each_shadow_slash_selects_one_enemy_and_excludes_ally(self):
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests

        x = self.x

        extra = ()
        def enter(context):
            nonlocal extra
            self.wall, guilds = context.declare_public_war()
            self.roles = [x.a.role, x.b.role]
            rival = GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
            ally = GuixuanPublicWarTests.member(self, x.b.e.actor + 2, x.a, guilds[0], 120)
            for owner in (rival, ally):
                self.set_target_health(owner)
            context.flush(4, extra=(rival, ally))
            extra = rival, ally

        raw = self.start(battlefield=enter)
        rival, ally = extra
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, rival, ally)}
        jobs = [self.next_hit(ordinal, extra=extra) for ordinal in range(1, 7)]
        self.assertEqual(len(self.jobs()), 6)
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, rival.e.actor})
        self.assertTrue(all(job.ack.value['hit'] for job in jobs))
        for owner in (x.b, rival, ally):
            received = sum(job.ack.value['plan']['damage'] for job in jobs if job.request.target.actor == owner.e.actor)
            self.assertEqual(before[owner.e.actor] - owner.state()['hp'][0], received)
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        after = tuple(owner.state()['hp'] for owner in (x.b, rival, ally))
        x.a.dispatch(raw)
        x.advance(.4, extra=extra)
        self.assertEqual(len(self.jobs()), 6)
        self.assertEqual(tuple(owner.state()['hp'] for owner in (x.b, rival, ally)), after)
        self.assertEqual(x.a.state()['powers'][10], (1, 3))

    def test_public_npc_death_ends_shadow_when_no_hostile_target_remains(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        x = self.x
        targets = WujiAreaTests.spawn(self, ((10300, 3000), (10701, 3000)), hp=1000000)
        npc, outside = targets['1'], targets['2']
        raw = self.start(npc=npc, battlefield=lambda _: None)

        def lower_anchor_health():
            world = x.a.c.world_mobs
            node = world.state['mobs'][npc]
            node['hp'] = (1, node['hp'][1])
            world.entries[node['point_id']]['hp'] = node['hp']

        x.a.call(lower_anchor_health)
        before = x.b.state()['hp']
        yin = x.a.state()['powers'][9]
        x.advance(7)
        mobs = x.a.state()['mobs']['mobs']
        lethal, = [event for name, event in x.a.events if name == 'world_mob_hit'
                    and event['actor'] == npc and event['spell'] == DRIVER and event['killed']]
        self.assertEqual(lethal['hp'][0], 0)
        self.assertEqual(mobs[outside]['hp'][0], 1000000)
        self.assertEqual(x.b.state()['hp'], before)
        launches = [event['targets'] for name, event in x.a.events
                    if name == 'career_driver_parent_phase_committed' and event['flow'] == 1201]
        self.assertEqual(launches, [[npc]])
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        x.a.dispatch(raw)
        x.advance(.5)
        self.assertEqual(x.a.state()['powers'][9], yin)
        self.assertEqual(x.a.state()['powers'][10], (0, 3))

    def test_public_war_lethal_shadow_stops_without_a_second_enemy(self):
        x = self.x
        raw = self.start(battlefield=lambda context: context.declare_public_war())

        self.lower_target_health(x.b)
        x.flush(3)
        job = self.next_hit(1)
        self.assertEqual(job.ack.value['plan']['damage'], 1)
        self.assertEqual(x.b.state()['hp'][0], 0)
        yin = x.a.state()['powers'][9]
        x.advance(7)
        launches = [event['targets'] for name, event in x.a.events
                    if name == 'career_driver_parent_phase_committed' and event['flow'] == 1201]
        self.assertEqual(launches, [[x.b.e.actor]])
        self.assertEqual(len(self.jobs()), 1)
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        x.a.dispatch(raw)
        x.advance(.5)
        self.assertEqual(len(self.jobs()), 1)
        self.assertEqual(x.a.state()['powers'][9], yin)

    def test_public_war_lethal_shadow_continues_against_an_enemy_in_the_original_circle(self):
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests

        x = self.x
        rival = None

        def enter(context):
            nonlocal rival
            self.wall, guilds = context.declare_public_war()
            self.roles = [x.a.role, x.b.role]
            offset = x.b.x - x.a.x + 401
            rival = GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], offset)
            self.set_target_health(rival)
            context.flush(3, extra=(rival,))

        self.start(battlefield=enter)
        extra = (rival,)
        self.lower_target_health(x.b)
        x.flush(3, extra=extra)
        first = self.submit_first()
        self.assertEqual(first.request.target.actor, x.b.e.actor)
        self.assertEqual(rival.x - x.b.x, 401)
        x.b.x += 1
        x.b.call(x.b.sample)
        x.flush(3, extra=extra)
        self.assertTrue(first.target_committed and first.ack.accepted, first.ack)
        self.assertEqual(first.ack.value['target_facts']['target_position'][0], x.b.x)
        self.assertEqual(first.ack.value['plan']['damage'], 1)
        self.assertEqual(x.b.state()['hp'][0], 0)
        self.assertEqual(rival.x - x.b.x, 400)
        before = rival.state()['hp'][0]
        rest = [self.next_hit(ordinal, extra=extra) for ordinal in range(2, 7)]
        self.assertTrue(all(job.request.target.actor == rival.e.actor for job in rest))
        self.assertEqual(before - rival.state()['hp'][0], sum(job.ack.value['plan']['damage'] for job in rest))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))

    def test_wuqu_nine_player_hits_keep_first_knockdown_and_single_yang(self):
        self.start(18108100)
        first=self.next_hit(1)
        self.assertTrue(first.ack.value['hit'])
        self.assertTrue(self.knockdown())
        for ordinal in range(2,10):
            self.next_hit(ordinal)
            self.assertEqual(self.x.a.state()['powers'][10],(int(ordinal>=5),3))
        self.assertFalse(self.knockdown())
        self.x.advance(1)
        self.assertEqual(len(self.jobs()),9)

    def test_qisha_six_player_hits_keep_base_hp_and_dingli_formulas(self):
        self.start(18108200)
        before=self.x.b.state()['powers'][3][0]
        plans=[]
        for n in range(1,7):
            job=self.next_hit(n)
            modifier=job.request.payload['source']['career']
            self.assertEqual((modifier['hp_damage_factor'],modifier['dingli_factor']),(1.,1.))
            plans.append(job.ack.value['plan'])
        self.assertTrue(all('local_post_primary_dingli' not in plan for plan in plans))
        self.assertEqual(before-self.x.b.state()['powers'][3][0],sum(plan['dingli_damage'] for plan in plans))

    def test_liyuan_on_sixth_qisha_slash_protects_player_hp_and_dingli(self):
        x = self.x
        x.a.x = x.b.x - 600
        x.advance(.1)
        self.start(18108200)
        first = [self.next_hit(n).ack.value['plan'] for n in range(1, 6)]
        self.assertGreater(sum(plan['dingli_damage'] for plan in first), 0)
        x.b.dispatch(request(18106001, 1202, 0, actor=x.b.e.actor, direction=0.))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        hp, dingli = x.b.state()['hp'], x.b.state()['powers'][3]
        sixth = self.next_hit(6)
        self.assertTrue(sixth.ack.value['hit'])
        plan = sixth.ack.value['plan']
        self.assertTrue(plan['liyuan_prevent_dingli_damage'])
        self.assertEqual((plan['damage'], plan['dingli_damage']), (0, 0))
        self.assertNotIn('local_post_primary_dingli',plan)
        self.assertEqual((x.b.state()['hp'], x.b.state()['powers'][3]), (hp, dingli))

    def test_pojun_ordinary_launches_one_synchronized_wave(self):
        self.start(18108300)
        self.next_hit(1)
        self.x.advance(1)
        self.assertEqual(len(self.jobs()), 1)
        self.assertEqual(self.x.a.state()['powers'][10], (0, 3))

    def test_pojun_empowered_single_player_nine_launches_do_not_award_yang(self):
        self.start(18108300, empowered=True)
        for ordinal in range(1, 10):
            self.next_hit(ordinal)
            self.assertEqual(self.x.a.state()['powers'][10], (0, 3))
        self.x.advance(1)
        self.assertEqual(len(self.jobs()), 9)

    def test_wuqu_first_miss_leaves_no_late_knockdown_and_awards_yang_at_five(self):
        self.start(18108100, accuracy=0)
        self.x.a.call(lambda: self.x.a.c.world_mobs.rng.seed(23))
        self.x.a.call(lambda: self.x.a.effect.powers.update({3: (40, 100)}))
        jobs = [self.next_hit(n) for n in range(1, 10)]
        self.assertFalse(jobs[0].ack.value['hit'])
        hits = sum(job.ack.value['hit'] for job in jobs)
        self.assertEqual(self.x.a.state()['powers'][3], (min(100,40 + 5 * hits), 100))
        self.assertFalse(self.knockdown())
        self.assertEqual(self.x.a.state()['powers'][10], (1, 3))

    def test_wuqu_draws_each_slash_once_from_nearby_npc_and_duel_peer(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        x = self.x
        npc = WujiAreaTests.spawn(self, ((10300, 3000),), hp=1000000)['1']
        self.set_target_health(x.b)
        x.b.x = 10600
        x.b.call(x.b.sample)
        x.b.pump()
        x.flush(2)
        before_player = x.b.state()['hp']
        self.start(18108100, npc=npc)
        self.assertEqual(x.b.state()['hp'], before_player)
        x.a.call(lambda: x.a.c.world_mobs.rng.seed(0))
        before_npc = x.a.state()['mobs']['mobs'][npc]['hp'][0]
        before_player = x.b.state()['hp'][0]
        for _ in range(50):
            x.advance(.2)
            launches = [event for name,event in x.a.events if name == 'career_driver_parent_phase_committed'
                        and event['flow'] == 1201]
            self.assertEqual(x.a.state()['powers'][10],(int(len(launches)>=5),3))
            if len(launches)==9:break
        self.assertEqual([event['ordinal'] for event in launches],list(range(1,10)),x.a.events[-12:])
        self.assertTrue(all(len(event['targets']) == 1 for event in launches))
        self.assertEqual({event['targets'][0] for event in launches},{npc,x.b.e.actor})
        self.assertLess(x.a.state()['mobs']['mobs'][npc]['hp'][0],before_npc)
        self.assertLess(x.b.state()['hp'][0],before_player)
        self.assertEqual(x.a.state()['powers'][10],(1,3))
        self.assertFalse(self.knockdown())

    def test_duel_peer_leaving_400_cm_before_receiver_quote_does_not_reassign_slash(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        x = self.x
        npc = WujiAreaTests.spawn(self, ((10300, 3000),), hp=1000000)['1']
        self.start(18108100, npc=npc)
        x.a.call(lambda: x.a.c.world_mobs.rng.seed(0))
        job = self.submit_first()
        before_npc = x.a.state()['mobs']['mobs'][npc]['hp']
        before_player = x.b.state()['hp']
        x.b.x = 10701
        x.b.call(x.b.sample)
        x.b.pump()
        x.flush(3)
        self.assertEqual(job.status,'settled')
        self.assertFalse(job.target_committed)
        self.assertIn('离开选定目标周围',job.ack.error)
        self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'],before_npc)
        self.assertEqual(x.b.state()['hp'],before_player)
        for _ in range(50):
            x.advance(.2)
            launches = [event for name,event in x.a.events if name == 'career_driver_parent_phase_committed'
                        and event['flow'] == 1201]
            if len(launches)==9:break
        self.assertEqual([event['targets'] for event in launches],[[]]+[[npc]]*8)
        self.assertEqual(len(self.jobs()),1)
        self.assertEqual(x.a.state()['powers'][10],(1,3))

    def test_player_anchor_draws_nearby_npc_and_excludes_npc_at_401_cm(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        x = self.x
        targets = WujiAreaTests.spawn(self, ((10500, 3000), (10501, 3000)), hp=1000000)
        self.start(18108200)
        x.a.call(lambda: x.a.c.world_mobs.rng.seed(1))
        from native_shenbing_hit import quote_player
        import native_shenbing_hit as damage
        def capture(*args,**kwargs):
            if kwargs['root']==DRIVER:
                self.assertEqual(kwargs['career_modifiers'].hp_damage_factor,2.)
            return quote_player(*args,**kwargs)
        with patch.object(damage,'quote_player',side_effect=capture):
            for _ in range(36):
                x.advance(.2)
                launches = [event for name,event in x.a.events if name == 'career_driver_parent_phase_committed'
                            and event['flow'] == 1201]
                if len(launches)==6:break
        self.assertEqual([event['ordinal'] for event in launches],list(range(1,7)),x.a.events[-12:])
        self.assertTrue(all(len(event['targets']) == 1 for event in launches))
        self.assertEqual({event['targets'][0] for event in launches},{targets['1'],x.b.e.actor})
        mobs=x.a.state()['mobs']['mobs']
        self.assertLess(mobs[targets['1']]['hp'][0],1000000)
        self.assertEqual(mobs[targets['2']]['hp'][0],1000000)
        self.assertTrue(all(job.request.payload['source']['career']['hp_damage_factor']==1. for job in self.jobs()))

    def test_player_anchor_requotes_late_pose_as_the_anchor(self):
        self.start()
        x = self.x
        job = self.submit_first()
        before = x.b.state()['hp'][0]
        x.b.x += 401
        x.b.call(x.b.sample)
        x.flush(3)
        self.assertTrue(job.target_committed,job.ack)
        self.assertEqual(job.ack.value['target_facts']['target_position'][0],x.b.x)
        self.assertLess(x.b.state()['hp'][0],before)

    def test_empowered_parent_third_wave_ack_unlocks_normal_shadow_coefficients(self):
        from native_dungeon_damage import _raw_node
        self.start(empowered=True)
        job = self.next_hit(1)
        source=job.request.payload['source']['caster']['skill_catalog']['nodes'][str(HEGUANG)]
        ordinary=self.x.a.call(lambda:_raw_node(self.x.a.e.stage_row(HEGUANG,HEGUANG)))
        self.assertEqual(source['fields'],ordinary['fields'])
        self.assertEqual(source['selection'],ordinary['selection'])
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1.)
        self.assertEqual(job.ack.value['source_modifiers']['dingli_factor'], 1.)
        self.assertTrue(self.knockdown())

    def submit_first(self):
        x = self.x
        x.advance(1.)
        x.now += .21
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        x.a.pump()
        job, = self.jobs()
        self.assertEqual(job.status, 'pending')
        return job

    def test_failed_receiver_store_has_no_knockdown_until_commit(self):
        self.start()
        x = self.x
        x.a.call(lambda: x.a.effect.powers.update({3: (98, 100)}))
        job = self.submit_first()
        before = x.b.state()['file']
        with patch.object(x.b.store, '_commit', side_effect=OSError('和光驱影临时 Store 失败')):
            x.b.pump()
        self.assertFalse(job.target_committed)
        self.assertFalse(self.knockdown())
        self.assertEqual(x.b.state()['file'], before)
        self.assertEqual(x.a.state()['powers'][3], (98, 100))
        x.advance(.26)
        self.next_hit(1)
        self.assertTrue(self.knockdown())
        self.assertEqual(x.a.state()['powers'][3], (100, 100))

    def test_slow_receiver_store_keeps_first_hit_when_source_view_expires(self):
        self.start()
        x = self.x
        job = self.submit_first()
        entered = threading.Event()
        release = threading.Event()
        commit = x.b.store._commit

        def slow(draft):
            entered.set()
            if not release.wait(30):
                raise AssertionError('和光驱影测试释放 Store 超时')
            return commit(draft)

        with patch.object(x.b.store, '_commit', side_effect=slow), concurrent.futures.ThreadPoolExecutor(1) as pool:
            receiver = pool.submit(x.b.pump)
            try:
                self.assertTrue(entered.wait(15))
                x.now += 1.2
                x.a.pump()
                self.assertNotIn(x.a.c.player_combat.lease.token, x.peers.views)
                self.assertEqual(job.status, 'target_committing')
            finally:
                release.set()
            receiver.result(timeout=30)
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        x.flush(3)
        self.assertTrue(job.target_committed)
        self.assertEqual(job.status, 'settled')
        self.assertTrue(self.knockdown())
