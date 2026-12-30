"""真实切磋来袭与上善若水、追打的原动作入口。"""
import copy
import math
import random
import struct
import unittest
from unittest.mock import patch

import family_xiaoye as xiaoye
from actor_activity_state import DAY
from native_player_combat_skills import DAFA, HEGUANG, SHANGSHAN, SHANGSHAN_COUNTER
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics import test_player_combat_weiming as weiming_fixture
from static.world_mobs.test_world_mob_runtime import request


def answer_pursuit_ground(test, owner, *, endpoint=None):
    def answer():
        bridge = owner.e._career_motion_bridge
        test.assertEqual(len(bridge.service.jobs), 1, bridge.failures)
        job, = bridge.service.jobs.values()
        if endpoint is not None:
            test.assertEqual((job.points[-1]['x'], job.points[-1]['y']), endpoint)
        test.assertTrue(owner.terrain.receive(dict(kind='npc_height_result', request_id=job.ticket,
            scene=job.authority.scope[2], actor=str(job.authority.scope[0]), map_id=job.authority.scope[1],
            points=[dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for point in job.points])))
    owner.call(answer)


class ShangshanTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)
        x = self.x

        def accurate():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            return x.a.c.sync_shenbing_profile(profile)

        for packet in x.a.call(accurate):
            x.a.send(packet)
        x.flush(2)
        x.duel()

    def ranged(self, distance=100):
        x = self.x
        x.b.call(lambda: setattr(x.b, 'x', 10000 + distance))
        x.advance(.01)
        x.b.call(lambda: x.b.effect.powers.update({3: (0, 10000)}))
        x.b.dispatch(request(SHANGSHAN, 1250, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        self.assertIn('shangshan_guard', x.b.state()['entry']['career_semantics']['0']['statuses'])
        x.cast(1251)
        x.flush(3)
        self.assertEqual(len(x.service.transfers.jobs), 1, x.a.events[-10:])
        job, = x.service.transfers.jobs.values()
        self.assertTrue(job.ack.accepted, job.ack.error)
        self.assertTrue(job.target_committed)
        self.assertEqual(job.ack.value['plan']['skill_id'], HEGUANG)
        self.assertTrue(job.ack.value['hit'])
        x.advance(.5)
        return job

    def test_original_guard_blocks_guixuan_and_daofa_before_payment(self):
        from native_player_combat_skills import GUIXUAN
        from skill_support import build_cast_failure

        x = self.x
        b = x.b
        b.dispatch(request(SHANGSHAN, 1250, 0, actor=b.e.actor, direction=0.))
        x.flush(2)
        before = b.state()
        disk = b.store.path.read_bytes()
        for spell, flow, target in ((GUIXUAN, 1251, 0), (DAFA, 1252, x.a.e.actor)):
            with self.subTest(spell=spell):
                raw = request(spell, flow, target, actor=b.e.actor, direction=math.pi)
                self.assertIn(build_cast_failure(spell, flow), b.dispatch(raw))
                self.assertEqual(b.state(), before)
                self.assertEqual(b.store.path.read_bytes(), disk)

        x.cast(1253)
        x.flush(3)
        incoming, = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted, incoming.ack.error)
        self.assertEqual(incoming.ack.value['plan']['damage'], 0)
        self.assertIn('shangshan_pursuit', b.state()['entry']['career_semantics']['0']['statuses'])

        x.advance(.81)
        retry = request(GUIXUAN, 1251, 0, actor=b.e.actor, direction=math.pi)
        self.assertNotIn(build_cast_failure(GUIXUAN, 1251), b.dispatch(retry))
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']))

    def test_paid_roll_preserves_ruoshui_and_the_original_pursuit_source(self):
        from skill_support import build_cast_failure

        x = self.x
        b = x.b
        b.call(lambda: b.effect.powers.update({4: (100, 100)}))
        b.dispatch(request(SHANGSHAN, 1250, 0, actor=b.e.actor, direction=0.))
        x.flush(2)
        before = b.state()
        guard = before['entry']['career_semantics']['0']['statuses']['shangshan_guard']
        roll = request(1107002, 1251, 0, actor=b.e.actor, direction=0.)
        with patch.object(b.store, '_commit', side_effect=OSError('上善期间翻滚付款失败')):
            b.dispatch(roll)
        self.assertEqual(b.state(), before)

        b.dispatch(roll)
        self.assertTrue(b.call(lambda: b.c.world_mobs.casts[(1107002, 1251)]['charged']))
        self.assertLess(b.state()['powers'][1][0], before['powers'][1][0])
        x.cast(1252)
        x.flush(4)
        incoming, = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted and incoming.ack.value['hit'], incoming.ack.error)
        plan = incoming.ack.value['plan']
        self.assertLess(plan['quoted_at'], guard['until'])
        self.assertGreater(plan['incoming_damage'], 0)
        self.assertEqual(plan['damage'], 0)
        statuses = b.state()['entry']['career_semantics']['0']['statuses']
        self.assertEqual(statuses['shangshan_guard']['cast_key'], guard['cast_key'])
        self.assertEqual(statuses['shangshan_guard']['until'], guard['until'])
        pursuit = statuses['shangshan_pursuit']
        self.assertEqual((pursuit['target'], pursuit['original_incoming_event']), (x.a.e.actor, incoming.request.token))
        blocked = request(DAFA, 1253, x.a.e.actor, actor=b.e.actor, direction=math.pi)
        self.assertIn(build_cast_failure(DAFA, 1253), b.dispatch(blocked))

        x.advance(.5)
        followup = request(18110201, 1254, 0, actor=b.e.actor, direction=math.pi)
        self.assertNotIn(build_cast_failure(18110201, 1254), b.dispatch(followup))
        self.assertEqual(b.call(lambda: b.e.last_result['flow']), 1254)
        self.assertNotIn('shangshan_pursuit', b.state()['entry']['career_semantics']['0']['statuses'])
        self.assertEqual(b.state()['powers'][3][0], b.state()['powers'][3][1])

    def test_near_hit_after_paid_roll_counters_using_original_guard_flow(self):
        x = self.x
        b = x.b
        b.call(lambda: b.effect.powers.update({4: (100, 100)}))
        b.dispatch(request(SHANGSHAN, 1250, 0, actor=b.e.actor, direction=0.))
        x.flush(2)
        b.dispatch(request(1107002, 1251, 0, actor=b.e.actor, direction=0.))
        self.assertTrue(b.call(lambda: b.c.world_mobs.casts[(1107002, 1251)]['charged']))
        raw = request(DAFA, 1252, b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(7)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted, incoming.ack.error)
        self.assertEqual(incoming.ack.value['plan']['damage'], 0)
        self.assertTrue(counter.ack.accepted and counter.target_committed, counter.ack.error)
        self.assertEqual(counter.ack.value['plan']['resolved_spell'], 18110501)
        self.assertEqual(counter.request.payload['source']['career']['flow'], 1250)
        self.assertGreater(counter.ack.value['plan']['damage'], 0)
        after = x.a.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.state()['hp'], after)
        self.assertEqual(len(x.service.transfers.jobs), 2)

    def test_roll_after_guard_expiry_keeps_existing_pursuit_deadline(self):
        from skill_support import build_cast_failure

        x = self.x
        b = x.b
        self.ranged()
        x.advance(.85)
        pursuit = b.state()['entry']['career_semantics']['0']['statuses']['shangshan_pursuit']
        b.call(lambda: b.effect.powers.update({4: (100, 100)}))
        b.dispatch(request(1107002, 1252, 0, actor=b.e.actor, direction=0.))
        statuses = b.state()['entry']['career_semantics']['0']['statuses']
        after = statuses['shangshan_pursuit']
        self.assertEqual((after['until'], after['original_incoming_event']),
                         (pursuit['until'], pursuit['original_incoming_event']))
        followup = request(18110201, 1253, 0, actor=b.e.actor, direction=math.pi)
        self.assertNotIn(build_cast_failure(18110201, 1253), b.dispatch(followup))
        self.assertEqual(b.call(lambda: b.e.last_result['flow']), 1253)
        self.assertNotIn('shangshan_pursuit', b.state()['entry']['career_semantics']['0']['statuses'])

    def test_completed_roll_still_blocks_only_single_target_counter(self):
        x = self.x
        b = x.b
        b.call(lambda: b.effect.powers.update({4: (100, 100)}))
        b.dispatch(request(SHANGSHAN, 1250, 0, actor=b.e.actor, direction=0.))
        x.flush(2)
        b.dispatch(request(1107002, 1251, 0, actor=b.e.actor, direction=0.))
        x.flush(2)

        def answer():
            job, = b.c.world_mobs._entry_motion_jobs.values()
            return b.terrain.receive(dict(kind='npc_height_result', request_id=job['ticket'],
                scene=job['scope'][2], actor=str(job['scope'][0]), map_id=job['scope'][1],
                points=[dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in job['points']]))

        self.assertTrue(b.call(answer))
        x.flush(3)
        self.assertIn('1059', b.state()['entry']['buffs'][str(b.e.actor)])
        hp = x.a.state()['hp'], b.state()['hp']
        x.a.dispatch(request(DAFA, 1252, b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(7)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted and counter.ack.accepted, (incoming.ack.error, counter.ack.error))
        self.assertEqual(counter.ack.value['blocked_counter_child'], 1059)
        self.assertEqual((x.a.state()['hp'], b.state()['hp']), hp)
        self.assertIn('180104', b.state()['entry']['buffs'][str(b.e.actor)])
        self.assertIn('shangshan_pursuit', b.state()['entry']['career_semantics']['0']['statuses'])

    def test_ranged_hit_reaches_actual_guard_and_opens_pursuit(self):
        x = self.x
        job = self.ranged()
        plan = job.ack.value['plan']
        self.assertGreater(plan['incoming_damage'], 0)
        self.assertLess(plan['damage'], plan['incoming_damage'])
        state = x.b.state()
        self.assertGreater(state['powers'][3][0], 0)
        pursuit = state['entry']['career_semantics']['0']['statuses']['shangshan_pursuit']
        self.assertEqual(pursuit['target'], x.a.e.actor)
        self.assertEqual(pursuit['original_incoming_event'], job.request.token)
        buffs = state['entry']['buffs'][str(x.b.e.actor)]
        self.assertEqual(buffs['180021']['original_lifetime_literal'], 5000)

    def test_league_archer_at_melee_distance_opens_pursuit_without_retaliation(self):
        import family_league as league
        from family_league_archers import AIM, BASIC, IMPACT

        x = self.x
        ally, week, wall, _, _, actor = x.prepare_league_guard()
        wall[0] = week + league.FIRST_START
        x.flush(2, extra=(ally,))
        arrow = x.a.call(lambda: x.a.c.world_mobs.league_archers.pending)
        self.assertEqual(arrow.actor, actor)
        x.now = arrow.due - .5
        x.a.call(x.a.sample)
        x.a.call(lambda: x.a.effect.powers.update({3: (1, 110)}))
        x.a.dispatch(request(SHANGSHAN, 1380, 0, actor=x.a.e.actor, direction=0.))
        x.flush(2, extra=(ally,))
        before = x.a.state()
        self.assertIn('shangshan_guard', before['entry']['career_semantics']['0']['statuses'])
        self.assertEqual(before['powers'][3], (1, 110))
        x.now = arrow.due
        x.a.call(x.a.sample)
        x.a.pump()

        hit, = [data for name, data in x.a.events if name == 'family_league_counterattack' and data['spell'] == IMPACT]
        self.assertEqual(hit['npc'], actor)
        self.assertEqual(hit['damage'], 0)
        after = x.a.state()
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after['powers'][3], (55, 110))
        statuses = after['entry']['career_semantics']['0']['statuses']
        self.assertEqual(statuses['shangshan_pursuit']['target'], actor)
        self.assertEqual(after['mobs']['mobs'][actor]['hp'], before['mobs']['mobs'][actor]['hp'])
        self.assertFalse(statuses['shangshan_guard']['triggered'])

        raw = request(18110201, 1381, actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertTrue(result['accepted'], result)
        self.assertEqual(result['flow'], 1381)
        state = x.a.state()
        self.assertEqual(state['powers'][3], (110, 110))
        self.assertNotIn('shangshan_pursuit', state['entry']['career_semantics']['0']['statuses'])
        save = x.a.store._commit
        xp = x.a.call(lambda: x.a.c.active[1].power4)
        xp_time = [x.now]

        def start_xp_clock():
            xp.clock = lambda: xp_time[0]
            xp.reset()
            xp.poll()

        def step_xp_clock():
            xp_time[0] += 1.
            for packet in x.a.call(xp.poll):
                x.a.send(packet)

        x.a.call(start_xp_clock)
        step_xp_clock()
        before_arrow = x.a.state()['powers'][4]
        self.assertGreater(before_arrow[0], state['powers'][4][0])

        def fail_arrow(draft):
            if draft.powers[0][0] < state['hp'][0]:
                raise OSError('联赛普通箭未能写盘')
            return save(draft)

        with patch.object(x.a.store, '_commit', side_effect=fail_arrow):
            x.a.pump()
        self.assertTrue(any(name == 'family_league_counter_save_failed' for name, _ in x.a.events))
        self.assertEqual(x.a.state()['hp'], state['hp'])
        bridge = x.a.e._career_motion_bridge
        self.assertEqual(x.a.call(lambda: len(bridge.service.jobs)), 1)
        self.assertFalse(x.a.call(lambda: bridge.service.incoming_starts or bridge.service.incoming_changes))
        x.flush(2, extra=(ally,))
        basic, = [data for name, data in x.a.events if name == 'family_league_counterattack' and data['spell'] == BASIC]
        hurt = x.a.state()
        self.assertGreater(basic['damage'], 0)
        self.assertEqual(hurt['hp'][0], state['hp'][0] - basic['damage'])
        self.assertEqual(hurt['mobs']['mobs'][actor]['hp'], after['mobs']['mobs'][actor]['hp'])

        committed, = x.a.call(lambda: tuple(bridge.service.incoming_changes))
        self.assertEqual(committed.after_store.powers[0], hurt['hp'])
        self.assertEqual(committed.after_powers[3], hurt['powers'][3])
        self.assertEqual(committed.start.before_powers[4], before_arrow)
        step_xp_clock()
        hurt = x.a.state()
        self.assertGreater(hurt['powers'][4][0], committed.after_powers[4][0])
        answer_pursuit_ground(self, x.a)
        with patch.object(x.a.store, '_commit', side_effect=OSError('联赛上善追打未能写盘')):
            x.a.pump()
        self.assertEqual(x.a.state(), hurt)
        self.assertTrue(x.a.call(lambda: bool(x.a.e._career_phase_retries)))
        x.advance(.26, extra=(ally,))
        x.flush(4, extra=(ally,))
        settled = x.a.state()
        self.assertLess(settled['mobs']['mobs'][actor]['hp'][0], after['mobs']['mobs'][actor]['hp'][0],
                        [(event, data.get('reason')) for event, data in x.a.events[-20:]])
        self.assertEqual(settled['hp'], hurt['hp'])
        self.assertEqual(settled['powers'][3], hurt['powers'][3])
        self.assertEqual(settled['powers'][4], hurt['powers'][4])
        buff = settled['entry']['buffs'][str(actor)]['1005']
        self.assertAlmostEqual(buff['until'], x.now + 1.6, places=6)
        self.assertTrue(x.a.call(lambda: x.a.e.controlled(actor)))
        self.assertEqual(x.a.dispatch(raw), [])
        self.assertEqual(x.a.state(), settled)

        def ready_archer():
            ai = x.a.c.world_mobs.league_archers
            ai.ready[actor] = ai.special_ready[actor] = x.now
        x.a.call(ready_archer)
        blocked = x.a.pump()
        self.assertFalse(any(p[8:12] == struct.pack('>I', 0x15f) and
                             struct.unpack_from('>I',p,12)[0] in (AIM,BASIC,IMPACT) for p in blocked))
        self.assertIsNone(x.a.call(lambda: x.a.c.world_mobs.league_archers.pending))
        self.assertEqual(x.a.state()['hp'], settled['hp'])
        x.advance(buff['until']-x.now+.01, extra=(ally,))
        windup = x.a.call(lambda: x.a.c.world_mobs.league_archers.pending)
        self.assertIsNotNone(windup)
        self.assertEqual(windup.actor, actor)

    def test_ruoshui_restores_dingli_after_actual_ranged_break_from_full(self):
        from native_career_self_conditions import KEY
        x = self.x
        x.b.call(lambda: x.b.effect.powers.update({3: (110, 110)}))
        x.b.dispatch(request(SHANGSHAN, 1250, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.cast(1251)
        x.flush(3)
        job, = x.service.transfers.jobs.values()
        self.assertTrue(job.ack.accepted, job.ack.error)
        self.assertTrue(job.ack.value['hit'])
        plan = job.ack.value['plan']
        self.assertEqual(plan['damage'], 0)
        self.assertEqual(plan['hits'][0]['dingli_damage'], 110)
        state = x.b.state()
        self.assertEqual(state['powers'][3], (55, 110))
        self.assertNotIn(KEY, state['entry']['status'])

    def test_near_hit_is_absorbed_and_counter_commits_once_on_attacker(self):
        from skill_support import build_cast_failure

        x = self.x
        x.b.dispatch(request(SHANGSHAN, 1260, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        before_a, before_b = x.a.state(), x.b.state()
        raw = request(DAFA, 1261, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(7)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted, incoming.ack.error)
        self.assertEqual(incoming.ack.value['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'], before_b['hp'])
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertTrue(counter.target_committed)
        self.assertEqual(counter.request.source.actor, x.b.e.actor)
        self.assertEqual(counter.request.target.actor, x.a.e.actor)
        hit = counter.ack.value['plan']['hits'][0]
        self.assertEqual(hit['skill_id'], 18110501)
        self.assertEqual(hit['original_fields'], dict(m_eLifeDamageType=8, m_nLifeDamageValue=10,
            m_fLifeDamageFactor=0.10000000149011612, m_fLifeDamageParam=0.125, m_fGongLiDamageFactor=0.0))
        after = x.a.state()
        self.assertLess(after['hp'][0], before_a['hp'][0])
        from native_buff_protocol import build_buff_add
        layers = after['entry']['status']['player_control_layers']
        control = layers['shangshan_pursuit']
        down = layers['shangshan_counter_down']
        buffs = after['entry']['buffs'][str(x.a.e.actor)]
        self.assertEqual((control['buff_id'], down['buff_id']), (1005, 1001))
        self.assertAlmostEqual(down['until'] - control['until'], .85)
        self.assertNotEqual(control['buff_serial'], down['buff_serial'])
        self.assertEqual(layers['shangshan_brace_related']['buff_id'], 1049)
        self.assertEqual(layers['shangshan_brace_grapple']['buff_id'], 1006)
        self.assertAlmostEqual(layers['shangshan_brace_grapple']['until'] - down['until'], .5)
        for buff, duration in ((buffs['1049'], 1500), (buffs['1006'], 2000), (buffs['1005'], 650), (buffs['1001'], 1500)):
            self.assertIn(build_buff_add(x.a.e.actor, buff['id'], x.b.e.actor, buff['serial'], duration,
                                         statuses=((12, 1),)), x.sent[x.a.e.actor])
        self.assertEqual(control['source'], SHANGSHAN)
        self.assertEqual(control['source_event'], counter.request.token)
        from native_dungeon_packets import _cast_layout
        frames = [[p for p in x.sent[owner.e.actor] if p[8:16] == struct.pack('>II', 0x15f, 18110501)]
                  for owner in (x.a, x.b)]
        self.assertEqual(len(frames[0]), 1)
        self.assertEqual(frames[1], frames[0])
        frame, = frames[0]
        targets, count_at, _, tags = _cast_layout(frame)
        self.assertEqual(targets, [x.a.e.actor])
        self.assertEqual(tags, [36, 37])
        self.assertEqual(struct.unpack_from('>HH', frame, count_at - 4), (1260, 0x101))
        self.assertEqual(struct.unpack_from('>i', frame, count_at + 12)[0], counter.ack.value['plan']['damage'])
        self.assertAlmostEqual(struct.unpack_from('>f', frame, count_at + 3)[0], math.pi, places=6)
        pursuit = x.b.state()['entry']['career_semantics']['0']['statuses']['shangshan_pursuit']
        self.assertEqual(pursuit['original_incoming_event'], incoming.request.token)
        local_buffs = x.b.state()['entry']['buffs'][str(x.b.e.actor)]
        bind = local_buffs['1002']
        self.assertIn(build_buff_add(x.b.e.actor, 1002, x.b.e.actor, bind['serial'], 3500,
            statuses=((12, 1),)), x.sent[x.b.e.actor])
        self.assertIn('1008', local_buffs)
        point = struct.pack('>iiiB', 10050, 20000, 1500, 0)
        before = x.b.call(lambda: x.b.c.movement.position)
        self.assertEqual(x.b.request(0xc, point), [])
        self.assertEqual(x.b.call(lambda: x.b.c.movement.position), before)
        x.advance(.499)
        followup = request(18110201, 1262, 0, actor=x.b.e.actor, direction=3.14)
        self.assertIn(build_cast_failure(18110201, 1262), x.b.dispatch(followup))
        x.advance(.001)
        self.assertNotIn(build_cast_failure(18110201, 1262), x.b.dispatch(followup))
        x.flush(3)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        self.assertEqual(x.b.state()['powers'][3][0], x.b.state()['powers'][3][1])
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.state()['hp'], after['hp'])
        self.assertEqual(len(x.service.transfers.jobs), 2)

    def test_near_counter_jump_guard_blocks_only_original_jump_until_expiry(self):
        from skill_support import build_cast_failure
        from static.movement.test_jump_self_selection_candidate import selected_frame

        x = self.x
        x.b.dispatch(request(SHANGSHAN, 1260, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1261, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(7)
        x.advance(1.73)
        jump = selected_frame(1101091, x.b.e.actor, 1262)
        self.assertIn(build_cast_failure(1101091, 1262), x.b.dispatch(jump))
        self.assertEqual(x.b.call(lambda: x.b.e.last_result['reason']), 'original_1008_SkillOut_blocked')
        x.advance(.02)
        self.assertNotIn(build_cast_failure(1101091, 1262), x.b.dispatch(jump))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        self.assertIn('1002', x.b.state()['entry']['buffs'][str(x.b.e.actor)])

    def test_near_counter_downed_actor_remains_restricted_after_suppression_expires(self):
        from native_buff_protocol import build_buff_remove
        from skill_support import build_cast_failure

        x = self.x
        x.b.dispatch(request(SHANGSHAN, 1260, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1261, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(7)
        layers = x.a.state()['entry']['status']['player_control_layers']
        suppression = layers['shangshan_pursuit']
        down = layers['shangshan_counter_down']
        grapple = layers['shangshan_brace_grapple']
        related = layers['shangshan_brace_related']
        cast = request(SHANGSHAN, 1262, 0, actor=x.a.e.actor, direction=0.)
        x.advance(.64)
        self.assertIn(build_cast_failure(SHANGSHAN, 1262), x.a.dispatch(cast))
        x.advance(.02)
        self.assertIn(build_buff_remove(x.a.e.actor, 1005, suppression['buff_serial']), x.sent[x.a.e.actor])
        self.assertIn(build_cast_failure(SHANGSHAN, 1262), x.a.dispatch(cast))
        before = x.a.call(lambda: x.a.c.movement.position)
        point = struct.pack('>iiiB', 10050, 20000, 1500, 0)
        self.assertEqual([p[4:8] for p in x.a.request(0xc, point)], [struct.pack('>I', 7)])
        self.assertEqual(x.a.call(lambda: x.a.c.movement.position), before)
        x.a.call(lambda: x.a.effect.powers.update({4: (100, 100)}))
        roll = request(1107002, 1263, 0, actor=x.a.e.actor, direction=0.)
        self.assertIn(build_cast_failure(1107002, 1263), x.a.dispatch(roll))
        self.assertEqual(x.a.state()['entry']['buffs'][str(x.a.e.actor)]['1001']['serial'], down['buff_serial'])
        self.assertIn(build_cast_failure(SHANGSHAN, 1262), x.a.dispatch(cast))
        x.advance(.85)
        self.assertIn(build_buff_remove(x.a.e.actor, 1001, down['buff_serial']), x.sent[x.a.e.actor])
        self.assertIn(build_buff_remove(x.a.e.actor, 1049, related['buff_serial']), x.sent[x.a.e.actor])
        self.assertIn(build_cast_failure(SHANGSHAN, 1262), x.a.dispatch(cast))
        self.assertIn(build_cast_failure(1107002, 1263), x.a.dispatch(roll))
        self.assertIn(struct.pack('>I', 7), [p[4:8] for p in x.a.request(0xc, point)])
        x.advance(.50)
        self.assertIn(build_buff_remove(x.a.e.actor, 1006, grapple['buff_serial']), x.sent[x.a.e.actor])
        self.assertNotIn(struct.pack('>I', 7), [p[4:8] for p in x.a.request(0xc, point)])
        self.assertNotIn(build_cast_failure(SHANGSHAN, 1262), x.a.dispatch(cast))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))

    def test_near_counter_armor_survives_roll_and_expires_on_its_own(self):
        from native_buff_protocol import build_buff_add, build_buff_remove

        x = self.x
        b = x.b
        b.dispatch(request(SHANGSHAN, 1260, 0, actor=b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1261, b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(7)
        armor = b.state()['entry']['buffs'][str(b.e.actor)]['1023']
        addition = build_buff_add(b.e.actor, 1023, b.e.actor, armor['serial'], 2000)
        removal = build_buff_remove(b.e.actor, 1023, armor['serial'])
        self.assertEqual(x.sent[b.e.actor].count(addition), 1)
        x.advance(1.75)
        def published_armor():
            owner = b.c.player_combat
            return owner.manager.casts.snapshots[owner.lease.token].context['player_super_armor']
        self.assertTrue(b.call(published_armor))
        b.call(lambda: b.effect.powers.update({4: (100, 100)}))
        with patch.object(b.store, '_commit', side_effect=OSError('微风拂柳写盘')):
            failed = b.dispatch(request(1107002, 1265, 0, actor=b.e.actor, direction=3.14))
        self.assertNotIn(removal, failed)
        self.assertEqual(b.state()['entry']['buffs'][str(b.e.actor)]['1023'], armor)
        retry = b.dispatch(request(1107002, 1266, 0, actor=b.e.actor, direction=3.14))
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-8:])
        self.assertNotIn(removal, retry)
        self.assertEqual(b.state()['entry']['buffs'][str(b.e.actor)]['1023'], armor)
        x.advance(.3)
        self.assertFalse(b.call(published_armor))
        self.assertNotIn('1023', b.state()['entry']['buffs'][str(b.e.actor)])
        self.assertEqual(x.sent[b.e.actor].count(removal), 1)

    def test_brace_armor_resists_a_live_daosheng_break_and_keeps_damage(self):
        from native_player_combat_skills import DAOSHENG
        from native_player_combat_control import controlled

        x = self.x
        x.b.dispatch(request(SHANGSHAN, 1260, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1261, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(7)
        armor = x.b.state()['entry']['buffs'][str(x.b.e.actor)]['1023']
        x.advance(1.51)
        # 只检查反击方霸体接道生的结算，让来袭方退出与本断言无关的擒抱。
        x.a.call(lambda: x.a.e.state['buffs'][str(x.a.e.actor)].pop('1006'))
        x.b.call(lambda: x.b.effect.powers.update({3: (1, 110)}))
        x.b.call(x.b.sample)
        x.a.dispatch(request(DAOSHENG, 1262, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(2)
        job = None
        for _ in range(8):
            weiming_fixture.PlayerWeimingTests.ground(x)
            x.flush(3)
            job = next((j for j in x.service.transfers.jobs.values()
                        if (j.request.payload['source']['facts'] or {}).get('root') == DAOSHENG), None)
            if job is not None and job.status == 'settled':
                break
            x.advance(.1)
        self.assertIsNotNone(job, x.a.events[-10:])
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.ack.accepted, job.ack.error)
        plan = job.ack.value['plan']
        self.assertLess(plan['quoted_at'], armor['until'])
        self.assertGreater(plan['damage'], 0)
        self.assertEqual(plan['new_dingli'], (0, 110))
        self.assertTrue(job.ack.value['target_facts']['target_control_immune'])
        self.assertFalse(x.b.call(lambda: controlled(x.b.e, state=x.b.e.state, scope=x.b.e.scope, now=x.now)))

    def test_near_counter_replacement_expires_before_pursuit_tag(self):
        from native_buff_protocol import build_buff_add, build_buff_remove

        x = self.x
        x.b.dispatch(request(SHANGSHAN, 1260, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1261, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(7)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        actor = x.b.e.actor
        buffs = x.b.state()['entry']['buffs'][str(actor)]
        tag, replacement = buffs['180020'], buffs['180021']
        self.assertEqual(tag['original_lifetime_literal'], 5000)
        self.assertEqual(replacement['original_lifetime_literal'], 3500)
        self.assertEqual(replacement['shangshan_event'], incoming.request.token)
        for buff, ms in ((180104, 2000), (1008, 1740)):
            marker = buffs[str(buff)]
            self.assertEqual(marker['original_lifetime_literal'], ms)
            self.assertEqual(marker['source'], actor)
            self.assertTrue(marker['native'])
            self.assertEqual(x.sent[actor].count(build_buff_add(actor, buff, actor, marker['serial'], ms)), 1)
        remove = build_buff_remove(actor, 180021, replacement['serial'])
        unbind = build_buff_remove(actor, 1002, buffs['1002']['serial'])
        unlock = build_buff_remove(actor, 1008, buffs['1008']['serial'])
        clear_marker = build_buff_remove(actor, 180104, buffs['180104']['serial'])
        x.advance(1.75)
        self.assertEqual(x.sent[actor].count(unlock), 1)
        self.assertNotIn(clear_marker, x.sent[actor])
        x.advance(.26)
        self.assertEqual(x.sent[actor].count(clear_marker), 1)
        x.advance(1.48)
        self.assertNotIn(remove, x.sent[actor])
        self.assertNotIn(unbind, x.sent[actor])
        x.advance(.02)
        self.assertEqual(x.sent[actor].count(remove), 1)
        self.assertEqual(x.sent[actor].count(unbind), 1)
        buffs = x.b.state()['entry']['buffs'][str(actor)]
        self.assertEqual(buffs['180020'], tag)
        self.assertNotIn('180021', buffs)
        self.assertNotIn('1008', buffs)
        self.assertNotIn('1002', buffs)
        self.assertNotIn('180104', buffs)

    def test_jingangsui_uses_published_armor_and_grounded_retreat(self):
        x = self.x

        def install_armor():
            entry = x.a.e
            scope = x.a.c.player_combat.tx.binding.scope
            state = entry.fresh_state(scope)
            state['status'].setdefault('career_effect_leases', {})['test-actual-armor'] = dict(
                target=entry.actor, scope=scope, source=18150001, kind='superarmor',
                until=x.now+6, modifiers={'immune_control': 1})
            entry.scope=scope
            entry.state=state

        x.a.call(install_armor)
        x.flush(2)
        x.b.dispatch(request(SHANGSHAN, 1264, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1265, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(5)
        incoming, = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.value['counter']['armor'])
        self.assertTrue(x.a.c.player_combat.manager.casts.snapshots[x.a.c.player_combat.lease.token].context['player_super_armor'])

        def answer():
            job = x.b.c.player_combat.counter_ground
            self.assertIsNotNone(job)
            self.assertAlmostEqual(math.dist((job.points[-1]['x'],job.points[-1]['y']), (x.b.x,20000)), 300)
            self.assertTrue(x.b.terrain.receive(dict(kind='npc_height_result', request_id=job.ticket,
                scene=job.scope[2], actor=str(job.scope[0]), map_id=job.scope[1], points=[
                    dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in job.points])))

        x.b.call(answer)
        self.assertNotIn('career_counter_motion_issued', x.b.state()['entry']['status'])
        hp_before = x.a.state()['hp'][0]
        x.flush(6)
        _, counter = x.service.transfers.jobs.values()
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertEqual(counter.ack.value['source_modifiers']['damage_factor'], 2.)
        self.assertEqual(counter.ack.value['plan']['resolved_spell'], 18110501)
        self.assertNotIn('counter_visual', counter.ack.value)
        self.assertGreater(counter.ack.value['plan']['damage'], 0)
        self.assertEqual(hp_before-x.a.state()['hp'][0], counter.ack.value['plan']['damage'])
        layers = x.a.state()['entry']['status'].get('player_control_layers', {})
        self.assertTrue({'shangshan_pursuit', 'shangshan_counter_down'}.isdisjoint(layers))
        motion = x.b.state()['entry']['status']['career_counter_motion_issued']
        self.assertEqual(motion['source_event'], counter.request.token)
        self.assertAlmostEqual(math.dist(motion['endpoint'][:2], (x.b.x,20000)), 300)

    def test_counter_store_failure_does_not_damage_or_control_until_retry(self):
        from native_buff_protocol import build_buff_remove

        x = self.x
        def prepare_target_buffs():
            e = x.a.e
            state = e.fresh_state(x.a.c.player_combat.tx.binding.scope)
            packets = []
            e.add_buff(state, e.actor, 141184, 10000, packets)
            e.add_buff(state, e.actor, 180104, 10000, packets)
            e.scope = x.a.c.player_combat.tx.binding.scope
            e.state = state
            return packets

        for packet in x.a.call(prepare_target_buffs):
            x.a.send(packet)
        x.flush(2)
        x.b.dispatch(request(SHANGSHAN, 1266, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1267, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        for _ in range(5):
            x.a.pump(); x.b.pump()
            if len(x.service.transfers.jobs)==2:
                break
        _, counter=x.service.transfers.jobs.values()
        self.assertEqual(counter.status, 'pending')
        before=x.a.state()
        buffs=before['entry']['buffs'][str(x.a.e.actor)]
        self.assertTrue(buffs['141184']['native'])
        clear=build_buff_remove(x.a.e.actor,141184,buffs['141184']['serial'])
        commit=x.a.store._commit
        write_attempts=[]

        def fail(draft):
            if counter.status=='target_committing':
                write_attempts.append(counter.request.token)
                raise OSError('counter write interrupted')
            return commit(draft)

        with patch.object(x.a.store, '_commit', side_effect=fail):
            # 只轮询来袭事务。完整会话轮询还可独立刷新其他系统的存档时间。
            for packet in x.a.call(lambda: x.a.c.player_combat.poll()):
                x.a.send(packet)
        self.assertEqual(write_attempts, [counter.request.token])
        self.assertEqual(counter.status, 'pending')
        self.assertEqual(x.a.state()['hp'], before['hp'])
        self.assertEqual(x.a.state()['file'], before['file'])
        self.assertEqual(x.a.state()['entry'], before['entry'])
        signature = struct.pack('>II', 0x15f, SHANGSHAN_COUNTER)
        self.assertFalse(any(p[8:16] == signature for owner in (x.a, x.b) for p in x.sent[owner.e.actor]))
        x.advance(.26)
        x.flush(4)
        self.assertEqual(counter.status, 'settled')
        self.assertTrue(counter.ack.accepted)
        self.assertLess(x.a.state()['hp'][0], before['hp'][0])
        after=x.a.state()['entry']['buffs'][str(x.a.e.actor)]
        self.assertNotIn('141184',after)
        self.assertEqual(after['180104'],buffs['180104'])
        self.assertEqual(x.sent[x.a.e.actor].count(clear),1)
        visual = counter.ack.value['counter_visual']
        for owner in (x.a, x.b):
            self.assertEqual(x.sent[owner.e.actor].count(visual), 1)

    def test_slow_original_guard_store_preserves_already_authorized_counter(self):
        x = self.x
        x.b.dispatch(request(SHANGSHAN, 1268, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1269, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.a.pump()
        incoming, = x.service.transfers.jobs.values()
        commit = x.b.store._commit

        def slow(draft):
            result = commit(draft)
            if incoming.status=='target_committing':
                x.now += 6.1
            return result

        with patch.object(x.b.store, '_commit', side_effect=slow):
            x.b.pump()
        for actor in (x.a, x.b):
            actor.call(actor.sample)
        x.flush(7)
        self.assertEqual(len(x.service.transfers.jobs), 2, (incoming.status,
            [(k, v.get('reason')) for k, v in x.b.events if 'counter' in k or 'rejected' in k],
            x.b.call(lambda: x.b.c.player_combat.counter_pending)))
        _, counter = x.service.transfers.jobs.values()
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertGreater(counter.ack.value['plan']['damage'], 0)
        pursuit = x.b.state()['entry']['career_semantics']['0']['statuses']['shangshan_pursuit']
        self.assertEqual(pursuit['until'], x.now + 5.)

    def test_target_161140_blocks_counter_hit_and_preserves_brace_clear(self):
        x = self.x

        def grant_original_buffs():
            entry = x.a.e
            scope = x.a.c.player_combat.tx.binding.scope
            state = entry.fresh_state(scope)
            entry.add_buff(state,entry.actor,161140,10000,[],source=x.b.e.actor)
            entry.add_buff(state,entry.actor,141184,10000,[])
            entry.scope = scope
            entry.state = state

        x.a.call(grant_original_buffs)
        x.flush(2)
        x.b.dispatch(request(SHANGSHAN,1274,0,actor=x.b.e.actor,direction=0.))
        x.flush(2)
        before = x.a.state()
        x.a.dispatch(request(DAFA,1275,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        for _ in range(5):
            x.a.pump();x.b.pump()
            if len(x.service.transfers.jobs)==2:break
        incoming,counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted,incoming.ack.error)
        self.assertEqual(counter.status,'pending')
        retained=x.a.state()
        with patch.object(x.a.store,'_commit',side_effect=OSError('blocked child brace clear write')):
            x.a.call(lambda:x.a.c.player_combat.poll())
        self.assertEqual(counter.status,'pending')
        self.assertEqual(x.a.state(),retained)
        x.advance(.26)
        x.flush(4)
        self.assertTrue(counter.ack.accepted,counter.ack.error)
        self.assertEqual(counter.ack.value['blocked_counter_child'],161140)
        self.assertIsNone(counter.ack.value['plan'])
        state = x.a.state()
        self.assertEqual(state['hp'],before['hp'])
        self.assertTrue({'shangshan_pursuit', 'shangshan_counter_down'}.isdisjoint(
            state['entry']['status'].get('player_control_layers', {})))
        buffs = state['entry']['buffs'][str(x.a.e.actor)]
        self.assertIn('161140',buffs)
        self.assertEqual(buffs['1049']['source'], x.b.e.actor)
        self.assertEqual(buffs['1006']['source'], x.b.e.actor)
        layers=state['entry']['status']['player_control_layers']
        self.assertAlmostEqual(layers['shangshan_brace_grapple']['until']-x.now,2.)
        self.assertNotIn('141184',buffs)
        self.assertIn('180104',x.b.state()['entry']['buffs'][str(x.b.e.actor)])

        from static.skill_semantics.player_chongying_20261117.test_player_chongying import CHONGYING,arm_request
        x.a.call(lambda:x.a.effect.powers.update({10:(3,3)}))
        x.a.dispatch(arm_request(1276,0,x.a.e.actor))
        cast=x.a.call(lambda:x.a.c.world_mobs.casts.get((CHONGYING,1276)))
        self.assertTrue(cast and cast['charged'],x.a.events[-8:])
        self.assertIn('1006',x.a.state()['entry']['buffs'][str(x.a.e.actor)])

    def test_actual_public_roll_blocks_single_target_counter_in_duel(self):
        x = self.x
        owner = x.b
        owner.dispatch(request(1107002,1276,0,actor=owner.e.actor,direction=0.))
        x.flush(2)

        def answer_roll_ground():
            job, = owner.c.world_mobs._entry_motion_jobs.values()
            return owner.terrain.receive(dict(kind='npc_height_result',request_id=job['ticket'],
                scene=job['scope'][2],actor=str(job['scope'][0]),map_id=job['scope'][1],
                points=[dict(point,ok=True,physical_z=3000,wire_z=1500,z_factor=2) for point in job['points']]))

        self.assertTrue(owner.call(answer_roll_ground))
        x.flush(3)
        self.assertIn('1059',owner.state()['entry']['buffs'][str(owner.e.actor)])
        owner.dispatch(request(SHANGSHAN,1277,0,actor=owner.e.actor,direction=0.))
        x.flush(2)
        self.assertTrue(owner.call(lambda:owner.e.last_result['accepted']))
        before_a,before_b=x.a.state()['hp'],owner.state()['hp']
        x.a.dispatch(request(DAFA,1278,owner.e.actor,actor=x.a.e.actor,direction=0.))
        x.flush(7)
        incoming,counter=x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted,incoming.ack.error)
        self.assertTrue(counter.ack.accepted,counter.ack.error)
        self.assertEqual(counter.ack.value['blocked_counter_child'],1059)
        self.assertIsNone(counter.ack.value['plan'])
        self.assertEqual((x.a.state()['hp'],owner.state()['hp']),(before_a,before_b))
        self.assertIn('180104',owner.state()['entry']['buffs'][str(owner.e.actor)])

    def test_coefficient_leaf_cannot_be_cast_as_client_request(self):
        x = self.x
        before = x.b.state()
        for spell, flow in ((SHANGSHAN_COUNTER, 1263), (18110601, 1264)):
            x.b.dispatch(request(spell, flow, x.a.e.actor, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertFalse(x.service.transfers.jobs)

    def test_connected_near_attack_still_triggers_control_on_counter_damage_miss(self):
        x = self.x
        def lower_accuracy():
            profile = copy.deepcopy(x.b.c.profile)
            profile['fight'][37] = 0
            x.b.c.world_mobs.rng = random.Random(23)
            return x.b.c.sync_shenbing_profile(profile)

        for packet in x.b.call(lower_accuracy):
            x.b.send(packet)
        x.flush(2)
        x.b.dispatch(request(SHANGSHAN, 1270, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        hp = x.a.state()['hp']
        x.a.dispatch(request(DAFA, 1271, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(7)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.value['hit'])
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertFalse(counter.ack.value['hit'])
        self.assertNotIn('counter_visual', counter.ack.value)
        self.assertEqual(x.a.state()['hp'], hp)
        layers = x.a.state()['entry']['status']['player_control_layers']
        self.assertEqual(layers['shangshan_pursuit']['source'], SHANGSHAN)
        self.assertEqual(layers['shangshan_counter_down']['source'], SHANGSHAN)

    def test_duel_target_without_incoming_receipt_cannot_start_pursuit(self):
        x = self.x
        before = x.b.state()
        x.b.dispatch(request(SHANGSHAN, 1254, x.a.e.actor, actor=x.b.e.actor, direction=3.14))
        x.flush(2)
        self.assertFalse(x.b.call(lambda: (SHANGSHAN, 1254) in x.b.c.world_mobs.casts))
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.state()['powers'][3], before['powers'][3])

    def test_second_input_without_selection_uses_original_attacker_and_restores_full_dingli_once(self):
        x = self.x
        self.ranged()
        cd = x.b.state()['cooldowns']
        raw = request(SHANGSHAN, 1252, 0, actor=x.b.e.actor, direction=3.14)
        x.b.dispatch(raw)
        x.flush(3)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertEqual(x.b.state()['powers'][3], (10000, 10000))
        self.assertEqual(x.b.state()['cooldowns'], cd)
        self.assertNotIn('shangshan_pursuit', x.b.state()['entry']['career_semantics']['0']['statuses'])
        x.b.dispatch(raw)
        x.flush(2)
        self.assertEqual(len(x.service.transfers.jobs), 1)
        self.assertEqual(x.b.state()['cooldowns'], cd)
        before = x.a.state()['hp']
        answer_pursuit_ground(self, x.b)
        x.flush(7)
        self.assertLess(x.a.state()['hp'][0], before[0])
        _, pursuit = x.service.transfers.jobs.values()
        self.assertTrue(pursuit.ack.accepted, pursuit.ack.error)
        self.assertEqual(pursuit.request.target.actor, x.a.e.actor)
        self.assertEqual(x.b.state()['cooldowns'], cd)

    def test_pursuit_uses_actual_attackers_position_and_original_ground_path(self):
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_support import build_cast_failure
        from native_dungeon_packets import _cast_layout
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import CHONGYING, arm_request
        x = self.x
        second = 18110201
        b = x.b
        raw = request(second, 1253, x.a.e.actor, actor=b.e.actor, direction=3.14)
        self.assertIn(build_cast_failure(second, 1253), b.dispatch(raw))
        self.ranged(distance=600)
        buffs = b.state()['entry']['buffs'][str(b.e.actor)]
        remove = [build_buff_remove(b.e.actor, bid, buffs[str(bid)]['serial']) for bid in (180020, 180021)]
        self.assertTrue(all(buffs[str(bid)]['native'] for bid in (180020, 180021)))
        def change_tag(event):
            b.e.state['buffs'][str(b.e.actor)]['180020']['shangshan_event'] = event
        b.call(lambda: change_tag('different-incoming-event'))
        self.assertIn(build_cast_failure(second, 1253), b.dispatch(raw))
        b.call(lambda: change_tag(buffs['180020']['shangshan_event']))
        b.x = 12501
        x.advance(.01)
        before = b.state()
        self.assertIn(build_cast_failure(second, 1253), b.dispatch(raw))
        self.assertEqual(b.state(), before)
        b.x = 12500
        x.advance(.01)
        before = b.state()
        with patch.object(b.store, '_commit', side_effect=OSError('上善原二段写入失败')):
            self.assertIn(build_cast_failure(second, 1253), b.dispatch(raw))
        self.assertEqual(b.state(), before)
        attacker_hp = x.a.state()['hp']
        at = len(x.sent[b.e.actor]); reply = b.dispatch(raw)
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-8:])
        x.flush(2)

        answer_pursuit_ground(self, b, endpoint=(10100, 20000))
        for _ in range(4):
            x.sent[b.e.actor].extend(b.pump())
            if len(x.service.transfers.jobs) == 2:
                break
        pursuit, = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('player:18110001:1253:')]
        self.assertEqual(pursuit.status, 'pending')
        attacker_before = x.a.state()
        save = x.a.store._commit
        attempts = []

        def fail_pursuit(draft):
            if pursuit.status == 'target_committing':
                attempts.append(pursuit.request.token)
                raise OSError('上善追打受方写入失败')
            return save(draft)

        with patch.object(x.a.store, '_commit', side_effect=fail_pursuit):
            for packet in x.a.call(lambda: x.a.c.player_combat.poll()):
                x.a.send(packet)
        self.assertEqual(attempts, [pursuit.request.token])
        self.assertEqual(pursuit.status, 'pending')
        self.assertEqual(x.a.state(), attacker_before)
        self.assertFalse({'1002','1065'} & b.state()['entry']['buffs'].get(str(b.e.actor), {}).keys())

        x.advance(.26)
        x.flush(4)
        self.assertEqual(b.state()['powers'][3], (10000, 10000))
        motion = b.state()['entry']['status']['career_motion_issued']
        self.assertEqual((motion['root'], motion['flow']), (SHANGSHAN, 1253))
        self.assertTrue(motion['motion_issued'])
        self.assertEqual(tuple(motion['endpoint'][:2]), (10100, 20000))
        self.assertFalse(motion['arrival_verified'])
        self.assertLess(x.a.state()['hp'][0], attacker_hp[0])
        self.assertEqual(len(x.service.transfers.jobs), 2)
        self.assertTrue(pursuit.ack.accepted, pursuit.ack.error)
        self.assertEqual(pursuit.status, 'settled')
        self.assertTrue(pursuit.target_committed)
        self.assertEqual(attacker_hp[0] - x.a.state()['hp'][0], pursuit.ack.value['plan']['damage'])
        row = x.a.state()['entry']['status']['player_control_layers']['shangshan_pursuit']
        self.assertEqual(row['control'], 'suppression')
        self.assertEqual((row['source'], row['source_actor'], row['source_flow']), (SHANGSHAN, b.e.actor, 1253))
        self.assertAlmostEqual(row['until'], x.now + 1.6, places=6)
        source_state = b.state()['entry']
        owned = source_state['buffs'][str(b.e.actor)]
        for buff in (1002, 1065):
            self.assertAlmostEqual(owned[str(buff)]['until'], x.now + .6, places=6)
        attacker_frames = x.sent[x.a.e.actor]
        add = build_buff_add(x.a.e.actor, 1005, b.e.actor, row['buff_serial'], 1600, statuses=((12, 1),))
        self.assertEqual(attacker_frames.count(add), 1)
        self.assertEqual((pursuit.request.source.actor, pursuit.request.target.actor), (b.e.actor, x.a.e.actor))
        self.assertEqual(tuple(pursuit.request.payload['source']['caster']['position']), (10100, 20000, 3000, 0))
        phases = []
        frames = reply + x.sent[b.e.actor][at:]
        self.assertEqual([frames.count(packet) for packet in remove], [1, 1])
        for buff, statuses in ((1002, ((12, 1),)), (1065, ())):
            self.assertEqual(frames.count(build_buff_add(b.e.actor, buff, b.e.actor,
                owned[str(buff)]['serial'], 600, statuses=statuses)), 1)
        for packet in frames:
            if packet[8:12] != struct.pack('>I', 0x15f): continue
            flow, routine = struct.unpack_from('>HH', packet, 33 + 8 * packet[32])
            if flow != 1253: continue
            targets, count_at, _, tags = _cast_layout(packet)
            phases.append((struct.unpack_from('>I', packet, 12)[0], routine))
            if routine == 0x101:
                self.assertEqual(targets, [x.a.e.actor])
                self.assertEqual(tags, [31, 36, 37])
                self.assertEqual(packet[count_at + 5], 2)
        self.assertEqual(phases, [(second, 1), (second, 0x101)])
        settled = x.a.state()
        self.assertEqual(b.dispatch(raw), [])
        x.flush(2)
        self.assertEqual(x.a.state()['hp'], settled['hp'])
        self.assertEqual(attacker_frames.count(add), 1)
        self.assertIn(build_cast_failure(DAFA, 1254),
            x.a.dispatch(request(DAFA, 1254, b.e.actor, actor=x.a.e.actor, direction=0.)))
        before_position = x.a.call(lambda: x.a.c.movement.position)
        point = struct.pack('>iiiB', 10050, 20000, 1500, 0)
        move = struct.pack('>i', 1) + point + struct.pack('>IBfIiB', 2, 0, 0., 200, 0, 0)
        for movement in (x.a.request(4, move), x.a.request(0xc, point)):
            self.assertEqual([p[4:8] for p in movement], [struct.pack('>I', 7)])
        self.assertEqual(x.a.call(lambda: x.a.c.movement.position), before_position)
        x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
        x.a.dispatch(arm_request(1255, 0, x.a.e.actor))
        self.assertIn('chongying_armed', x.a.state()['entry']['career_semantics']['0']['statuses'])
        self.assertIn('1005', x.a.state()['entry']['buffs'][str(x.a.e.actor)])
        from native_player_combat_control import superarmor
        self.assertTrue(b.call(lambda: superarmor(b.e,b.e.state,b.e.scope,x.now)))
        source_position=b.call(lambda: b.c.movement.position)
        self.assertEqual(b.request(0xc, point), [])
        self.assertEqual(b.call(lambda: b.c.movement.position), source_position)

        def incoming_control():
            draft=copy.deepcopy(b.e.state); packets=[]
            b.e.add_buff(draft,b.e.actor,1005,1600,packets,source=x.a.e.actor)
            return packets
        self.assertEqual(b.call(incoming_control), [])
        x.advance(.59)
        self.assertTrue(b.call(lambda: superarmor(b.e,b.e.state,b.e.scope,x.now)))
        x.advance(.02)
        self.assertFalse(b.call(lambda: superarmor(b.e,b.e.state,b.e.scope,x.now)))
        self.assertTrue(b.call(incoming_control))
        for buff in (1002, 1065):
            removal=build_buff_remove(b.e.actor,buff,owned[str(buff)]['serial'])
            self.assertEqual(x.sent[b.e.actor].count(removal),1)
        b.request(0xc, point)
        self.assertEqual(b.call(lambda: b.c.movement.position), (10050, 20000, 1500, 0))
        x.advance(.98)
        self.assertIn('1005', x.a.state()['entry']['buffs'][str(x.a.e.actor)])
        x.advance(.02)
        self.assertNotIn('1005', x.a.state()['entry']['buffs'].get(str(x.a.e.actor), {}))
        self.assertEqual(attacker_frames.count(build_buff_remove(x.a.e.actor, 1005, row['buff_serial'])), 1)
        x.a.request(0xc, point)
        self.assertEqual(x.a.call(lambda: x.a.c.movement.position), (10050, 20000, 1500, 0))

    def test_pursuit_hit_respects_original_liyuan_control_immunity(self):
        x = self.x
        self.ranged(distance=600)
        ready = x.a.call(lambda: x.a.c.fashion_summons.cooldowns.get((x.a.e.actor, 0), x.now))
        x.advance(max(0, ready - x.now) + .001)
        x.a.dispatch(request(18106001, 1259, 0, actor=x.a.e.actor, direction=0.))
        x.flush(4)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-8:])
        before = x.a.state()['hp']
        x.b.dispatch(request(18110201, 1253, 0, actor=x.b.e.actor, direction=3.14))
        x.flush(2)
        answer_pursuit_ground(self, x.b)
        x.flush(6)
        _, pursuit = x.service.transfers.jobs.values()
        self.assertTrue(pursuit.ack.accepted, pursuit.ack.error)
        self.assertTrue(pursuit.ack.value['hit'])
        self.assertEqual(x.a.state()['hp'], before)
        self.assertNotIn('1005', x.a.state()['entry']['buffs'].get(str(x.a.e.actor), {}))

    def test_pursuit_bind_survives_roll_and_expires_on_its_own(self):
        from native_buff_protocol import build_buff_remove
        x = self.x
        b = x.b
        self.ranged(distance=600)
        b.dispatch(request(18110201, 1253, 0, actor=b.e.actor, direction=3.14))
        x.flush(2)
        answer_pursuit_ground(self, b)
        x.flush(6)
        owned = b.state()['entry']['buffs'][str(b.e.actor)]
        b.call(lambda: b.effect.powers.update({4: (100, 100)}))
        raw = request(1107002, 1265, 0, actor=b.e.actor, direction=3.14)
        remove = build_buff_remove(b.e.actor,1002,owned['1002']['serial'])
        with patch.object(b.store,'_commit',side_effect=OSError('微风拂柳写盘')):
            self.assertNotIn(remove,b.dispatch(raw))
        self.assertEqual(b.state()['entry']['buffs'][str(b.e.actor)],owned)
        retry = request(1107002, 1266, 0, actor=b.e.actor, direction=3.14)
        out = b.dispatch(retry)
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']), b.events[-10:])
        self.assertNotIn(remove,out)
        active = b.state()['entry']['buffs'][str(b.e.actor)]
        self.assertEqual(active['1002'],owned['1002'])
        self.assertEqual(active['1065'],owned['1065'])
        x.advance(.61)
        self.assertNotIn('1002',b.state()['entry']['buffs'].get(str(b.e.actor),{}))
        self.assertEqual(x.sent[b.e.actor].count(remove),1)


    def test_pursuit_rejects_attacker_who_moves_after_ground_confirmation(self):
        from skill_support import build_cast_failure

        x = self.x
        self.ranged(distance=600)
        raw = request(18110201, 1254, x.a.e.actor, actor=x.b.e.actor, direction=3.14)
        x.b.dispatch(raw)
        x.flush(2)

        answer_pursuit_ground(self, x.b)
        for _ in range(4):
            x.sent[x.b.e.actor].extend(x.b.pump())
            if len(x.service.transfers.jobs) == 2:
                break
        _, chase = x.service.transfers.jobs.values()
        self.assertEqual(chase.status, 'pending')
        old_hp = x.a.state()['hp']
        x.a.x -= 200
        x.a.call(x.a.sample)
        x.flush(5)
        self.assertEqual(chase.status, 'settled')
        self.assertFalse(chase.ack.accepted)
        self.assertFalse(chase.target_committed)
        self.assertEqual(x.a.state()['hp'], old_hp)
        self.assertNotIn('1005', x.a.state()['entry']['buffs'].get(str(x.a.e.actor), {}))
        self.assertIn(build_cast_failure(18110201, 1254), x.sent[x.b.e.actor])


    def test_clipped_pursuit_does_not_submit_a_player_hit(self):
        from native_dungeon_tangxuanling_motion import constrain

        x = self.x
        self.ranged(distance=600)
        old_hp = x.a.state()['hp']
        raw = request(18110201, 1255, 0, actor=x.b.e.actor, direction=3.14)
        x.b.dispatch(raw)
        x.flush(2)
        answer_pursuit_ground(self, x.b)

        def clip(owner, physical_path, wire_path):
            physical, wire = constrain(owner, physical_path, wire_path)
            return physical[:2], wire[:2]

        with patch('native_dungeon_tangxuanling_motion.constrain', side_effect=clip):
            x.flush(4)
        self.assertEqual(len(x.service.transfers.jobs), 1)
        self.assertEqual(x.a.state()['hp'], old_hp)
        self.assertNotIn('1005', x.a.state()['entry']['buffs'].get(str(x.a.e.actor), {}))
        state = x.b.state()
        self.assertEqual(state['powers'][3], (10000, 10000))
        endpoint = state['entry']['status']['career_motion_issued']['endpoint']
        self.assertGreater(endpoint[0], x.a.x + 100)


class XiaoyeShangshanTests(unittest.TestCase):
    def setUp(self):
        self.x = x = weiming_fixture.PlayerWeimingTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        self.week, self.wall = fixture.prepare_xiaoye(self, ((x.a, 5, 0), (x.b, 6, 0)))
        fixture.load_xiaoye(self, x.a, self.week, 0)
        fixture.load_xiaoye(self, x.b, self.week, 100)
        self.wall[0] = self.week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
        x.flush(3)
        for owner in (x.a, x.b):
            def accurate():
                profile = copy.deepcopy(owner.c.profile)
                profile['fight'][37] = 100000
                return owner.c.sync_shenbing_profile(profile)

            for packet in owner.call(accurate):
                owner.send(packet)
        x.flush(2)

    def attack(self):
        x = self.x
        x.b.dispatch(request(SHANGSHAN, 1260, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        self.assertIn('shangshan_guard', x.b.state()['entry']['career_semantics']['0']['statuses'])
        raw, _ = x.cast(1261)
        for _ in range(10):
            x.ground()
            x.a.pump()
            if x.service.transfers.jobs:
                return raw
        self.fail(x.a.events[-12:])

    def test_counter_credits_only_the_defender_and_allows_pursuit(self):
        x = self.x
        before_a, before_b = x.a.state()['hp'][0], x.b.state()['hp'][0]
        raw = self.attack()
        x.flush(7)
        self.assertEqual(len(x.service.transfers.jobs), 2, (x.a.events[-12:], x.b.events[-12:]))
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted, incoming.ack.error)
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertEqual(incoming.ack.value['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'][0], before_b)
        self.assertEqual(counter.request.source.scope[3], xiaoye.instance_id(402002, self.week))
        self.assertEqual((counter.request.source.actor, counter.request.target.actor), (x.b.e.actor, x.a.e.actor))
        self.assertEqual(counter.ack.value['plan']['hits'][0]['skill_id'], SHANGSHAN_COUNTER)
        self.assertTrue(counter.target_committed)
        after = x.a.state()
        damage = before_a - after['hp'][0]
        self.assertGreater(damage, 0)
        self.assertEqual(after['entry']['status']['player_control_layers']['shangshan_pursuit']['source_event'],
                         counter.request.token)
        self.assertFalse(x.service.relations.counter_continuations)
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.a.state()['hp'], after['hp'])
        report = x.b.call(x.b.c.social.xiaoye_final_rank)
        self.assertEqual(tuple(side.total for side in report.factions), (0, damage))
        self.assertEqual(report.participants, ((x.b.e.actor, damage, 0),))
        x.advance(1.75)
        x.b.dispatch(request(SHANGSHAN, 1262, 0, actor=x.b.e.actor, direction=3.14))
        x.flush(3)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertEqual(x.b.state()['powers'][3][0], x.b.state()['powers'][3][1])
        self.assertNotIn('shangshan_pursuit', x.b.state()['entry']['career_semantics']['0']['statuses'])
        self.assertEqual(len(x.service.transfers.jobs), 2)
        answer_pursuit_ground(self, x.b)
        x.flush(7)
        _, _, pursuit = x.service.transfers.jobs.values()
        self.assertTrue(pursuit.ack.accepted, pursuit.ack.error)
        self.assertTrue(pursuit.target_committed)
        self.assertEqual((pursuit.request.source.actor, pursuit.request.target.actor), (x.b.e.actor, x.a.e.actor))
        settled = x.a.state()
        pursuit_damage = after['hp'][0] - settled['hp'][0]
        self.assertGreater(pursuit_damage, 0)
        layers = settled['entry']['status']['player_control_layers']
        self.assertEqual(layers['shangshan_pursuit']['source_event'], pursuit.request.token)
        self.assertNotEqual(layers['shangshan_pursuit']['buff_serial'],
                            after['entry']['status']['player_control_layers']['shangshan_pursuit']['buff_serial'])
        self.assertNotIn('1001', settled['entry']['buffs'][str(x.a.e.actor)])
        report = x.b.call(x.b.c.social.xiaoye_final_rank)
        self.assertEqual(tuple(side.total for side in report.factions), (0, damage + pursuit_damage))

    def test_lethal_counter_sends_death_to_both_sides_and_revives_attacker(self):
        from native_family_npc_combat import REVIVE_SECONDS

        x = self.x
        full_hp = x.a.state()['hp'][1]

        def set_one_hp():
            draft = copy.deepcopy(x.a.store.state)
            draft.powers[0] = (1, full_hp)
            x.a.store._commit(draft)

        x.a.call(set_one_hp)
        self.attack()
        x.flush(7)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted, incoming.ack.error)
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertTrue(counter.ack.value['plan']['killed'])
        self.assertEqual(x.a.state()['hp'][0], 0)
        for owner in (x.a, x.b):
            deaths = [raw for raw in x.sent[owner.e.actor] if raw[4:8] == struct.pack('>I', 0x533)
                      and struct.unpack_from('>Q', raw, 16)[0] == x.a.e.actor]
            self.assertEqual(len(deaths), 1)
        self.assertEqual(x.b.call(x.b.c.social.xiaoye_final_rank).factions[1].total, 1)
        self.wall[0] += REVIVE_SECONDS - 1
        x.flush(2)
        self.assertEqual(x.a.state()['hp'][0], 0)
        self.wall[0] += 1
        x.flush(2)
        self.assertEqual(x.a.state()['hp'][0], full_hp)
        self.assertTrue(any(raw[4:8] == struct.pack('>I', 0x53d) for raw in x.sent[x.a.e.actor]))

    def test_queued_counter_cannot_land_after_combat_closes(self):
        x = self.x
        close = self.week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][2] - 60
        self.wall[0] = close - 1
        before = x.a.state()['hp']
        self.attack()
        x.b.pump()
        x.a.pump()
        x.b.pump()
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted, incoming.ack.error)
        self.assertEqual(counter.status, 'pending')
        self.wall[0] = close
        x.flush(4)
        self.assertFalse(counter.ack.accepted)
        self.assertFalse(counter.target_committed)
        self.assertEqual(x.a.state()['hp'], before)
        self.assertEqual(x.b.call(x.b.c.social.xiaoye_final_rank).factions[1].total, 0)

    def test_departed_attacker_invalidates_pending_counter(self):
        x = self.x
        before = x.a.state()['hp']
        self.attack()
        x.b.pump()
        x.a.pump()
        incoming, = x.service.transfers.jobs.values()
        self.assertEqual(incoming.status, 'settled')
        self.assertIsNotNone(incoming.ack.value['counter'])
        x.a.request(xiaoye.LEAVE_REQ, struct.pack('>i', xiaoye.FINAL))
        x.flush(4)
        self.assertFalse(x.service.transfers.jobs)
        self.assertTrue(any(event == 'player_shangshan_counter_rejected' for event, _ in x.b.events))
        self.assertIsNone(x.b.call(lambda: x.b.c.player_combat.counter_pending))
        self.assertEqual(x.a.state()['hp'], before)
        self.assertEqual(x.b.call(x.b.c.social.xiaoye_final_rank).factions[1].total, 0)


class PublicWarShangshanTests(unittest.TestCase):
    attack = XiaoyeShangshanTests.attack

    def setUp(self):
        self.x = x = weiming_fixture.PlayerWeimingTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        x.declare_public_war()
        for owner in (x.a, x.b):
            def accurate():
                profile = copy.deepcopy(owner.c.profile)
                profile['fight'][37] = 100000
                return owner.c.sync_shenbing_profile(profile)
            for packet in owner.call(accurate):
                owner.send(packet)
        x.flush(2)

    def test_counter_then_pursuit_against_original_public_war_attacker(self):
        x = self.x
        x.b.call(lambda: x.b.effect.powers.update({3: (0, 10000)}))
        before_a, before_b = x.a.state()['hp'][0], x.b.state()['hp'][0]
        raw = self.attack()
        x.flush(7)
        self.assertEqual(len(x.service.transfers.jobs), 2, (x.a.events[-12:], x.b.events[-12:]))
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted, incoming.ack.error)
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertEqual(incoming.ack.value['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'][0], before_b)
        self.assertEqual(counter.request.source.scope[3], 0)
        self.assertEqual((counter.request.source.actor, counter.request.target.actor), (x.b.e.actor, x.a.e.actor))
        self.assertEqual(counter.ack.value['plan']['hits'][0]['skill_id'], SHANGSHAN_COUNTER)
        self.assertTrue(counter.target_committed)
        after = x.a.state()
        self.assertEqual(before_a - after['hp'][0], counter.ack.value['plan']['damage'])
        self.assertLess(after['hp'][0], before_a)
        self.assertEqual(after['entry']['status']['player_control_layers']['shangshan_pursuit']['source_event'],
                         counter.request.token)
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.a.state()['hp'], after['hp'])
        x.advance(1.75)
        before = x.b.state()
        self.assertLess(before['powers'][3][0], 10000)
        x.b.dispatch(request(SHANGSHAN, 1262, 0, actor=x.b.e.actor, direction=3.14))
        x.flush(3)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertEqual(x.b.state()['powers'][3], (10000, 10000))
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(len(x.service.transfers.jobs), 2)
        answer_pursuit_ground(self, x.b)
        x.flush(7)
        _, _, pursuit = x.service.transfers.jobs.values()
        self.assertTrue(pursuit.ack.accepted and pursuit.target_committed, pursuit.ack.error)
        self.assertEqual((pursuit.request.source.actor, pursuit.request.target.actor), (x.b.e.actor, x.a.e.actor))
        self.assertGreater(after['hp'][0] - x.a.state()['hp'][0], 0)
        self.assertEqual(x.a.state()['entry']['status']['player_control_layers']['shangshan_pursuit']['source_event'],
                         pursuit.request.token)


class ShouzhongCounterTests(unittest.TestCase):
    def ready(self, distance, *, suppressed=True):
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request

        x = PlayerDaoshengTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        x.b.call(lambda: setattr(x.b, 'x', 10000+distance))
        x.target_hp(80000)
        x.advance(.05)
        x.duel()
        x.b.dispatch(request(18109501, 1301, 0, actor=x.b.e.actor, direction=0.))
        x.flush(3)
        ready = x.b.call(lambda: x.b.c.fashion_summons.cooldowns.get((x.b.e.actor, 0), x.now))
        x.advance(max(0, ready - x.now) + .001)
        if not suppressed:return x
        x.a.dispatch(arm_request(1302, 0, x.a.e.actor))
        x.flush(2)
        ready = x.a.call(lambda: x.a.c.fashion_summons.cooldowns.get((x.a.e.actor, 0), x.now))
        x.advance(max(0, ready - x.now) + .001)
        x.cast(1303)
        self.assertTrue(x.settle(1303).ack.value['hit'])
        return x

    def pressure(self, owner):
        from native_player_combat_control import controlled
        return owner.call(lambda: controlled(owner.e, state=owner.e.state, scope=owner.e.scope, now=owner.e.clock()))

    def cast_counter(self, x):
        self.assertTrue(self.pressure(x.b))
        raw = request(SHANGSHAN, 1304, 0, actor=x.b.e.actor, direction=0.)
        x.b.dispatch(raw)
        x.flush(4)
        self.assertFalse(self.pressure(x.b))
        statuses = x.b.state()['entry']['career_semantics']['0']['statuses']
        self.assertTrue(statuses['shangshan_guard']['enhanced'])
        self.assertNotIn('shangshan_pursuit', statuses)
        self.assertEqual(len(x.service.transfers.jobs), 1)
        return raw

    def test_paid_self_cleanse_applies_one_nearby_pressure_without_granting_pursuit(self):
        x = self.ready(100)
        before = x.a.state()['hp']
        raw = self.cast_counter(x)
        self.assertTrue(self.pressure(x.a))
        self.assertEqual(x.a.state()['hp'], before)
        row = x.a.state()['entry']['status']['player_control_layers']['suppression']
        self.assertTrue(row['source_event'].startswith('shouzhong-counter:'))
        self.assertEqual(row['source_flow'], 1304)
        x.b.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.a.state()['entry']['status']['player_control_layers']['suppression'], row)
        x.advance(2.01)
        self.assertFalse(self.pressure(x.a))

    def test_paid_array_counter_suppresses_nearby_peer_without_existing_suppression(self):
        x = self.ready(100, suppressed=False)
        before = x.a.state()['hp']
        self.assertFalse(self.pressure(x.b))
        x.b.dispatch(request(SHANGSHAN, 1304, 0, actor=x.b.e.actor, direction=0.))
        x.flush(4)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        self.assertTrue(self.pressure(x.a))
        self.assertEqual(x.a.state()['hp'], before)
        statuses = x.b.state()['entry']['career_semantics']['0']['statuses']
        self.assertTrue(statuses['shangshan_guard']['enhanced'])
        self.assertNotIn('shangshan_pursuit', statuses)

    def test_attacker_outside_counter_area_is_not_suppressed(self):
        x = self.ready(401)
        self.cast_counter(x)
        self.assertFalse(self.pressure(x.a))

    def test_public_war_counter_rechecks_original_radius_before_target_control(self):
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests

        x = self.x = fixture.PlayerCombatSessionTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        x.b.x = x.a.x + 400
        x.advance(.05)
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        moving = GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 399)
        ally = GuixuanPublicWarTests.member(self, x.b.e.actor + 2, x.a, guilds[0], 180)
        extra = moving, ally
        x.flush(4, extra=extra)
        x.a.dispatch(request(18109501, 1301, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=extra)
        x.advance(.5, extra=extra)
        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, moving, ally)}
        raw = request(SHANGSHAN, 1304, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        queue = x.service.relations.shouzhong_counters
        self.assertEqual(set(queue), {owner.c.player_combat.lease.token for owner in (x.b, moving)})
        moving.x = x.a.x + 401
        moving.call(moving.sample)
        moving.call(moving.c.fashion_youyu.publish_current)
        x.a.x += 50
        x.a.call(x.a.sample)
        x.flush(4, extra=extra)
        self.assertTrue(self.pressure(x.b))
        self.assertFalse(self.pressure(moving))
        self.assertFalse(self.pressure(ally))
        self.assertFalse(queue)
        self.assertEqual({owner.e.actor: owner.state()['hp'] for owner in (x.b, moving, ally)}, before)
        statuses = x.a.state()['entry']['career_semantics']['0']['statuses']
        self.assertNotIn('shangshan_pursuit', statuses)
        row = x.b.state()['entry']['status']['player_control_layers']['suppression']
        self.assertEqual((row['source_actor'], row['source_flow']), (x.a.e.actor, 1304))
        x.a.dispatch(raw)
        x.flush(3, extra=extra)
        self.assertEqual(x.b.state()['entry']['status']['player_control_layers']['suppression'], row)
        self.assertFalse(queue)

        for owner, accepted in ((x.b, False), (moving, True)):
            prior = owner.state()
            owner.dispatch(request(HEGUANG, 1305, x.a.e.actor, actor=owner.e.actor, direction=180.))
            charged = owner.call(lambda: owner.c.world_mobs.casts.get((HEGUANG, 1305), {}).get('charged') is True)
            self.assertIs(charged, accepted)
            if not accepted:
                self.assertEqual(owner.state()['cooldowns'], prior['cooldowns'])
                self.assertEqual(owner.state()['powers'], prior['powers'])

    def test_xiaoye_paid_array_counter_suppresses_both_enemies_without_pursuit(self):
        from static.skill_semantics.test_player_combat_dafa import DafaTests

        x = self.x = fixture.PlayerCombatSessionTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        enemy, ally = extra = DafaTests.xiaoye_enemies(self)
        enemy.x = x.a.x + 400
        x.advance(.05, extra=extra)
        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, enemy, ally)}
        x.a.dispatch(request(18109501, 1301, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=extra)
        ready = x.a.call(lambda: x.a.c.fashion_summons.cooldowns.get((x.a.e.actor, 0), x.now))
        x.advance(max(0, ready - x.now) + .001, extra=extra)
        raw = request(SHANGSHAN, 1304, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(4, extra=extra)
        statuses = x.a.state()['entry']['career_semantics']['0']['statuses']
        self.assertTrue(statuses['shangshan_guard']['enhanced'])
        self.assertNotIn('shangshan_pursuit', statuses)
        first = {}
        for owner in (x.b, enemy):
            row = owner.state()['entry']['status'].get('player_control_layers', {}).get('suppression')
            self.assertIsNotNone(row, owner.events[-7:])
            self.assertEqual((row['source_actor'], row['source_flow']), (x.a.e.actor, 1304))
            first[owner.e.actor] = row
        self.assertFalse(self.pressure(ally))
        for owner in (x.b, enemy, ally):
            self.assertEqual(owner.state()['hp'], before[owner.e.actor])
        x.a.dispatch(raw)
        x.flush(3, extra=extra)
        for owner in (x.b, enemy):
            self.assertEqual(owner.state()['entry']['status']['player_control_layers']['suppression'], first[owner.e.actor])
