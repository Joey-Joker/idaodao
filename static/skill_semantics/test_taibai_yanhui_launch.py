"""燕回武曲从实际后撤发出至首次腾空的受击边界。"""
import copy
from functools import partial
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from native_air_fact import POLICY
from native_taibai_mechanics import HUIFENG, YANHUI, YANXIA
from static.skill_semantics import test_taibai_yanhui_evade as evade


class PlayerLaunchTests(unittest.TestCase):
    setUp = evade.YanhuiEvadeTests.setUp
    cast = evade.YanhuiEvadeTests.cast
    retreat = evade.YanhuiEvadeTests.retreat
    attack = evade.YanhuiEvadeTests.attack
    marker = evade.YanhuiEvadeTests.marker
    live = evade.YanhuiEvadeTests.live

    def air(self, value):
        # 原生腾空标记可以先于高度变化，保持接触双方的位置不变。
        b = self.x.b
        b.sample = partial(type(b).sample, b, height=0, air=value)
        b.call(b.sample)

    def test_paid_retreat_evades_before_first_air_sample(self):
        raw = self.retreat(airborne=False)
        x = self.x
        self.assertTrue(x.b.state()['entry']['status']['career_motion_issued']['motion_issued'])
        before = x.b.state()['powers']
        self.air(False)
        plan = self.attack(4951)
        after = x.b.state()['powers']
        self.assertEqual([hit['hit'] for hit in plan['hits']], [False])
        self.assertEqual((after[0], after[3]), (before[0], before[3]))
        self.assertEqual(after[9], (2, 5))
        self.assertEqual(self.live(), {})
        self.air(True)
        self.air(False)
        x.b.dispatch(raw)
        x.advance(1.1)
        self.assertIsNone(self.marker())

    def test_later_jump_cannot_activate_retreat_with_no_air_during_motion(self):
        self.retreat(airborne=False)
        self.x.now += .75
        self.x.a.call(self.x.a.sample)
        self.air(True)
        before = self.x.b.state()['hp']
        plan = self.attack(4952)
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertLess(self.x.b.state()['hp'][0], before[0])
        self.assertIsNone(self.marker())

    def test_takeoff_during_motion_survives_late_first_incoming(self):
        self.retreat(airborne=False)
        self.x.now += .15
        self.air(True)
        self.x.now += .6
        self.x.a.call(self.x.a.sample)
        self.air(True)
        before = self.x.b.state()['hp']
        plan = self.attack(4953)
        self.assertFalse(plan['hits'][0]['hit'])
        self.assertEqual(self.x.b.state()['hp'], before)
        self.assertTrue(self.marker()['air_seen'])

    def test_first_landing_before_poll_also_ends_launch(self):
        self.retreat(airborne=False)
        self.air(True)
        self.air(False)
        self.air(True)
        plan = self.attack(4954)
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertIsNone(self.marker())


