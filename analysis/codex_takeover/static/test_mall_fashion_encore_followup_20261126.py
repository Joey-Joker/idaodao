"""返场查询、重放及IO边界修复契约；仅写系统临时角色，不改POLICY。"""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import datetime
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_purchase_store as persistence
from fashion_encore_protocol import (INFO_REQ, EXPLORE_REQ, WISH_REQ, LIST_REQ,
                                    SCORE_REQ, CLAIM_REQ, EXPLORE_RSP, WISH_RSP, CLAIM_RSP)
from native_fashion_encore import FashionEncore, POLICY
from native_items import NormalItem
from native_mall import Mall as NativeMall
from native_mall_catalog import MallCatalog
from role_appearance_store import store_path

ACTOR = 281475032260659
NONCE = 'e' * 32
SHOP, SHELF = 4415, 50009
OBSERVATIONS = {}


def opcode(raw):
    return int.from_bytes(raw[4:8], 'big')


def packet(mid, body, sequence=1):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, sequence, ACTOR, mid) + body


def shop_packet(action, body, sequence=1):
    return packet(0x37de, bytes([action]) + body, sequence)


class TemporaryMall:
    snapshot_packets = NativeMall.snapshot_packets

    def __init__(self, store):
        self.store, self.actor = store, store.actor
        self._restore()

    def _restore(self):
        self.bag = {(item.container, item.position): item for item in self.store.state.items}


class FashionEncoreFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='encore_followup_20261126_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = store_path(self.root, ACTOR)
        self.store = persistence.PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(3000779, 100, 1000, 0, flags=1),
                           NormalItem(3000780, 101, 5000, 1, flags=1)],
            initial_wallets=dict(points=5000, bound_points=5000, score=0))
        self.store._commit(self.store.state)
        self.service = self.connect(self.store)
        self.mall, self.shop = self.service.mall, self.service.shop
        self.open_shop()

    def connect(self, store):
        return FashionEncore(TemporaryMall(store), NONCE, lambda *args, **kw: None,
                             randbelow=lambda n: 99 if n == 100 else 0)

    def other(self):
        return self.connect(persistence.PurchaseStore(self.path, ACTOR, self.policies))

    def open_shop(self, service=None):
        service = self.service if service is None else service
        return service.handle_request(0x37de, shop_packet(9, struct.pack('>iI', 1, SHOP)))

    def buy_raw(self, sequence=2):
        return shop_packet(2, struct.pack('>QIiI', 0, SHOP, SHELF, 1), sequence)

    def apply(self, raw, service=None):
        return (self.service if service is None else service).handle_request(opcode(raw), raw)

    def query(self, mid, service=None):
        return self.apply(packet(mid, bytes(1)), service)

    def shop_queries(self):
        return [shop_packet(7, struct.pack('>i', 5086)),
                shop_packet(9, struct.pack('>iI', 1, SHOP)),
                shop_packet(1, struct.pack('>QI', 0, SHOP))]

    def operation(self, mid, sequence=20):
        if mid == EXPLORE_REQ:
            body = struct.pack('>iii', 11, 0, 1)
        elif mid == WISH_REQ:
            body = struct.pack('>ii', 1, min(self.service.candidates))
        else:
            proposed = deepcopy(self.store.state)
            self.service.prepare(proposed)['total'] = 350
            self.store._commit(proposed)
            self.mall._restore()
            body = struct.pack('>iiq', 10, 1, 0)
        return packet(mid, body, sequence)

    def unchanged(self):
        return self.path.read_bytes(), deepcopy(self.store.state), dict(self.mall.bag)

    def assert_unchanged(self, before):
        self.assertEqual(self.unchanged(), before)

    def assert_result(self, replies, mid, *, success):
        response_mid = {EXPLORE_REQ: EXPLORE_RSP, WISH_REQ: WISH_RSP, CLAIM_REQ: CLAIM_RSP}.get(mid, 0x37dd)
        result = next(raw for raw in replies if opcode(raw) == response_mid)
        error = struct.unpack('>i', result[-4:])[0] if mid == 0x37de else struct.unpack_from('>i', result, 12)[0]
        self.assertEqual(error, 0 if success else (-1 if mid == 0x37de else -120008))
        if not success:
            self.assertEqual(replies, [result])

    @contextmanager
    def fail_io(self, operation):
        name = '_read_purchase_bytes' if operation == 'read' else '_replace_purchase_bytes'
        original = getattr(persistence, name)

        def fail_role(path, *args):
            if path == self.path:
                raise OSError('isolated encore role ' + operation + ' failure')
            return original(path, *args)

        with patch('native_purchase_store.' + name, side_effect=fail_role) as mocked:
            yield mocked

    def pending(self):
        proposed = deepcopy(self.store.state)
        proposed.wallets['points'] -= 5
        self.pending_points = proposed.wallets['points']
        with persistence.purchase_save_guard:
            with self.fail_io('write'):
                with self.assertRaises(persistence.FamilySavePending):
                    persistence.commit_family_saves(self.root, [(self.store, proposed)])
        journal = self.root / persistence._FAMILY_JOURNAL
        self.assertTrue(journal.exists())
        return journal

    def test_activity_queries_reject_stale_store_but_cold_current(self):
        mids = (INFO_REQ, LIST_REQ, SCORE_REQ)
        old = {mid: self.query(mid) for mid in mids}
        external = self.other()
        self.assert_result(self.apply(packet(EXPLORE_REQ, struct.pack('>iii', 11, 0, 1)), external),
                           EXPLORE_REQ, success=True)
        fresh = {mid: self.query(mid, external) for mid in mids}
        for mid in mids:
            self.assertNotEqual(old[mid], fresh[mid])
            self.assertEqual(self.query(mid), [])
        cold = self.other()
        self.assertEqual({mid: self.query(mid, cold) for mid in mids}, fresh)
        OBSERVATIONS['activity_queries_stale'] = {'opcodes': list(mids), 'old_returned': False, 'cold_current': True}

    def test_activity_queries_suppress_read_failure(self):
        mids = (INFO_REQ, LIST_REQ, SCORE_REQ)
        expected = {mid: self.query(mid) for mid in mids}
        before = self.unchanged()
        with self.fail_io('read') as denied:
            actual = {mid: self.query(mid) for mid in mids}
        self.assertEqual(actual, dict.fromkeys(expected, []))
        self.assertGreater(denied.call_count, 0)
        self.assert_unchanged(before)
        OBSERVATIONS['activity_query_read_failure'] = {'read_calls': denied.call_count, 'absolute_state_returned': False}

    def test_queries_recover_pending_or_suppress_state(self):
        expected = {mid: self.query(mid) for mid in (INFO_REQ, LIST_REQ, SCORE_REQ)}
        shop_expected = [self.apply(raw) for raw in self.shop_queries()]
        journal = self.pending()
        before = self.unchanged()
        with self.fail_io('write') as denied:
            actual = {mid: self.query(mid) for mid in expected}
            shop_actual = [self.apply(raw) for raw in self.shop_queries()]
        self.assertEqual(actual, dict.fromkeys(expected, []))
        self.assertEqual(shop_actual, [[] for _ in shop_expected])
        self.assertGreater(denied.call_count, 0)
        self.assertTrue(journal.exists())
        self.assert_unchanged(before)
        recovered = self.query(INFO_REQ)
        self.assertFalse(journal.exists())
        self.assertEqual(self.store.state.wallets['points'], self.pending_points)
        self.assertEqual(recovered, self.query(INFO_REQ, self.other()))
        self.assertEqual([self.apply(raw) for raw in self.shop_queries()], shop_expected)
        OBSERVATIONS['queries_pending'] = {'recovery_calls': denied.call_count, 'journal_retained': True,
                                          'query_recovery_then_current': True}

    def test_activity_read_failure_new_and_exact_replay_is_failure_only(self):
        for mid in (EXPLORE_REQ, WISH_REQ, CLAIM_REQ):
            raw = self.operation(mid)
            for replay in (False, True):
                if replay:
                    self.assert_result(self.apply(raw), mid, success=True)
                before = self.unchanged()
                with self.fail_io('read') as denied:
                    self.assert_result(self.apply(raw), mid, success=False)
                self.assertGreater(denied.call_count, 0)
                self.assert_unchanged(before)
        OBSERVATIONS['activity_read_failure'] = {'new_and_replay': 'failure_only', 'atomic': True}

    def test_activity_write_failure_retry_and_replay_commit_once(self):
        for mid in (EXPLORE_REQ, WISH_REQ, CLAIM_REQ):
            raw = self.operation(mid)
            before = self.unchanged()
            with self.fail_io('write'):
                self.assert_result(self.apply(raw), mid, success=False)
            self.assert_unchanged(before)
            self.assert_result(self.apply(raw), mid, success=True)
            after = self.unchanged()
            self.assert_result(self.apply(raw), mid, success=True)
            self.assert_unchanged(after)
        OBSERVATIONS['activity_write_failure'] = {'atomic': True, 'retry_and_replay': 'one_commit'}

    def test_activity_pending_recovery_failure_new_and_replay_is_atomic(self):
        raw = self.operation(EXPLORE_REQ)
        for replay in (False, True):
            journal = self.pending()
            before = self.unchanged()
            with self.fail_io('write') as denied:
                self.assert_result(self.apply(raw), EXPLORE_REQ, success=False)
            self.assertGreater(denied.call_count, 0)
            self.assertTrue(journal.exists())
            self.assert_unchanged(before)
            self.assert_result(self.apply(raw), EXPLORE_REQ, success=True)
            self.assertFalse(journal.exists())
            self.assertEqual(self.store.state.fashion_encore['total'], 1)
            self.assertEqual(sum(item.count for item in self.store.state.items
                                 if item.template_id == 3000779), 999)
        OBSERVATIONS['activity_pending_recovery'] = {'new_and_replay': 'failure_only',
            'failure_atomic': True, 'recovery_retry': 'one_charge', 'total': 1}

    def test_activity_exact_replay_rejects_stale_store(self):
        raw = self.operation(EXPLORE_REQ)
        self.assert_result(self.apply(raw), EXPLORE_REQ, success=True)
        external = self.other().mall.store
        with persistence.transaction_lock(external):
            proposed = deepcopy(external.state)
            proposed.wallets['points'] -= 1
            external._commit(proposed)
        before = self.unchanged()
        self.assert_result(self.apply(raw), EXPLORE_REQ, success=False)
        self.assert_unchanged(before)
        OBSERVATIONS['activity_stale_replay'] = 'failure_only'

    def test_delegated_weekly_claim_failure_preserves_failure_without_scores(self):
        from native_fitting_lottery import FittingLottery, LOCAL_TIME, WEEKLY_SCORE_RULES, WEEK_SCORE_WINDOW

        now = datetime.datetime.fromisoformat(WEEK_SCORE_WINDOW[0]).replace(tzinfo=LOCAL_TIME).timestamp() + 3600
        self.service.lingshi = FittingLottery(self.mall, NONCE, lambda *args, **kw: None, clock=lambda: now)
        score_type = next(iter(WEEKLY_SCORE_RULES))
        raw = packet(CLAIM_REQ, struct.pack('>iiq', score_type, 1, 0))
        before = self.unchanged()
        with self.fail_io('read') as denied:
            replies = self.apply(raw)
        self.assertGreater(denied.call_count, 0)
        self.assertEqual(len(replies), 1)
        self.assertNotEqual(struct.unpack_from('>i', replies[0], 12)[0], 0)
        self.assertEqual(struct.unpack_from('>i', replies[0], 16)[0], score_type)
        self.assert_unchanged(before)
        delegated = self.apply(raw)
        self.assertEqual(len(delegated), 1)
        self.assertNotEqual(struct.unpack_from('>i', delegated[0], 12)[0], 0)
        self.assert_unchanged(before)
        external = self.other()
        external.lingshi = FittingLottery(external.mall, NONCE, lambda *args, **kw: None, clock=lambda: now)
        self.assertEqual(self.service.scores(), external.scores())
        self.assert_result(self.apply(packet(EXPLORE_REQ, struct.pack('>iii', 11, 0, 1)), external),
                           EXPLORE_REQ, success=True)
        stale_replies = self.apply(raw)
        self.assertNotEqual(struct.unpack_from('>i', stale_replies[0], 12)[0], 0)
        self.assertEqual(len(stale_replies), 1)
        OBSERVATIONS['delegated_weekly_claim_failure'] = {'read_calls': denied.call_count,
            'failure_result_returned': True, 'old_absolute_scores_appended': False, 'score_type': score_type,
            'real_delegate_threshold_failure': True}

    def activity_boundary(self, *, replay):
        raw = self.operation(EXPLORE_REQ)
        if replay:
            self.assert_result(self.apply(raw), EXPLORE_REQ, success=True)
        real_lock = persistence.transaction_lock
        events, observed = [], {}
        original = self.mall.snapshot_packets

        def encode():
            events.append('encode_snapshot')
            observed['old_info'] = self.service.initial()
            return original()

        @contextmanager
        def release_then_external(store):
            with real_lock(store):
                yield
            events.append('transaction_lock_released')
            external = self.other()
            with real_lock(external.mall.store):
                proposed = deepcopy(external.mall.store.state)
                external.explore(proposed, 11, 0, 1)
                external.mall.store._commit(proposed)
            observed['fresh_info'] = external.initial()
            events.append('external_commit')

        with patch.object(self.mall, 'snapshot_packets', side_effect=encode):
            with patch('native_fashion_encore.transaction_lock', side_effect=release_then_external):
                replies = self.apply(raw)
        self.assertIn(observed['old_info'], replies)
        self.assertNotIn(observed['fresh_info'], replies)
        expected = ['encode_snapshot', 'transaction_lock_released', 'external_commit']
        self.assertEqual(events, expected)
        OBSERVATIONS['activity_replay_boundary' if replay else 'activity_success_boundary'] = {'events': events}

    def test_activity_success_encodes_inside_lock(self):
        self.activity_boundary(replay=False)

    def test_activity_exact_replay_encodes_inside_lock(self):
        self.activity_boundary(replay=True)

    def test_shop_queries_reject_stale_limits_but_cold_current(self):
        queries = self.shop_queries()
        expected = [self.apply(raw) for raw in queries]
        external = self.other()
        self.open_shop(external)
        self.assert_result(self.apply(self.buy_raw(), external), 0x37de, success=True)
        fresh = [self.apply(raw, external) for raw in queries]
        for raw, old, current in zip(queries, expected, fresh, strict=True):
            self.assertNotEqual(old, current)
            self.assertEqual(self.apply(raw), [])
        cold = self.other()
        self.assertEqual([self.apply(raw, cold) for raw in queries], fresh)
        OBSERVATIONS['shop_queries_stale'] = {'actions': [7, 9, 1], 'old_returned': False, 'cold_current': True}

    def test_shop_queries_and_replay_reject_read_failure(self):
        raw = self.buy_raw()
        self.assert_result(self.apply(raw), 0x37de, success=True)
        expected = [self.apply(query) for query in self.shop_queries()]
        before = self.unchanged()
        with self.fail_io('read') as denied:
            actual = [self.apply(query) for query in self.shop_queries()]
            self.assert_result(self.apply(raw), 0x37de, success=False)
        self.assertEqual(actual, [[] for _ in expected])
        self.assertGreater(denied.call_count, 0)
        self.assert_unchanged(before)
        OBSERVATIONS['shop_read_failure_queries_and_replay'] = {'read_calls': denied.call_count, 'successful_replay': False}

    def test_shop_exact_replay_rejects_stale_store(self):
        raw = self.buy_raw()
        self.assert_result(self.apply(raw), 0x37de, success=True)
        external = self.other().mall.store
        with persistence.transaction_lock(external):
            proposed = deepcopy(external.state)
            external._consume_exchange_items(proposed, 3000780, 1)
            external._commit(proposed)
        before = self.unchanged()
        replies = self.apply(raw)
        self.assert_result(replies, 0x37de, success=False)
        old_bag = self.mall.snapshot_packets()
        self.assertNotEqual(old_bag, TemporaryMall(external).snapshot_packets())
        self.assert_unchanged(before)
        OBSERVATIONS['shop_stale_replay'] = {'successful': False, 'old_absolute_bag_returned': False, 'no_new_charge': True}

    def test_shop_new_read_and_write_failures_retry_and_replay_are_atomic(self):
        raw = self.buy_raw()
        for operation in ('read', 'write'):
            before = self.unchanged()
            with self.fail_io(operation) as denied:
                self.assert_result(self.apply(raw), 0x37de, success=False)
            self.assertGreater(denied.call_count, 0)
            self.assert_unchanged(before)
        self.assert_result(self.apply(raw), 0x37de, success=True)
        after = self.unchanged()
        self.assert_result(self.apply(raw), 0x37de, success=True)
        self.assert_unchanged(after)
        OBSERVATIONS['shop_new_io_failure'] = {'atomic': True, 'retry_and_replay': 'one_commit', 'failure_only': True}

    def test_shop_replay_recovers_pending_or_returns_failure(self):
        raw = self.buy_raw()
        self.assert_result(self.apply(raw), 0x37de, success=True)
        journal = self.pending()
        before = self.unchanged()
        with self.fail_io('write') as denied:
            self.assert_result(self.apply(raw), 0x37de, success=False)
        self.assertGreater(denied.call_count, 0)
        self.assertTrue(journal.exists())
        self.assert_unchanged(before)
        self.assert_result(self.apply(raw), 0x37de, success=True)
        self.assertFalse(journal.exists())
        self.assertEqual(self.store.state.wallets['points'], self.pending_points)
        after = self.unchanged()
        self.assert_result(self.apply(raw), 0x37de, success=True)
        self.assert_unchanged(after)
        OBSERVATIONS['shop_pending_replay'] = {'recovery_calls': denied.call_count, 'successful_during_failure': False,
            'journal_retained_during_failure': True, 'recovery_replay': 'one_commit'}

    def test_shop_success_encodes_inside_outer_transaction_lock(self):
        real_lock = persistence.transaction_lock
        events, observed = [], {}
        original = self.mall.snapshot_packets

        def encode():
            events.append('encode_snapshot')
            observed['old_bag'] = original()
            return observed['old_bag']

        @contextmanager
        def release_then_external(store):
            with real_lock(store):
                yield
            events.append('transaction_lock_released')
            external = self.other().mall.store
            with real_lock(external):
                proposed = deepcopy(external.state)
                external._consume_exchange_items(proposed, 3000780, 1)
                external._commit(proposed)
            observed['fresh_bag'] = TemporaryMall(external).snapshot_packets()
            events.append('external_commit')

        with patch.object(self.mall, 'snapshot_packets', side_effect=encode):
            with patch('fashion_encore_shop.transaction_lock', side_effect=release_then_external):
                replies = self.apply(self.buy_raw())
        self.assert_result(replies, 0x37de, success=True)
        self.assertEqual(replies[:len(observed['old_bag'])], observed['old_bag'])
        self.assertNotEqual(observed['old_bag'], observed['fresh_bag'])
        self.assertEqual(events, ['encode_snapshot', 'transaction_lock_released', 'external_commit'])
        OBSERVATIONS['shop_success_boundary'] = {'events': events, 'encoded_before_external_commit': True}

    def test_queries_and_shop_exact_replay_encode_inside_lock(self):
        raw = self.buy_raw()
        self.assert_result(self.apply(raw), 0x37de, success=True)
        depth, encoded = [0], []

        @contextmanager
        def locked(store):
            with persistence.transaction_lock(store):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1

        def observe(name, function):
            def encode(*args, **kwargs):
                self.assertGreater(depth[0], 0, name)
                encoded.append(name)
                return function(*args, **kwargs)
            return encode

        with ExitStack() as stack:
            for module in ('native_fashion_encore', 'fashion_encore_shop'):
                stack.enter_context(patch(module + '.transaction_lock', side_effect=locked))
            for owner, name in ((self.service, 'scores'), (self.service, 'initial'),
                                (self.service, 'rows'), (self.shop, 'limits'), (self.mall, 'snapshot_packets')):
                stack.enter_context(patch.object(owner, name, side_effect=observe(name, getattr(owner, name))))
            for mid in (INFO_REQ, LIST_REQ, SCORE_REQ):
                self.assertTrue(self.query(mid))
            for query in self.shop_queries():
                self.assertTrue(self.apply(query))
            self.assert_result(self.apply(raw), 0x37de, success=True)
        self.assertIn('snapshot_packets', encoded)
        OBSERVATIONS['query_and_shop_replay_encoding'] = {'all_inside_lock': True, 'encoders': encoded}

    def test_delegated_weekly_success_and_write_failure_encode_under_outer_lock(self):
        from native_fitting_lottery import FittingLottery, LOCAL_TIME, WEEKLY_SCORE_RULES, WEEK_SCORE_WINDOW, monday_of
        from fitting_lottery_state import WEEKLY_POOLS, reward_thresholds

        local = datetime.datetime.fromisoformat(WEEK_SCORE_WINDOW[0]).replace(tzinfo=LOCAL_TIME) + datetime.timedelta(hours=1)
        self.service.lingshi = FittingLottery(self.mall, NONCE, lambda *args, **kw: None, clock=lambda: local.timestamp())
        score_type = next(iter(WEEKLY_SCORE_RULES))
        pool = WEEKLY_SCORE_RULES[score_type]['pool']
        draws = reward_thresholds(pool)[0][0]
        config = WEEKLY_POOLS[pool][0][0]
        proposed = deepcopy(self.store.state)
        proposed.fitting_lottery['pools'][pool] = dict(count=draws, guarantee=[0] * 5, groups={}, special=0, extra=0,
            weeks={monday_of(local.date()): {config: draws}})
        self.store._commit(proposed)
        raw = packet(CLAIM_REQ, struct.pack('>iiq', score_type, 1, 0))
        before = self.unchanged()
        with self.fail_io('write') as denied:
            replies = self.apply(raw)
        self.assertGreater(denied.call_count, 0)
        self.assertEqual(len(replies), 1)
        self.assertNotEqual(struct.unpack_from('>i', replies[0], 12)[0], 0)
        self.assert_unchanged(before)
        depth, events = [0], []

        @contextmanager
        def locked(store):
            with persistence.transaction_lock(store):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1

        def observe(name, function):
            def encode():
                self.assertGreater(depth[0], 0)
                events.append(name)
                return function()
            return encode

        with patch('native_fashion_encore.transaction_lock', side_effect=locked):
            with patch.object(self.mall, 'snapshot_packets', side_effect=observe('snapshot', self.mall.snapshot_packets)):
                with patch.object(self.service, 'scores', side_effect=observe('scores', self.service.scores)):
                    replies = self.apply(raw)
        self.assertEqual(struct.unpack_from('>i', replies[-2], 12)[0], 0)
        self.assertEqual(opcode(replies[-1]), 0x3fa)
        self.assertEqual(events, ['snapshot', 'scores'])
        saved = self.unchanged()
        replay = self.apply(raw)
        self.assertEqual(len(replay), 1)
        self.assertNotEqual(struct.unpack_from('>i', replay[0], 12)[0], 0)
        self.assert_unchanged(saved)
        OBSERVATIONS['delegated_weekly_success'] = {'real_delegate': True, 'write_failure_atomic': True,
            'encoders_inside_outer_lock': events, 'duplicate_stage_no_second_reward': True}


