"""苍龙出水沿原范围、位移和受方回执的离线回归。"""
import copy
import struct
import unittest
from unittest.mock import patch

from native_taibai_mechanics import CANGLONG, FENGLEI, YULUO
from static.skill_semantics.test_player_combat_taibai_ordinary_area import TaibaiOrdinaryAreaTests
from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests
from static.world_mobs.test_world_mob_runtime import request


class CanglongPlayerTests(unittest.TestCase):
    def prepare(self, knack=None, **kwargs):
        x = TaibaiOrdinaryAreaTests.prepare(self, knack, **kwargs)
        x.a.request(0xc, struct.pack('>iiiB', x.a.x, x.a.y, 1500, 0))
        return x

    def pump(self, seconds):
        x = self.x
        for _ in range(round(seconds / .05)):
            PlayerWeimingTests.ground(x)
            def answer_return():
                service = getattr(x.a.e, '_career_taibai_return', None)
                if service is not None:
                    for job in list(service.motion.jobs.values()):
                        self.assertTrue(x.a.terrain.receive(dict(
                            kind='npc_height_result', request_id=job.ticket,
                            scene=job.authority.scope[2], actor=str(job.authority.scope[0]),
                            map_id=job.authority.scope[1],
                            points=[dict(q, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                                    for q in job.points])))
            x.a.call(answer_return)
            x.advance(.05, extra=self.extra)
            x.flush(2, extra=self.extra)

    def cast(self, flow=4710, *, target=None):
        x = self.x
        raw = request(CANGLONG, flow, x.b.e.actor if target is None else target,
                      actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('spell'), result.get('flow')),
                         (True, CANGLONG, flow), (result, x.a.events[-8:]))
        return raw

    def jobs(self, flow=4710):
        return [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'taibai-canglong:{flow}:')]

    def test_duel_original_rectangle_damages_player_and_grants_hit_windows(self):
        x = self.prepare()
        hp = x.b.state()['hp']
        raw = self.cast()
        self.pump(.5)
        job, = self.jobs()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
        self.assertLess(x.b.state()['hp'][0], hp[0])
        self.assertEqual(job.ack.value['plan']['skill_id'], CANGLONG)
        statuses = x.a.state()['entry']['career_semantics']['1']['statuses']
        self.assertEqual(statuses['canglong_fenglei']['range_add_cm'], 500)
        self.assertEqual(statuses['canglong_yuluo']['damage_multiplier'], 1.5)
        before = copy.deepcopy((x.b.state()['hp'], statuses, x.a.state()['cooldowns']))
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], x.a.state()['entry']['career_semantics']['1']['statuses'],
                          x.a.state()['cooldowns']), before)

    def test_wuqu_public_two_players_and_npc_reduce_cooldown_once(self):
        from native_skill_cooldowns import binding
        x = self.prepare((36702, 16103100), public=True, monsters=True)
        before = {actor: x.a.state()['mobs']['mobs'][actor]['hp'][0] for actor in self.mobs}
        raw = self.cast()
        initial = x.a.state()['cooldowns'][binding(CANGLONG)['cd_id']]
        self.pump(.5)
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2)
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
            self.assertEqual(job.ack.value['source_modifiers']['dingli_factor'], 1.5)
        self.assertEqual(x.a.state()['cooldowns'][binding(CANGLONG)['cd_id']], initial - 2)
        for actor in self.mobs:
            self.assertLess(x.a.state()['mobs']['mobs'][actor]['hp'][0], before[actor])
        x.a.dispatch(raw)
        x.flush(4, extra=self.extra)
        self.assertEqual(x.a.state()['cooldowns'][binding(CANGLONG)['cd_id']], initial - 2)

    def test_qisha_player_hit_keeps_fenglei_cooldown_and_npc_hit_resets(self):
        for monsters in (False, True):
            with self.subTest(monsters=monsters):
                x = self.prepare((36703, 16103200), monsters=monsters)
                deadline = x.now + 20
                x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({FENGLEI: deadline}))
                self.cast()
                self.pump(.5)
                job, = self.jobs()
                self.assertTrue(job.target_committed and job.ack.value['hit'], job.ack)
                actual = x.a.state()['cooldowns'][FENGLEI]
                if monsters:
                    self.assertLessEqual(actual, x.now)
                else:
                    self.assertEqual(actual, deadline)
                self.doCleanups()

    def test_pojun_original_scalar_is_tripled_once(self):
        from native_dungeon_damage import _raw_node
        x = self.prepare((36704, 16103300))
        base = x.a.call(lambda: _raw_node(x.a.e.profile['_career_enhancement']['original_rows'][str(CANGLONG)]))
        self.cast()
        self.pump(.5)
        job, = self.jobs()
        self.assertTrue(job.target_committed and job.ack.value['hit'], job.ack)
        fields = job.request.payload['source']['caster']['skill_catalog']['nodes'][str(CANGLONG)]['fields']
        self.assertEqual(fields['m_nLifeDamageValue'], int(base['fields']['m_nLifeDamageValue'] * 3))
        for key in ('m_fLifeDamageFactor', 'm_fLifeDamageParam'):
            self.assertAlmostEqual(fields[key], base['fields'][key] * 3, places=5)
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1.)

    def test_receiver_store_failure_defers_hit_windows_and_retry_commits_once(self):
        x = self.prepare((36702, 16103100))
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('苍龙受方保存暂缓')):
            raw = self.cast()
            initial = x.a.state()['cooldowns'][CANGLONG]
            self.pump(.5)
            receiver=x.b.state()
            self.assertEqual(receiver['hp'], before)
            self.assertFalse({'1004','1005'} & receiver['entry']['buffs'].get(str(x.b.e.actor),{}).keys())
            self.assertNotIn('canglong_fenglei', x.a.state()['entry']['career_semantics']['1']['statuses'])
            self.assertEqual(x.a.state()['cooldowns'][CANGLONG], initial)
        self.pump(.3)
        job, = self.jobs()
        self.assertTrue(job.target_committed and job.ack.value['hit'], job.ack)
        self.assertEqual(x.a.state()['cooldowns'][CANGLONG], initial - 2)
        statuses = x.a.state()['entry']['career_semantics']['1']['statuses']
        self.assertAlmostEqual(statuses['canglong_fenglei']['until'] - job.ack.value['plan']['quoted_at'], 3)
        self.assertAlmostEqual(statuses['canglong_yuluo']['until'] - job.ack.value['plan']['quoted_at'], 1)
        receiver=x.b.state()
        buffs=receiver['entry']['buffs'][str(x.b.e.actor)]
        native=(buffs['1004'],buffs['1005'])
        self.assertEqual([row['original_lifetime_literal'] for row in native],[900,1000])
        self.assertTrue(all(row['source']==x.a.e.actor for row in native))
        self.assertAlmostEqual(native[1]['until']-native[0]['until'],.1)
        after = copy.deepcopy((receiver['hp'], x.a.state()['entry']['career_semantics']['1']['statuses'], native))
        x.a.dispatch(raw)
        x.flush(4)
        receiver=x.b.state()
        buffs=receiver['entry']['buffs'][str(x.b.e.actor)]
        self.assertEqual((receiver['hp'], x.a.state()['entry']['career_semantics']['1']['statuses'],
                          (buffs['1004'],buffs['1005'])), after)

    def test_actual_player_miss_grants_no_hit_windows_speed_or_cd_reduction(self):
        x = self.prepare((36702, 16103100))
        def evade():
            e = x.b.e
            e.state['status'].setdefault('career_effect_leases', {})['fixture-evasion'] = dict(
                target=e.actor, scope=e.scope, source=CANGLONG, kind='stats',
                until=x.now + 10, modifiers={'evasion_add': 1000}, generation=None)
            x.b.c.fashion_youyu.publish_current()
        x.b.call(evade)
        hp = x.b.state()['hp']
        self.cast()
        initial = x.a.state()['cooldowns'][CANGLONG]
        self.pump(.5)
        job, = self.jobs()
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertFalse(job.ack.value['hit'])
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertEqual(x.a.state()['cooldowns'][CANGLONG], initial)
        state = x.a.state()['entry']
        self.assertNotIn('canglong_fenglei', state['career_semantics']['1']['statuses'])
        self.assertFalse(any(tag.endswith(':longzhu.speed') for tag in state['status']['career_effect_leases']))
        self.assertFalse({'1004','1005'} & x.b.state()['entry']['buffs'].get(str(x.b.e.actor),{}).keys())

    def test_defender_control_checks_block_and_superarmor(self):
        for armor, remaining in ((False,100000),(False,1),(True,100000)):
            with self.subTest(armor=armor,remaining=remaining):
                x = self.prepare()
                def configure():
                    e = x.b.e
                    e.state['status'].setdefault('career_effect_leases', {})['fixture-defense'] = dict(
                        target=e.actor, scope=e.scope, source=CANGLONG, generation=None,
                        until=x.now+10, kind='superarmor' if armor else 'stats',
                        modifiers={} if armor else {'block_rate_add': 1000})
                    x.b.effect.powers[3]=(remaining,100000)
                    x.b.c.fashion_youyu.publish_current()
                x.b.call(configure)
                with patch('native_dungeon_damage._roll', return_value=.25):
                    self.cast()
                    self.pump(.5)
                job, = self.jobs()
                hit, = job.ack.value['plan']['hits']
                receiver = x.b.state()
                self.assertTrue(job.target_committed and hit['hit'])
                self.assertGreater(hit['damage'],0)
                self.assertEqual(hit['blocked'],not armor)
                broken=receiver['powers'][3][0]==0
                self.assertEqual(broken,remaining==1)
                buffs=receiver['entry']['buffs'].get(str(x.b.e.actor),{})
                self.assertEqual({'1004','1005'} & buffs.keys(),{'1004','1005'} if broken else set())
                self.doCleanups()

    def test_canglong_eagle_uses_original_clear_after_unblocked_hit(self):
        x = self.prepare()
        eagle=1114001
        self.assertTrue(x.b.call(lambda:x.b.e.handles(eagle)))
        x.b.call(lambda:x.b.effect.powers.update({3:(100000,100000)}))
        self.cast()
        self.pump(.3)
        job, = self.jobs()
        receiver=x.b.state()
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertGreater(receiver['powers'][3][0],0)
        self.assertFalse(job.ack.value['plan']['hits'][0]['blocked'])
        self.assertTrue({'1004','1005'} <= receiver['entry']['buffs'][str(x.b.e.actor)].keys())
        x.b.dispatch(request(eagle,4771,0,actor=x.b.e.actor,direction=0.))
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']),x.b.events[-8:])
        self.pump(.3)
        buffs=x.b.state()['entry']['buffs'][str(x.b.e.actor)]
        self.assertFalse({'1004','1005'} & buffs.keys())
        self.assertIn('11004',buffs)

    def test_empty_selection_uses_shifted_rectangle_at_both_boundaries(self):
        for inside, outside in ((-200, -201), (1800, 1801)):
            with self.subTest(inside=inside):
                x = self.prepare(public=True)
                rival, = self.extra
                x.b.x = x.a.x + inside
                rival.x = x.a.x + outside
                for target in (x.b, rival):
                    target.call(target.sample)
                inside_hp, outside_hp = (target.state()['hp'] for target in (x.b, rival))
                self.cast(target=0)
                self.pump(.5)
                job, = self.jobs()
                self.assertEqual(job.request.target.actor, x.b.e.actor)
                self.assertTrue(job.target_committed and job.ack.value['hit'], job.ack)
                geometry = job.request.payload['source']['facts']['area_geometry']
                self.assertEqual((geometry['range'], geometry['width'], geometry['distanceOffset']),
                                 (2000, 400, -200))
                self.assertLess(x.b.state()['hp'][0], inside_hp[0])
                self.assertEqual(rival.state()['hp'], outside_hp)
                self.doCleanups()

    def test_source_new_position_keeps_cast_origin_rectangle(self):
        x = self.prepare()
        origin = x.a.x
        self.cast()
        x.a.x += 1000
        x.a.call(x.a.sample)
        self.pump(.5)
        job, = self.jobs()
        self.assertTrue(job.target_committed and job.ack.value['hit'], (job.ack, x.a.events[-10:]))
        facts = job.request.payload['source']['facts']
        self.assertEqual(facts['position'][0], origin)
        self.assertEqual(facts['area_origin'][0], origin)
        self.assertEqual(facts['area_geometry']['center'][0], origin)

    def test_speed_original_packet_increases_and_expires_after_five_seconds(self):
        from static.skill_semantics.test_taibai_longzhu_support_contract import TaibaiLongzhuSupportTests
        x = self.prepare()
        with patch.object(x.a, 'send', wraps=x.a.send) as sender:
            self.cast()
            self.pump(.5)
            packets = [call.args[0] for call in sender.call_args_list]
            self.assertIn(750, TaibaiLongzhuSupportTests.speeds(self, packets))
            lease = next(v for k, v in x.a.state()['entry']['status']['career_effect_leases'].items()
                         if k.endswith(':longzhu.speed'))
            self.assertEqual(lease['modifiers']['speed_multiplier'], 1.5)
            x.advance(lease['until'] - x.now + .3)
            x.flush(4)
            packets = [call.args[0] for call in sender.call_args_list]
            self.assertEqual(TaibaiLongzhuSupportTests.speeds(self, packets), [750, 500])

    def test_pojun_waiting_for_native_displacement_does_not_extend_speed(self):
        from static.skill_semantics.test_taibai_longzhu_support_contract import TaibaiLongzhuSupportTests
        x = self.prepare((36704, 16103300))
        origin = (x.a.x, x.a.y)
        self.cast()
        self.pump(.5)
        pending = x.a.call(lambda: x.a.e._career_taibai_return)
        self.assertIsNotNone(pending.forward)
        speed = TaibaiLongzhuSupportTests.speeds
        self.assertEqual(speed(self, x.sent[x.a.e.actor]), [750])
        lease = next(v for k, v in x.a.state()['entry']['status']['career_effect_leases'].items()
                     if k.endswith(':longzhu.speed'))
        x.advance(lease['until'] - x.now + .15)
        x.flush(5)
        self.assertLess(x.now, pending.forward.until)
        self.assertEqual(speed(self, x.sent[x.a.e.actor]), [750, 500])
        self.assertIsNone(pending.job)
        self.assertFalse(pending.done)

        x.a.x, x.a.y = pending.forward.motion.proposal.path[-1][:2]
        x.a.call(x.a.sample)
        self.pump(.4)
        self.assertTrue(pending.done)
        self.assertEqual(pending.prepared.path[-1][:2], origin)
        self.assertEqual(speed(self, x.sent[x.a.e.actor]), [750, 500])

    def test_pojun_rejected_return_ground_does_not_extend_speed(self):
        from static.skill_semantics.test_taibai_longzhu_support_contract import TaibaiLongzhuSupportTests
        x = self.prepare((36704, 16103300))
        self.cast()
        self.pump(.5)
        pending = x.a.call(lambda: x.a.e._career_taibai_return)
        self.assertIsNotNone(pending.forward)
        speed = TaibaiLongzhuSupportTests.speeds
        self.assertEqual(speed(self, x.sent[x.a.e.actor]), [750])
        lease = next(v for k, v in x.a.state()['entry']['status']['career_effect_leases'].items()
                     if k.endswith(':longzhu.speed'))
        x.advance(lease['until'] - x.now - .25)
        x.a.x, x.a.y = pending.forward.motion.proposal.path[-1][:2]
        x.a.call(x.a.sample)
        x.flush(4)
        self.assertIsNotNone(pending.job)
        hp = x.b.state()['hp']

        def reject_ground():
            job = pending.job
            return x.a.terrain.receive(dict(kind='npc_height_result', request_id=job.ticket,
                scene=job.authority.scope[2], actor=str(job.authority.scope[0]),
                map_id=job.authority.scope[1], points=[dict(p, ok=False) for p in job.points]))

        self.assertTrue(x.a.call(reject_ground))
        x.advance(lease['until'] - x.now + .15)
        x.flush(4)
        self.assertLess(x.now, pending.forward.until)
        self.assertEqual(speed(self, x.sent[x.a.e.actor]), [750, 500])
        self.assertFalse(pending.done)
        self.assertIsNone(pending.job)
        self.assertEqual(x.b.state()['hp'], hp)

    def test_failed_payment_keeps_root_cooldown_and_hit_effects_then_retry(self):
        x = self.prepare()
        before = x.a.state()
        raw = request(CANGLONG, 4720, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        with patch.object(x.a.store, '_commit', side_effect=OSError('苍龙施放付款暂缓')):
            x.a.dispatch(raw)
        self.assertEqual(x.a.state()['file'], before['file'])
        self.assertEqual(x.a.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(self.jobs(4720), [])
        self.cast(4721)
        self.pump(.5)
        job, = self.jobs(4721)
        self.assertTrue(job.target_committed and job.ack.value['hit'], job.ack)

    def test_paid_rain_first_canglong_then_second_consumes_one_second_bonus(self):
        x = self.prepare()
        raw = request(YULUO, 4722, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.pump(.9)
        original_cd = x.a.state()['cooldowns'][YULUO]
        self.cast()
        self.pump(.5)
        raw = request(YULUO, 4723, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-8:])
        self.pump(.9)
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith('taibai-yuluo:4723:')
                and not job.request.key.endswith(':contact')]
        self.assertEqual(len(jobs), 1, (x.a.events[-18:], x.b.events[-8:]))
        job, = jobs
        self.assertTrue(job.target_committed and job.ack.value['hit'], job.ack)
        self.assertEqual(job.request.payload['source']['facts']['phase'], 16113201)
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 2.25)
        self.assertEqual(x.a.state()['cooldowns'][YULUO], original_cd)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_player_hit_extends_actual_fenglei_range_for_three_seconds(self):
        x = self.prepare()
        self.cast()
        self.pump(.5)
        x.b.x = x.a.x + 1000
        x.b.call(x.b.sample)
        x.flush(2)
        raw = request(FENGLEI, 4724, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-8:])
        self.pump(.5)
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{FENGLEI}:4724:')]
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],
                        (job.ack, x.a.events[-10:]))

    def test_pojun_return_uses_new_position_and_original_ground_once(self):
        from native_career_motion_owner import _events
        from static.mall.emulate_empty_actor import CPU
        x = self.prepare((36704, 16103300))
        origin = (x.a.x, x.a.y)
        raw = self.cast()
        self.pump(.5)
        service = x.a.call(lambda: x.a.e._career_taibai_return)
        self.assertIsNotNone(service.forward)
        bind = x.a.state()['entry']['buffs'][str(x.a.e.actor)]['1002']
        self.assertGreater(bind['until'],x.now)
        self.assertEqual(bind['career_effect_source'],CANGLONG)
        standing = x.a.call(lambda: tuple(x.a.c.movement.position))
        attempted = (standing[0] + 25, *standing[1:])
        x.a.request(0xc, struct.pack('>iiiB', *attempted))
        self.assertEqual(x.a.call(lambda: tuple(x.a.c.movement.position)), standing)
        end = service.forward.motion.proposal.path[-1]
        x.a.x, x.a.y = end[:2]
        x.a.call(x.a.sample)
        before_hp = x.b.state()['hp']
        before_cd = x.a.state()['cooldowns']
        self.pump(.5)
        self.assertTrue(x.a.call(lambda: service.done), x.a.events[-12:])
        self.assertEqual(tuple(service.prepared.path[-1][:2]), origin)
        for proposal in (service.forward.motion.proposal, service.prepared):
            self.assertEqual(len(proposal.job.points), 4)
            event, = [event for event in _events(proposal.packet) if event[0] == 31]
            self.assertEqual(event[4], 2)
            self.assertEqual(tuple(int.from_bytes(event[i:i+3], 'big') for i in (15, 18, 21)),
                             proposal.path[-1][:3])
            self.assertEqual(CPU(proposal.packet[12:]).run(0x3BEFEF0), (0, len(proposal.packet) - 12))
            self.assertIn(proposal.packet, x.sent[x.a.e.actor])
        self.assertEqual(x.b.state()['hp'], before_hp)
        self.assertEqual(x.a.state()['cooldowns'], before_cd)
        self.assertGreaterEqual(x.now,bind['until'])
        x.a.request(0xc, struct.pack('>iiiB', *attempted))
        self.assertEqual(x.a.call(lambda: tuple(x.a.c.movement.position)), attempted)
        self.assertEqual(len([v for k, v in x.a.events if k == 'career_taibai_return_committed']), 1)
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(len([v for k, v in x.a.events if k == 'career_taibai_return_committed']), 1)

    def test_expired_wind_window_rejects_extended_range_before_payment(self):
        x = self.prepare()
        self.cast()
        self.pump(.5)
        until = x.a.state()['entry']['career_semantics']['1']['statuses']['canglong_fenglei']['until']
        x.advance(until - x.now + .01)
        x.b.x = x.a.x + 1000
        x.b.call(x.b.sample)
        x.flush(2)
        before = x.a.state()
        x.a.dispatch(request(FENGLEI, 4730, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertFalse(any(job.request.key.startswith(f'player:{FENGLEI}:4730:')
                             for job in x.service.transfers.jobs.values()))
        self.assertEqual(x.a.state()['powers'][9], before['powers'][9])
        self.assertEqual(x.a.state()['cooldowns'], before['cooldowns'])
        self.assertTrue(any(k == 'player_combat_preflight_rejected' and v['spell'] == FENGLEI
                            for k, v in x.a.events))

    def test_expired_rain_bonus_keeps_original_second_and_single_target_factor(self):
        x = self.prepare()
        x.a.dispatch(request(YULUO, 4731, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.pump(.9)
        initial = x.a.state()['cooldowns'][YULUO]
        self.cast()
        self.pump(1.2)
        x.a.dispatch(request(YULUO, 4732, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-8:])
        self.pump(.9)
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith('taibai-yuluo:4732:')
                and not job.request.key.endswith(':contact')]
        self.assertTrue(job.target_committed and job.ack.value['hit'], job.ack)
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1.5)
        self.assertEqual(x.a.state()['cooldowns'][YULUO], initial)

    def test_second_public_receiver_retry_preserves_first_and_reduces_cd_once(self):
        x = self.prepare((36702, 16103100), public=True)
        rival, = self.extra
        before = rival.state()['hp']
        with patch.object(rival.store, '_commit', side_effect=OSError('苍龙第二受方保存暂缓')):
            self.cast()
            initial = x.a.state()['cooldowns'][CANGLONG]
            self.pump(.5)
            self.assertEqual(rival.state()['hp'], before)
            self.assertEqual(sum(job.target_committed for job in self.jobs()), 1)
            self.assertEqual(x.a.state()['cooldowns'][CANGLONG], initial - 2)
        first = x.b.state()['hp']
        self.pump(.3)
        self.assertEqual(x.b.state()['hp'], first)
        self.assertTrue(all(job.target_committed and job.ack.value['hit'] for job in self.jobs()))
        self.assertEqual(x.a.state()['cooldowns'][CANGLONG], initial - 2)

    def test_height_and_other_layer_are_excluded_from_same_rectangle(self):
        import functools
        x = self.prepare(public=True)
        rival, = self.extra
        x.b.sample = functools.partial(type(x.b).sample, x.b, height=301)
        x.b.call(x.b.sample)
        original = type(rival).sample
        def other_layer():
            original(rival)
            sample = rival.terrain.player_sample(rival.c.npcs.scene, rival.e.actor, rival.c.npcs.map_id)
            sample['position'][3] = 1
            sample['placement_sequence'] = rival.sequence + 1
            rival.sequence += 1
            self.assertTrue(rival.terrain.receive(sample))
        rival.sample = other_layer
        rival.call(rival.sample)
        before = [owner.state()['hp'] for owner in (x.b, rival)]
        self.cast(target=0)
        self.pump(.5)
        self.assertEqual(self.jobs(), [])
        self.assertEqual([owner.state()['hp'] for owner in (x.b, rival)], before)


if __name__ == '__main__':
    unittest.main()
