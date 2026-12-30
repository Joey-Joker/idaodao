"""飞燕单体保护期间，道法与和光破军继续按各自的前方范围结算。"""
import unittest

from native_player_combat_control import _lives
from native_player_combat_skills import DAFA, DRIVER, HEGUANG
from native_taibai_mechanics import FEIYAN
from skill_support import build_cast_failure
from static.skill_semantics import test_player_combat_dafa as daofa
from static.skill_semantics import test_taibai_wuhen_driver as weiming
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class FeiyanDriverTests(unittest.TestCase):
    def prepare(self, *, pojun=False):
        case = daofa.DafaTests()
        self.addCleanup(case.doCleanups)
        case.prepare(careers=(0, 1))
        x = case.x
        if pojun:
            select_knack(x, 44904, 18108300)
        x.duel()
        x.a.call(lambda: x.a.effect.powers.update({9: (60, 100), 10: (0, 3)}))
        return x

    def feiyan(self, x):
        # 让飞燕两击落空，避免压制真武。单体保护由太白的实际施放授予。
        def evade():
            x.a.e.state['status'].setdefault('career_effect_leases', {})['feiyan-miss'] = dict(
                target=x.a.e.actor, scope=x.a.e.scope, source=FEIYAN, kind='stats', until=x.now+10,
                modifiers={'evasion_add': 1000}, generation=None)
            x.a.c.fashion_youyu.publish_current()

        x.a.call(evade)
        x.b.call(lambda: x.b.effect.powers.update({9: (1, 5)}))
        x.b.dispatch(request(FEIYAN, 6802, x.a.e.actor, actor=x.b.e.actor, direction=0.))
        x.flush(4)
        x.advance(.17)
        x.flush(5)
        jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('taibai-feiyan:6802:')]
        self.assertEqual(len(jobs), 2, x.b.events[-8:])
        self.assertTrue(all(j.target_committed and j.ack.accepted and not j.ack.value['hit'] for j in jobs))
        mark = x.b.state()['entry']['buffs'][str(x.b.e.actor)]['161060']
        self.assertAlmostEqual(mark['until']-x.now, .5)
        return mark

    def check_area_driver(self, *, aimed=False, pojun=False):
        x = self.prepare(pojun=pojun)
        parent = HEGUANG if pojun else DAFA
        x.a.dispatch(request(parent, 6801, x.b.e.actor if aimed else 0, actor=x.a.e.actor, direction=0.))
        x.flush(4)
        first, = x.service.transfers.jobs.values()
        self.assertTrue(first.ack.accepted and first.ack.value['hit'])
        raw = request(DRIVER, 6803, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        for _ in range(8):
            x.flush(3)
            if x.a.call(lambda: x.a.e._career_driver_parent.active is not None):
                break
            x.advance(.2)
        else:
            self.fail(x.a.events[-8:])
        # 和光破军先确认接触，受方落盘后再回阴并扣除驱影消耗。
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        due = x.a.call(lambda: x.a.e._career_driver_parent.active['next_at'])
        x.advance(due-x.now-.37)
        mark = self.feiyan(x)
        before = x.b.state()['hp'][0]
        self.assertLess(x.now, due)
        self.assertLess(due, mark['until'])
        x.advance(due-x.now+.01)
        x.flush(6)
        jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('player-driver:6803:')]
        self.assertEqual(len(jobs), 2 if pojun else 1, x.a.events[-8:])
        if pojun:
            probe = jobs[0]
            self.assertTrue(probe.request.payload['pojun_probe'] and probe.ack.accepted)
            self.assertFalse(probe.target_committed)
        hit = jobs[-1]
        self.assertEqual(hit.request.payload['driver']['parent'], parent)
        self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'], hit.ack)
        damage = hit.ack.value['plan']['damage']
        self.assertGreater(damage, 0)
        self.assertEqual(x.b.state()['hp'][0], before-damage)
        self.assertEqual(x.b.state()['entry']['buffs'][str(x.b.e.actor)]['161060'], mark)
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][10], (0 if pojun else 1, 3))
        self.assertEqual(x.b.call(lambda: any(v['control'] == 'knockup'
            for _, v in _lives(x.b.e, x.b.e.state, x.b.e.scope, x.now))), not pojun)
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'][0], before-damage)
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][10], (0 if pojun else 1, 3))

    def test_unselected_daofa_shadow_hits_inside_feiyan_protection(self):
        self.check_area_driver()

    def test_aimed_daofa_shadow_hits_after_feiyan_starts_during_delay(self):
        self.check_area_driver(aimed=True)

    def test_heguang_pojun_contact_then_one_hit_during_feiyan_without_single_player_yang(self):
        self.check_area_driver(pojun=True)

    def test_aimed_daofa_body_and_driver_payment_during_feiyan(self):
        x = self.prepare()
        mark = self.feiyan(x)
        hp = x.b.state()['hp'][0]
        x.a.dispatch(request(DAFA, 6901, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(5)
        body = list(x.service.transfers.jobs.values())[-1]
        self.assertTrue(body.request.key.startswith('player:18101001:6901:'), x.a.events[-8:])
        self.assertTrue(body.target_committed and body.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], hp)
        self.assertEqual(x.a.state()['powers'][9], (70, 100))
        x.a.dispatch(request(DRIVER, 6903, 0, actor=x.a.e.actor, direction=0.))
        self.assertGreater(mark['until'], x.now)
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        x.advance(.62)
        x.flush(6)
        shadow = list(x.service.transfers.jobs.values())[-1]
        self.assertEqual(shadow.request.payload['driver']['parent'], DAFA)
        self.assertTrue(shadow.target_committed and shadow.ack.value['hit'])
        self.assertEqual(x.a.state()['powers'][10], (1, 3))

    def blocked(self, x):
        self.feiyan(x)
        before = x.a.state()
        hp = x.b.state()['hp']
        packets = x.a.dispatch(request(DRIVER, 6904, 0, actor=x.a.e.actor, direction=0.))
        self.assertIn(build_cast_failure(DRIVER, 6904), packets)
        self.assertIn(('player_combat_preflight_rejected', '飞燕逐月期间无法选为单体目标'),
                      [(k, v.get('reason')) for k, v in x.a.events])
        self.assertEqual(x.a.state()['powers'][9], before['powers'][9])
        self.assertEqual(x.a.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.state()['hp'], hp)

    def test_ordinary_heguang_shadow_still_requires_a_selectable_target(self):
        x = self.prepare()
        x.cast(6900)
        x.flush(4)
        self.blocked(x)

    def test_weiming_takeover_still_requires_a_selectable_target(self):
        case = weiming.WuhenWeimingDriverTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.body()
        self.blocked(case.x)
