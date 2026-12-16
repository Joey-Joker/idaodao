"""神池直接INFO核验及编码边界；角色和恢复事务仅落系统临时目录。"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_purchase_store as persistence
from fitting_lottery_protocol import INFO_REQ, INFO_RSP, DRAW_REQ, DRAW_RSP
from native_fitting_lottery import FittingLottery
from native_items import NormalItem
from native_mall import Mall as NativeMall
from native_mall_catalog import MallCatalog
from role_appearance_store import store_path

ACTOR = 281475032260659
OBSERVATIONS = {}


def opcode(raw):
    return int.from_bytes(raw[4:8], 'big')


def packet(mid, values, *, actor=ACTOR, sequence=1):
    return (struct.pack('>IIIIQI', 28 + 4 * len(values), mid, 0, sequence, actor, mid)
            + struct.pack('>' + 'i' * len(values), *values))


class TemporaryMall:
    snapshot_packets = NativeMall.snapshot_packets

    def __init__(self, store):
        self.store, self.actor = store, store.actor
        self._restore()

    def _restore(self):
        self.bag = {(item.container, item.position): item for item in self.store.state.items}


@contextmanager
def fail_role_io(path, operation):
    name = '_read_purchase_bytes' if operation == 'read' else '_replace_purchase_bytes'
    original = getattr(persistence, name)

    def denied(target, *args):
        if target == path:
            raise OSError('isolated fitting info ' + operation + ' failure')
        return original(target, *args)

    with patch('native_purchase_store.' + name, side_effect=denied) as mocked:
        yield mocked


class FittingInfoFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='fitting_info_20261126_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = store_path(self.root, ACTOR)
        self.store = persistence.PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(3000728, 100, 10, 0, flags=1)], initial_wallets={'points': 5000})
        self.store._commit(self.store.state)
        self.service = self.connect(self.store)

    def connect(self, store):
        return FittingLottery(TemporaryMall(store), 'c' * 32, lambda *args, **kwargs: None)

    def cold(self):
        return self.connect(persistence.PurchaseStore(self.path, ACTOR, self.policies))

    def query(self, service=None):
        return (self.service if service is None else service).handle_request(INFO_REQ, packet(INFO_REQ, (0,)))

    def draw(self, service):
        activity = 36
        single = service.catalog['lucky_draw'][str(activity)]['nOneSSRId']
        replies = service.handle_request(DRAW_REQ, packet(DRAW_REQ, (activity, single, 0)))
        result = next(raw for raw in replies if opcode(raw) == DRAW_RSP)
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)

    def unchanged(self):
        return self.path.read_bytes(), deepcopy(self.store.state), dict(self.service.mall.bag)

    def test_current_and_cold_store_queries_match_without_writes(self):
        expected = [*self.service.shop.condition_updates(), self.service.initial()]
        before = self.unchanged()
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as checked:
            self.assertEqual(self.query(), expected)
        self.assertEqual(checked.call_count, 1)
        self.assertEqual(self.query(self.cold()), expected)
        self.assertEqual(self.unchanged(), before)
        OBSERVATIONS['current'] = {'assert_current_save_calls': checked.call_count, 'cold_store_current': True, 'no_write': True}

    def test_read_failure_suppresses_absolute_info_and_is_atomic(self):
        before = self.unchanged()
        with fail_role_io(self.path, 'read') as denied:
            self.assertEqual(self.query(), [])
        self.assertGreater(denied.call_count, 0)
        self.assertEqual(self.unchanged(), before)
        self.assertTrue(self.query())
        OBSERVATIONS['read_failure'] = {'read_calls': denied.call_count, 'replies': [], 'atomic': True, 'retry_current': True}

    def test_external_draw_makes_old_query_empty_and_cold_query_current(self):
        old = self.query()
        external = self.cold()
        self.draw(external)
        current = self.query(external)
        self.assertNotEqual(old, current)
        before = self.unchanged()
        self.assertEqual(self.query(), [])
        self.assertEqual(self.unchanged(), before)
        self.assertEqual(self.query(self.cold()), current)
        OBSERVATIONS['stale'] = {'external_real_draw': True, 'old_replies': [], 'cold_store_current': True, 'atomic': True}

    def test_pending_recovery_failure_suppresses_info_then_query_recovers(self):
        proposed = deepcopy(self.store.state)
        proposed.wallets['points'] -= 5
        with persistence.purchase_save_guard:
            with fail_role_io(self.path, 'write'):
                with self.assertRaises(persistence.FamilySavePending):
                    persistence.commit_family_saves(self.root, [(self.store, proposed)])
        journal = self.root / persistence._FAMILY_JOURNAL
        self.assertTrue(journal.exists())
        before = self.unchanged()
        with fail_role_io(self.path, 'write') as denied:
            self.assertEqual(self.query(), [])
        self.assertGreater(denied.call_count, 0)
        self.assertTrue(journal.exists())
        self.assertEqual(self.unchanged(), before)
        recovered = self.query()
        self.assertFalse(journal.exists())
        self.assertEqual(self.store.state.wallets['points'], proposed.wallets['points'])
        self.assertEqual(recovered, self.query(self.cold()))
        OBSERVATIONS['pending'] = {'recovery_write_calls': denied.call_count, 'failed_replies': [],
            'journal_retained_on_failure': True, 'failure_atomic': True, 'query_recovers_then_current': True}

    def test_condition_and_info_encoders_run_before_original_lock_releases(self):
        events = []
        depth = [0]
        real_lock = persistence.transaction_lock
        expected = self.query()

        @contextmanager
        def observed_lock(store):
            if store is not self.store:
                with real_lock(store):
                    yield
                return
            with real_lock(store):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1
            events.append('lock_released')
            external = self.cold()
            self.draw(external)
            events.append('external_draw_committed')

        def observe(name, function):
            def encode():
                self.assertGreater(depth[0], 0)
                events.append(name)
                return function()
            return encode

        with patch('native_fitting_lottery.transaction_lock', side_effect=observed_lock):
            with patch.object(self.service.shop, 'condition_updates',
                              side_effect=observe('condition_updates', self.service.shop.condition_updates)):
                with patch.object(self.service, 'initial', side_effect=observe('info', self.service.initial)):
                    replies = self.query()
        self.assertEqual(replies, expected)
        self.assertEqual(events, ['condition_updates', 'info', 'lock_released', 'external_draw_committed'])
        OBSERVATIONS['encoding'] = {'events': events, 'all_success_encoding_inside_lock': True}


class FittingInfoCareerRouteTests(unittest.TestCase):
    def test_full_route_current_read_failure_stale_draw_guard_and_cold_login(self):
        from static import test_career_session_integration as integration

        case = integration.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        session = case.session
        self.addCleanup(session.close)
        role = session.roles.roles[0]
        case.select(session, role)
        mall, actor = session.active[2], role['actor_id']
        store = mall.store
        self.assertTrue(store.path.is_relative_to(case.root))
        activity = 36
        single = session.fitting_lottery.catalog['lucky_draw'][str(activity)]['nOneSSRId']
        cfg = session.fitting_lottery.catalog['configs'][str(single)]
        offer = persistence.Offer('fitting.info.route.fixture', cfg['nItemId'], 10, 'points', 0, 1)
        proposed = deepcopy(store.state)
        store._offer(offer)
        store._deliver(proposed, offer, 1)
        store._commit(proposed)
        mall._restore()
        raw = packet(INFO_REQ, (0,), actor=actor)
        current = session.handle_request(INFO_REQ, raw)
        self.assertIn(INFO_RSP, [opcode(reply) for reply in current])
        saved = store.path.read_bytes()
        with fail_role_io(store.path, 'read') as denied:
            self.assertEqual(session.handle_request(INFO_REQ, raw), [])
        self.assertGreater(denied.call_count, 0)
        self.assertEqual(store.path.read_bytes(), saved)
        external_store = persistence.PurchaseStore(store.path, actor, store.policies)
        external = FittingLottery(TemporaryMall(external_store), 'd' * 32, lambda *args, **kwargs: None)
        replies = external.handle_request(DRAW_REQ, packet(DRAW_REQ, (activity, single, 0), actor=actor, sequence=40))
        draw_result = next(reply for reply in replies if opcode(reply) == DRAW_RSP)
        self.assertEqual(struct.unpack_from('>i', draw_result, 12)[0], 0)
        external_info = external.initial()
        self.assertNotIn(external_info, current)
        saved = store.path.read_bytes()
        with patch.object(store, 'assert_current_save', wraps=store.assert_current_save) as checked:
            self.assertEqual(session.handle_request(INFO_REQ, raw), [])
        self.assertGreater(checked.call_count, 0)
        rejected = session.handle_request(DRAW_REQ, packet(DRAW_REQ, (activity, single, 0), actor=actor, sequence=41))
        self.assertEqual([opcode(reply) for reply in rejected], [DRAW_RSP])
        self.assertEqual(struct.unpack_from('>i', rejected[0], 12)[0], -120008)
        self.assertEqual(store.path.read_bytes(), saved)
        session.close()
        cold = case.fresh()
        self.addCleanup(cold.close)
        case.login(cold)
        case.select(cold, role)
        after_login = store.path.read_bytes()
        cold_replies = cold.handle_request(INFO_REQ, raw)
        self.assertEqual(next(reply for reply in cold_replies if opcode(reply) == INFO_RSP), external_info)
        self.assertEqual(store.path.read_bytes(), after_login)
        OBSERVATIONS['career_route'] = {'real_session': True, 'current_query': True, 'failed_read_calls': denied.call_count,
            'read_failure_replies': [], 'stale_query_assert_calls': checked.call_count, 'stale_query_replies': [],
            'existing_new_draw_error': -120008, 'request_phase_file_unchanged': True, 'full_cold_login_current': True,
            'cold_info_query_file_unchanged': True}


if __name__ == '__main__':
    unittest.main()
