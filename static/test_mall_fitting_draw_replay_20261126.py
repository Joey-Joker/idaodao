"""DRAW成功回执重放：真实CareerSession、临时角色和真实恢复事务。"""
from base64 import b64decode
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import json
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_purchase_store as persistence
from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP, INFO_RSP
from native_fitting_lottery import ERROR, FittingLottery, market_draw_catalog
from native_mall import Mall as NativeMall
from native_role_store import save_roles

OBSERVATIONS = {}


def opcode(raw):
    return int.from_bytes(raw[4:8], 'big')


def request(actor, values, sequence=1):
    return (struct.pack('>IIIIQI', 40, DRAW_REQ, 0, sequence, actor, DRAW_REQ)
            + struct.pack('>iii', *values))


class SnapshotMall:
    snapshot_packets = NativeMall.snapshot_packets

    def __init__(self, store, role):
        self.store, self.actor, self.role = store, store.actor, role
        self._restore()

    def _restore(self):
        self.bag = {(item.container, item.position): item for item in self.store.state.items}


@contextmanager
def role_io(path, operation, *, fail=False):
    name = '_read_purchase_bytes' if operation == 'read' else '_replace_purchase_bytes'
    original = getattr(persistence, name)
    calls = []

    def access(target, *args):
        if target == path:
            calls.append(str(target))
            if fail:
                raise OSError('isolated fitting draw replay ' + operation + ' failure')
        return original(target, *args)

    with patch('native_purchase_store.' + name, side_effect=access):
        yield calls


