"""原移花入梦引、真武守中及双连接 Store 的离线回归。"""
import struct
import unittest
from unittest.mock import patch

from native_player_combat_skills import RUMENG
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request


class RumengPlayerTests(unittest.TestCase):
    def ready(self, *, knack=None, distance=100):
        duel = fixture.PlayerCombatSessionTests()
        duel.setUp(careers=(9, 0))
        self.addCleanup(duel.doCleanups)
        if knack is not None:
            select_knack(duel, *knack)
        duel.b.x = duel.a.x + distance
        duel.advance(.1)
        duel.duel()
        return duel

    def cast(self, duel):
        raw = request(RUMENG, 2401, duel.b.e.actor, actor=duel.a.e.actor, direction=0.)
        duel.a.dispatch(raw)
        return raw

    @staticmethod
    def binding(duel):
        return duel.b.state()['entry']['status'].get('player_control_layers', {}).get('bind')

    def test_shouzhong_cleanses_actual_rumeng_only_after_successful_store(self):
        duel = self.ready()
        hp = duel.b.state()['hp']
        dingli = duel.b.state()['powers'][3]
        raw = self.cast(duel)
        duel.advance(.9)
        duel.flush(3)
        job, = duel.service.transfers.jobs.values()
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.ack.value['applied'])
        self.assertEqual(job.request.payload['source']['facts']['seconds'], 3.)
        row = self.binding(duel)
        self.assertEqual((row['source'], row['source_actor'], row['source_event']), (RUMENG, duel.a.e.actor, job.request.token))
        self.assertEqual(duel.b.state()['hp'], hp)
        self.assertEqual(duel.b.state()['powers'][3], dingli)
        self.assertFalse(duel.b.call(lambda: duel.b.e.controlled(duel.b.e.actor)))
        offset = struct.pack('>iiiB', duel.b.x+200, duel.b.y, 1500, 0)
        self.assertTrue(duel.b.request(0xc, offset))
        self.assertNotEqual(duel.b.call(lambda: duel.b.c.movement.position[0]), duel.b.x+200)
        roll = duel.b.dispatch(request(1107005, 2404, 0, actor=duel.b.e.actor, direction=0.))
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in roll))
        self.assertEqual(self.binding(duel), row)

        guard = request(18109501, 2402, 0, actor=duel.b.e.actor, direction=0.)
        with patch.object(duel.b.store, '_commit', side_effect=OSError('test Shouzhong write failure')):
            duel.b.dispatch(guard)
        self.assertEqual(self.binding(duel), row)
        duel.b.dispatch(guard)
        duel.flush(2)
        self.assertTrue(duel.b.call(lambda: duel.b.e.last_result['accepted']), duel.b.events[-10:])
        self.assertIsNone(self.binding(duel))
        duel.b.request(0xc, offset)
        self.assertEqual(duel.b.call(lambda: duel.b.c.movement.position[0]), duel.b.x+200)
        duel.a.dispatch(raw)
        duel.flush(2)
        self.assertEqual(len(duel.service.transfers.jobs), 1)
        self.assertIsNone(self.binding(duel))

    def test_wuqu_retries_receiver_store_once_then_binds_for_four_seconds(self):
        duel = self.ready(knack=(58302, 20009310), distance=1800)
        self.cast(duel)
        with patch.object(duel.b.store, '_commit', side_effect=OSError('test Rumeng write failure')):
            duel.advance(.9)
        job, = duel.service.transfers.jobs.values()
        self.assertFalse(job.target_committed)
        self.assertIsNone(self.binding(duel))
        duel.advance(.26)
        duel.flush(3)
        self.assertTrue(job.target_committed)
        self.assertTrue(job.ack.value['applied'])
        row = self.binding(duel)
        self.assertGreater(row['until']-duel.now, 3.5)
        self.assertEqual(job.request.payload['source']['facts']['seconds'], 4.)
        duel.advance(4.01)
        duel.b.request(0xc, struct.pack('>iiiB', duel.b.x+200, duel.b.y, 1500, 0))
        self.assertEqual(duel.b.call(lambda: duel.b.c.movement.position[0]), duel.b.x+200)

    def test_liyuan_ward_resists_bound_without_installing_control(self):
        duel = self.ready(distance=500)
        duel.b.dispatch(request(18106001, 2402, 0, actor=duel.b.e.actor, direction=0.))
        duel.flush(2)
        self.cast(duel)
        duel.advance(.9)
        duel.flush(3)
        job, = duel.service.transfers.jobs.values()
        self.assertTrue(job.target_committed)
        self.assertFalse(job.ack.value['applied'])
        self.assertIsNone(self.binding(duel))

    def test_original_range_and_qisha_require_valid_target_before_payment(self):
        for options in ({'distance': 1801}, {'knack': (58303, 20009320)}):
            with self.subTest(options=options):
                duel = self.ready(**options)
                before = duel.a.state()['cooldowns']
                self.cast(duel)
                self.assertEqual(duel.a.state()['cooldowns'], before)
                self.assertFalse(duel.service.transfers.jobs)
                self.assertIsNone(self.binding(duel))
