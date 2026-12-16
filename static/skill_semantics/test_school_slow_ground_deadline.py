"""真实破穴、冲盈和光命中后，迟到地形回执不能延长减速移动。"""
import copy
import unittest

from static.skill_semantics import test_taibai_poxue_walk as poxue_walk
from static.skill_semantics import test_taibai_shared_debuffs as shared_debuffs
from static.skill_semantics import test_zhenwu_heguang_contract as heguang_contract
from static.skill_semantics import test_longshou_party_combat as shared_combat
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase
from static.skill_semantics.test_longshou_party_combat import ThreatProtocol


class PrivateSlowGroundTests(unittest.TestCase):
    setUpClass = classmethod(poxue_walk.PrivatePoxueWalkTests.setUpClass.__func__)
    ready = poxue_walk.PrivatePoxueWalkTests.ready
    cast = poxue_walk.PrivatePoxueWalkTests.cast
    pump = poxue_walk.PrivatePoxueWalkTests.pump
    walk = poxue_walk.PrivatePoxueWalkTests.walk
    hit = poxue_walk.PrivatePoxueWalkTests.hit

    def test_delayed_poxue_reply_rechecks_remaining_slow_lifetime(self):
        f, e = self.ready()
        until = self.hit(f, e, 6430)
        f.clock.advance(until - f.clock() - .2)
        self.walk(f, e, answer=False)
        pending = copy.deepcopy(f.r.pending_height)
        f.clock.advance(.1)
        self.walk(f, e, answer=True)
        self.assertIsNone(f.r.boss['step'], '旧回执将0.2秒慢速段从剩余0.1秒处开始')
        self.assertNotEqual(f.r.pending_height['id'], pending['id'])
        self.walk(f, e, answer=True)
        step = f.r.boss['step']
        self.assertIsNotNone(step)
        self.assertLessEqual(step['end_at'], until)
        queried = f.f.terrain.calls[-1]['points'][0]
        self.assertEqual(step['end'][:2], (queried['x'], queried['y']))

    def test_short_delay_uses_original_endpoint_when_it_still_fits(self):
        f, e = self.ready()
        until = self.hit(f, e, 6431)
        self.walk(f, e, answer=False)
        pending = copy.deepcopy(f.r.pending_height)
        count = len(f.f.terrain.calls)
        f.clock.advance(.1)
        self.walk(f, e, answer=True)
        self.assertEqual(len(f.f.terrain.calls), count)
        self.assertIsNone(f.r.pending_height)
        self.assertIsNotNone(f.r.boss['step'])
        self.assertLessEqual(f.r.boss['step']['end_at'], until)
        self.assertEqual(f.r.boss['walk_speed'], pending['speed'])

    def test_diagonal_last_segment_keeps_integer_endpoint_inside_deadline(self):
        for dx, dy in ((2000, 2000), (-2000, 2000), (-2000, -2000), (2000, -2000)):
            with self.subTest(dx=dx, dy=dy):
                f, e = self.ready()
                until = self.hit(f, e, 6432)
                f.clock.advance(until - f.clock() - .2)
                r = f.r
                x, y, z, layer = r.boss['physical']
                destination = (x + dx, y + dy, z, layer)
                r._walk(r.boss, destination, e, f.clock())
                f.f.terrain.complete()
                r._walk(r.boss, destination, e, f.clock())
                step = r.boss['step']
                self.assertIsNotNone(step, '整数端点舍入不应重复申请同一条超时路径')
                self.assertLessEqual(step['end_at'], until)
                endpoint = f.f.terrain.calls[-1]['points'][0]
                self.assertEqual(step['wire_end'][:2], (endpoint['x'], endpoint['y']))
                self.doCleanups()

    def test_sub_centimeter_remainder_waits_without_repeating_zero_length_query(self):
        f, e = self.ready()
        until = self.hit(f, e, 6433)
        f.clock.advance(until - f.clock() - .001)
        count = len(f.f.terrain.calls)
        for _ in range(3):
            self.walk(f, e, answer=True)
        self.assertIsNone(f.r.boss['step'])
        self.assertIsNone(f.r.pending_height)
        self.assertEqual(len(f.f.terrain.calls), count)
        f.clock.advance(until - f.clock())
        self.walk(f, e, answer=True)
        self.assertIsNotNone(f.r.boss['step'])

    def test_rejected_replacement_ground_does_not_move_npc(self):
        f, e = self.ready()
        until = self.hit(f, e, 6434)
        f.clock.advance(until - f.clock() - .2)
        self.walk(f, e, answer=False)
        f.clock.advance(.1)
        self.walk(f, e, answer=True)
        self.assertIsNone(f.r.boss['step'])
        f.f.terrain.complete(ok=False)
        self.walk(f, e, answer=False)
        self.assertIsNone(f.r.boss['step'])
        self.assertIsNone(f.r.pending_height)


