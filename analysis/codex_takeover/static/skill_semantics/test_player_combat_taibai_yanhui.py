"""燕回朝阳通过双连接真实压制、击飞来源解控。"""
import copy
import functools
import unittest
from unittest.mock import patch

from native_taibai_mechanics import YANHUI
from static.skill_semantics.player_daosheng_20261117 import test_main as fixture
from static.skill_semantics.player_daosheng_20261117.test_control_session import ControlSessionTests
from static.world_mobs.test_world_mob_runtime import request


def answer_height(owner):
    def answer():
        job = owner.c.skill_facts.pending
        _, query = owner.terrain.waiting[job['ticket']]
        point, = query['points']
        assert point['key'] == 'skill-ground-proof'
        return owner.terrain.receive(dict(query, kind='npc_height_result',
            points=[dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)]))
    return owner.call(answer)


class YanhuiPlayerTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerDaoshengTests()
        self.x.setUp(careers=(0, 1))
        self.addCleanup(self.x.doCleanups)
        self.x.target_hp(1000000, 1000000)
        self.x.b.call(lambda: self.x.b.effect.powers.update({3: (1, 110), 9: (5, 5)}))
        self.x.duel()

    live = ControlSessionTests.live
    heguang = ControlSessionTests.heguang

    def suppress(self):
        self.x.cast(980)
        self.x.settle(980)
        self.assertIn('suppression', self.live())

    def cast(self, flow=981):
        x = self.x
        raw = request(YANHUI, flow, 0, actor=x.b.e.actor, direction=0.)
        x.b.dispatch(raw)
        x.flush(3)
        if x.b.call(lambda: x.b.c.skill_facts.cloud_body_request is not None):
            self.assertTrue(answer_height(x.b))
            x.flush(3)
        return raw

    def test_actual_suppression_clears_and_sword_spent_once(self):
        x = self.x
        self.suppress()
        raw = self.cast()
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertEqual(self.live(), {})
        self.assertEqual(x.b.state()['powers'][9], (0, 5))
        after = copy.deepcopy(x.b.state())
        x.b.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.b.state()['powers'], after['powers'])
        self.assertEqual(x.b.state()['cooldowns'], after['cooldowns'])

    def test_actual_knockup_and_linked_knockdown_clear(self):
        x = self.x
        self.heguang()
        self.assertEqual(set(self.live()), {'knockup', 'knockdown'})
        self.cast()
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertEqual(self.live(), {})
        buffs = x.b.state()['entry'].get('buffs', {}).get(str(x.b.e.actor), {})
        self.assertNotIn('1004', buffs)
        self.assertNotIn('1001', buffs)

    def test_actual_airborne_knockup_clears_and_issues_backward_path(self):
        from native_career_motion_owner import _events
        from static.mall.emulate_empty_actor import CPU
        x = self.x
        self.heguang()
        x.b.sample = functools.partial(type(x.b).sample, x.b, height=400, air=True)
        x.b.call(x.b.sample)
        self.cast()
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertEqual(self.live(), {})
        motion = None
        def answer_ground():
            bridge = getattr(x.b.e, '_career_motion_bridge', None)
            if bridge is None:
                return
            for job in list(bridge.service.jobs.values()):
                self.assertTrue(x.b.terrain.receive(dict(
                    kind='npc_height_result', request_id=job.ticket,
                    scene=job.authority.scope[2], actor=str(job.authority.scope[0]),
                    map_id=job.authority.scope[1],
                    points=[dict(q, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                            for q in job.points])))
        for _ in range(40):
            x.b.call(answer_ground)
            x.advance(.1)
            x.flush(2)
            motion = x.b.state()['entry']['status'].get('career_motion_issued')
            if motion is not None:
                break
        errors = [(k, v) for k, v in x.b.events if 'motion' in k or 'exception' in k]
        failures = x.b.call(lambda: x.b.e._career_motion_bridge.failures)
        self.assertIsNotNone(motion, (errors, failures))
        self.assertEqual(motion['root'], YANHUI)
        self.assertTrue(motion['motion_issued'])
        self.assertEqual(motion['airborne_height_cm'], 400)
        self.assertEqual(motion['endpoint'][2], 1500)
        self.assertFalse(motion['arrival_verified'])
        self.assertLess(motion['endpoint'][0], x.b.x)
        packets = [packet for packet in x.sent[x.b.e.actor]
                   if packet[4:8] == bytes.fromhex('0000015f')
                   and int.from_bytes(packet[12:16], 'big') == YANHUI
                   and any(event[0] == 31 for event in _events(packet))]
        packet, = packets
        event, = [event for event in _events(packet) if event[0] == 31]
        self.assertEqual(event[4], 2)
        self.assertEqual(tuple(int.from_bytes(event[i:i+3], 'big') for i in (15, 18, 21)),
                         tuple(motion['endpoint'][:3]))
        self.assertEqual(int.from_bytes(event[11:14], 'big'), 1700)
        self.assertEqual(CPU(packet[12:]).run(0x3BEFEF0), (0, len(packet) - 12))
        self.assertFalse([v for k, v in x.b.events if k == 'career_description_phase_exception'])

    def test_store_failure_keeps_control_and_sword_then_retry_clears(self):
        x = self.x
        self.suppress()
        before = self.live()
        powers = x.b.state()['powers']
        disk = x.b.store.path.read_bytes()
        with patch.object(x.b.store, '_commit', side_effect=OSError('燕回解控存档失败')):
            self.cast()
        self.assertEqual(self.live(), before)
        self.assertEqual(x.b.state()['powers'], powers)
        self.assertEqual(x.b.store.path.read_bytes(), disk)
        self.cast(982)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-10:])
        self.assertEqual(self.live(), {})
        self.assertEqual(x.b.state()['powers'][9], (0, 5))


class YanhuiMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics.test_career_motion_owner import MotionOwnerTests
        MotionOwnerTests.setUpClass()

    def prepare(self, air):
        from native_air_fact import POLICY
        from static.combat.audit_normal_skill_routes import RouteCase
        from static.skill_semantics.test_career_motion_owner import MotionOwnerTests
        f = RouteCase(dict(MotionOwnerTests.profiles[1], _description_semantics_enabled=True))
        self.addCleanup(f.close)
        f.route(YANHUI, 333)
        e = f.skills.entry_skills
        self.assertTrue(e.last_result['accepted'], e.last_result)
        # 燕回随付款请求发起地形查询，取本次请求已经登记的实际后撤。
        service = e._career_motion_bridge.service
        job, = service.jobs.values()
        self.assertEqual((job.authority.root, job.authority.flow), (YANHUI, 333))
        self.assertIs(e.authorize(job.authority.packet), job.authority.phase)
        original_sample = f.f.terrain.player_sample

        def airborne_sample(scene, actor, map_id):
            sample = original_sample(scene, actor, map_id)
            position = sample['physical_position']
            wire = sample['position']
            sample.update(scene=scene, actor=str(actor), map_id=map_id,
                physical_position=(*position[:2], position[2] + 400),
                position=(*wire[:2], wire[2] + 200, wire[3]))
            if air is not None:
                sample['native_air'] = dict(policy=POLICY, known=True, value=air,
                    flags=0x40000 if air else 0, forced=0, extra=0)
            return sample

        f.f.terrain.player_sample = airborne_sample
        answer = MotionOwnerTests.answer(self, f, job)
        return service, job, answer

    def test_height_without_confirmed_air_keeps_ground_check(self):
        import native_career_motion_owner as motion
        for air in (None, False):
            with self.subTest(air=air):
                service, job, _ = self.prepare(air)
                with self.assertRaisesRegex(motion.MotionRejected, 'ground step/grounded limit'):
                    service.poll_prepare(job)

    def test_confirmed_air_still_requires_traversable_ground(self):
        import native_career_motion_owner as motion
        service, job, answer = self.prepare(True)
        answer['points'][1]['physical_z'] += motion.MAX_STEP + 1
        with self.assertRaisesRegex(motion.MotionRejected, 'ground step/grounded limit'):
            service.poll_prepare(job)


if __name__ == '__main__':
    unittest.main(verbosity=2)
