"""真实空间查询完成后，公共组和共享组9仍须在提交前复核。"""
from contextlib import ExitStack
import copy
import unittest
from unittest.mock import patch

import test_fashion_spatial_cast as spatial
import native_entry_world as world
from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_white_egret_resources import ROOT as EGRET
from native_skill_cooldowns import binding
from skill_support import build_cast_failure

LANYUE = 20162407


def rows(packets):
    return [row for packet in packets if spatial.fixture.op(packet) == 0x4269
            for row in decode_cooldown(packet)[1]]


class PendingSpatialGroup0Tests(unittest.TestCase):
    sample = spatial.SpatialTests.sample
    queue = spatial.SpatialTests.queue
    answer = spatial.SpatialTests.answer

    def start(self):
        spatial.SpatialTests.start(self, LANYUE, gender=1, additional_spells=(EGRET,))
        self.m = self.c.fashion_summons
        self.portal = self.c.white_egret_summons
        self.m.clock = self.portal.clock = self.c.travel.clock = lambda: self.now
        self.assertTrue(self.c.world_mobs.active())
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(self.m.cooldowns, {})
        self.queue(LANYUE, 1)
        self.job = self.s.pending
        self.assertEqual(self.s.poll(), [])
        self.assertIs(self.s.pending, self.job)
        self.now += .0625
        self.answer()

    def ledger(self):
        e, m, portal = self.e, self.m, self.portal
        return copy.deepcopy(dict(
            store=self.store.state, powers=self.c.active[1].bag.effect_handler.powers,
            entry=dict(state=e.state, scope=e.scope, pending=e.pending, issued=e.issued,
                       seen=e.seen, serial=e.serial, generation=e.generation,
                       cancellation=e.cancellation_serial, interruption=e.interruption_serial),
            shared=dict(cooldowns=m.cooldowns, records=m.shared_group_records,
                        gcd=m.performance_gcd, seen=m.seen, serial=m.serial, groups=m.groups),
            portal=dict(cooldowns=portal.cooldowns, seen=portal.seen, serial=portal.serial),
            world_cooldowns=self.c.world_mobs.cooldowns,
            dungeon_cooldowns=self.c.dungeon.cooldowns))

    def occupy_group0(self, stack):
        self.assertNotIn((self.owner, 0), self.m.cooldowns)
        serial = self.e.cancellation_serial
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.c.handle_request(
                0x172, spatial.request(EGRET, 2, actor=self.owner))
        writer.assert_called_once()
        self.assertIn(CooldownRow(0, 0, 1000, 1000), rows(out))
        self.assertIsNotNone(self.portal.group)
        self.assertEqual(self.e.cancellation_serial, serial + 1)
        self.assertEqual(self.m.cooldowns, {(self.owner, 0): self.now + 1.})
        self.assertEqual(self.m.performance_gcd, (self.owner, self.now + 1., 1000))
        self.assertNotIn((self.owner, 9), self.m.cooldowns)
        self.assertTrue(self.c.world_mobs.active())
        self.before = self.ledger()
        self.disk = self.store.path.read_bytes()
        self.group = self.portal.group
        self.writer = stack.enter_context(
            patch.object(self.store, '_commit', wraps=self.store._commit))

    def occupy_group9(self, stack):
        self.assertNotIn((self.owner, 0), self.m.cooldowns)
        self.assertNotIn((self.owner, 9), self.m.cooldowns)
        deadline = self.now + .7
        # 仅注入原700ms共享组，隔离group0门禁和其他动作的取消副作用。
        self.m.cooldowns[(self.owner, 9)] = deadline
        self.m.shared_group_records[(self.owner, 9)] = (deadline, 700)
        self.before = self.ledger()
        self.disk = self.store.path.read_bytes()
        self.group = self.portal.group
        self.writer = stack.enter_context(
            patch.object(self.store, '_commit', wraps=self.store._commit))

    def assert_rejected_and_retry(self, out, *, group=0):
        self.writer.assert_not_called()
        self.assertIn(build_cast_failure(LANYUE, 1), out)
        self.assertNotIn(0x15f, map(spatial.fixture.op, out))
        self.assertEqual(rows(out), [])
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn('公共' if group == 0 else '共享', self.e.last_result['reason'])
        self.assertIn('冷却', self.e.last_result['reason'])
        self.assertEqual(self.ledger(), self.before)
        self.assertEqual(self.store.path.read_bytes(), self.disk)
        self.assertIs(self.portal.group, self.group)
        self.assertNotIn((LANYUE, 1), self.e.seen)
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.placement.waiting, {})
        self.assertEqual(self.s.placement.results, {})
        self.assertFalse(self.c.world_mobs.casts[(LANYUE, 1)]['charged'])

        self.now = self.m.cooldowns[(self.owner, group)]
        self.sample()
        self.queue(LANYUE, 3)
        self.assertEqual(self.s.pending['key'], (LANYUE, 3))
        self.assertNotEqual(self.s.pending['ticket'], self.job['ticket'])
        self.answer()
        # 只消费本次空间结果；fixture.finish还会推进独立career tick。
        out = self.s.poll()
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertNotIn(0x17d, map(spatial.fixture.op, out))
        self.assertIn(0x15f, map(spatial.fixture.op, out))
        self.assertIn((LANYUE, 3), self.e.seen)
        self.assertTrue(self.c.world_mobs.casts[(LANYUE, 3)]['charged'])
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.placement.waiting, {})
        self.assertEqual(self.s.placement.results, {})
        self.assertEqual([r for r in rows(out) if r.type == 0],
                         [CooldownRow(0, 0, 600, 600), CooldownRow(0, 9, 700, 700)])
        self.assertEqual(self.m.cooldowns[(self.owner, 0)], self.now + .6)
        self.assertEqual(self.m.cooldowns[(self.owner, 9)], self.now + .7)
        self.assertEqual(self.m.performance_gcd, (self.owner, self.now + .6, 600))
        self.assertEqual(self.m.shared_group_records[(self.owner, 9)], (self.now + .7, 700))
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in binding(LANYUE)['groups']],
                         [(0, 600), (9, 700)])

    def test_group0_rechecked_after_query_consumption_before_entry_snapshot(self):
        self.start()
        take = self.s.placement.take
        with ExitStack() as stack:
            def consume(ticket):
                result = take(ticket)
                self.assertTrue(result['known'])
                self.assertIs(self.s.pending, self.job)
                # 此处已通过旧任务取消检查，白鹭仍走真实Coordinator施放。
                self.occupy_group0(stack)
                return result

            with patch.object(self.s.placement, 'take', side_effect=consume) as consumed, \
                 patch.object(world, 'authority', wraps=world.authority) as authority:
                out = self.s.poll()
            consumed.assert_called_once_with(self.job['ticket'])
            self.assertEqual([call.args[1] for call in authority.call_args_list
                              if call.args[2]['spell'] == LANYUE], ['snapshot'])
        self.assert_rejected_and_retry(out)

    def test_group0_rechecked_after_plan_before_entry_commit(self):
        self.start()
        plan = self.e.plan
        with ExitStack() as stack:
            def planned(*args, **kwargs):
                result = plan(*args, **kwargs)
                self.assertIsNone(self.s.pending)
                self.occupy_group0(stack)
                return result

            with patch.object(self.e, 'plan', side_effect=planned) as planned_cast, \
                 patch.object(world, 'authority', wraps=world.authority) as authority:
                out = self.s.poll()
            planned_cast.assert_called_once()
            self.assertEqual([call.args[1] for call in authority.call_args_list
                              if call.args[2]['spell'] == LANYUE], ['snapshot', 'commit'])
        self.assert_rejected_and_retry(out)

    def test_group9_rechecked_after_query_consumption_before_entry_snapshot(self):
        self.start()
        take = self.s.placement.take
        with ExitStack() as stack:
            def consume(ticket):
                result = take(ticket)
                self.assertTrue(result['known'])
                self.assertIs(self.s.pending, self.job)
                self.occupy_group9(stack)
                return result

            with patch.object(self.s.placement, 'take', side_effect=consume) as consumed, \
                 patch.object(world, 'authority', wraps=world.authority) as authority:
                out = self.s.poll()
            consumed.assert_called_once_with(self.job['ticket'])
            self.assertEqual([call.args[1] for call in authority.call_args_list
                              if call.args[2]['spell'] == LANYUE], ['snapshot'])
        self.assert_rejected_and_retry(out, group=9)

    def test_group9_rechecked_after_plan_before_entry_commit(self):
        self.start()
        plan = self.e.plan
        with ExitStack() as stack:
            def planned(*args, **kwargs):
                result = plan(*args, **kwargs)
                self.assertIsNone(self.s.pending)
                self.occupy_group9(stack)
                return result

            with patch.object(self.e, 'plan', side_effect=planned) as planned_cast, \
                 patch.object(world, 'authority', wraps=world.authority) as authority:
                out = self.s.poll()
            planned_cast.assert_called_once()
            self.assertEqual([call.args[1] for call in authority.call_args_list
                              if call.args[2]['spell'] == LANYUE], ['snapshot', 'commit'])
        self.assert_rejected_and_retry(out, group=9)


if __name__ == '__main__':
    unittest.main()