class FittingDrawReplayTests(unittest.TestCase):
    @contextmanager
    def route(self, activity):
        from static import test_career_session_integration as integration

        case = integration.CareerSessionTests()
        case.setUp()
        session = case.session
        try:
            role = session.roles.roles[0]
            # 真实选角会从临时角色档刷新等级，周池夹具先保存原92级门槛。
            if activity == 21:
                role['level'] = max(role['level'], 92)
                save_roles(session.roles.store, session.roles.roles)
            case.select(session, role)
            mall, service = session.active[2], session.fitting_lottery
            if activity == 21:
                self.assertGreaterEqual(mall.role['level'], 92)
            now = service.clock()
            service.clock = lambda: now
            store = mall.store
            self.assertTrue(store.path.is_relative_to(case.root))
            catalog = market_draw_catalog() if activity == 21 else service.catalog
            rows = catalog['activities'] if activity == 21 else catalog['lucky_draw']
            single = rows[str(activity)]['nOneSSRId']
            cfg = catalog['configs'][str(single)]
            offer = persistence.Offer('fitting.draw.replay.fixture', cfg['nItemId'], 10, 'points', 0, 1)
            proposed = deepcopy(store.state)
            store._offer(offer)
            store._deliver(proposed, offer, 1)
            store._commit(proposed)
            mall._restore()
            raw = request(store.actor, (activity, single, 0))
            original = session.handle_request(DRAW_REQ, raw)
            result = next(packet for packet in original if opcode(packet) == DRAW_RSP)
            self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
            yield case, session, store, raw, original, cfg
        finally:
            session.close()
            case.tearDown()

    def unchanged(self, store, mall):
        return store.path.read_bytes(), deepcopy(store.state), dict(mall.items.bag.items)

    def rejected(self, replies):
        self.assertEqual([opcode(packet) for packet in replies], [DRAW_RSP])
        self.assertEqual(struct.unpack_from('>i', replies[0], 12)[0], ERROR)

    def pending(self, case, store, cfg):
        proposed = deepcopy(store.state)
        proposed.wallets['points'] -= 5
        store._consume_exchange_items(proposed, cfg['nItemId'], 1)
        with persistence.purchase_save_guard, role_io(store.path, 'write', fail=True) as writes:
            with self.assertRaises(persistence.FamilySavePending):
                persistence.commit_family_saves(case.root, [(store, proposed)])
        self.assertGreater(len(writes), 0)
        journal = case.root / persistence._FAMILY_JOURNAL
        self.assertTrue(journal.exists())
        rows = json.loads(journal.read_bytes())
        self.assertEqual(rows[0][0], store.actor)
        return journal, b64decode(rows[0][3])

    def test_current_exact_replay_encodes_state_inside_original_lock_without_another_draw(self):
        for activity in (36, 21):
            with self.subTest(activity=activity), self.route(activity) as row:
                _, session, store, raw, original, _ = row
                service, mall = session.fitting_lottery, session.active[2]
                before = self.unchanged(store, mall)
                real_lock = persistence.transaction_lock
                depth, events = [0], []

                @contextmanager
                def observed_lock(target):
                    with real_lock(target):
                        depth[0] += 1
                        try:
                            yield
                        finally:
                            depth[0] -= 1
                    events.append('released')

                def observed(name, function):
                    def call():
                        self.assertGreater(depth[0], 0)
                        events.append(name)
                        return function()
                    return call

                with patch('native_fitting_lottery.transaction_lock', side_effect=observed_lock), \
                        patch.object(store, 'assert_current_save', side_effect=observed('check', store.assert_current_save)), \
                        patch.object(mall, 'snapshot_packets', side_effect=observed('bag', mall.snapshot_packets)), \
                        patch.object(service.shop, 'condition_updates', side_effect=observed('conditions', service.shop.condition_updates)), \
                        patch.object(service, 'initial', side_effect=observed('info', service.initial)), \
                        patch.object(service, 'draw', wraps=service.draw) as draw, \
                        patch.object(store, '_commit', wraps=store._commit) as commit:
                    replies = session.handle_request(DRAW_REQ, raw)
                self.assertEqual(replies, original)
                self.assertEqual(events, ['check', 'bag', 'conditions', 'info', 'released'])
                self.assertEqual((draw.call_count, commit.call_count), (0, 0))
                self.assertEqual(self.unchanged(store, mall), before)
                OBSERVATIONS['current_' + str(activity)] = {'events': events, 'draw_calls': 0,
                    'commit_calls': 0, 'identical_success': True, 'unchanged': True}

    def test_external_commit_rejects_old_success_receipt_through_full_route(self):
        for activity in (36, 21):
            with self.subTest(activity=activity), self.route(activity) as row:
                case, session, store, raw, original, _ = row
                mall = session.active[2]
                other_store = persistence.PurchaseStore(store.path, store.actor, store.policies)
                external = FittingLottery(SnapshotMall(other_store, mall.role), 'd' * 32,
                    lambda *a, **kw: None, clock=session.fitting_lottery.clock)
                values = struct.unpack_from('>iii', raw, 28)
                other_replies = external.handle_request(DRAW_REQ, request(store.actor, values, 40))
                other_result = next(packet for packet in other_replies if opcode(packet) == DRAW_RSP)
                self.assertEqual(struct.unpack_from('>i', other_result, 12)[0], 0)
                self.assertNotEqual(next(packet for packet in original if opcode(packet) == INFO_RSP), external.initial())
                before = self.unchanged(store, mall)
                with patch.object(store, 'assert_current_save', wraps=store.assert_current_save) as checked:
                    replies = session.handle_request(DRAW_REQ, raw)
                self.rejected(replies)
                self.assertGreater(checked.call_count, 0)
                self.assertEqual(self.unchanged(store, mall), before)
                session.close()
                cold = case.fresh()
                try:
                    case.login(cold)
                    case.select(cold, session.roles.roles[0])
                    self.assertEqual(cold.active[2].store.state.fitting_lottery, other_store.state.fitting_lottery)
                finally:
                    cold.close()
                OBSERVATIONS['external_' + str(activity)] = {'assert_calls': checked.call_count,
                    'opcodes': [hex(opcode(packet)) for packet in replies], 'error': ERROR,
                    'request_phase_unchanged': True, 'cold_login_loads_external_progress': True}

    def test_replay_read_failure_returns_existing_error_then_retries_without_consuming(self):
        for activity in (36, 21):
            with self.subTest(activity=activity), self.route(activity) as row:
                _, session, store, raw, original, _ = row
                mall, service = session.active[2], session.fitting_lottery
                before = self.unchanged(store, mall)
                with role_io(store.path, 'read', fail=True) as reads:
                    self.rejected(session.handle_request(DRAW_REQ, raw))
                self.assertGreater(len(reads), 0)
                self.assertEqual(self.unchanged(store, mall), before)
                with patch.object(service, 'draw', wraps=service.draw) as draw, \
                        patch.object(store, '_commit', wraps=store._commit) as commit:
                    self.assertEqual(session.handle_request(DRAW_REQ, raw), original)
                self.assertEqual((draw.call_count, commit.call_count), (0, 0))
                self.assertEqual(self.unchanged(store, mall), before)
                OBSERVATIONS['read_' + str(activity)] = {'failed_reads': len(reads), 'error': ERROR,
                    'failure_atomic': True, 'retry_identical_success': True, 'no_repeat_consumption': True}

    def test_real_pending_failure_keeps_journal_then_replay_recovers_current_bag(self):
        for activity in (36, 21):
            with self.subTest(activity=activity), self.route(activity) as row:
                case, session, store, raw, original, cfg = row
                mall, service = session.active[2], session.fitting_lottery
                journal, expected_bytes = self.pending(case, store, cfg)
                before = self.unchanged(store, mall)
                journal_before = journal.read_bytes()
                with role_io(store.path, 'write', fail=True) as writes:
                    self.rejected(session.handle_request(DRAW_REQ, raw))
                    self.rejected(session.handle_request(DRAW_REQ, raw))
                self.assertEqual(len(writes), 2)
                self.assertEqual(self.unchanged(store, mall), before)
                self.assertEqual(journal.read_bytes(), journal_before)
                expected_receipt = next(packet for packet in original if opcode(packet) == DRAW_RSP)
                with role_io(store.path, 'write') as recovered, \
                        patch.object(service, 'draw', wraps=service.draw) as draw, \
                        patch.object(store, '_commit', wraps=store._commit) as commit:
                    replies = session.handle_request(DRAW_REQ, raw)
                    self.assertEqual(session.handle_request(DRAW_REQ, raw), replies)
                self.assertEqual(len(recovered), 1)
                self.assertFalse(journal.exists())
                self.assertEqual(store.path.read_bytes(), expected_bytes)
                self.assertEqual((draw.call_count, commit.call_count), (0, 0))
                self.assertEqual(replies, [*mall.snapshot_packets(), expected_receipt,
                                          *service.shop.condition_updates(), service.initial()])
                self.assertNotEqual(mall.snapshot_packets(), [packet for packet in original if opcode(packet) in (0x6f5, 0x3e82)])
                self.assertEqual(store.state, before[1])
                OBSERVATIONS['pending_' + str(activity)] = {'failed_recovery_writes': len(writes),
                    'journal_retained_on_failure': True, 'failure_atomic': True, 'recovery_writes': len(recovered),
                    'current_bag_returned': True, 'original_success_receipt': True, 'no_repeat_consumption': True}


if __name__ == '__main__':
    unittest.main()
