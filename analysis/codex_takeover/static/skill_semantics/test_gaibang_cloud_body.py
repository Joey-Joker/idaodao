"""追风踢低空真实 Entry；原 CompareHeight300、同场景 Air 和地形。"""
import copy
import math
import unittest

from native_air_fact import POLICY
from native_skill_facts import SkillFacts
import native_career_motion_bridge as motion
import native_gaibang_mechanics as g
from static.skill_semantics import test_gaibang_description_contract as description
from static.world_mobs.test_world_mob_runtime import request


class GaibangCloudBodyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.GaibangDescriptionTests.setUpClass()
        cls.profiles = description.GaibangDescriptionTests.profiles

    ready = description.GaibangDescriptionTests.ready

    def fixture(self, height, *, air=True):
        f, r, e = self.ready()
        terrain = f.f.terrain
        original = terrain.player_sample
        x, y, _, layer = terrain.point
        terrain.point = (x, y, 1000 + height, layer)
        terrain.wire_z = 500 + height / 2

        def sample(scene, actor, map_id):
            return dict(original(scene, actor, map_id), actor=str(actor), map_id=map_id,
                scene=scene, z_factor=2, native_air=dict(policy=POLICY, known=air is not None,
                    value=air is True, flags=0x40000 if air else 0, forced=0, extra=0))

        terrain.player_sample = sample
        scope = (e.actor, r.context['map_id'], f.c.npcs.scene, r.context['id'])
        f.c.world_mobs = None
        f.c._request_boundary = None
        f.c.power4_scope = lambda: dict(actor=scope[0], map_id=scope[1], scene=scope[2], instance=scope[3])
        f.c.skill_facts = SkillFacts(f.c, terrain, f.emit, clock=f.clock)
        f.effect.powers[9] = (0, 100)
        return f, e, scope

    def ground(self, f):
        for q in f.f.terrain.calls:
            if q['id'] not in f.f.terrain.results:
                f.f.terrain.results[q['id']] = dict(scene=q['scene'], points=[dict(p,
                    ok=True, physical_z=1000, wire_z=500, z_factor=2) for p in q['points']])

    def prove(self, f, scope, height):
        facts = f.c.skill_facts
        facts.poll()
        self.ground(f)
        facts.poll()
        self.assertEqual(facts.height(scope, f.f.terrain.player_sample(scope[2], scope[0], scope[1])), height)

    def raw(self, f, e, flow):
        return request(g.ZHUIFENG, flow, f.r.boss['actor'], actor=e.actor, direction=math.pi)

    def dispatch(self, f, raw):
        pre = f.r.preflight(0x172, raw)
        return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172, raw) or [])

    def pump(self, f):
        for _ in range(40):
            self.ground(f)
            f.r.accepted(f.skills.poll_replies())
            if any(k == 'career_entry_phase_committed' and v['root'] == g.ZHUIFENG for k, v in f.events):
                return
            f.clock.advance(.05)
        self.fail('追风踢实际阶段未完成')

    def saved(self, f, e):
        return copy.deepcopy((e.state, e.generation, e.serial, e.pending, f.effect.powers,
            f.r.cooldowns, f.store.state, f.r.boss)), f.store.path.read_bytes()

    def test_root_original_height_gate_is_exactly_300_cm(self):
        f, e, _ = self.fixture(0, air=False)
        frame, = e.row(g.ZHUIFENG)['functions']['NeedsStatusFunc']['frames']
        condition, = frame['conditions']
        self.assertEqual(condition['operation_name'], 'CompareHeight')
        self.assertEqual([a['value'] for a in condition['arguments']], ['EventSource', '>', str(g.CLOUD_BODY_MAX_HEIGHT_CM)])
        operation, = frame['operations']
        self.assertEqual(operation['operation_name'], 'BlockEvent')
        self.assertEqual(g.CLOUD_BODY_MAX_HEIGHT_CM, 300)

    def test_low_air_emits_1500_path_damage_knockdown_and_force50_once(self):
        for height in (100, 250, 300):
            with self.subTest(height=height):
                f, e, scope = self.fixture(height)
                self.prove(f, scope, height)
                hp = f.r.boss['hp'][0]
                x, y, _, layer = f.f.terrain.point
                raw = self.raw(f, e, 6540)
                self.dispatch(f, raw)
                self.assertTrue(e.last_result['accepted'], e.last_result)
                self.pump(f)
                issued = e.state['status']['career_motion_issued']
                self.assertEqual(issued['root'], g.ZHUIFENG)
                self.assertEqual(issued['low_airborne_height_cm'], height)
                self.assertEqual(issued['endpoint'], (x-1500, y, 500, layer))
                self.assertTrue(issued['motion_issued'])
                self.assertFalse(issued['arrival_verified'])
                self.assertLess(f.r.boss['hp'][0], hp)
                self.assertEqual(f.effect.powers[9], (50, 100))
                self.assertGreater(f.r.boss['career_control_until'], f.clock())
                self.assertEqual(motion.errors(e), [])
                before = self.saved(f, e)
                self.dispatch(f, raw)
                self.assertEqual(self.saved(f, e), before)
                self.doCleanups()

    def test_above_original_boundary_rejected_without_payment(self):
        f, e, scope = self.fixture(301)
        self.prove(f, scope, 301)
        before = self.saved(f, e)
        self.dispatch(f, self.raw(f, e, 6541))
        self.assertFalse(e.last_result['accepted'], e.last_result)
        self.assertEqual(self.saved(f, e), before)

    def test_direct_air_entry_without_height_never_pays(self):
        f, e, _ = self.fixture(100)
        before = self.saved(f, e)
        self.dispatch(f, self.raw(f, e, 6542))
        self.assertEqual(e.last_result['reason'], 'gaibang_cloud_body_height_unavailable')
        self.assertEqual(self.saved(f, e), before)

    def test_first_air_sample_defers_and_resumes_once_after_proof(self):
        f, e, scope = self.fixture(300)
        facts = f.c.skill_facts
        raw = self.raw(f, e, 6543)
        before = self.saved(f, e)
        self.assertEqual(facts.defer_cloud_body(raw), [])
        self.assertEqual(facts.defer_cloud_body(raw), [])
        self.assertEqual(facts.resume_cloud_body(lambda *a: self.fail('无高度证据时不得重放')), [])
        self.assertEqual(self.saved(f, e), before)
        self.prove(f, scope, 300)
        facts.resume_cloud_body(lambda mid, packet: self.dispatch(f, packet))
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(facts.resume_cloud_body(lambda *a: self.fail('重复云体重放')), [])
        self.pump(f)
        self.assertEqual(f.effect.powers[9], (50, 100))
        self.assertEqual(motion.errors(e), [])

    def test_air_height_timeout_never_dispatches_or_pays(self):
        f, e, _ = self.fixture(100)
        before = self.saved(f, e)
        facts = f.c.skill_facts
        self.assertEqual(facts.defer_cloud_body(self.raw(f, e, 6544)), [])
        f.clock.advance(2)
        replies = facts.resume_cloud_body(lambda *a: self.fail('过期云体不得施放'))
        self.assertEqual(len(replies), 1)
        self.assertEqual(int.from_bytes(replies[0][4:8], 'big'), 0x17d)
        self.assertIsNone(facts.cloud_body_request)
        self.assertEqual(self.saved(f, e), before)

    def test_missing_native_air_never_grants_low_air_motion(self):
        for air in (False, None):
            with self.subTest(air=air):
                f, e, scope = self.fixture(100, air=air)
                self.prove(f, scope, 100)
                hp = f.r.boss['hp']
                self.dispatch(f, self.raw(f, e, 6545))
                for _ in range(40):
                    self.ground(f)
                    f.r.accepted(f.skills.poll_replies())
                    f.clock.advance(.05)
                self.assertEqual(f.r.boss['hp'], hp)
                self.assertEqual(f.effect.powers[9], (0, 100))
                self.assertNotIn('career_motion_issued', e.state['status'])
                self.assertEqual([x['error'] for x in motion.errors(e)], ['Original sampled ground step/grounded limit'])
                self.doCleanups()


if __name__ == '__main__':
    unittest.main()
