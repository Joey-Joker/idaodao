"""市井退出回执重放沿用当前角色存档归属。"""
from copy import deepcopy
from contextlib import ExitStack
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'identity'))

from static.identity import test_native_identity_city as fixture
import identity_city as rules
from identity_city_scenery import CityScenery
from native_identity_city import City, ERROR
from native_purchase_store import PurchaseError, PurchaseStore
from npc_protocol import build_npc_leave
from static.travel.travel_protocol import return_response


class CityExitReceiptOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CityTests.setUpClass()

    def setUp(self):
        self.case = fixture.CityTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.enter()
        self.raw = self.case.raw(0x4e2f, bytes(4), 28400)
        packets = self.case.a.handle_request(0x4e2f, self.raw)
        self.assertIn(return_response(0), packets)
        self.assertTrue(self.case.travel.loaded(10011, 'return-scene'))

    def test_current_and_cold_owner_replay_does_not_restart_travel_or_work(self):
        case = self.case
        saved = case.path.read_bytes(), deepcopy(case.store.state), deepcopy(case.scene_calls)
        cold = PurchaseStore(case.path, case.store.actor, case.policies, wall_clock=case.clock)
        for store in (case.store, cold):
            with self.subTest(cold=store is cold):
                case.mall.store = store
                city = City(case.host, terrain=case.terrain, monotonic=case.clock)
                self.assertTrue(city.owns_exit_receipt(0x4e2f, self.raw))
                with (patch.object(store, '_commit', side_effect=AssertionError('退出重放不得保存')),
                      patch.object(city, 'close', side_effect=AssertionError('退出重放不得停止工作')),
                      patch.object(case.travel, 'change_instance',
                                   side_effect=AssertionError('退出重放不得再次转图'))):
                    self.assertEqual(city.handle_request(0x4e2f, self.raw), [return_response(0)])
        self.assertEqual((case.path.read_bytes(), case.store.state, case.scene_calls), saved)
        self.assertEqual(cold.state, case.store.state)

    def test_stale_exit_receipt_returns_failure_without_state_or_scene_change(self):
        case = self.case
        external = PurchaseStore(case.path, case.store.actor, case.policies, wall_clock=case.clock)
        proposed = deepcopy(external.state)
        proposed.wallets['silver'] = proposed.wallets.get('silver', 0) + 1
        external._commit(proposed)
        before = (case.path.read_bytes(), deepcopy(case.store.state),
                  deepcopy(external.state), deepcopy(case.scene_calls))
        with (patch.object(case.store, '_commit', side_effect=AssertionError('旧会话不得保存')),
              patch.object(case.a, 'close', side_effect=AssertionError('旧会话不得停止工作')),
              patch.object(case.travel, 'change_instance',
                           side_effect=AssertionError('旧会话不得转图'))):
            self.assertEqual(case.a.handle_request(0x4e2f, self.raw), [return_response(ERROR)])
        self.assertEqual((case.path.read_bytes(), case.store.state,
                          external.state, case.scene_calls), before)

class CityCloseOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CityTests.setUpClass()

    def setUp(self):
        self.case = fixture.CityTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.enter()
        self.case.start(units=10)
        self.case.host.city = self.case.a

    def close_identity_with_other_adapters_stubbed(self):
        case = self.case
        calls = []
        names = ('pet_shop', 'fishing', 'atlas', 'contracts', 'treasure',
                 'assassination', 'capture', 'hunting', 'pets', 'supplies',
                 'city_scenery', 'merchant', 'music')
        with ExitStack() as stack:
            for name in names:
                adapter = getattr(case.host, name)
                stack.enter_context(patch.object(
                    adapter, 'close',
                    side_effect=lambda *args, _name=name, **kwargs:
                        calls.append(_name) or []))
            if case.host.atlas_context is not None:
                stack.enter_context(patch.object(
                    case.host.atlas_context, 'close',
                    side_effect=lambda: calls.append('atlas_context')))
            stack.enter_context(patch.object(
                case.host.predicates, 'revoke',
                side_effect=lambda: calls.append('predicates')))
            packets = case.host.close()
        return packets, calls

    def test_stale_close_does_not_overwrite_owner_or_publish_stopped_work(self):
        case = self.case
        external = PurchaseStore(case.path, case.store.actor, case.policies,
                                 wall_clock=case.clock)
        proposed = deepcopy(external.state)
        proposed.wallets['silver'] = proposed.wallets.get('silver', 0) + 1
        external._commit(proposed)
        saved = case.path.read_bytes()
        packets, calls = self.close_identity_with_other_adapters_stubbed()
        persisted = PurchaseStore(case.path, case.store.actor, case.policies,
                                  wall_clock=case.clock)
        self.assertEqual(case.path.read_bytes(), saved)
        self.assertEqual(persisted.state.wallets['silver'], external.state.wallets['silver'])
        self.assertEqual(packets, [])
        self.assertIn('predicates', calls)
        self.assertIn('music', calls)
        self.assertIsNone(case.a.ground)
        self.assertEqual(case.a.elapsed, 0.)
        self.assertIsNone(case.a._anchor)
        self.assertFalse(case.a.work_paused)

    def test_stale_identity_close_only_leaves_visible_scenery_and_clears_runtime(self):
        case = self.case
        case.tick(1)
        self.assertIsNotNone(case.a.ground)
        self.assertGreater(case.a.elapsed, 0.)
        scenery = case.host.city_scenery = CityScenery(case.a)
        case.terrain.pos = 223255, 92208, 1000, 0
        self.assertEqual(scenery.poll_replies(), [])
        case.terrain.complete()
        self.assertTrue(scenery.poll_replies())
        self.assertTrue(scenery.visible)
        self.assertIsNotNone(scenery.scope)
        self.assertTrue(scenery.heights)
        leaves = [build_npc_leave(rid) for rid in scenery.visible.values()]

        external = PurchaseStore(case.path, case.store.actor, case.policies,
                                 wall_clock=case.clock)
        proposed = deepcopy(external.state)
        proposed.wallets['silver'] = proposed.wallets.get('silver', 0) + 1
        external._commit(proposed)
        before = case.path.read_bytes(), deepcopy(case.store.state)
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            case.store.assert_current_save()

        packets = case.host.close()

        self.assertEqual(packets, leaves)
        self.assertEqual((case.path.read_bytes(), case.store.state), before)
        self.assertIsNone(case.a.pending)
        self.assertIsNone(case.a.ground)
        self.assertIsNone(case.a._anchor)
        self.assertFalse(case.a.work_paused)
        self.assertEqual(case.a.elapsed, 0.)
        self.assertEqual(case.a.last_tick, case.clock())
        self.assertIsNone(scenery.scope)
        self.assertIsNone(scenery.pending)
        self.assertEqual(scenery.visible, {})
        self.assertEqual(scenery.heights, {})

    def test_current_owner_close_settles_cancellation_and_survives_reload(self):
        case = self.case
        case.tick(300)
        job = rules.current(case.a.state)['job']
        self.assertEqual((job['completed'], job['status']), (5, 'running'))
        packets, calls = self.close_identity_with_other_adapters_stubbed()
        self.assertTrue(packets)
        settled = rules.current(case.a.state)['job']
        self.assertEqual((settled['token'], settled['completed'], settled['status']),
                         (job['token'], 5, 'claimable'))
        cold = PurchaseStore(case.path, case.store.actor, case.policies,
                             wall_clock=case.clock)
        self.assertEqual(cold.state.identity['activities']['city'], case.a.state)
        self.assertIn('predicates', calls)

    def test_close_write_oserror_propagates_without_persisting_or_publishing(self):
        case = self.case
        before = deepcopy(case.store.state)
        saved = case.path.read_bytes()
        with patch('native_purchase_store.os.replace',
                   side_effect=OSError('city close save failed')):
            with self.assertRaises(OSError):
                self.close_identity_with_other_adapters_stubbed()
        self.assertEqual(case.store.state, before)
        self.assertEqual(case.path.read_bytes(), saved)

    def test_other_current_owner_purchase_errors_propagate(self):
        case = self.case
        with patch.object(case.store, '_commit',
                          side_effect=PurchaseError('city business constraint failed')):
            with self.assertRaisesRegex(PurchaseError, 'city business constraint failed'):
                self.close_identity_with_other_adapters_stubbed()

if __name__ == '__main__':
    unittest.main()
