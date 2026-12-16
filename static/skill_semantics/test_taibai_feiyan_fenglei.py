"""飞燕逐月的起手目标、每段重选、无痕群攻与原高差。"""
import unittest
from unittest.mock import patch

from native_taibai_mechanics import FEIYAN, FENGLEI, HUIFENG
from native_taibai_player_feiyan import contains
from static.skill_semantics import test_player_combat_fenglei_mixed as mixed
from static.skill_semantics import test_player_combat_taibai_feiyan as flying
from static.skill_semantics import test_player_combat_taibai_ordinary_area as area
from static.skill_semantics import test_taibai_feiyan_driver as guard
from static.skill_semantics.player_wuji_20261117 import test_area as mobs
from static.world_mobs.test_world_mob_runtime import request


class FeiyanSelectionTests(unittest.TestCase):
    def prepare(self, *, empowered=False, monsters=True):
        self.case = flying.FeiyanPlayerTests()
        self.addCleanup(self.case.doCleanups)
        return self.case.prepare(defender=1, empowered=empowered, monsters=monsters)

    def attempts(self, x):
        records = x.a.state()['entry']['career_semantics']['1']['statuses']
        paid, = (v for k, v in records.items() if k.startswith('cast:16106001:4760:'))
        return paid['target_attempts']

    def denied(self, x, skill, target):
        before = x.a.state()
        x.a.dispatch(request(skill, 6812, target, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        after = x.a.state()
        self.assertEqual((after['powers'], after['cooldowns']), (before['powers'], before['cooldowns']))
        self.assertFalse(any(':6812:' in j.request.key for j in x.service.transfers.jobs.values()))

    def test_paid_attack_rechecks_new_protection_at_receiver_before_deducting_hp(self):
        x = self.prepare(monsters=False)
        x.b.call(lambda: x.b.effect.powers.update({9: (2, 5)}))
        x.b.dispatch(request(FEIYAN, 6815, x.a.e.actor, actor=x.b.e.actor, direction=0.))
        due = x.b.call(lambda: x.b.e.pending['next_at'])
        self.assertAlmostEqual(due-x.now, .32)
        x.advance(.24)
        self.case.input()
        for _ in range(5):
            x.a.pump()
            if self.case.jobs():
                break
        job, = self.case.jobs()
        self.assertEqual(job.status, 'pending')
        self.assertNotIn('161060', x.b.state()['entry']['buffs'].get(str(x.b.e.actor), {}))
        before = x.b.state()
        # 先提交受方自己的首击，再处理此前已发出的单体命中。
        x.now = due
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        x.b.call(lambda: x.b.c.world_mobs.accepted(x.b.c.active[0].poll_replies()))
        self.assertIn('161060', x.b.state()['entry']['buffs'][str(x.b.e.actor)])
        x.flush(5)
        self.assertFalse(job.target_committed or job.ack.accepted)
        self.assertIn('无法选为单体目标', job.ack.error)
        x.advance(.1)
        x.flush(5)
        self.assertEqual((x.b.state()['hp'], x.b.state()['powers'][3]), (before['hp'], before['powers'][3]))
        self.assertEqual(self.attempts(x), {})
        self.assertEqual(len(self.case.jobs()), 1)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))

    def test_normal_feiyan_skips_protected_player_and_keeps_both_attacks_on_npc(self):
        x = self.prepare()
        npc, = self.case.mobs
        mark = guard.FeiyanDriverTests().feiyan(x)
        before = x.b.state()
        self.denied(x, FEIYAN, x.b.e.actor)
        raw = self.case.input(target=npc)
        x.advance(.17)
        x.flush(5)
        self.assertLess(x.now, mark['until'])
        self.assertEqual(self.case.jobs(), [])
        self.assertEqual(self.attempts(x), {str(npc): 2})
        self.assertEqual((x.b.state()['hp'], x.b.state()['powers'][3]), (before['hp'], before['powers'][3]))
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        saved = x.a.state()
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(self.attempts(x), {str(npc): 2})
        self.assertEqual(x.a.state()['cooldowns'], saved['cooldowns'])
        self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'], saved['mobs']['mobs'][npc]['hp'])

    def test_normal_feiyan_reselects_player_when_protection_ends_between_attacks(self):
        x = self.prepare()
        npc, = self.case.mobs
        mark = guard.FeiyanDriverTests().feiyan(x)
        x.advance(.4)
        self.assertLess(x.now, mark['until'])
        self.case.input(target=npc)
        self.assertEqual(self.attempts(x), {str(npc): 1})
        x.advance(.17)
        x.flush(5)
        self.assertGreater(x.now, mark['until'])
        last, = self.case.jobs()
        self.assertEqual(last.request.payload['source']['facts']['ordinal'], 2)
        self.assertTrue(last.target_committed and last.ack.value['hit'])
        self.assertEqual(last.ack.value['source_modifiers']['damage_factor'], 1.)
        self.assertEqual(self.attempts(x), {str(npc): 1, str(x.b.e.actor): 1})

    def test_wuhen_feiyan_hits_protected_player_twice_with_npc_anchor(self):
        x = self.prepare(empowered=True)
        npc, = self.case.mobs
        mark = guard.FeiyanDriverTests().feiyan(x)
        before = x.b.state()['hp'][0]
        self.case.input(target=npc)
        x.flush(4)
        x.advance(.17)
        x.flush(5)
        self.assertLess(x.now, mark['until'])
        jobs = self.case.jobs()
        self.assertEqual(self.attempts(x), {str(npc): 2, str(x.b.e.actor): 2})
        self.assertEqual([j.ack.value['source_modifiers']['damage_factor'] for j in jobs], [1., .25])
        self.assertTrue(all(j.target_committed and j.ack.value['hit'] for j in jobs))
        self.assertEqual(x.b.state()['hp'][0], before-sum(j.ack.value['plan']['damage'] for j in jobs))

    def test_player_height_rejected_before_payment_and_limit_is_inclusive(self):
        x = self.prepare(monsters=False)
        x.b.call(lambda: x.b.sample(height=302))
        x.flush(3)
        self.denied(x, FEIYAN, x.b.e.actor)
        self.assertTrue(any(k == 'player_combat_preflight_rejected' and '300cm' in v['reason']
                            for k, v in x.a.events))
        x.b.call(lambda: x.b.sample(height=300))
        x.flush(3)
        self.case.input()
        x.flush(5)
        hit, = self.case.jobs()
        self.assertTrue(hit.target_committed and hit.ack.value['hit'])
        self.assertEqual(hit.request.payload['source']['facts']['area_geometry']['height'], 300)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))

    def test_out_of_height_npc_cannot_be_anchor_or_secondary_in_wuhen_area(self):
        x = self.prepare(empowered=True, monsters=False)
        spawned = mobs.WujiAreaTests.spawn(self.case, ((x.a.x+200, 2698), (x.a.x+250, 2700)), hp=50000)
        far, edge = spawned['1'], spawned['2']
        self.denied(x, FEIYAN, far)
        self.assertIn('300cm', x.a.call(lambda: x.a.e.last_result)['reason'])
        self.case.input(target=edge)
        x.flush(4)
        x.advance(.17)
        x.flush(5)
        self.assertEqual(self.attempts(x), {str(edge): 2, str(x.b.e.actor): 2})
        self.assertEqual(x.a.state()['mobs']['mobs'][far]['hp'][0], 50000)
        self.assertLess(x.a.state()['mobs']['mobs'][edge]['hp'][0], 50000)

    def test_player_leaving_height_before_second_attack_does_not_take_npc_slot(self):
        x = self.prepare()
        npc, = self.case.mobs
        before = x.b.state()['hp']
        self.case.input(target=npc)
        x.flush(4)
        with patch.object(x.b, 'sample', side_effect=lambda: type(x.b).sample(x.b, height=302)):
            x.b.call(x.b.sample)
            x.flush(3)
            x.advance(.17)
            x.flush(5)
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(self.attempts(x), {str(npc): 2})

    def test_selection_retains_three_dimensional_reach_layer_and_jiuxiao_direction(self):
        center = (0, 0, 3000, 0)
        for dz in (-301, -300, 300, 301):
            self.assertEqual(contains(center, (500, 0, 3000+dz, 0), False, 0.), abs(dz) <= 300)
        self.assertTrue(contains(center, (800, 0, 3000, 0), False, 0.))
        self.assertFalse(contains(center, (800, 0, 3001, 0), False, 0.))
        self.assertFalse(contains(center, (100, 0, 3000, 1), False, 0.))
        self.assertFalse(contains(center, (-1, 0, 3000, 0), True, 0.))
        self.assertTrue(contains(center, (-1, 0, 3000, 0), False, 0.))

    def test_fenglei_rejects_primary_but_pojun_splash_retries_once_during_protection(self):
        case = mixed.FengleiMixedTests()
        self.addCleanup(case.doCleanups)
        x = case.ready(defender=1)
        npc = case.spawn(((x.a.x+500, 3000),), hp=1000000)['1']
        case.lower_npc(npc, 200000)
        mark = guard.FeiyanDriverTests().feiyan(x)
        before = x.b.state()['hp'][0]
        self.denied(x, FENGLEI, x.b.e.actor)
        self.assertTrue(any(k == 'player_combat_preflight_rejected' and '飞燕逐月' in v['reason']
                            for k, v in x.a.events))
        raw = request(FENGLEI, 6813, npc, actor=x.a.e.actor, direction=0.)
        with patch.object(x.b.store, '_commit', side_effect=OSError('风雷破军受方保存暂缓')):
            x.a.dispatch(raw)
            x.flush(5)
            self.assertEqual(x.b.state()['hp'][0], before)
            case.rewards()
            pending, = case.jobs(area=True)
            self.assertFalse(pending.target_committed)
        x.advance(.26)
        x.flush(5)
        self.assertLess(x.now, mark['until'])
        hit, = case.jobs(area=True)
        self.assertTrue(hit.target_committed and hit.ack.value['hit'])
        self.assertEqual(x.b.state()['hp'][0], before-hit.ack.value['plan']['damage'])
        case.assert_area_passive(hit)
        after = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], after)
        self.assertEqual(len(case.jobs(area=True)), 1)
        case.rewards()

    def test_huifeng_pojun_counts_protected_player_once_in_public_war(self):
        case = area.TaibaiOrdinaryAreaTests()
        self.addCleanup(case.doCleanups)
        x = case.prepare((36104, 16108300), public=True, defender=1)
        mark = guard.FeiyanDriverTests().feiyan(x)
        before = x.b.state()['hp'][0]
        raw = request(HUIFENG, 6814, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.advance(.03, extra=case.extra)
        x.flush(6, extra=case.extra)
        self.assertLess(x.now, mark['until'])
        jobs = case.jobs(HUIFENG, 6814)
        self.assertEqual(len(jobs), 2)
        self.assertTrue(all(j.target_committed and j.ack.value['hit'] for j in jobs))
        self.assertLess(x.b.state()['hp'][0], before)
        self.assertEqual(x.a.state()['cooldowns'][FEIYAN], case.deadline-2)
        after = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3, extra=case.extra)
        self.assertEqual(x.b.state()['hp'], after)
        self.assertEqual(x.a.state()['cooldowns'][FEIYAN], case.deadline-2)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
