"""真实身份入口在市井初始化、工作和景观轮询前拒绝临时旧 Store。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'identity'))

from static.identity import test_native_identity_city as fixture
from identity_city_scenery import CityScenery
from native_identity_city import City
from native_purchase_store import PurchaseError, PurchaseStore
import identity_city as rules


class CitySceneryOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CityTests.setUpClass()

    def setUp(self):
        self.case = fixture.CityTests(methodName='runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.enter()
        self.case.host.city = self.case.a
        self.case.host.city_scenery = CityScenery(self.case.a)

    def external_update(self):
        case = self.case
        external = PurchaseStore(case.path, case.store.actor, case.policies, wall_clock=case.clock)
        draft = deepcopy(external.state)
        draft.wallets['silver'] = draft.wallets.get('silver', 0) + 1
        external._commit(draft)
        return external

    def test_stale_initial_cannot_publish_old_city_snapshot(self):
        case = self.case
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state)
        with patch.object(case.store, '_commit', side_effect=AssertionError('旧初始化不得提交')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.host.initial()
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state), before)

    def test_stale_running_initial_cannot_stop_work_or_publish_snapshot(self):
        case = self.case
        case.start()
        external = self.external_update()
        before = case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state)
        for city in (case.a, City(case.host, terrain=case.terrain, monotonic=case.clock)):
            with self.subTest(reconnected=city is not case.a):
                case.host.city = city
                with patch.object(city, 'close', side_effect=AssertionError('旧初始化不得停止工作')):
                    with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                        case.host.initial()
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state), before)

    def test_stale_pending_work_poll_cannot_consume_ground_reply_or_clear_pending(self):
        case = self.case
        point = rules.catalog().job(277001)['point']
        case.terrain.pos = point['x'], point['y'], 1000, 0
        raw = case.raw(0x8b3b, struct.pack('>2i', 277001, 5), 601)
        self.assertEqual(case.a.handle_request(0x8b3b, raw), [])
        case.terrain.complete()
        external = self.external_update()
        before = (case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state),
                  deepcopy(case.a.pending), deepcopy(case.terrain.results))
        with patch.object(case.store, '_commit', side_effect=AssertionError('旧地面回复不得提交')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.host.poll_replies()
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state,
                          case.a.pending, case.terrain.results), before)

    def test_stale_running_poll_cannot_accrue_runtime_before_next_unit(self):
        case = self.case
        case.start()
        external = self.external_update()
        case.clock.now += 1
        before = (case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state),
                  case.a.elapsed, case.a.last_tick, case.a.work_paused, deepcopy(case.a.ground))
        with patch.object(case.store, '_commit', side_effect=AssertionError('旧工作不得提交')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                case.host.poll_replies()
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state,
                          case.a.elapsed, case.a.last_tick, case.a.work_paused, case.a.ground), before)

    def test_stale_scenery_cannot_request_ground_from_cached_selected_role(self):
        case = self.case
        case.terrain.pos = 223255, 92208, 1000, 0
        scenery = case.host.city_scenery
        external = self.external_update()
        before = (case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state),
                  deepcopy(case.terrain.calls), deepcopy(scenery.scope))
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            case.host.poll_replies()
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state, case.terrain.calls), before[:4])
        self.assertEqual(scenery.scope, before[4])
        self.assertIsNone(scenery.pending)
        self.assertEqual(scenery.visible, {})

    def test_stale_scenery_cannot_spawn_from_pending_ground_response(self):
        case = self.case
        case.terrain.pos = 223255, 92208, 1000, 0
        scenery = case.host.city_scenery
        self.assertEqual(scenery.poll_replies(), [])
        self.assertIsNotNone(scenery.pending)
        case.terrain.complete()
        external = self.external_update()
        before = (case.path.read_bytes(), deepcopy(case.store.state), deepcopy(external.state),
                  scenery.pending, deepcopy(case.terrain.results), deepcopy(scenery.heights))
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            case.host.poll_replies()
        self.assertEqual(scenery.visible, {})
        self.assertEqual((case.path.read_bytes(), case.store.state, external.state,
                          scenery.pending, case.terrain.results, scenery.heights), before)

    def test_current_and_reloaded_owner_initial_and_scenery_are_read_only(self):
        case = self.case
        case.terrain.pos = 223255, 92208, 1000, 0
        for reloaded in (False, True):
            with self.subTest(reloaded=reloaded):
                if reloaded:
                    case.store = PurchaseStore(case.path, case.store.actor, case.policies, wall_clock=case.clock)
                    case.mall.store = case.store
                    case.a = City(case.host, terrain=case.terrain, monotonic=case.clock)
                scenery = CityScenery(case.a)
                before = case.path.read_bytes(), deepcopy(case.store.state)
                with patch.object(case.store, '_commit', side_effect=AssertionError('当前列表与景观不得写盘')):
                    self.assertEqual(case.a.initial(), rules.packets(case.a.state))
                    self.assertEqual(case.a.poll_replies(), [])
                    self.assertEqual(scenery.poll_replies(), [])
                    case.terrain.complete()
                    packets = scenery.poll_replies()
                    self.assertTrue(packets)
                    self.assertTrue(all(int.from_bytes(packet[4:8], 'big') == 0x58d for packet in packets))
                    self.assertEqual(scenery.poll_replies(), [])
                    case.c.npcs.scene = 'other-scene'
                    leaves = scenery.poll_replies()
                    self.assertTrue(leaves)
                    self.assertTrue(all(int.from_bytes(packet[4:8], 'big') == 0x597 for packet in leaves))
                    self.assertEqual(scenery.visible, {})
                    case.c.npcs.scene = 'owned-city-scene'
                self.assertEqual((case.path.read_bytes(), case.store.state), before)

    def test_read_io_errors_propagate_before_runtime_or_scenery_changes(self):
        case = self.case
        case.start()
        case.clock.now += 1
        scenery = case.host.city_scenery
        before = (case.path.read_bytes(), deepcopy(case.store.state), case.a.elapsed,
                  case.a.last_tick, deepcopy(case.terrain.calls))
        for callback in (case.host.initial, case.host.poll_replies):
            with self.subTest(callback=callback.__qualname__):
                with patch('native_purchase_store.read_purchase_save', side_effect=OSError('city owner read unavailable')):
                    with self.assertRaisesRegex(OSError, 'city owner read unavailable'):
                        callback()
        self.assertEqual((case.path.read_bytes(), case.store.state, case.a.elapsed,
                          case.a.last_tick, case.terrain.calls), before)
        self.assertIsNone(scenery.scope)
        self.assertIsNone(scenery.pending)


if __name__ == '__main__':
    unittest.main()