class FashionEncoreCareerRouteTests(unittest.TestCase):
    fail_io = FashionEncoreFollowupTests.fail_io
    pending = FashionEncoreFollowupTests.pending

    def setUp(self):
        from static import test_career_session_integration as integration

        self.case = integration.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.session = self.case.session
        self.addCleanup(self.session.close)
        self.role = self.session.roles.roles[0]
        self.case.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.root, self.path = self.case.root, self.store.path
        offer = persistence.Offer('encore.route.fixture', 3000780, 5000, 'points', 0, 1)
        proposed = deepcopy(self.store.state)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 1)
        self.store._commit(proposed)
        self.mall._restore()

    def request(self, action=7, body=None, sequence=1):
        if body is None:
            body = struct.pack('>i', 5086)
        body = bytes([action]) + body
        return struct.pack('>IIIIQI', 28 + len(body), 0x37de, 0, sequence, self.store.actor, 0x37de) + body

    def route(self, raw=None, session=None):
        return (self.session if session is None else session).handle_request(0x37de, self.request() if raw is None else raw)

    def limits(self, replies):
        return [raw for raw in replies if opcode(raw) == 0x37dd and raw[12] == 7]

    def full_limits(self, session=None):
        from fitting_lottery_shop_protocol import build_personal_limits

        session = self.session if session is None else session
        return build_personal_limits([*session.market.limit_rows(), *session.fitting_lottery.shop.limit_rows(),
                                      *session.fashion_encore.shop.limit_rows()])

    def test_route_merges_current_three_shop_table_and_encodes_under_lock(self):
        import fitting_lottery_shop_protocol as protocol

        events, depth = [], [0]
        real_lock, build = persistence.transaction_lock, protocol.build_personal_limits
        sources = [('market', self.session.market), ('fitting', self.session.fitting_lottery.shop),
                   ('encore', self.session.fashion_encore.shop)]
        original_rows = [owner.limit_rows for _, owner in sources]

        def expected():
            return build([row for function in original_rows for row in function()])

        @contextmanager
        def locked(store):
            with real_lock(store):
                depth[0] += 1
                try:
                    yield
                finally:
                    depth[0] -= 1

        def rows(name, function):
            def collect():
                events.append((name, depth[0]))
                return function()
            return collect

        def encode(values):
            self.assertGreater(depth[0], 0)
            self.assertEqual([name for name, _ in events[-3:]], ['market', 'fitting', 'encore'])
            self.assertTrue(all(level > 0 for _, level in events[-3:]))
            events.append(('full_table', depth[0]))
            return build(values)

        with ExitStack() as stack:
            stack.enter_context(patch('native_purchase_store.transaction_lock', side_effect=locked))
            stack.enter_context(patch.object(protocol, 'build_personal_limits', side_effect=encode))
            for name, owner in sources:
                stack.enter_context(patch.object(owner, 'limit_rows', side_effect=rows(name, owner.limit_rows)))
            current = self.route()
            self.assertEqual(self.limits(current), [expected()])
            self.route(self.request(9, struct.pack('>iI', 1, SHOP)))
            raw = self.request(2, struct.pack('>QIiI', 0, SHOP, SHELF, 1), sequence=2)
            bought = self.route(raw)
            self.assertEqual(self.limits(bought), [expected()])
            saved = self.path.read_bytes()
            replay = self.route(raw)
            self.assertEqual(self.limits(replay), [expected()])
            self.assertEqual(self.path.read_bytes(), saved)
        rows = {row[0]: row[1:] for row in struct.iter_unpack('>iIiii', self.limits(replay)[0][17:])}
        self.assertEqual(rows[SHELF][0], 1)
        self.assertGreater(sum(name == 'full_table' for name, _ in events), 0)
        OBSERVATIONS['career_current_route'] = {'real_session': True, 'query_purchase_replay': True,
            'complete_table_count': len(rows), 'all_three_sources_and_final_encoding_locked': True, 'replay_one_charge': True}

    def test_route_query_failure_does_not_append_fitting_or_publish_pending_state(self):
        original = self.session.fashion_encore.shop.handle_request
        denied_counts = []

        def denied_encore(mid, raw):
            with self.fail_io('read') as denied:
                result = original(mid, raw)
            denied_counts.append(denied.call_count)
            return result

        with patch.object(self.session.fashion_encore.shop, 'handle_request', side_effect=denied_encore):
            with patch.object(self.session.fitting_lottery, 'handle_request', wraps=self.session.fitting_lottery.handle_request) as fitting:
                self.assertEqual(self.route(), [])
                fitting.assert_not_called()
        self.assertGreater(denied_counts[0], 0)
        journal = self.pending()
        saved = self.path.read_bytes()
        with self.fail_io('write') as denied:
            self.assertEqual(self.limits(self.route()), [])
        self.assertGreater(denied.call_count, 0)
        self.assertTrue(journal.exists())
        self.assertEqual(self.path.read_bytes(), saved)
        healed = self.route()
        self.assertFalse(journal.exists())
        self.assertEqual(self.store.state.wallets['points'], self.pending_points)
        self.assertEqual(self.limits(healed), [self.full_limits()])
        OBSERVATIONS['career_query_failure_route'] = {'real_session': True, 'encore_failed_read_calls': denied_counts[0],
            'fitting_append_calls_on_empty': 0, 'pending_recovery_write_calls': denied.call_count,
            'failed_pending_no_limits': True, 'query_recovers_then_current': True}

    def test_route_final_merge_rechecks_io_and_external_commit_then_cold_login_current(self):
        original, reader = self.session.fitting_lottery.handle_request, persistence._read_purchase_bytes
        after_consumer, denied_calls = [False], []

        def completed(mid, raw):
            replies = original(mid, raw)
            after_consumer[0] = True
            return replies

        def denied(path):
            if path == self.path and after_consumer[0]:
                denied_calls.append(path)
                raise OSError('isolated final limits merge read failure')
            return reader(path)

        with patch.object(self.session.fitting_lottery, 'handle_request', side_effect=completed):
            with patch('native_purchase_store._read_purchase_bytes', side_effect=denied):
                self.assertEqual(self.limits(self.route()), [])
        self.assertTrue(after_consumer[0])
        self.assertGreater(len(denied_calls), 0)
        external_results = []

        def externally_committed(mid, raw):
            replies = original(mid, raw)
            external = FashionEncore(TemporaryMall(persistence.PurchaseStore(self.path, self.store.actor, self.store.policies)),
                                    'f' * 32, lambda *args, **kw: None)
            external.handle_request(0x37de, self.request(9, struct.pack('>iI', 1, SHOP)))
            external_results.extend(external.handle_request(0x37de, self.request(2,
                struct.pack('>QIiI', 0, SHOP, SHELF, 1), sequence=40)))
            return replies

        with patch.object(self.session.fitting_lottery, 'handle_request', side_effect=externally_committed):
            self.assertEqual(self.limits(self.route()), [])
        result = next(raw for raw in external_results if opcode(raw) == 0x37dd and raw[12] == 2)
        self.assertEqual(struct.unpack('>i', result[-4:])[0], 0)
        self.assertEqual(self.limits(self.route()), [])
        self.session.close()
        cold = self.case.fresh()
        self.addCleanup(cold.close)
        self.case.login(cold)
        self.case.select(cold, self.role)
        current = self.route(session=cold)
        self.assertEqual(self.limits(current), [self.full_limits(cold)])
        rows = {row[0]: row[1:] for row in struct.iter_unpack('>iIiii', self.limits(current)[0][17:])}
        self.assertEqual(rows[SHELF][0], 1)
        OBSERVATIONS['career_final_merge_route'] = {'real_session': True, 'merge_read_failure_calls': len(denied_calls),
            'io_failure_suppressed': True, 'external_purchase_between_consumer_and_merge_suppressed': True,
            'old_session_still_suppressed': True, 'full_cold_login_current_bought': rows[SHELF][0]}


if __name__ == '__main__':
    unittest.main()
