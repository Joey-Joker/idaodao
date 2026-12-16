"""剑履山河的原杀意入口、逐段范围与玩家受方事务。"""
import copy
import math
import struct
import unittest
from unittest.mock import patch

from cooldown_protocol import CooldownRow, decode_cooldown
from native_taibai_mechanics import FENGLEI, XP
from static.skill_semantics.test_player_combat_taibai_ordinary_area import TaibaiOrdinaryAreaTests
from static.world_mobs.test_world_mob_runtime import request


class TaibaiXpPlayerTests(unittest.TestCase):
    def prepare(self, *, sword=0, xp=1000, monsters=False, **kwargs):
        x = TaibaiOrdinaryAreaTests.prepare(self, **kwargs)
        if monsters:
            from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
            area = WujiAreaTests()
            area.x = x
            self.mobs = tuple(area.spawn(((x.a.x + 250, 3000),), hp=1000000).values())
        def ready():
            draft = copy.deepcopy(x.a.store.state)
            draft.powers[4] = (xp, 1000)
            x.a.store._commit(draft)
            x.a.effect.powers.update({4: (xp, 1000), 9: (sword, 5)})
            x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        x.flush(3, extra=self.extra)
        return x

    def cast(self, *, flow=4900, target=None):
        x = self.x
        raw = request(XP, flow, x.b.e.actor if target is None else target,
                      actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('spell'), result.get('flow')),
                         (True, XP, flow), (result, x.a.events[-12:]))
        return raw

    def pump(self, seconds=7.):
        for _ in range(round(seconds / .1)):
            self.x.advance(.1, extra=self.extra)
            self.x.flush(3, extra=self.extra)

    def jobs(self, flow=4900):
        return sorted((job for job in self.x.service.transfers.jobs.values()
                       if job.request.key.startswith(f'taibai-xp:{flow}:')),
                      key=lambda job: (job.request.payload['source']['facts']['ordinal'], job.request.target.actor))

    def test_original_player_request_pays_once_and_keeps_six_damage_stages(self):
        x = self.prepare(sword=5)
        before = x.b.state()['hp']
        raw = self.cast()
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.assertEqual(x.a.state()['powers'][9], (5, 5))
        self.pump()
        jobs = self.jobs()
        self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in jobs], [1, 2, 3, 4, 6, 7], x.a.events[-12:])
        self.assertEqual([j.ack.value['plan']['skill_id'] for j in jobs],
                         [16400001, 16400002, 16400003, 16400004, 16400013, 16400014])
        self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
        self.assertTrue(all(j.ack.value['plan']['damage'] > 0 for j in jobs))
        self.assertLess(x.b.state()['hp'][0], before[0])
        for job in jobs:
            modifier = job.request.payload['source']['career']
            self.assertEqual(modifier['external_attack_factor'], 1.1)
        saved = (x.b.state()['hp'], x.b.state()['powers'][3], x.a.state()['powers'][4])
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], x.b.state()['powers'][3], x.a.state()['powers'][4]), saved)

    def test_fifth_stage_installs_original_public_cooldown_and_keeps_combo(self):
        x = self.prepare(sword=5)
        flow = 4971
        actor = x.a.e.actor
        first_reply = x.a.dispatch(request(XP, flow, x.b.e.actor, actor=actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))

        def group_source(group):
            return x.a.call(lambda: x.a.c.fashion_summons.shared_group_sources.get((actor, group)))

        def next_phase():
            delay = x.a.call(lambda: x.a.e.next_paid_phase_delay(include_due=True))
            x.advance(max(.001, delay + .00001))
            x.flush(3)

        for index, (skill, duration) in enumerate(((16400001, 555), (16400002, 533),
                                                   (16400003, 666), (16400004, 600), (16400015, 2500))):
            if index:
                next_phase()
            source = group_source(0)
            self.assertIsNotNone(source, (skill, x.a.events[-8:]))
            self.assertEqual((source[0], source[2]), (skill, duration))
            self.assertAlmostEqual(source[1] - x.now, duration / 1000, delta=.001)
        self.assertEqual(group_source(93)[::2], (16400001, 20000))
        rows = [row for p in [*first_reply, *x.sent[actor]] if int.from_bytes(p[4:8], 'big') == 0x4269
                for row in decode_cooldown(p)[1]]
        self.assertIn(CooldownRow(0, 0, 2500, 2500), rows)
        self.assertIn(CooldownRow(0, 93, 20000, 20000), rows)

        x.advance(.1)
        wind = request(FENGLEI, 4979, x.b.e.actor, actor=actor, direction=0.)
        x.a.dispatch(wind)
        x.flush(3)
        self.assertFalse(x.a.call(lambda: x.a.c.world_mobs.casts.get((FENGLEI, 4979), {}).get('charged')))
        self.assertEqual(x.a.call(lambda: x.a.e.pending['plan']['spell']), XP)
        expiry = group_source(0)[1]
        x.advance(expiry - x.now - .01)
        self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), 5)
        self.assertEqual(group_source(0)[0], 16400015)
        buffs = x.a.state()['entry']['buffs'][str(actor)]
        bind = buffs['1002']
        combo = buffs['1024']
        self.assertEqual((bind['source'], combo['source']), (actor, actor))
        self.assertAlmostEqual(bind['until'] - expiry, .5, delta=.001)
        self.assertEqual(bind['until'], combo['until'])
        position = x.a.call(lambda: tuple(x.a.c.movement.position))
        walked = (position[0] + 75, *position[1:])
        body = struct.pack('>iiiB', *walked)
        x.a.request(0xc, body)
        self.assertEqual(x.a.call(lambda: tuple(x.a.c.movement.position)), position)

        next_phase()
        self.assertEqual(group_source(0)[::2], (16400013, 733))
        x.a.request(0xc, body)
        self.assertEqual(x.a.call(lambda: tuple(x.a.c.movement.position)), position)
        next_phase()
        self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in self.jobs(flow)
                          if j.target_committed and j.ack.accepted and j.ack.value['hit']], [1, 2, 3, 4, 6, 7])
        self.assertFalse({'1002', '1024'} & x.a.state()['entry']['buffs'].get(str(actor), {}).keys())
        x.a.request(0xc, body)
        self.assertEqual(x.a.call(lambda: tuple(x.a.c.movement.position)), walked)

    def test_fifth_buffs_wait_for_store_and_have_full_lifetime_after_slow_retry(self):
        import native_entry_world

        x = self.prepare(xp=500)
        flow = 4974
        actor = x.a.e.actor
        raw = self.cast(flow=flow)
        for index in range(2, 5):
            delay = x.a.call(lambda: x.a.e.next_paid_phase_delay(include_due=True))
            x.advance(delay + .00001)
            x.flush(3)
            self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), index)
        delay = x.a.call(lambda: x.a.e.next_paid_phase_delay(include_due=True))
        original_save = x.a.store._commit
        original_accept = native_entry_world._accept
        attempts = []

        def read_buffs():
            return x.a.state()['entry']['buffs'].get(str(actor), {})

        def buff_packets():
            return [p for p in x.sent[actor] if len(p) >= 49
                    and int.from_bytes(p[4:8], 'big') == 0x161
                    and int.from_bytes(p[12:20], 'big') == actor
                    and int.from_bytes(p[24:28], 'big') in (1002, 1024)]

        def fail_once_then_wait(draft):
            self.assertEqual(draft.powers[4], x.a.store.state.powers[4])
            if not attempts:
                attempts.append('first')
                raise OSError('剑履第五段保存暂缓')
            attempts.append('retry')
            x.now += .8
            return original_save(draft)

        def accept_fifth(owner, packet):
            phase = x.a.e.authorize(packet) if owner is x.a.c.world_mobs else None
            if phase is not None and phase['skill'] == 16400015:
                with patch.object(x.a.store, '_commit', side_effect=fail_once_then_wait):
                    return original_accept(owner, packet)
            return original_accept(owner, packet)

        with patch.object(native_entry_world, '_accept', side_effect=accept_fifth):
            x.advance(delay + .00001)
            x.flush(3)
            self.assertEqual(attempts, ['first'])
            self.assertEqual(read_buffs(), {})
            self.assertEqual(buff_packets(), [])
            x.advance(.26)
            x.flush(3)
        self.assertEqual(attempts, ['first', 'retry'])
        rows = read_buffs()
        for key in ('1002', '1024'):
            self.assertAlmostEqual(rows[key]['until'] - x.now, 3., delta=.001)
        packets = buff_packets()
        self.assertEqual([(int.from_bytes(p[24:28], 'big'), int.from_bytes(p[41:45], 'big'))
                          for p in packets], [(1002, 3000), (1024, 3000)])
        self.assertEqual(packets[0][48:52], bytes((1, 12, 0, 1)))
        paid = x.a.state()['powers'][4]
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(read_buffs(), rows)
        self.assertEqual(buff_packets(), packets)
        self.assertEqual(x.a.state()['powers'][4], paid)

    def test_fifth_combo_is_removed_when_original_mobility_skill_is_accepted(self):
        from native_buff_protocol import build_buff_remove

        x = self.prepare(sword=5)
        flow = 4975
        actor = x.a.e.actor
        self.cast(flow=flow)
        for index in range(2, 6):
            delay = x.a.call(lambda: x.a.e.next_paid_phase_delay(include_due=True))
            x.advance(delay + .00001)
            x.flush(3)
            self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), index)

        before = x.a.state()['entry']['buffs'][str(actor)]
        roll = request(1107005, 4976, 0, actor=actor, direction=0.)
        reply = x.a.dispatch(roll)
        x.flush(3)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('spell'), result.get('flow'), result.get('accepted')),
                         (1107005, 4976, True), result)
        after = x.a.state()['entry']['buffs'][str(actor)]
        self.assertIn(build_buff_remove(actor, 1024, before['1024']['serial']), reply)
        self.assertNotIn('1024', after)
        self.assertEqual(after['1002'], before['1002'])
        self.assertFalse(x.a.call(lambda: x.a.e.pending and x.a.e.pending['plan']['spell'] == XP))
        self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in self.jobs(flow)],
                         [1, 2, 3, 4])

    def test_fifth_combo_is_interrupted_by_committed_original_player_binds(self):
        from native_player_combat_skills import RUMENG
        from native_player_combat_tianxiang_curtain import STATUS
        from native_tianxiang_mechanics import CURTAIN
        from static.skill_semantics import test_player_combat_session as fixture

        for skill, career in ((RUMENG, 9), (CURTAIN, 7)):
            with self.subTest(skill=skill):
                self.x = x = fixture.PlayerCombatSessionTests()
                self.extra = ()
                self.addCleanup(x.doCleanups)
                x.setUp(careers=(1, career))
                x.duel()
                flow = 4977

                def fund():
                    draft = copy.deepcopy(x.a.store.state)
                    draft.powers[4] = (500, 1000)
                    x.a.store._commit(draft)
                    x.a.effect.powers[4] = (500, 1000)
                    x.a.c.fashion_youyu.publish_current()

                x.a.call(fund)
                x.flush(3)
                incoming = request(skill, 4978, x.a.e.actor, actor=x.b.e.actor, direction=math.pi)
                self.cast(flow=flow)
                for index in range(2, 6):
                    delay = x.a.call(lambda: x.a.e.next_paid_phase_delay(include_due=True))
                    x.advance(delay + .00001)
                    x.flush(3)
                    self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), index)
                    if skill == CURTAIN and index == 2:
                        x.b.dispatch(incoming)
                        curtain_due = x.b.state()['entry']['status'][STATUS]['until']

                buffs = x.a.state()['entry']['buffs'][str(x.a.e.actor)]
                if skill == RUMENG:
                    x.b.dispatch(incoming)
                    with patch.object(x.a.store, '_commit', side_effect=OSError('入梦引受方保存暂缓')):
                        x.advance(.95)
                    job, = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('rumeng:')]
                    self.assertFalse(job.target_committed)
                    self.assertEqual(x.a.call(lambda: x.a.e.pending['plan']['spell']), XP)
                    self.assertNotIn('bind', x.a.state()['entry']['status'].get('player_control_layers', {}))
                    x.advance(.3)
                    self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['applied'])
                else:
                    self.assertGreater(curtain_due, x.now)
                    x.advance(curtain_due - x.now + .05)
                x.flush(3)

                state = x.a.state()['entry']
                self.assertEqual(state['status']['player_control_layers']['bind']['source'], skill)
                self.assertIsNone(x.a.call(lambda: x.a.e.pending))
                self.assertLess(x.now, buffs['1024']['until'])
                self.assertEqual(state['buffs'][str(x.a.e.actor)], buffs)
                x.advance(3.1)
                x.flush(3)
                self.assertEqual([job.request.payload['source']['facts']['ordinal'] for job in self.jobs(flow)],
                                 [1, 2, 3, 4])
                self.doCleanups()

    def test_paid_first_stage_dispatches_before_the_next_martial_input(self):
        x = self.prepare()
        xp_flow, wind_flow = 4971, 4979
        actor, target = x.a.e.actor, x.b.e.actor
        raw = request(XP, xp_flow, target, actor=actor, direction=0.)
        reply = x.a.dispatch(raw)
        phases = [int.from_bytes(packet[12:16], 'big') for packet in reply
                  if int.from_bytes(packet[4:8], 'big') == 0x15f
                  and int.from_bytes(packet[33:35], 'big') == xp_flow]
        self.assertEqual(phases, [XP, 16400001])

        x.a.dispatch(request(FENGLEI, wind_flow, target, actor=actor, direction=0.))
        x.flush(4)
        self.assertFalse(x.a.call(lambda: x.a.c.world_mobs.casts.get((FENGLEI, wind_flow), {}).get('charged')))
        self.assertEqual(x.a.call(lambda: x.a.e.pending['plan']['spell']), XP)
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in self.jobs(xp_flow)
                          if j.target_committed and j.ack.accepted and j.ack.value['hit']], [1])

    def test_first_stage_store_failure_retries_without_a_second_xp_payment(self):
        x = self.prepare()
        flow = 4971
        commit = x.a.store._commit
        attempts = []

        def reject_first_phase(draft):
            pending = x.a.e.pending
            if pending and pending['plan']['spell'] == XP and pending['index'] == 1:
                attempts.append(pending['index'])
                raise OSError('剑履山河首段保存暂缓')
            return commit(draft)

        before = x.b.state()['hp']
        with patch.object(x.a.store, '_commit', side_effect=reject_first_phase):
            self.cast(flow=flow)
        self.assertEqual(attempts, [1])
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.assertEqual(x.b.state()['hp'], before)
        self.assertFalse(self.jobs(flow))
        x.advance(.3)
        x.flush(4)
        first, = self.jobs(flow)
        self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], before[0])
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))

    def test_native_root_repeat_uses_the_paid_sequence_after_public_cooldown(self):
        x = self.prepare(xp=500)
        self.cast(flow=4980)
        actor, target = x.a.e.actor, x.b.e.actor
        x.advance(.54)
        early = request(XP, 4981, target, actor=actor, direction=0.)
        x.a.dispatch(early)
        self.assertFalse(x.a.call(lambda: x.a.e.last_result['accepted']))
        self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), 1)

        x.now += .02
        # 报告当前位置，保留下一次轮询给这条先到的原格式续发。
        x.a.call(x.a.sample)
        x.b.call(x.b.sample)
        original_repeat = request(XP, 4982, target, actor=actor, direction=0.)
        reply = x.a.dispatch(original_repeat)
        continuation = x.a.call(lambda: x.a.e.last_result)
        self.assertTrue(continuation['accepted'] and continuation['continuation'])
        stages = [(int.from_bytes(p[12:16], 'big'), int.from_bytes(p[33:35], 'big'))
                  for p in reply if len(p)>=38 and int.from_bytes(p[4:8], 'big')==0x15f]
        self.assertEqual(stages, [(16400002, 4980)])
        x.a.dispatch(original_repeat)
        x.flush(4)
        self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), 2)
        self.assertEqual(x.a.state()['powers'][4], (0, 1000))
        self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in self.jobs(4980)
                          if j.target_committed and j.ack.accepted and j.ack.value['hit']], [1, 2])

    def test_automatic_continuations_follow_each_paid_group0_and_merge_native_repeat(self):
        x = self.prepare(xp=500)
        flow = 4983
        actor, target = x.a.e.actor, x.b.e.actor
        self.cast(flow=flow)
        stages = ((16400001, 555), (16400002, 533), (16400003, 666), (16400004, 600),
                  (16400015, 2500), (16400013, 733), (16400014, 500))

        for ordinal, (skill, milliseconds) in enumerate(stages, 1):
            group = x.a.call(lambda: x.a.c.fashion_summons.shared_group_sources[(actor, 0)])
            self.assertEqual((group[0], group[2]), (skill, milliseconds))
            if ordinal > 1:
                previous_xp = x.a.state()['powers'][4]
                existing_jobs = self.jobs(flow)
                repeat = request(XP, 5000 + ordinal, target, actor=actor, direction=0.)
                self.assertEqual(x.a.dispatch(repeat), [])
                self.assertTrue(x.a.call(lambda: x.a.e.last_result['already_released']))
                self.assertEqual(x.a.dispatch(repeat), [])
                self.assertEqual(x.a.state()['powers'][4], previous_xp)
                self.assertEqual(self.jobs(flow), existing_jobs)
                self.assertNotIn((XP, 5000 + ordinal), x.a.call(lambda: x.a.c.world_mobs.casts))
            x.advance(group[1] - x.now - .001)
            self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), ordinal)
            x.advance(.002)
            x.flush(3)
            if ordinal < len(stages):
                self.assertEqual(x.a.call(lambda: x.a.e.pending['index']), ordinal + 1)
            else:
                self.assertIsNone(x.a.call(lambda: x.a.e.pending))

        self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in self.jobs(flow)
                          if j.target_committed and j.ack.accepted and j.ack.value['hit']], [1, 2, 3, 4, 6, 7])

    def test_public_players_and_npc_share_each_original_damage_stage(self):
        for selection in ('player', 'npc', 'none'):
            with self.subTest(selection=selection):
                x = self.prepare(public=True, monsters=True)
                npc, = self.mobs
                before = x.a.state()['mobs']['mobs'][npc]['hp'][0]
                target = {'player': x.b.e.actor, 'npc': npc, 'none': 0}[selection]
                self.cast(target=target)
                self.assertEqual(x.a.state()['powers'][4], (500, 1000))
                self.pump()
                jobs = self.jobs()
                self.assertEqual(len(jobs), 12, x.a.events[-12:])
                self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
                for actor in (x.b.e.actor, self.extra[0].e.actor):
                    self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in jobs
                                      if j.request.target.actor == actor], [1, 2, 3, 4, 6, 7])
                self.assertLess(x.a.state()['mobs']['mobs'][npc]['hp'][0], before)
                ledger, = [row for row in x.a.state()['entry']['status']['career_sequence_hits'].values()
                           if row['root'] == XP and row['flow'] == 4900]
                self.assertEqual(set(ledger['stages']), {'1', '2', '3', '4', '6', '7'})
                self.assertTrue(all(any(key.startswith(f'{npc}:') for key in stage['targets'])
                                    for stage in ledger['stages'].values()))
                self.doCleanups()

    def test_original_sector_and_round_distance_boundaries(self):
        for offset, expected in ((500, [1, 2, 3, 4, 6, 7]),
                                 (600, [1, 2, 3, 4, 6, 7]),
                                 (601, [3, 4, 6, 7]), (-400, [7])):
            with self.subTest(offset=offset):
                x = self.prepare()
                x.b.x = x.a.x + offset
                x.b.call(x.b.sample)
                x.flush(3)
                self.cast(target=0)
                self.pump()
                jobs = self.jobs()
                self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in jobs], expected,
                                 x.a.events[-12:])
                self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
                self.doCleanups()

    def test_insufficient_xp_and_payment_failure_preserve_resources_then_retry(self):
        x = self.prepare(xp=499)
        before = (x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp'])
        x.a.dispatch(request(XP, 4900, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertFalse(x.a.call(lambda: x.a.e.last_result.get('accepted', False)))
        self.assertEqual((x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp']), before)
        self.assertFalse(self.jobs())
        self.doCleanups()
        x = self.prepare(xp=500)
        before = (x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp'])
        with patch.object(x.a.store, '_commit', side_effect=OSError('剑履山河付款暂缓')):
            x.a.dispatch(request(XP, 4900, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertEqual((x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp']), before)
        self.assertFalse(self.jobs())
        self.cast(flow=4901)
        self.assertEqual(x.a.state()['powers'][4], (0, 1000))
        self.pump()
        self.assertEqual(len(self.jobs(4901)), 6)
        self.assertTrue(all(j.target_committed for j in self.jobs(4901)))

    def test_second_receiver_retry_preserves_completed_player_and_npc(self):
        x = self.prepare(public=True, monsters=True)
        rival, = self.extra
        before = rival.state()['hp']
        with patch.object(rival.store, '_commit', side_effect=OSError('剑履山河第二受方暂缓')):
            raw = self.cast()
            for _ in range(20):
                self.pump(.1)
                if len(self.jobs()) == 2:
                    break
            first, second = self.jobs()
            self.assertTrue(first.target_committed and first.ack.accepted)
            self.assertFalse(second.target_committed)
            saved = (x.b.state()['hp'], x.a.state()['mobs']['mobs'][self.mobs[0]]['hp'])
            self.pump(.2)
            self.assertEqual((x.b.state()['hp'], x.a.state()['mobs']['mobs'][self.mobs[0]]['hp']), saved)
            self.assertEqual(rival.state()['hp'], before)
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 12, x.a.events[-12:])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in jobs))
        self.assertEqual(len({(j.request.payload['source']['facts']['ordinal'], j.request.target.actor)
                              for j in jobs}), 12)
        saved = (x.b.state()['hp'], rival.state()['hp'], x.a.state()['powers'][4])
        x.a.dispatch(raw)
        x.flush(4, extra=self.extra)
        self.assertEqual((x.b.state()['hp'], rival.state()['hp'], x.a.state()['powers'][4]), saved)

    def test_actual_misses_do_not_damage_or_refund_paid_xp(self):
        x = self.prepare()
        def evade():
            x.b.e.state['status'].setdefault('career_effect_leases', {})['xp-miss'] = dict(
                target=x.b.e.actor, scope=x.b.e.scope, source=XP, kind='stats',
                until=x.now + 20, modifiers={'evasion_add': 1000}, generation=None)
            x.b.c.fashion_youyu.publish_current()
        x.b.call(evade)
        before = x.b.state()['hp']
        self.cast()
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 6)
        self.assertTrue(all(j.target_committed and j.ack.accepted and not j.ack.value['hit'] for j in jobs))
        self.assertEqual(x.b.state()['hp'], before)
        self.assertLess(x.a.state()['powers'][4][0], 520)

    def test_selected_player_departure_keeps_remaining_npc_stages(self):
        x = self.prepare(monsters=True)
        self.cast()
        for _ in range(20):
            self.pump(.1)
            if self.jobs() and self.jobs()[0].status == 'settled':
                break
        self.assertEqual(len(self.jobs()), 1, x.a.events[-12:])
        before = x.b.state()['hp']
        npc_before = x.a.state()['mobs']['mobs'][self.mobs[0]]['hp'][0]
        x.b.x = x.a.x + 2000
        x.b.call(x.b.sample)
        x.flush(3)
        self.pump()
        self.assertEqual(len(self.jobs()), 1)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertLess(x.a.state()['mobs']['mobs'][self.mobs[0]]['hp'][0], npc_before)

    def test_ending_duel_after_first_stage_stops_later_player_damage(self):
        x = self.prepare()
        self.cast()
        for _ in range(20):
            self.pump(.1)
            if self.jobs() and self.jobs()[0].status == 'settled':
                break
        self.assertEqual(len(self.jobs()), 1)
        before = x.b.state()['hp']
        x.a.call(lambda: x.service.relations.finish(x.a.c.player_combat.lease, 'xp_test_end'))
        self.pump()
        self.assertEqual(len(self.jobs()), 1)
        self.assertEqual(x.b.state()['hp'], before)

    def test_hidden_stages_cannot_create_damage_or_spend_xp(self):
        x = self.prepare()
        before = (x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp'])
        for flow, skill in enumerate((16400001, 16400015, 16400014), 4910):
            x.a.dispatch(request(skill, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        self.assertEqual((x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp']), before)
        self.assertFalse(self.jobs())

    def test_expired_failed_stage_is_not_replayed_by_later_successful_stages(self):
        x = self.prepare()
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('剑履山河受方持续失败')):
            raw = self.cast()
            for _ in range(20):
                self.pump(.1)
                if self.jobs():
                    break
            first, = self.jobs()
            deadline = first.request.deadline
            x.advance(deadline - x.now + .1, extra=self.extra)
            x.flush(3, extra=self.extra)
            self.assertFalse(first.target_committed)
            self.assertEqual(x.b.state()['hp'], before)
        self.pump()
        jobs = self.jobs()
        self.assertTrue(first.status == 'settled' and not first.target_committed)
        committed = [j for j in jobs if j.target_committed]
        self.assertTrue(committed)
        self.assertTrue(all(j.ack.accepted and j.request.payload['source']['facts']['ordinal'] > 1 for j in committed))
        self.assertEqual(before[0] - x.b.state()['hp'][0], sum(j.ack.value['plan']['damage'] for j in committed))
        self.assertTrue(x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None))
        saved = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], saved)
        self.assertLess(x.a.state()['powers'][4][0], 530)

    def test_xiaoye_six_stages_score_only_committed_damage(self):
        from static.skill_semantics.test_player_combat_session import start_xiaoye
        x = self.prepare()
        start_xiaoye(x)
        before = x.b.state()['hp'][0]
        raw = self.cast()
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 6, x.a.events[-12:])
        self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
        damage = sum(j.ack.value['plan']['damage'] for j in jobs)
        self.assertEqual(before - x.b.state()['hp'][0], damage)
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), damage)
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), damage)

    def test_league_six_stages_exclude_ally_and_record_actual_damage(self):
        import family_league as league
        from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests
        x = self.prepare()
        ally, week, wall, instance, _, _ = x.prepare_league(third_is_opponent=False)
        self.extra = (ally,)
        wall[0] = week + league.FIRST_START
        x.advance(.05, extra=self.extra)
        for owner in (x.b, ally):
            HeguangDriverTests.set_target_health(self, owner)
        x.flush(3, extra=self.extra)
        before, ally_before = x.b.state()['hp'][0], ally.state()['hp']
        raw = self.cast()
        self.assertEqual(x.a.state()['powers'][4], (500, 1000))
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 6, x.a.events[-12:])
        self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
        self.assertEqual({j.request.target.actor for j in jobs}, {x.b.e.actor})
        damage = sum(j.ack.value['plan']['damage'] for j in jobs)
        self.assertEqual(before - x.b.state()['hp'][0], damage)
        self.assertEqual(ally.state()['hp'], ally_before)
        ledger = x.b.call(lambda: x.b.store.state.social['league_hits'][str(instance)]['sources'])
        self.assertEqual(ledger[f'{x.a.e.actor:016x}'], [damage, 0])
        x.a.dispatch(raw)
        x.flush(3, extra=self.extra)
        self.assertEqual(x.b.state()['hp'][0], before - damage)