class SharedSlowGroundTests(ThreatProtocol, LongshouPartyCase):
    career_pair = (1, 0)
    expanded_config = True
    steady_boss = shared_combat.SharedDriverTests.steady_boss
    steps = shared_combat.SharedDaquyingTests.field_steps
    heguang = shared_combat.SharedChongyingHeguangTests.heguang

    def ready_slow(self):
        self.heguang(spell=18111001)
        for _ in range(12):
            self.advance(.2)
            self.flush(4)
            boss = self.a.dungeon_state()['boss']
            if 'heguang_slow_until' in boss:
                break
        else:
            self.fail('真实首道和光未提交减速')
        return boss['heguang_slow_until']

    def check_delayed_reply(self, *, retreat):
        until = self.ready_slow()
        self.now = until - .2
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        self.a.answer_heights = False
        x, y, z, layer = self.a.dungeon_state()['boss']['physical']
        def walk():
            r = self.a.c.dungeon
            r.retry_height = 0.
            r._walk(r.boss, (x + (1 if retreat else 2000), y, z, layer), self.a.e, self.now)
            return copy.deepcopy((r.boss['step'], r.pending_height))
        step, pending = self.a.call(walk)
        self.assertIsNone(step)
        self.assertEqual(pending['retreat'], retreat)
        query = copy.deepcopy(self.a.terrain_messages[-1])
        self.now += .1
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        self.a.answer_heights = True
        self.a.call(lambda: self.a._terrain_command(query))
        step, replaced = self.a.call(walk)
        self.assertIsNone(step, '迟到回执延长了减速移动')
        self.assertNotEqual(replaced['id'], pending['id'])
        step, _ = self.a.call(walk)
        self.assertIsNotNone(step)
        self.assertLessEqual(step['end_at'], until)

    def test_delayed_heguang_reply_rechecks_remaining_slow_lifetime(self):
        self.check_delayed_reply(retreat=False)

    def test_heguang_retreat_uses_its_own_speed_and_same_expiry(self):
        self.check_delayed_reply(retreat=True)

    def test_two_actual_slows_restore_only_the_expired_factor(self):
        from math import pi
        from static.world_mobs.test_world_mob_runtime import request
        import native_taibai_mechanics as tb
        until = self.ready_slow()
        actor = self.a.dungeon_state()['boss']['actor']
        self.record(self.a, self.a.dispatch(request(tb.POXUE, 6435, actor, actor=self.a.e.actor, direction=pi)))
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']))
        self.advance(.2)
        self.flush(5)
        boss = self.a.dungeon_state()['boss']
        self.assertGreater(boss['taibai_poxue_until'], until)
        self.now = until - .2
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        self.a.answer_heights = False
        x, y, z, layer = boss['physical']
        def walk():
            r = self.a.c.dungeon
            r.retry_height = 0.
            r._walk(r.boss, (x + 2000, y, z, layer), self.a.e, self.now)
            return copy.deepcopy(r.pending_height)
        combined = self.a.call(walk)
        self.assertTrue(combined['heguang_slow'])
        self.assertTrue(combined['taibai_poxue'])
        self.now = until
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        remaining = self.a.call(walk)
        self.assertNotEqual(combined['id'], remaining['id'])
        self.assertNotIn('heguang_slow', remaining)
        self.assertTrue(remaining['taibai_poxue'])
        self.assertEqual(combined['speed'], int(remaining['speed'] * .4))
        self.now = boss['taibai_poxue_until']
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        normal = self.a.call(walk)
        self.assertEqual(remaining['speed'], int(normal['speed'] * .7))
        self.assertNotIn('taibai_poxue', normal)


class PrivateHeguangGroundTests(unittest.TestCase):
    setUpClass = classmethod(heguang_contract.HeguangEmpoweredContractTests.setUpClass.__func__)
    ready = heguang_contract.HeguangEmpoweredContractTests.ready
    arm = heguang_contract.HeguangEmpoweredContractTests.arm
    settle = heguang_contract.HeguangEmpoweredContractTests.settle
    next_phase = heguang_contract.HeguangEmpoweredContractTests.next_phase
    walk = poxue_walk.PrivatePoxueWalkTests.walk

    def test_delayed_private_heguang_reply_rechecks_expiry(self):
        f, r, e = self.ready()
        self.arm(f, r, e)
        f.route(18108001, 6436)
        self.assertTrue(e.last_result['accepted'])
        self.next_phase(f, r, e)
        until = r.boss['heguang_slow_until']
        f.clock.advance(until - f.clock() - .2)
        self.walk(f, e, answer=False)
        pending = copy.deepcopy(r.pending_height)
        f.clock.advance(.1)
        x, y, z, layer = r.boss['physical']
        # 此夹具的take自动回答；一次调用只消费旧回执，下一次才消费替换请求。
        r._walk(r.boss, (x + 2000, y, z, layer), e, f.clock())
        self.assertIsNone(r.boss['step'])
        self.assertNotEqual(r.pending_height['id'], pending['id'])
        self.walk(f, e, answer=True)
        self.assertIsNotNone(r.boss['step'])
        self.assertLessEqual(r.boss['step']['end_at'], until)


class SharedPoxueGroundTests(ThreatProtocol, LongshouPartyCase):
    career_pair = (0, 1)
    expanded_config = True
    ready = shared_debuffs.SharedTaibaiDebuffTests.ready
    check_delayed_reply = SharedSlowGroundTests.check_delayed_reply

    def ready_slow(self):
        import native_taibai_mechanics as tb
        self.ready()
        self.prepare_skill_hit(tb.POXUE, 6437)
        self.flush(4)
        return self.a.dungeon_state()['boss']['taibai_poxue_until']

    def test_delayed_shared_poxue_reply_rechecks_expiry(self):
        self.check_delayed_reply(retreat=False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
