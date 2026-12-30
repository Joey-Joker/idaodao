"""飞燕逐月实际玩家输入、混合目标段次与受方提交回归。"""
import copy
import unittest
from unittest.mock import patch

from native_taibai_mechanics import FEIYAN, WUHEN
from native_skill_cooldowns import binding
from static.skill_semantics.test_player_combat_taibai_ordinary_area import TaibaiOrdinaryAreaTests
from static.world_mobs.test_world_mob_runtime import request


class FeiyanPlayerTests(unittest.TestCase):
    def prepare(self, *, sword=1, empowered=False, special=False, **kwargs):
        x = TaibaiOrdinaryAreaTests.prepare(self, (37004, 16122300) if special else None, **kwargs)
        def ready():
            x.a.effect.powers[9] = (sword, 5)
            x.a.c.world_mobs.cooldowns.pop(FEIYAN)
            x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        if empowered:
            self.input(WUHEN, 4759, 0)
            x.flush(4, extra=self.extra)
            until = x.a.call(lambda: x.a.c.fashion_summons.cooldowns.get((x.a.e.actor, 0), x.now))
            if until >= x.now:
                x.advance(until - x.now + .01, extra=self.extra)
        return x

    def input(self, root=FEIYAN, flow=4760, target=None):
        x = self.x
        raw = request(root, flow, x.b.e.actor if target is None else target,
                      actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('spell'), result.get('flow')),
                         (True, root, flow), (result, x.a.events[-10:]))
        return raw

    def pump(self, seconds=3.):
        for _ in range(round(seconds / .05)):
            self.x.advance(.05, extra=self.extra)
            self.x.flush(3, extra=self.extra)

    def jobs(self, flow=4760):
        return sorted((job for job in self.x.service.transfers.jobs.values()
                       if job.request.key.startswith(f'taibai-feiyan:{flow}:')),
                      key=lambda job: (job.request.payload['source']['facts']['ordinal'], job.request.target.actor))

    def test_one_sword_original_player_input_two_hits_repeat_and_completion(self):
        x = self.prepare()
        before = x.b.state()
        now = x.now
        raw = self.input()
        stage = x.a.call(lambda: x.a.c.player_combat.zhenwu_area.batch.selection.phase)
        self.assertEqual((stage['root'], stage['ordinal'], stage['kind']), (FEIYAN, 1, 'default'))
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2, x.a.events[-15:])
        self.assertTrue(all(job.target_committed and job.ack.accepted for job in jobs), jobs)
        self.assertEqual([job.ack.value['source_modifiers']['damage_factor'] for job in jobs], [1., .25])
        last = jobs[-1]
        self.assertTrue(last.request.payload['source']['facts']['sequence_complete'])
        dp = last.ack.value['plan']
        self.assertLessEqual(dp['new_dingli'][0], max(0, dp['expected_dingli'][0] - 12))
        self.assertLess(x.b.state()['hp'][0], before['hp'][0])
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        self.assertAlmostEqual(x.a.state()['cooldowns'][binding(FEIYAN)['cd_id']],
                               now + x.a.call(lambda: x.a.e.row(FEIYAN)['cdLength']) / 1000 - 1)
        saved = (x.b.state()['hp'], x.b.state()['powers'][3], x.a.state()['cooldowns'])
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], x.b.state()['powers'][3], x.a.state()['cooldowns']), saved)

    def test_public_two_players_and_npc_share_one_round_robin_budget(self):
        x = self.prepare(sword=5, public=True, monsters=True)
        npc, = self.mobs
        npc_before = x.a.state()['mobs']['mobs'][npc]['hp'][0]
        self.input()
        self.pump(4.)
        jobs = self.jobs()
        actors = sorted([x.b.e.actor, self.extra[0].e.actor, npc],
                        key=lambda actor: (actor != x.b.e.actor, actor))
        expected = [(i, actors[(i - 1) % 3]) for i in range(1, 12)]
        self.assertEqual([(j.request.payload['source']['facts']['ordinal'], j.request.target.actor) for j in jobs],
                         [row for row in expected if row[1] != npc], x.a.events[-12:])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in jobs))
        self.assertLess(x.a.state()['mobs']['mobs'][npc]['hp'][0], npc_before)
        paid = next(v for k,v in x.a.state()['entry']['career_semantics']['1']['statuses'].items()
                    if k.startswith('cast:16106001:4760:'))
        self.assertEqual(paid['target_attempts'], {str(actor): sum(a == actor for _,a in expected) for actor in actors})

    def test_wuhen_every_stage_hits_two_players_and_npc(self):
        x = self.prepare(sword=2, empowered=True, public=True, monsters=True)
        self.input()
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 6, x.a.events[-14:])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in jobs))
        for actor in (x.b.e.actor, self.extra[0].e.actor):
            own = [j for j in jobs if j.request.target.actor == actor]
            self.assertEqual([j.ack.value['source_modifiers']['damage_factor'] for j in own], [1., .25, .25])
        paid = next(v for k,v in x.a.state()['entry']['career_semantics']['1']['statuses'].items()
                    if k.startswith('cast:16106001:4760:'))
        self.assertEqual(paid['target_attempts'], {str(actor): 3 for actor in (*self.mobs,x.b.e.actor,self.extra[0].e.actor)})

    def test_actual_misses_keep_repeat_decay_and_last_extra_dingli(self):
        x = self.prepare()
        def evade():
            x.b.e.state['status'].setdefault('career_effect_leases', {})['feiyan-miss'] = dict(
                target=x.b.e.actor, scope=x.b.e.scope, source=FEIYAN, kind='stats',
                until=x.now + 10, modifiers={'evasion_add': 1000}, generation=None)
            x.b.c.fashion_youyu.publish_current()
        x.b.call(evade)
        before = x.b.state()
        self.input()
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2, x.a.events[-10:])
        self.assertTrue(all(j.target_committed and not j.ack.value['hit'] for j in jobs))
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertEqual(x.b.state()['powers'][3][0], max(0, before['powers'][3][0] - 12))
        self.assertEqual([j.ack.value['source_modifiers']['damage_factor'] for j in jobs], [1., .25])
        self.assertFalse(any(
            packet[4:8] == b'\0\0\x01\x61' and int.from_bytes(packet[12:20], 'big') == x.b.e.actor
            and int.from_bytes(packet[24:28], 'big') in (1005, 1050) for packet in x.sent[x.b.e.actor]))

    def test_zero_sword_and_no_selection_preserve_payment(self):
        x = self.prepare(sword=0)
        before = (x.a.state()['powers'], x.a.state()['cooldowns'])
        x.a.dispatch(request(FEIYAN, 4760, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        self.assertFalse(x.a.call(lambda: x.a.e.last_result.get('accepted', False)))
        self.assertEqual((x.a.state()['powers'], x.a.state()['cooldowns']), before)
        x.a.call(lambda: x.a.effect.powers.update({9: (1, 5)}))
        x.a.dispatch(request(FEIYAN, 4761, 0, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertNotIn(FEIYAN, x.a.state()['cooldowns'])

    def test_initial_payment_failure_preserves_sword_then_actual_retry(self):
        x = self.prepare(sword=3)
        before = copy.deepcopy((x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp']))
        with patch.object(x.a.store, '_commit', side_effect=OSError('飞燕付款暂缓')):
            x.a.dispatch(request(FEIYAN, 4760, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        self.assertEqual((x.a.state()['powers'], x.a.state()['cooldowns'], x.b.state()['hp']), before)
        self.input(flow=4761)
        self.pump()
        self.assertEqual(len(self.jobs(4761)), 4, x.a.events[-10:])
        self.assertTrue(all(j.target_committed for j in self.jobs(4761)))
        self.assertEqual(x.a.state()['powers'][9], (0, 5))

    def test_special_final_receiver_retry_keeps_immunity_until_committed(self):
        from native_career_sequence_immunity import active
        from skill_cast_routines import FINISH,INTERRUPT
        from static.skill_semantics.test_taibai_feiyan_timing import feiyan_routines
        x = self.prepare(sword=1, empowered=True, special=True)
        sent = x.sent[x.a.e.actor]
        self.input()
        for _ in range(100):
            self.pump(.05)
            if len(self.jobs()) == 3 and self.jobs()[-1].status == 'settled':
                break
        self.assertEqual(len(self.jobs()), 3, x.a.events[-10:])
        def immunity():
            return [lease for lease in x.a.e.state['status']['career_effect_leases'].values()
                    if lease['source'] == FEIYAN and active(x.a.e, lease, x.now)]
        self.assertTrue(x.a.call(immunity))
        before = (x.b.state()['hp'], x.b.state()['powers'][3])
        with patch.object(x.b.store, '_commit', side_effect=OSError('飞燕末段受方写盘暂缓')):
            for _ in range(8):
                self.pump(.05)
                if len(self.jobs()) == 4:
                    break
            self.assertEqual(len(self.jobs()), 4, x.a.events[-10:])
            self.pump(.3)
            self.assertFalse(self.jobs()[-1].target_committed)
            self.assertEqual((x.b.state()['hp'], x.b.state()['powers'][3]), before)
            self.assertTrue(x.a.call(immunity))
            self.assertNotIn(FINISH, feiyan_routines(sent,x.a.e.actor,4760))
        self.pump(.5)
        self.assertEqual(feiyan_routines(sent,x.a.e.actor,4760).count(FINISH),1)
        self.assertNotIn(INTERRUPT,feiyan_routines(sent,x.a.e.actor,4760))
        jobs = self.jobs()
        self.assertEqual(len(jobs), 4)
        self.assertTrue(all(job.target_committed and job.ack.accepted for job in jobs))
        self.assertEqual([job.ack.value['source_modifiers']['damage_factor'] for job in jobs], [1., .1, .1, .1])
        self.assertFalse(x.a.call(immunity))
        paid = next(v for k,v in x.a.state()['entry']['career_semantics']['1']['statuses'].items()
                    if k.startswith('cast:16106001:4760:'))
        self.assertEqual(paid['target_attempts'][str(x.b.e.actor)], 4)

    def test_player_replacement_interrupts_before_feiyan_first_damage(self):
        from native_taibai_mechanics import HUIFENG
        from skill_cast_routines import FINISH,INTERRUPT
        from static.skill_semantics.test_taibai_feiyan_timing import feiyan_routines
        x = self.prepare(sword=5)
        self.input()
        self.pump(1.)
        self.assertEqual(self.jobs(),[])
        replacement = request(HUIFENG,4761,x.b.e.actor,actor=x.a.e.actor,direction=0.)
        out=x.a.dispatch(replacement)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
        self.assertEqual(feiyan_routines(out,x.a.e.actor,4760),[INTERRUPT])
        self.assertEqual(feiyan_routines(x.a.dispatch(replacement),x.a.e.actor,4760),[])
        self.pump(1.5)
        self.assertEqual(self.jobs(),[])
        self.assertNotIn(FINISH,feiyan_routines(x.sent[x.a.e.actor],x.a.e.actor,4760))

    def test_incoming_suppression_interrupts_before_feiyan_first_damage(self):
        from native_player_combat_control import _lives
        from skill_cast_routines import INTERRUPT,PREPARE,START
        from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
        from static.skill_semantics.test_taibai_feiyan_timing import feiyan_routines

        x = PlayerDaoshengTests()
        x.setUp(careers=(0,1))
        self.addCleanup(x.doCleanups)
        x.target_hp(1000000,1000000)
        x.b.call(lambda: x.b.effect.powers.update({3: (1,110), 9: (5,5)}))
        x.duel()

        caster,enemy = x.b.e.actor,x.a.e.actor
        before = x.a.state()['hp']
        started = x.now
        out = x.b.dispatch(request(FEIYAN,5897,enemy,actor=caster,direction=0.))
        self.assertEqual(feiyan_routines(out,caster,5897),[START|PREPARE])
        x.advance(1.13)
        x.cast(5898)
        job = x.settle(5898)
        x.flush(3)
        self.assertTrue(job.target_committed)
        self.assertLess(x.now-started,1.6)
        live = x.b.call(lambda: {row['control'] for _,row in _lives(x.b.e,x.b.e.state,x.b.e.scope,x.now)})
        self.assertIn('suppression',live)
        self.assertIsNone(x.b.call(lambda: x.b.e.pending))
        self.assertEqual(feiyan_routines(x.sent[caster],caster,5897),[INTERRUPT])
        x.advance(2.)
        x.flush(3)
        self.assertEqual(feiyan_routines(x.sent[caster],caster,5897),[INTERRUPT])
        self.assertEqual(x.a.state()['hp'],before)

    def test_selected_player_departure_keeps_remaining_npc_stages(self):
        x = self.prepare(sword=2, monsters=True)
        npc, = self.mobs
        self.input()
        for _ in range(100):
            self.pump(.05)
            if self.jobs() and self.jobs()[0].status == 'settled':
                break
        self.assertEqual(len(self.jobs()), 1, x.a.events[-10:])
        x.b.x = x.a.x + 2000
        x.b.call(x.b.sample)
        hp = x.b.state()['hp']
        npc_hp = x.a.state()['mobs']['mobs'][npc]['hp'][0]
        self.pump(1.)
        self.assertEqual(len(self.jobs()), 1, x.a.events[-10:])
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertLess(x.a.state()['mobs']['mobs'][npc]['hp'][0], npc_hp)
        ledger = [node for node in x.a.state()['entry']['status']['career_sequence_hits'].values()
                  if node['root'] == FEIYAN and node['flow'] == 4760]
        self.assertEqual(set(ledger[0]['stages']), {'1', '2', '3'})

    def test_one_to_five_sword_player_budgets_and_cooldown_reduction(self):
        for sword, count in ((1, 2), (2, 3), (3, 4), (4, 6), (5, 11)):
            with self.subTest(sword=sword):
                x = self.prepare(sword=sword)
                now = x.now
                self.input()
                self.pump(4.)
                jobs = self.jobs()
                self.assertEqual(len(jobs), count, x.a.events[-10:])
                self.assertEqual([job.request.payload['source']['facts']['ordinal'] for job in jobs],
                                 list(range(1, count + 1)))
                self.assertTrue(all(job.target_committed and job.ack.accepted for job in jobs))
                self.assertEqual([job.ack.value['source_modifiers']['damage_factor'] for job in jobs],
                                 [1.] + [.25] * (count - 1))
                self.assertEqual(x.a.state()['powers'][9], (0, 5))
                self.assertAlmostEqual(x.a.state()['cooldowns'][binding(FEIYAN)['cd_id']],
                                       now + x.a.call(lambda: x.a.e.row(FEIYAN)['cdLength']) / 1000 - sword)
                self.doCleanups()

    def test_special_five_sword_twenty_two_area_stages_hit_each_player(self):
        from skill_cast_routines import FINISH
        from static.skill_semantics.test_taibai_feiyan_timing import feiyan_routines
        x = self.prepare(sword=5, empowered=True, special=True, public=True, monsters=True)
        self.input()
        self.pump(3.15)
        self.assertEqual(self.jobs(),[])
        self.pump(3.85)
        self.assertEqual(feiyan_routines(x.sent[x.a.e.actor],x.a.e.actor,4760).count(FINISH),1)
        jobs = self.jobs()
        self.assertEqual(len(jobs), 44, x.a.events[-15:])
        self.assertTrue(all(job.target_committed and job.ack.accepted for job in jobs))
        for actor in (x.b.e.actor, self.extra[0].e.actor):
            own = [job for job in jobs if job.request.target.actor == actor]
            self.assertEqual([job.ack.value['source_modifiers']['damage_factor'] for job in own],
                             [1.] + [.1] * 21)
            self.assertTrue(own[-1].request.payload['source']['facts']['sequence_complete'])
        paid = next(v for k,v in x.a.state()['entry']['career_semantics']['1']['statuses'].items()
                    if k.startswith('cast:16106001:4760:'))
        self.assertEqual(paid['target_attempts'],
                         {str(actor): 22 for actor in (*self.mobs,x.b.e.actor,self.extra[0].e.actor)})
        self.assertFalse([v for v in x.a.state()['entry']['status']['career_effect_leases'].values()
                          if v['source'] == FEIYAN])
        self.assertFalse([fields for event,fields in x.a.events
                          if event == 'career_description_phase_exception'])

    def test_second_player_retry_preserves_first_and_npc_attempts(self):
        x = self.prepare(sword=2, empowered=True, public=True, monsters=True)
        rival, = self.extra
        hp = rival.state()['hp']
        with patch.object(rival.store, '_commit', side_effect=OSError('飞燕第二受方暂缓')):
            self.input()
            for _ in range(100):
                self.pump(.05)
                if len(self.jobs()) == 2:
                    break
            first, second = self.jobs()
            self.assertTrue(first.target_committed)
            self.assertFalse(second.target_committed)
            self.assertEqual(rival.state()['hp'], hp)
            paid = next(v for k,v in x.a.state()['entry']['career_semantics']['1']['statuses'].items()
                        if k.startswith('cast:16106001:4760:'))
            self.assertEqual(paid['target_attempts'][str(x.b.e.actor)], 1)
            self.assertNotIn(str(rival.e.actor), paid['target_attempts'])
            self.assertEqual(paid['target_attempts'][str(self.mobs[0])], 1)
        self.pump(2.)
        jobs = self.jobs()
        self.assertEqual(len(jobs), 6, x.a.events[-15:])
        self.assertTrue(all(job.target_committed and job.ack.accepted for job in jobs))
        paid = next(v for k,v in x.a.state()['entry']['career_semantics']['1']['statuses'].items()
                    if k.startswith('cast:16106001:4760:'))
        self.assertEqual(paid['target_attempts'], {str(actor): 3 for actor in (*self.mobs,x.b.e.actor,rival.e.actor)})

    def test_original_npc_selection_distributes_remaining_stages_to_players(self):
        x = self.prepare(sword=2, public=True, monsters=True)
        npc, = self.mobs
        self.input(target=npc)
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2, x.a.events[-10:])
        self.assertEqual([job.request.payload['source']['facts']['ordinal'] for job in jobs], [2, 3])
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, self.extra[0].e.actor})
        self.assertTrue(all(job.target_committed for job in jobs))

    def test_selected_target_outside_original_eight_meters_is_rejected_before_payment(self):
        x = self.prepare(sword=5)
        x.b.x = x.a.x + 801
        x.b.call(x.b.sample)
        x.flush(3)
        before = (x.a.state()['powers'], x.a.state()['cooldowns'])
        x.a.dispatch(request(FEIYAN, 4760, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        self.assertEqual((x.a.state()['powers'], x.a.state()['cooldowns']), before)
        self.assertFalse(self.jobs())
        self.assertTrue(any(event == 'player_combat_preflight_rejected' for event,_ in x.a.events))

    def test_special_final_receiver_failure_expires_without_extra_dingli_or_unbounded_immunity(self):
        from native_career_sequence_immunity import active
        x = self.prepare(sword=1, empowered=True, special=True)
        self.input()
        for _ in range(100):
            self.pump(.05)
            if len(self.jobs()) == 3 and self.jobs()[-1].status == 'settled':
                break
        self.assertEqual(len(self.jobs()), 3, x.a.events[-10:])
        before = (x.b.state()['hp'], x.b.state()['powers'][3])
        with patch.object(x.b.store, '_commit', side_effect=OSError('飞燕末段受方持续写盘失败')):
            self.pump(6.)
        self.assertEqual((x.b.state()['hp'], x.b.state()['powers'][3]), before)
        self.assertFalse(self.jobs()[-1].target_committed)
        self.assertFalse(x.a.call(lambda: [
            lease for lease in x.a.e.state['status']['career_effect_leases'].values()
            if lease['source'] == FEIYAN and active(x.a.e, lease, x.now)]))
        self.assertTrue(x.a.call(lambda: x.a.c.player_combat.zhenwu_area is None))
        paid = next(v for k,v in x.a.state()['entry']['career_semantics']['1']['statuses'].items()
                    if k.startswith('cast:16106001:4760:'))
        self.assertEqual(paid['target_attempts'][str(x.b.e.actor)], 3)

    def prepare_counter(self):
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
        setup = PlayerCombatSessionTests.setUp
        def both_taibai(test, **kwargs):
            kwargs['careers'] = (1, 1)
            return setup(test, **kwargs)
        with patch.object(PlayerCombatSessionTests, 'setUp', both_taibai):
            x = self.prepare()
        x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))
        x.b.dispatch(request(WUHEN, 4870, 0, actor=x.b.e.actor, direction=0.))
        x.flush(3)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        return x

    def test_final_longzhu_dingli_respects_actual_wuhen_counter(self):
        x = self.prepare_counter()
        before = x.b.state()
        self.input()
        self.pump()
        jobs = self.jobs()
        self.assertEqual(len(jobs), 2, x.a.events[-12:])
        self.assertTrue(all(job.target_committed and job.ack.accepted for job in jobs))
        self.assertTrue(all(job.ack.value['plan']['hits'][0]['hit'] for job in jobs))
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertEqual(x.b.state()['powers'][3], before['powers'][3])
        self.assertEqual(x.b.state()['powers'][9], (2, 5))

    def test_final_counter_receiver_retry_preserves_dingli_and_awards_once(self):
        x = self.prepare_counter()
        self.input()
        for _ in range(100):
            self.pump(.05)
            if len(self.jobs()) == 1 and self.jobs()[0].status == 'settled':
                break
        self.assertEqual(len(self.jobs()), 1, x.a.events[-12:])
        before = x.b.state()['powers']
        with patch.object(x.b.store, '_commit', side_effect=OSError('飞燕末段拆招受方写盘暂缓')):
            self.pump(.3)
            self.assertEqual(len(self.jobs()), 2, x.a.events[-12:])
            self.assertFalse(self.jobs()[-1].target_committed)
            self.assertEqual(x.b.state()['powers'], before)
        self.pump(.5)
        self.assertTrue(self.jobs()[-1].target_committed and self.jobs()[-1].ack.accepted)
        self.assertEqual(x.b.state()['powers'][0], before[0])
        self.assertEqual(x.b.state()['powers'][3], before[3])
        self.assertEqual(x.b.state()['powers'][9], (2, 5))
        saved = {key: x.b.state()['powers'][key] for key in (0, 3, 9)}
        self.pump(.3)
        self.assertEqual({key: x.b.state()['powers'][key] for key in saved}, saved)

    def test_expired_wuhen_allows_final_hit_and_longzhu_dingli(self):
        x = self.prepare_counter()
        until = x.b.state()['entry']['career_semantics']['1']['statuses']['wuhen']['until']
        x.advance(until - x.now + .01)
        self.input()
        self.pump()
        self.assertEqual(len(self.jobs()), 2, x.a.events[-12:])
        last = self.jobs()[-1]
        self.assertTrue(last.target_committed and last.ack.accepted)
        plan = last.ack.value['plan']
        self.assertGreater(plan['quoted_at'], until)
        self.assertGreater(plan['damage'], 0)
        self.assertEqual(plan['new_dingli'][0], max(0, plan['hits'][0]['new_dingli'] - 12))
