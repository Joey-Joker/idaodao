"""真实公共小怪链路：冷却边界、重复输入、连击出伤和跳字一致性。

所有角色、时钟和 Store 均来自独立临时测试夹具，不连接运行中的服务。
"""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/combat'), str(CORE / 'static/mall')]
from career_profiles import load_profiles
from cooldown_protocol import CooldownRow, decode_cooldown
from native_basic_attacks import ROOTS
from native_skill_cooldowns import binding, build_skill_cooldown
from static.combat import test_basic_attack_real_routes as basic_routes
from static.combat import test_entry_world as world_cases

CASES = ((5, 17100001, (17100101, 17100201, 17100301)),
         (6, 11001001, (11001101, 11001201, 11001301)))
SHAOLIN_CD = 11003101


def cooldown_rows(packets):
    return [row for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x4269
            for row in decode_cooldown(packet)[1]]


class CooldownInteractionRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        world_cases.WorldEntryTests.setUpClass()
        cls.profiles = load_profiles(130)

    def public_case(self, career):
        f = world_cases.WorldEntryTests()
        with patch.object(world_cases.fixture.RuntimeTests, 'profile', self.profiles[career]):
            f.setUp()
        self.addCleanup(f.doCleanups)
        f.c.npcs.scene = '5' * 32
        f.f.spawn()
        # 保持目标存活，才能检查同一只小怪上的连续输入和冷却。
        for mob in f.w.state['mobs'].values():
            mob['hp'] = f.w.entries[mob['point_id']]['hp'] = (700000, 700000)
            mob['original_definition'] = copy.deepcopy(mob['original_definition'])
            mob['original_definition']['attributes']['nMAX_HP'] = 700000
        return f

    def consume_hit(self, f, packets, expected_skill):
        target = f.f.target()
        hp = lambda: f.w.state['mobs'][target]['hp'][0]
        before = hp()
        out, raw = basic_routes.consume_one(f.skills, f.f.clock, f.w.accepted, packets, hp)
        hits = basic_routes.positive_feedback(out)
        self.assertEqual(len(hits), 1)
        visual, hit = hits[0]
        self.assertEqual(visual['skill'], expected_skill)
        self.assertEqual(hit['actor'], target)
        self.assertEqual(hit['amount'], before - hp())
        self.assertEqual(hit['hp'], hp())
        after = copy.deepcopy(f.w.state)
        cooldowns = dict(f.w.cooldowns)
        self.assertEqual(f.w.accepted(raw), [])
        self.assertEqual(f.w.state, after)
        self.assertEqual(f.w.cooldowns, cooldowns)
        return out

    def test_all_numbered_basic_entrances_keep_exact_zero_cooldown(self):
        for career, root in ROOTS.items():
            with self.subTest(career=career, root=root):
                captured = binding(root)
                self.assertEqual(captured['native_cd_ms'], 0)
                self.assertEqual(decode_cooldown(build_skill_cooldown(captured)),
                                 (None, [CooldownRow(1, captured['cd_id'], 0, 0)]))

    def test_same_flow_burst_preserves_pending_hit_and_cooldown(self):
        for career, root, children in CASES:
            with self.subTest(career=career):
                f = self.public_case(career)
                start = f.route(root, 501)
                e = f.skills.entry_skills
                self.assertTrue(e.last_result['accepted'], e.last_result)
                pending = e.pending
                state = copy.deepcopy(e.state)
                cooldowns = dict(f.w.cooldowns)
                saved = f.f.store.path.read_bytes()
                for _ in range(12):
                    self.assertEqual(f.route(root, 501), [])
                self.assertIs(e.pending, pending)
                self.assertEqual(e.state, state)
                self.assertEqual(f.w.cooldowns, cooldowns)
                self.assertEqual(f.f.store.path.read_bytes(), saved)
                self.consume_hit(f, start, children[0])
                after = copy.deepcopy(f.w.state)
                self.assertEqual(f.route(root, 501), [])
                self.assertEqual(f.w.state, after)

    def test_fresh_flow_burst_cannot_replace_unconsumed_default_and_can_retry(self):
        for career, root, children in CASES:
            with self.subTest(career=career):
                f = self.public_case(career)
                f.route(root, 511)
                e = f.skills.entry_skills
                pending = e.pending
                state = copy.deepcopy(e.state)
                cooldowns = dict(f.w.cooldowns)
                hp = f.w.state['mobs'][f.f.target()]['hp']
                for issued in (False, True):
                    if issued:
                        f.f.clock.now = max(f.f.clock.now, pending['next_at']) + .000001
                        raw = f.skills.poll_replies()
                        self.assertTrue(any(e.authorize(p)['kind'] == 'default' for p in raw))
                    for flow in range(512, 520):
                        rejected = f.route(root, flow)
                        self.assertTrue(rejected)
                        self.assertTrue(all(int.from_bytes(p[4:8], 'big') == 0x17d for p in rejected))
                        self.assertEqual(e.last_result['reason'], 'offline_action_hold')
                        self.assertNotIn((root, flow), e.seen)
                    self.assertIs(e.pending, pending)
                    self.assertEqual(e.state, state)
                    self.assertEqual(f.w.cooldowns, cooldowns)
                    self.assertEqual(f.w.state['mobs'][f.f.target()]['hp'], hp)
                accepted = f.w.accepted(raw)
                hits = basic_routes.positive_feedback(accepted)
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0][0]['skill'], children[0])
                self.assertEqual(hits[0][1]['amount'], hp[0] - f.w.state['mobs'][f.f.target()]['hp'][0])
                self.assertEqual(f.w.accepted(raw), [])
                start = f.route(root, 512)
                self.assertTrue(e.last_result['accepted'], e.last_result)
                self.consume_hit(f, start, children[1])

    def test_consumed_default_allows_immediate_next_press_and_three_child_hits(self):
        for career, root, children in CASES:
            with self.subTest(career=career):
                f = self.public_case(career)
                e = f.skills.entry_skills
                for flow, child in enumerate(children, 531):
                    start = f.route(root, flow)
                    self.assertTrue(e.last_result['accepted'], e.last_result)
                    self.assertEqual(cooldown_rows(start), [])
                    self.consume_hit(f, start, child)
                    self.assertIsNotNone(e.pending)
                    self.assertLess(f.f.clock(), e.pending['next_at'])
                    self.assertLessEqual(f.w.cooldowns[binding(root)['cd_id']], f.f.clock())
                self.assertNotIn(SHAOLIN_CD, f.w.cooldowns)

    def test_rejected_cooling_skill_preserves_pending_basic_and_never_extends_deadline(self):
        f = self.public_case(6)
        start = f.route(SHAOLIN_CD, 551)
        self.assertEqual(cooldown_rows(start), [CooldownRow(1, SHAOLIN_CD, 15000, 15000)])
        deadline = f.w.cooldowns[SHAOLIN_CD]
        basic = f.route(11001001, 552)
        e = f.skills.entry_skills
        self.assertTrue(e.last_result['accepted'], e.last_result)
        pending = e.pending
        before = copy.deepcopy(f.w.state)
        saved = f.f.store.path.read_bytes()
        for flow in range(553, 565):
            rejected = f.route(SHAOLIN_CD, flow)
            self.assertTrue(rejected)
            self.assertTrue(all(int.from_bytes(p[4:8], 'big') == 0x17d for p in rejected))
        self.assertIs(e.pending, pending)
        self.assertEqual(f.w.cooldowns[SHAOLIN_CD], deadline)
        self.assertEqual(f.w.state, before)
        self.assertEqual(f.f.store.path.read_bytes(), saved)
        out = self.consume_hit(f, basic, 11001101)
        self.assertEqual(f.w.cooldowns[SHAOLIN_CD], deadline - 2)
        self.assertEqual(len(cooldown_rows(out)), 1)

    def test_shaolin_public_hits_reduce_actual_cooldown_once_preserving_effective_total(self):
        for total in (15000, 12000):
            with self.subTest(total=total):
                f = self.public_case(6)
                row = next(r for r in f.c.profile['resources']['rows'] if r['id'] == SHAOLIN_CD)
                row['cdLength'] = total
                self.assertEqual(cooldown_rows(f.route(SHAOLIN_CD, 571)),
                                 [CooldownRow(1, SHAOLIN_CD, total, total)])
                for flow, child, reduction in ((572, 11001101, 2), (573, 11001201, 2), (574, 11001301, 3)):
                    deadline = f.w.cooldowns[SHAOLIN_CD]
                    out = self.consume_hit(f, f.route(11001001, flow), child)
                    self.assertEqual(f.w.cooldowns[SHAOLIN_CD], deadline - reduction)
                    self.assertEqual(cooldown_rows(out), [CooldownRow(1, SHAOLIN_CD,
                        round((deadline - reduction - f.f.clock()) * 1000), total)])
                    self.assertEqual(f.route(11001001, flow), [])
                    self.assertEqual(f.w.cooldowns[SHAOLIN_CD], deadline - reduction)

    def test_exact_expiry_accepts_a_previously_rejected_flow_without_added_delay(self):
        f = self.public_case(6)
        self.assertEqual(cooldown_rows(f.route(SHAOLIN_CD, 591)),
                         [CooldownRow(1, SHAOLIN_CD, 15000, 15000)])
        deadline = f.w.cooldowns[SHAOLIN_CD]
        f.f.clock.now = deadline - .000001
        rejected = f.route(SHAOLIN_CD, 592)
        self.assertTrue(rejected)
        self.assertTrue(all(int.from_bytes(p[4:8], 'big') == 0x17d for p in rejected))
        self.assertEqual(f.w.cooldowns[SHAOLIN_CD], deadline)
        f.f.clock.now = deadline
        accepted = f.route(SHAOLIN_CD, 592)
        self.assertEqual(cooldown_rows(accepted), [CooldownRow(1, SHAOLIN_CD, 15000, 15000)])
        self.assertEqual(f.w.cooldowns[SHAOLIN_CD], deadline + 15)
        self.assertEqual(f.route(SHAOLIN_CD, 592), [])
        self.assertEqual(f.w.cooldowns[SHAOLIN_CD], deadline + 15)


if __name__ == '__main__':
    unittest.main()
