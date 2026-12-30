"""雨落云飞与云台三落的施法者原动作。"""
import math
import unittest
from unittest.mock import patch

from native_player_combat_skills import RUMENG
from native_taibai_mechanics import YULUO, YUNTAI
from static.skill_semantics import test_taibai_current_description as private
from static.skill_semantics import test_player_combat_taibai_tianfeng as players
from static.skill_semantics.test_taibai_fenglei_bind import walk
from static.world_mobs.test_world_mob_runtime import request


def grants(packets, actor):
    return [(int.from_bytes(p[24:28], 'big'), int.from_bytes(p[41:45], 'big')) for p in packets
            if int.from_bytes(p[4:8], 'big') == 0x161 and int.from_bytes(p[12:20], 'big') == actor
            and int.from_bytes(p[24:28], 'big') in (1002, 1024)]


class ManualActorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()
        cls.profiles = private.CurrentDescriptionTests.profiles

    ready = private.CurrentDescriptionTests.ready
    cast = private.CurrentDescriptionTests.cast
    pump = private.CurrentDescriptionTests.pump
    hits = private.CurrentDescriptionTests.hits

    def stage(self, f, e, root, flow, buffs, duration, delayed_defender=()):
        paid = f.clock()
        packets = self.cast(f, e, root, flow)
        self.assertEqual(grants(packets, e.actor), buffs)
        rows = e.state['buffs'][str(e.actor)]
        for buff, ms in buffs:
            r = rows[str(buff)]
            self.assertEqual((r['source'], r['career_effect_source']), (e.actor, root))
            self.assertAlmostEqual(r['until'], paid+ms/1000)
        serial = e.serial
        self.assertFalse(grants(f.route(root, flow), e.actor))
        self.assertEqual(e.serial, serial)
        self.pump(f, duration)
        self.assertEqual(e.serial, serial + len(delayed_defender))
        for i, (buff, ms) in enumerate(delayed_defender, 1):
            enemy = e.state['buffs'][str(f.r.boss['actor'])][str(buff)]
            self.assertEqual((enemy['serial'], enemy['original_lifetime_literal']), (serial+i, ms))
        for buff, ms in buffs:
            if duration < ms/1000:
                self.assertEqual(e.state['buffs'][str(e.actor)][str(buff)], rows[str(buff)])

    def test_yuluo_both_models_refresh_only_at_the_two_openings(self):
        for model, first, second in ((0, 2000, 460), (1, 2000, 460), (2, 1600, 1000)):
            with self.subTest(model=model):
                f, e = self.ready()
                e.profile['_role_gender'] = model
                self.stage(f, e, YULUO, 8021, [(1002, 980), (1024, first)], .9)
                self.stage(f, e, YULUO, 8022, [(1002, 1100), (1024, second)], .55,
                           ((1002, 800), (1011, 1000), (1129, 300)))
                self.assertEqual('1024' in e.state['buffs'][str(e.actor)], model == 2)
                self.assertEqual([p['resolved'] for p in self.hits(f, YULUO)], [16113101, 16113201])
                self.doCleanups()

    def test_wuqu_allows_second_input_while_first_bind_is_active(self):
        f, e = self.ready((16113100,))
        self.stage(f, e, YULUO, 8023, [(1002, 980), (1024, 2000)], .65)
        self.stage(f, e, YULUO, 8024, [(1002, 1100), (1024, 460)], .55,
                   ((1002, 800), (1011, 1000), (1129, 300)))
        self.assertEqual(len(self.hits(f, YULUO)), 2)

    def test_yuntai_third_open_does_not_create_another_combo_or_restart_at_impact(self):
        f, e = self.ready()
        self.stage(f, e, YUNTAI, 8025, [(1002, 800), (1024, 1300)], .9)
        self.stage(f, e, YUNTAI, 8026, [(1002, 800), (1024, 1100)], .9)
        self.stage(f, e, YUNTAI, 8027, [(1002, 1180)], .35, ((1002, 600),))
        self.assertNotIn('1024', e.state['buffs'][str(e.actor)])
        self.assertEqual([p['resolved'] for p in self.hits(f, YUNTAI)], [16105101, 16105201, 16105301])

    def test_failed_payment_grants_nothing_and_slow_payment_keeps_full_bind(self):
        f, e = self.ready()
        with patch.object(f.store, '_commit', side_effect=OSError('雨落付款暂缓')):
            self.assertFalse(grants(f.route(YULUO, 8028), e.actor))
        self.assertFalse(e.last_result['accepted'])
        self.assertIsNone(e.state)
        save = f.store._commit
        committed = []

        def slow(draft):
            save(draft)
            if not committed:
                f.clock.advance(1.25)
                committed.append(f.clock())

        with patch.object(f.store, '_commit', side_effect=slow):
            out = self.cast(f, e, YULUO, 8028)
        self.assertEqual(grants(out, e.actor), [(1002, 980), (1024, 2000)])
        self.assertAlmostEqual(e.state['buffs'][str(e.actor)]['1002']['until'], committed[0]+.98)


class ManualPlayerActorTests(unittest.TestCase):
    prepare = players.TianfengPlayerTests.prepare

    def test_duel_last_input_blocks_walking_only_until_its_own_deadline(self):
        for root, steps, ms in ((YUNTAI, 3, 1180), (YULUO, 2, 1100)):
            with self.subTest(root=root):
                x = self.prepare()
                for i in range(steps):
                    begin = x.now
                    x.a.dispatch(request(root, 8030+i, x.b.e.actor, actor=x.a.e.actor, direction=0.))
                    self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
                    x.advance(.9)
                    x.flush(7)
                row = x.a.state()['entry']['buffs'][str(x.a.e.actor)]['1002']
                self.assertAlmostEqual(row['until'], begin+ms/1000)
                x.now = begin+(ms-1)/1000
                self.assertEqual(walk(x.a), 0)
                x.now = begin+ms/1000
                self.assertEqual(walk(x.a), 25)
                self.doCleanups()

    def test_rumeng_interrupts_yuluo_second_during_preparation_only_after_receiver_commit(self):
        x = self.prepare(target_career=9)
        caster = x.a.e.actor
        opponent = x.b.e.actor
        x.a.dispatch(request(YULUO, 8033, opponent, actor=caster, direction=0.))
        x.advance(.9)
        x.flush(7)
        x.a.dispatch(request(YULUO, 8034, opponent, actor=caster, direction=0.))
        self.assertEqual(x.a.call(lambda: x.a.e.pending['mode']), 'default')
        self.assertEqual(x.a.state()['entry']['buffs'][str(caster)]['1024']['original_lifetime_literal'], 460)
        baseline = x.a.call(lambda: x.a.e.interruption_serial)
        with patch.object(x.a.store, '_commit', side_effect=OSError('暂缓入梦引受方保存')):
            x.b.dispatch(request(RUMENG, 8035, caster, actor=opponent, direction=math.pi))
            x.advance(.1)
            x.flush(2)
            incoming, = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('rumeng:')]
            self.assertFalse(incoming.target_committed)
            self.assertEqual(x.a.call(lambda: x.a.e.interruption_serial), baseline)
        x.advance(.26)
        x.flush(4)
        self.assertTrue(incoming.target_committed and incoming.ack.value['applied'])
        self.assertIsNone(x.a.call(lambda: x.a.e.pending))
        self.assertEqual(x.a.call(lambda: x.a.e.interruption_serial), baseline+1)
        x.advance(.3)
        self.assertFalse(any(job.request.key.startswith('taibai-yuluo:8034:') for job in x.service.transfers.jobs.values()))