class NpcLaunchTests(unittest.TestCase):
    attack = evade.YanhuiNpcEvadeTests.attack

    @classmethod
    def setUpClass(cls):
        from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
        CurrentDescriptionTests.setUpClass()
        cls.profiles = CurrentDescriptionTests.profiles
        original = Path(__file__).resolve().parents[2] / 'tmp/taibai_yanhui_behavior_complete_20261205.json'
        behavior = json.loads(original.read_bytes())['row']
        actor, = behavior['mBehaviorElements'][0]['mAttackerInfos']
        case, = actor['mBehaviorCases']
        moves = case['mBehaviorAtom']['m_vecMoveBehaviorSet']
        cls.duration = max(row['m_fLeftTime'] + row['m_fTime'] for row in moves if row['mEnable'])

    def ready(self, *, delay=0, wuqu=True):
        from static.skill_semantics.test_taibai_current_description import CurrentDescriptionTests
        from static.skill_semantics.test_shendao_cloud_body import ShendaoCloudBodyTests
        f, e = CurrentDescriptionTests.ready(self, (16112100,) if wuqu else (), sword=5)
        terrain = f.f.terrain
        original = terrain.player_sample

        def sample(scene, actor, map_id):
            return dict(original(scene, actor, map_id), actor=str(actor), map_id=map_id,
                        scene=scene, z_factor=2, placement_sequence=1,
                        native_air=dict(policy=POLICY, known=True, value=False, flags=0, forced=0, extra=0))

        terrain.player_sample = sample
        f.route(YANHUI, 4955)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        f.clock.advance(delay)
        for _ in range(20):
            ShendaoCloudBodyTests.ground(self, f)
            f.r.accepted(f.skills.poll_replies())
            if e.state['status'].get('career_motion_issued', {}).get('motion_issued'):
                return f, e
            f.clock.advance(.01)
        self.fail('原后撤未发出')

    def test_delay_and_failed_hit_save_do_not_consume_or_extend_ground_launch(self):
        f, e = self.ready(delay=.2)
        before = copy.deepcopy((e.state, f.effect.powers))
        f.clock.advance(self.duration - .01)
        with patch.object(f.store, '_commit', side_effect=OSError('受击保存失败')):
            with self.assertRaisesRegex(OSError, '受击保存失败'):
                self.attack(f)
        self.assertEqual((e.state, f.effect.powers), before)
        self.assertTrue(self.attack(f))
        self.assertEqual(f.effect.powers[0], before[1][0])
        self.assertEqual(f.effect.powers[3], before[1][3])
        f.clock.advance(.02)
        self.assertTrue(self.attack(f))
        self.assertLess(f.effect.powers[0][0], before[1][0][0])
        self.assertNotIn(evade.MARK, e.state['career_semantics']['1']['counters'])

    def test_piercing_cannot_be_dodged_during_launch(self):
        f, e = self.ready()
        f.r.boss['pierces_immunity'] = True
        before = f.effect.powers[0]
        self.assertTrue(self.attack(f))
        self.assertLess(f.effect.powers[0][0], before[0])

    def test_yanxia_during_launch_preserves_evasion_without_renewing_it(self):
        f, e = self.ready()
        f.clock.advance(.19)
        f.route(YANXIA, 4957)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        before = f.effect.powers[0]
        self.assertTrue(self.attack(f))
        self.assertEqual(f.effect.powers[0], before)
        f.clock.advance(self.duration - .19 + .001)
        self.assertTrue(self.attack(f))
        self.assertLess(f.effect.powers[0][0], before[0])

    def test_only_successful_attack_ends_launch(self):
        f, e = self.ready()
        # 公共调息（含客户端预输入容差）之外的回风仍被拒绝。
        f.clock.advance(.05)
        f.route(HUIFENG, 4958)
        self.assertFalse(e.last_result['accepted'])
        self.assertIn('公共调息', e.last_result['reason'])
        f.clock.advance(.47)
        before = f.effect.powers[0]
        with patch.object(f.store, '_commit', side_effect=OSError('回风保存失败')):
            f.route(HUIFENG, 4959)
        self.assertTrue(self.attack(f))
        self.assertEqual(f.effect.powers[0], before)
        f.route(HUIFENG, 4960)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertNotIn(evade.MARK, e.state['career_semantics']['1']['counters'])
        self.assertTrue(self.attack(f))
        self.assertLess(f.effect.powers[0][0], before[0])

    def test_real_takeoff_before_long_pause_outlives_phase_permission(self):
        from npc_terrain import TerrainBridge
        f, e = self.ready()
        deadline = max(p['expires'] for p in e.issued.values()
                       if p['root'] == YANHUI and p['kind'] == 'default')
        actor, mid, scene, _ = e.scope
        bridge = TerrainBridge(clock=f.clock)
        bridge.activate(scene, actor, mid)
        x, y, z, layer = f.f.terrain.point
        for seq, at in ((2, f.clock() + .15), (3, deadline + .2)):
            f.clock.advance(at - f.clock())
            self.assertTrue(bridge.receive(dict(kind='npc_player_sample', actor=str(actor),
                scene=scene, map_id=mid, placement_sequence=seq, physical_position=[x, y, z],
                position=[x, y, z // 2, layer], z_factor=2, native_air=dict(policy=POLICY,
                    known=True, value=True, flags=0x40000, forced=0, extra=0))))
        f.f.terrain.player_sample = bridge.player_sample
        f.r.accepted(f.skills.poll_replies())
        self.assertIsNone(e.pending)
        before = f.effect.powers[0]
        self.assertTrue(self.attack(f))
        self.assertEqual(f.effect.powers[0], before)
        self.assertTrue(e.state['career_semantics']['1']['counters'][evade.MARK]['air_seen'])

    def test_plain_yanhui_cannot_evade_during_launch(self):
        f, e = self.ready(wuqu=False)
        before = f.effect.powers[0]
        self.assertTrue(self.attack(f))
        self.assertLess(f.effect.powers[0][0], before[0])
        self.assertNotIn(evade.MARK, e.state['career_semantics']['1']['counters'])


class TakeoffHistoryTests(unittest.TestCase):
    def test_receive_time_wins_over_supplied_history_and_resets_on_rejump_and_scene(self):
        from native_air_fact import project
        from npc_terrain import TerrainBridge
        actor, scene = (1 << 48) + 19, 'b' * 32
        bridge = TerrainBridge(clock=lambda: now)
        now = 100.
        bridge.activate(scene, actor, 10001)
        for index, (at, air, expected) in enumerate(((100., False, None), (100.15, True, 100.15),
                (100.75, True, 100.15), (101., False, None), (101.25, True, 101.25),
                (101.5, True, 101.5)), 1):
            now = at
            if index == 6:
                bridge.activate(scene, actor, 10001)
            payload = dict(kind='npc_player_sample', actor=str(actor), scene=scene, map_id=10001,
                           placement_sequence=index, physical_position=[100, 100, 1000],
                           position=[100, 100, 500, 0], z_factor=2, _owned_air_history={'takeoff_at': 1.},
                           native_air=dict(policy=POLICY, known=True, value=air,
                                           flags=0x40000 if air else 0, forced=0, extra=0))
            self.assertTrue(bridge.receive(payload))
            facts = project({'scope': (actor, 10001, scene, 0)}, bridge.player_sample(scene, actor, 10001))
            self.assertEqual(facts.get('native_air_takeoff_at'), expected)
            self.assertEqual(facts['native_air_landing_sequence'], 4 if index in (4, 5) else 0)
