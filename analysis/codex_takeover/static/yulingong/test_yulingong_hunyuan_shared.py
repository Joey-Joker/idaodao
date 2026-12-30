"""魂渊四处共享接线：真实临时Store，不替换死亡、Travel清理或schema。"""
import copy
from pathlib import Path
import struct
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from static.yulingong import test_yulingong_hunyuan_host as fixtures
from money_protocol import build_money_sync
from native_instances import Instances
from native_mall import Mall
from native_purchase_store import PurchaseStore
from native_travel import Travel
import native_dungeon_units as units
import native_yulingong_hunyuan as host


class DispatcherTests(unittest.TestCase):
    def test_hunyuan_dispatch_passes_owned_target_root_and_time(self):
        node = dict(actor=123)
        owner = NS(boss=node, document_mechanics=None)
        proposed = NS(travel=dict(instance=dict(hunyuan={})))
        root, rng = object(), object()
        with patch.object(host, 'prepare_death') as death:
            units.prepare_death(owner, proposed, node, rng, root=root, at=987)
        death.assert_called_once_with(owner, proposed, node, rng, root=root, at=987)

    def test_foreign_generation_is_rejected_before_dispatch(self):
        node = dict(actor=123)
        owner = NS(boss=dict(node), document_mechanics=None)
        proposed = NS(travel=dict(instance=dict(hunyuan={})))
        with patch.object(host, 'prepare_death') as death:
            with self.assertRaisesRegex(ValueError, '目标已换代'):
                units.prepare_death(owner, proposed, node, None)
        death.assert_not_called()

    def test_existing_yulingong_dispatch_is_unchanged(self):
        node = dict(actor=123)
        owner = NS(boss=node, rows=[1], document_mechanics=None,
                   store=NS(wall_clock=lambda: 1234.9))
        proposed = NS(travel=dict(instance=dict(yulingong={})))
        root = object()
        with patch('native_yulingong.prepare_death') as death:
            units.prepare_death(owner, proposed, node, None, root=root, at=456)
        death.assert_called_once_with(proposed, owner.rows, 123, root=root, now=1234)

    def test_generic_dungeon_still_uses_its_original_reward_journal(self):
        node = dict(actor=123, row=dict(boss_id=1))
        context = dict(id=77, map_id=10940, plane_id=504342, phase='active',
                       created=100, dead=[])
        owner = NS(boss=node, rows=[node['row']], index=0, context=context, instance=77,
                   reward_provider=Mock(return_value=['original-loot']),
                   document_mechanics=None,
                   c=NS(team=NS(tongxin_partner_distance=lambda: None,
                                has_friend_in_team=lambda: False)))
        proposed = NS(travel=dict(instance=context))
        rng = object()
        with patch('dungeon_journal.death') as death:
            units.prepare_death(owner, proposed, node, rng, at=900)
        self.assertEqual(context['dead'], [123])
        self.assertEqual(context['phase'], 'complete')
        owner.reward_provider.assert_called_once_with(10940, 1, rng)
        death.assert_called_once_with(proposed, 77, 10940, 1, ['original-loot'],
            final=True, started_at=100, now=900, tongxin_distance=None, friend_in_team=False)


class SharedStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.HostTests.setUpClass()

    def setUp(self):
        self.f = fixtures.HostTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def reconnect(self):
        f = self.f
        return Travel(f.mall, f.c.role, 'reconnected', f.emit, f.c.travel.begin_scene,
                      f.origin, terrain=f.terrain, clock=f.clock)

    def manager(self, *, before_leave=None, gameplay=False):
        f = self.f
        return Instances(f.mall, f.c.role, f.c.travel, f.c.npcs, 'shared-hooks',
                         f.emit, gameplay=gameplay, before_leave=before_leave)

    def test_ten_actual_waves_use_real_shared_death_and_never_generic_loot(self):
        f = self.f
        f.open()
        f.spawn()
        flow = 1
        with patch('dungeon_journal.death', side_effect=AssertionError('generic loot')):
            for wave in range(10):
                self.assertEqual(f.rt.boss['hp'], (3000, 3000))
                flow = f.kill(flow)
                self.assertEqual(len(f.rt.context['dead']), wave + 1)
                if wave < 9:
                    self.assertEqual(fixtures.progress(f.store.state)['current_run']['wave'], wave + 1)
                    f.clock.advance(3)
                    f.spawn()
        self.assertEqual(f.rt.context['hunyuan']['result'], 'win')
        self.assertEqual(fixtures.progress(f.store.state)['highest_layer'], 1)
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertFalse(f.store.state.items)

    def test_entry_cancel_clears_run_and_refunds_in_same_draft_and_commit(self):
        f = self.f
        f.send(host.CHALLENGE, 1, 1)
        before = copy.deepcopy(f.store.state)
        original = host.prepare_departure

        def departure(proposed, context):
            self.assertIsNot(proposed, f.store.state)
            self.assertIs(context, proposed.travel['instance'])
            self.assertEqual(f.store.state, before)
            return original(proposed, context)

        with patch.object(host, 'prepare_departure', side_effect=departure) as hook:
            with patch.object(f.store, '_commit', wraps=f.store._commit) as commit:
                f.c.travel.cancel_pending()
        self.assertEqual(commit.call_count, 1)
        self.assertEqual(hook.call_count, 1)
        self.assertIsNone(f.store.state.travel['instance'])
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertEqual(f.store.state.travel['yulingong']['stamina'], 100)
        self.assertEqual(f.store.state.wallets, before.wallets)
        self.assertEqual(f.store.state.travel['yulingong']['local']['forge'],
                         before.travel['yulingong']['local']['forge'])
        reopened = PurchaseStore(f.path, fixtures.ACTOR, f.policies)
        self.assertEqual(reopened.state.travel, f.store.state.travel)

    def test_entry_timeout_uses_same_cleanup(self):
        f = self.f
        f.send(host.CHALLENGE, 1, 1)
        f.clock.advance(61)
        with patch.object(f.store, '_commit', wraps=f.store._commit) as commit:
            self.assertTrue(f.c.travel.poll_replies())
        self.assertEqual(commit.call_count, 1)
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertIsNone(f.store.state.travel['instance'])
        self.assertEqual(f.store.state.travel['yulingong']['stamina'], 100)

    def test_entry_cancel_replace_failure_preserves_run_stamina_disk_and_scene(self):
        f = self.f
        f.send(host.CHALLENGE, 1, 1)
        before = copy.deepcopy(f.store.state)
        disk, location, deadline = f.path.read_bytes(), dict(f.c.travel.location), f.c.travel.deadline
        with patch('native_purchase_store.os.replace', side_effect=OSError('replace')):
            with self.assertRaises(OSError):
                f.c.travel.cancel_pending()
        self.assertEqual(f.store.state, before)
        self.assertEqual(f.path.read_bytes(), disk)
        self.assertEqual(f.c.travel.location, location)
        self.assertEqual(f.c.travel.deadline, deadline)

    def test_active_disconnect_clears_run_once_without_stamina_refund(self):
        f = self.f
        f.open()
        before = copy.deepcopy(f.store.state)
        with patch.object(f.store, '_commit', wraps=f.store._commit) as commit:
            recovered = self.reconnect()
        self.assertEqual(commit.call_count, 1)
        self.assertEqual(recovered.location, f.origin)
        self.assertIsNone(f.store.state.travel['instance'])
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertEqual(f.store.state.travel['yulingong']['stamina'],
                         before.travel['yulingong']['stamina'])
        self.assertEqual(f.store.state.wallets, before.wallets)

    def test_loading_disconnect_refunds_and_clears_run(self):
        f = self.f
        f.send(host.CHALLENGE, 1, 1)
        self.assertEqual(self.reconnect().location, f.origin)
        self.assertIsNone(f.store.state.travel['pending'])
        self.assertIsNone(f.store.state.travel['instance'])
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertEqual(f.store.state.travel['yulingong']['stamina'], 100)

    def test_disconnect_replace_failure_preserves_active_instance(self):
        f = self.f
        f.open()
        before, disk = copy.deepcopy(f.store.state), f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('replace')):
            with self.assertRaises(OSError):
                self.reconnect()
        self.assertEqual(f.store.state, before)
        self.assertEqual(f.path.read_bytes(), disk)

    def test_direct_exit_freezes_failed_snapshot_before_clearing_instance(self):
        f = self.f
        f.open()
        before = copy.deepcopy(f.store.state)
        with patch.object(f.store, '_commit', wraps=f.store._commit) as commit:
            f.c.travel.change_instance(f.origin, None, 'e' * 64)
        self.assertEqual(commit.call_count, 1)
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        old = f.store.state.travel['pending']['previous_instance']
        self.assertEqual(old['phase'], 'complete')
        self.assertEqual(old['hunyuan']['result'], 'loss')
        self.assertIsNone(before.travel['instance']['hunyuan']['result'])
        self.assertEqual(f.store.state.travel['yulingong']['stamina'],
                         before.travel['yulingong']['stamina'])

    def test_exit_timeout_restores_finished_scene_without_reviving_run(self):
        f = self.f
        f.open()
        f.c.travel.change_instance(f.origin, None, 'e' * 64)
        f.clock.advance(61)
        f.c.travel.poll_replies()
        self.assertEqual(f.store.state.travel['instance']['phase'], 'complete')
        self.assertEqual(f.store.state.travel['instance']['hunyuan']['result'], 'loss')
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertEqual(f.c.travel.location['map_id'], 20501)

    def test_cancel_exit_with_leave_instance_cleans_restored_snapshot(self):
        f = self.f
        f.open()
        f.c.travel.change_instance(f.origin, None, 'e' * 64)
        with patch.object(f.store, '_commit', wraps=f.store._commit) as commit:
            f.c.travel.cancel_pending(leave_instance=True)
        self.assertEqual(commit.call_count, 1)
        self.assertIsNone(f.store.state.travel['instance'])
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertEqual(f.c.travel.location, f.origin)

    def test_exit_replace_failure_does_not_mutate_original_context_or_run(self):
        f = self.f
        f.open()
        before, disk = copy.deepcopy(f.store.state), f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('replace')):
            with self.assertRaises(OSError):
                f.c.travel.change_instance(f.origin, None, 'e' * 64)
        self.assertEqual(f.store.state, before)
        self.assertEqual(f.path.read_bytes(), disk)
        self.assertIsNone(f.c.travel.deadline)

    def test_replacing_hunyuan_cannot_restore_active_run_on_rollback(self):
        f = self.f
        f.open()
        previous_id = f.rt.context['id']
        target = dict(f.origin, map_id=10940)
        replacement = dict(id=previous_id + 1, plane_id=504342, map_id=10940,
            origin=f.origin, location=target, created=f.now, phase='loading',
            session='shared-hooks', hp={}, dead=[], casts=[])
        f.c.travel.change_instance(target, replacement, 'd' * 64, replace_instance=True)
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        f.c.travel.cancel_pending()
        self.assertEqual(f.store.state.travel['instance']['id'], previous_id)
        self.assertEqual(f.store.state.travel['instance']['hunyuan']['result'], 'loss')
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])

    def test_generic_exit_calls_hunyuan_callback_when_gameplay_is_false(self):
        f = self.f
        f.open()
        f.spawn()
        callback = Mock(wraps=f.rt.before_leave)
        manager = self.manager(before_leave=callback)
        self.assertTrue(manager._leave(b'shared-exit'))
        callback.assert_called_once_with()
        self.assertFalse(f.rt.boss['visible'])
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])
        self.assertEqual(f.store.state.travel['pending']['previous_instance']['hunyuan']['result'], 'loss')

    def test_generic_exit_without_callback_still_cleans_hunyuan_via_travel(self):
        f = self.f
        f.open()
        with patch.object(f.store, '_commit', wraps=f.store._commit) as commit:
            self.manager()._leave(b'shared-exit')
        self.assertEqual(commit.call_count, 1)
        self.assertIsNone(fixtures.progress(f.store.state)['current_run'])

    def test_non_hunyuan_exit_and_gameplay_callback_policy_are_preserved(self):
        f = self.f
        target = dict(f.origin, map_id=10940)
        context = dict(id=99, plane_id=504342, map_id=10940, origin=f.origin,
            location=target, created=f.now, phase='loading', session='ordinary',
            hp={}, dead=[], casts=[])
        f.c.travel.change_instance(target, context, 'a' * 64)
        f.c.travel.loaded(10940, 42)
        callback = Mock(return_value=[])
        self.manager(before_leave=callback)._leave(b'ordinary-exit')
        callback.assert_not_called()
        f.c.travel.cancel_pending()
        self.assertEqual(f.store.state.travel['instance']['phase'], 'active')
        self.manager(before_leave=callback, gameplay=True)._leave(b'gameplay-exit')
        callback.assert_called_once_with()


class MoneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.HostTests.setUpClass()

    def test_currency_26_mapping_preserves_all_other_money_metadata(self):
        current = [100 + index for index in range(38)]
        template = build_money_sync(fixtures.ACTOR, current,
            negative=[900 + n for n in range(38)],
            weekly=[(n, n + 10, n + 20, n + 30, n + 40, n + 50) for n in range(38)],
            accumulated=[(n, n + 60, n + 70, n + 80, n + 90) for n in range(38)])
        wallet = dict(bound_points=12, score=13, native_money_26=10500, native_money_27=7)
        mall = NS(actor=fixtures.ACTOR, store=NS(state=NS(wallets=wallet)), money_template=template)
        expected = bytearray(template)
        for index, value in ((2, 12), (3, 13), (26, 10500), (27, 7)):
            struct.pack_into('>Q', expected, 20 + index * 8, value)
        self.assertEqual(Mall.money(mall), bytes(expected))
        self.assertEqual(mall.money_template, template)

    def test_absent_currency_26_retains_template_balance(self):
        current = [0] * 38
        current[26] = 1234
        template = build_money_sync(fixtures.ACTOR, current)
        mall = NS(store=NS(state=NS(wallets=dict(bound_points=0, score=0))), money_template=template)
        self.assertEqual(Mall.money(mall), template)

    def test_claimed_currency_26_is_projected_from_real_temporary_store(self):
        f = fixtures.HostTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        proposed = copy.deepcopy(f.store.state)
        proposed.wallets.update(bound_points=0, score=0)
        f.store._commit(proposed)
        f.won_fixture()
        f.send(host.REWARD, 1)
        f.mall.money_template = build_money_sync(fixtures.ACTOR, [0] * 38)
        packet = Mall.money(f.mall)
        self.assertEqual(struct.unpack_from('>Q', packet, 20 + 26 * 8)[0], 10500)
        self.assertEqual(struct.unpack_from('>Q', packet, 20 + 27 * 8)[0], 1)


if __name__ == '__main__':
    unittest.main()
