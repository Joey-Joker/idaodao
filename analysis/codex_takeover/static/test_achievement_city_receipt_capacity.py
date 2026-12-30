"""市井真实工作容量：开始、计时、停止、领奖及跨角色收尾使用临时角色档。"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import identity_city as rules
from identity_state import MAX_HISTORY, remaining_receipt_capacity
from native_identity_city import City
from native_purchase_store import PurchaseStore
from static.identity import test_native_identity_city as fixture


class CityReceiptCapacityTests(unittest.TestCase):
    def setUp(self):
        fixture.CityTests.setUpClass()
        self.case = fixture.CityTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.enter()
        self.store = self.case.store
        self.flow = 50000
        self.wallets = deepcopy(self.store.state.wallets)
        self.items = deepcopy(self.store.state.items)

    @property
    def city(self):
        return self.case.a

    @property
    def role(self):
        return rules.current(self.city.state)

    def raw(self, mid, *values):
        self.flow += 1
        return self.case.raw(mid, struct.pack('>' + 'i' * len(values), *values),
                             self.flow)

    def assert_ack(self, packets, mid, *, success=True):
        reply, = [packet for packet in packets
                  if int.from_bytes(packet[4:8], 'big') == mid]
        error, = struct.unpack_from('>i', reply, 12)
        if success:
            self.assertEqual(error, 0)
        else:
            self.assertLess(error, 0)

    def seed_history(self, count):
        draft = deepcopy(self.store.state)
        history = draft.identity['history']
        for index in range(len(history), count):
            token = 'id_' + hashlib.sha256(
                f'city-capacity-history-{index}'.encode()).hexdigest()
            self.assertNotIn(token, history)
            history[token] = dict(operation='city_work_info',
                                  command=dict(fixture=index), response=[])
        self.assertEqual(len(history), count)
        self.store._commit(draft)
        return deepcopy(history)

    def snapshot(self):
        return deepcopy(self.store.state), self.case.path.read_bytes()

    def assert_unchanged(self, before):
        self.assertEqual(self.store.state, before[0])
        self.assertEqual(self.case.path.read_bytes(), before[1])

    def capacity(self, history, remaining):
        self.assertEqual(len(self.store.state.identity['history']), history)
        self.assertEqual(remaining_receipt_capacity(self.store.state.identity), remaining)

    def begin(self, units=5, *, raw=None):
        point = rules.catalog().job(277001)['point']
        self.case.terrain.pos = (point['x'], point['y'], 1000, 0)
        raw = self.raw(0x8b3b, 277001, units) if raw is None else raw
        self.assertEqual(self.city.handle_request(0x8b3b, raw), [])
        self.assertIsNotNone(self.city.pending)
        self.case.terrain.complete()
        return raw, self.city.poll_replies()

    def running(self, units=5):
        self.seed_history(MAX_HISTORY - 3)
        raw, packets = self.begin(units)
        self.assert_ack(packets, 0x8b3c)
        self.assertEqual(self.role['job']['status'], 'running')
        self.assertEqual(self.role['energy'], 300)
        self.capacity(MAX_HISTORY - 2, 0)
        self.block_ordinary()
        return raw

    def ordinary(self):
        return self.city.handle_request(0x8af2, self.raw(
            0x8af2, 0, rules.SCRIPT, self.city.state['selected']))

    def block_ordinary(self):
        before = self.snapshot()
        self.assert_ack(self.ordinary(), 0x8af3, success=False)
        self.assert_unchanged(before)

    def stop(self, raw=None):
        raw = self.raw(0x8b3d, 277001, 1) if raw is None else raw
        return raw, self.city.handle_request(0x8b3d, raw)

    def reward(self, raw=None):
        raw = self.raw(0x8b3f, 277001) if raw is None else raw
        return raw, self.city.handle_request(0x8b3f, raw)

    def reload(self):
        cold = PurchaseStore(self.case.path, self.case.host.mall.actor,
                             self.case.policies, wall_clock=self.case.clock)
        self.assertEqual(cold.state, self.store.state)
        self.case.store = cold
        self.case.mall.store = cold
        self.store = cold
        self.case.a = City(self.case.host, terrain=self.case.terrain,
                           monotonic=self.case.clock)
        return self.city.initial()

    def assert_rewarded(self, job, history):
        self.capacity(history, MAX_HISTORY - history)
        self.assertEqual(self.role['job'], {})
        self.assertEqual(self.role['items'], {'99001': 10})
        self.assertEqual(self.role['skills']['277001']['points'], 5)
        self.assertEqual(self.city.state['history'][job['token']]['outcome'], 'rewarded')
        self.assertEqual(self.store.state.wallets, self.wallets)
        self.assertEqual(self.store.state.items, self.items)

    def assert_replay(self, requests):
        before = self.snapshot()
        for cold in (False, True):
            with self.subTest(cold_replay=cold):
                if cold:
                    self.reload()
                for mid, raw, ack in requests:
                    self.assert_ack(self.city.handle_request(mid, raw), ack)
                    self.assert_unchanged(before)

    def test_4094_and_4095_reject_start_without_energy_or_receipt_debit(self):
        self.assert_ack(self.ordinary(), 0x8af3)
        for count in (MAX_HISTORY - 2, MAX_HISTORY - 1):
            with self.subTest(history=count):
                self.seed_history(count)
                before = self.snapshot()
                _, packets = self.begin()
                self.assert_ack(packets, 0x8b3c, success=False)
                self.assert_unchanged(before)
                self.assertEqual(self.role['job'], {})
                self.assertEqual(self.role['energy'], 300)
                self.reload()
                self.assert_unchanged(before)

    def test_natural_five_minute_completion_releases_stop_slot_and_rewards_once(self):
        start = self.running()
        self.case.tick(299)
        self.assertEqual((self.role['energy'], self.role['job']['completed']), (296, 4))
        self.case.tick(1)
        self.assertEqual((self.role['energy'], self.role['job']['status']),
                         (295, 'claimable'))
        self.capacity(MAX_HISTORY - 2, 1)
        self.assert_ack(self.ordinary(), 0x8af3)
        self.capacity(MAX_HISTORY - 1, 0)
        self.block_ordinary()
        job = deepcopy(self.role['job'])
        self.reload()
        reward, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY)
        self.assert_replay(((0x8b3b, start, 0x8b3c), (0x8b3f, reward, 0x8b40)))

    def test_manual_stop_and_reward_each_use_one_reserved_receipt(self):
        start = self.running(10)
        self.case.tick(300)
        self.assertEqual((self.role['energy'], self.role['job']['status']), (295, 'running'))
        stop, packets = self.stop()
        self.assert_ack(packets, 0x8b3e)
        self.capacity(MAX_HISTORY - 1, 0)
        self.assertEqual(self.role['job']['status'], 'claimable')
        self.block_ordinary()
        job = deepcopy(self.role['job'])
        self.reload()
        reward, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY)
        self.assert_replay(((0x8b3b, start, 0x8b3c), (0x8b3d, stop, 0x8b3e),
                            (0x8b3f, reward, 0x8b40)))

    def test_manual_cancel_under_five_minutes_releases_unused_reward_slot(self):
        start = self.running(10)
        self.case.tick(120)
        job = deepcopy(self.role['job'])
        stop, packets = self.stop()
        self.assert_ack(packets, 0x8b3e)
        self.capacity(MAX_HISTORY - 1, 1)
        self.assertEqual((self.role['energy'], self.role['job']), (298, {}))
        self.assertEqual(self.city.state['history'][job['token']],
                         dict(at=int(self.case.clock()), completed=2, outcome='cancelled'))
        before = self.snapshot()
        _, packets = self.reward()
        self.assert_ack(packets, 0x8b40, success=False)
        self.assert_unchanged(before)
        self.assert_replay(((0x8b3b, start, 0x8b3c), (0x8b3d, stop, 0x8b3e)))

    def test_disconnect_cancel_releases_both_slots_without_global_receipt(self):
        self.running(10)
        self.case.tick(120)
        self.assertTrue(self.city.close())
        self.capacity(MAX_HISTORY - 2, 2)
        self.assertEqual((self.role['energy'], self.role['job']), (298, {}))
        before = self.snapshot()
        self.city.close()
        self.reload()
        self.assert_unchanged(before)

    def test_cold_running_under_minimum_cancels_without_refunding_energy(self):
        start = self.running(10)
        self.case.tick(120)
        self.reload()
        self.capacity(MAX_HISTORY - 2, 2)
        self.assertEqual((self.role['energy'], self.role['job']), (298, {}))
        self.assertEqual(self.role['items'], {})
        self.assert_replay(((0x8b3b, start, 0x8b3c),))

    def test_cold_running_after_minimum_becomes_claimable_and_can_reward(self):
        start = self.running(10)
        self.case.tick(300)
        self.reload()
        self.capacity(MAX_HISTORY - 2, 1)
        self.assertEqual((self.role['energy'], self.role['job']['status']), (295, 'claimable'))
        job = deepcopy(self.role['job'])
        reward, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY - 1)
        self.assert_replay(((0x8b3b, start, 0x8b3c), (0x8b3f, reward, 0x8b40)))

    def test_start_disk_failure_has_no_job_energy_or_receipt_then_retry(self):
        self.seed_history(MAX_HISTORY - 3)
        before = self.snapshot()
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('市井开始写盘失败')) as replace:
            with self.assertRaises(OSError):
                self.begin()
        replace.assert_called_once()
        self.assert_unchanged(before)
        self.running()

    def test_last_poll_disk_failure_retries_without_double_energy_debit(self):
        self.running()
        self.case.tick(299)
        before = self.snapshot()
        self.case.clock.now += 1
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('市井每分钟结算写盘失败')) as replace:
            with self.assertRaises(OSError):
                self.city.poll_replies()
        replace.assert_called_once()
        self.assert_unchanged(before)
        self.assertTrue(self.city.poll_replies())
        self.assertEqual((self.role['energy'], self.role['job']['completed']), (295, 5))
        self.capacity(MAX_HISTORY - 2, 1)
        job = deepcopy(self.role['job'])
        _, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY - 1)

    def test_manual_stop_disk_failure_keeps_both_reservations_then_retry(self):
        self.running(10)
        self.case.tick(300)
        raw = self.raw(0x8b3d, 277001, 1)
        before = self.snapshot()
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('市井停止写盘失败')) as replace:
            with self.assertRaises(OSError):
                self.stop(raw)
        replace.assert_called_once()
        self.assert_unchanged(before)
        self.capacity(MAX_HISTORY - 2, 0)
        _, packets = self.stop(raw)
        self.assert_ack(packets, 0x8b3e)
        self.capacity(MAX_HISTORY - 1, 0)
        job = deepcopy(self.role['job'])
        _, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY)

    def test_reward_disk_failure_keeps_private_coin_points_and_receipt_then_retry(self):
        self.running(10)
        self.case.tick(300)
        self.assert_ack(self.stop()[1], 0x8b3e)
        raw = self.raw(0x8b3f, 277001)
        job = deepcopy(self.role['job'])
        before = self.snapshot()
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('市井领奖写盘失败')) as replace:
            with self.assertRaises(OSError):
                self.reward(raw)
        replace.assert_called_once()
        self.assert_unchanged(before)
        self.reload()
        self.assert_ack(self.reward(raw)[1], 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY)
        self.assert_replay(((0x8b3f, raw, 0x8b40),))

    def test_cancel_disk_failure_keeps_work_then_retry_releases_both_slots(self):
        self.running(10)
        self.case.tick(120)
        before = self.snapshot()
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('市井取消写盘失败')) as replace:
            with self.assertRaises(OSError):
                self.city.close()
        replace.assert_called_once()
        self.assert_unchanged(before)
        self.capacity(MAX_HISTORY - 2, 0)
        self.city.close()
        self.capacity(MAX_HISTORY - 2, 2)
        self.assertEqual((self.role['energy'], self.role['job']), (298, {}))
        self.reload()

    def leave_scene(self):
        packets = self.city.handle_request(0x4e2f, self.raw(0x4e2f, 0))
        self.assert_ack(packets, 0x4e30)
        self.assertTrue(self.case.travel.loaded(10011, 'return-scene'))
        self.case.c.scene_ready = True

    def select_role(self, npc):
        raw = self.raw(0x8af8, rules.SCRIPT, npc)
        return raw, self.city.handle_request(0x8af8, raw)

    def enter_scene(self):
        packets = self.city.handle_request(0x8ad9, self.raw(0x8ad9, 0))
        self.assert_ack(packets, 0x8ada)
        self.assertTrue(self.case.travel.loaded(rules.MAP, self.case.c.npcs.scene))
        self.case.c.scene_ready = True

    def switch_role(self, npc, *, allocate=False):
        self.leave_scene()
        raw, packets = self.select_role(npc)
        self.assert_ack(packets, 0x8af9)
        if allocate:
            remaining = 15
            values = []
            for maximum in map(int, rules.catalog().role(npc)['attr_max_value'].split(';')):
                value = min(maximum, remaining)
                values.append(value)
                remaining -= value
            self.assertEqual(remaining, 0)
            packets = self.city.handle_request(0x8ad7, self.raw(
                0x8ad7, rules.SCRIPT, npc, *values))
            self.assert_ack(packets, 0x8ad8)
        self.enter_scene()
        return raw

    def another_claimable_role(self):
        _, packets = self.begin()
        self.assert_ack(packets, 0x8b3c)
        self.case.tick(300)
        self.assertEqual(self.role['job']['status'], 'claimable')
        self.switch_role(26000101, allocate=True)
        other = self.city.state['roles'][rules.key(26000102)]
        self.assertEqual(other['job']['status'], 'claimable')
        self.assertEqual(self.role['job'], {})

    def test_other_role_claimable_is_counted_when_admitting_a_new_job(self):
        self.another_claimable_role()
        for count in (MAX_HISTORY - 4, MAX_HISTORY - 3):
            with self.subTest(history=count):
                self.seed_history(count)
                before = self.snapshot()
                _, packets = self.begin(10)
                self.assert_ack(packets, 0x8b3c, success=False)
                self.assert_unchanged(before)
                self.assertEqual(self.role['job'], {})

    def test_selected_claimable_rejects_switch_without_return_and_reward_capacity(self):
        self.assert_ack(self.begin()[1], 0x8b3c)
        self.case.tick(300)
        self.assertEqual(self.role['job']['status'], 'claimable')
        job = deepcopy(self.role['job'])
        self.leave_scene()
        self.seed_history(MAX_HISTORY - 2)
        before = self.snapshot()
        self.assert_ack(self.select_role(26000101)[1], 0x8af9, success=False)
        self.assert_unchanged(before)
        self.assertEqual(self.city.state['selected'], 26000102)
        self.reload()
        self.assert_unchanged(before)
        self.enter_scene()
        self.assert_ack(self.reward()[1], 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY - 1)

    def test_claimable_a_to_b_to_a_and_reward_use_last_three_receipts(self):
        start, packets = self.begin()
        self.assert_ack(packets, 0x8b3c)
        self.case.tick(300)
        self.assertEqual(self.role['job']['status'], 'claimable')
        job = deepcopy(self.role['job'])
        self.leave_scene()
        previous = self.seed_history(MAX_HISTORY - 3)
        select_b, packets = self.select_role(26000101)
        self.assert_ack(packets, 0x8af9)
        self.capacity(MAX_HISTORY - 2, 0)
        self.assertEqual(self.city.state['selected'], 26000101)
        self.block_ordinary()
        before = self.snapshot()
        self.reload()
        self.assert_unchanged(before)
        select_a, packets = self.select_role(26000102)
        self.assert_ack(packets, 0x8af9)
        self.capacity(MAX_HISTORY - 1, 0)
        self.assertEqual(self.role['job'], job)
        self.enter_scene()
        reward, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.assert_rewarded(job, MAX_HISTORY)
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in previous}, previous)
        self.assert_replay(((0x8b3b, start, 0x8b3c),
                            (0x8af8, select_b, 0x8af9),
                            (0x8af8, select_a, 0x8af9),
                            (0x8b3f, reward, 0x8b40)))

    def test_two_claimable_roles_reserve_both_rewards_and_return_selection(self):
        self.another_claimable_role()
        self.assert_ack(self.begin()[1], 0x8b3c)
        self.case.tick(300)
        self.assertTrue(all(role['job']['status'] == 'claimable'
                            for role in self.city.state['roles'].values()))
        previous = self.seed_history(MAX_HISTORY - 3)
        self.capacity(MAX_HISTORY - 3, 0)
        self.block_ordinary()
        before = self.snapshot()
        expected = deepcopy(before[0])
        idle = expected.identity['activities']['city']['roles'][rules.key(26000102)]
        self.assertEqual(idle['energy'], 295)
        self.assertEqual(int(self.case.clock()) - idle['recovery_at'], 300)
        idle.update(energy=300, recovery_at=int(self.case.clock()))
        self.reload()
        self.assertEqual(self.store.state, expected)
        self.capacity(MAX_HISTORY - 3, 0)
        before = self.snapshot()
        self.reload()
        self.assert_unchanged(before)
        reward_b, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.capacity(MAX_HISTORY - 2, 0)
        self.block_ordinary()
        select_a = self.switch_role(26000102)
        self.capacity(MAX_HISTORY - 1, 0)
        reward_a, packets = self.reward()
        self.assert_ack(packets, 0x8b40)
        self.capacity(MAX_HISTORY, 0)
        self.assertTrue(all(role['job'] == {} and role['items'] == {'99001': 10}
                            and role['skills']['277001']['points'] == 5
                            for role in self.city.state['roles'].values()))
        self.assertEqual(self.store.state.wallets, self.wallets)
        self.assertEqual(self.store.state.items, self.items)
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in previous}, previous)
        self.assert_replay(((0x8b3f, reward_b, 0x8b40),
                            (0x8af8, select_a, 0x8af9),
                            (0x8b3f, reward_a, 0x8b40)))

    def test_two_roles_manual_stop_and_rewards_can_finish_at_capacity(self):
        self.another_claimable_role()
        previous = self.seed_history(MAX_HISTORY - 5)
        _, packets = self.begin(10)
        self.assert_ack(packets, 0x8b3c)
        self.capacity(MAX_HISTORY - 4, 0)
        self.block_ordinary()
        self.case.tick(300)
        self.assert_ack(self.stop()[1], 0x8b3e)
        self.capacity(MAX_HISTORY - 3, 0)
        self.assert_ack(self.reward()[1], 0x8b40)
        self.capacity(MAX_HISTORY - 2, 0)
        other = self.city.state['roles'][rules.key(26000102)]
        self.assertEqual(other['job']['status'], 'claimable')
        self.switch_role(26000102)
        self.capacity(MAX_HISTORY - 1, 0)
        self.assert_ack(self.reward()[1], 0x8b40)
        self.capacity(MAX_HISTORY, 0)
        self.assertTrue(all(role['job'] == {} for role in self.city.state['roles'].values()))
        self.assertTrue(all(role['items'] == {'99001': 10}
                            for role in self.city.state['roles'].values()))
        history = self.store.state.identity['history']
        self.assertEqual({key: history[key] for key in previous}, previous)
        self.reload()


if __name__ == '__main__':
    unittest.main()
