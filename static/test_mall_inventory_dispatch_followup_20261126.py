"""A purchased gift's real Windows write failure at the Coordinator boundary."""
from copy import deepcopy
from pathlib import Path
import ctypes
import hashlib
import json
import os
import struct
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OBSERVATIONS = {}
SOURCE, PRODUCT, REWARD, CALLBACK = 2490384, 3513, 1082001, 926
INPUTS = (
    'career_session.py', 'native_items.py', 'native_gameplay.py',
    'native_item_effects.py', 'native_mall.py', 'native_purchase_store.py',
    'native_inventory_store.py', 'native_gifts.py', 'native_mall_catalog.py',
    'gift_catalog.py', 'gift_simple_rules.py',
    'static/gifts/fixed_gift_catalog.json', 'static/mall/catalog.json',
    'static/test_career_session_integration.py', 'static/test_native_gifts.py',
    'static/test_native_mall.py',
    'static/test_mall_inventory_dispatch_followup_20261126.py',
)


class InventoryDispatchOwnerTests(unittest.TestCase):
    def test_same_token_paid_fallback_encoding_oserror_propagates(self):
        from static import test_mall_gift_atomicity_followup_20261126 as fixture

        case = fixture.GiftAtomicityFollowupTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.doCleanups)
        deliver = case.store._deliver
        snapshot = case.mall.snapshot_packets
        entered = paid = False

        def interleave(proposed, offer, quantity, **kw):
            nonlocal entered, paid
            result = deliver(proposed, offer, quantity, **kw)
            if not entered:
                entered = True
                case.assert_result(case.send(), 0)
                paid = True
            return result

        def encode():
            if paid:
                raise OSError('injected already-paid fallback encoding failure')
            return snapshot()

        returned = caught = None
        commit = case.store._commit
        with patch.object(case.store, '_deliver', side_effect=interleave), \
                patch.object(case.store, '_commit', wraps=commit) as commits, \
                patch.object(case.mall, 'snapshot_packets', side_effect=encode):
            try:
                returned = case.send()
            except OSError as error:
                caught = error
        self.assertEqual(commits.call_count, 1)
        case.assert_complete()
        committed = case.live(), case.files()
        rejection = [fields for kind, fields in case.events if kind == 'gift_use_rejected']
        with patch.object(case.store, '_commit', side_effect=AssertionError('paid retry cannot commit')), \
                patch.object(case.store, '_deliver', side_effect=AssertionError('paid retry cannot deliver')):
            case.assert_result(case.send(), 0)
        self.assertEqual((case.live(), case.files()), committed)
        case.open()
        case.assert_result(case.handler.replay_request(case.raw), 0)
        case.assert_complete()
        self.assertEqual(case.files(), committed[1])
        OBSERVATIONS[self._testMethodName] = dict(
            deterministic_same_raw_interleaving=True, real_commit_count=commits.call_count,
            fault='OSError at already-paid fallback snapshot; injected, not natural OS failure',
            propagated=None if caught is None else str(caught),
            returned_opcodes=None if returned is None else [hex(fixture.op(p)) for p in returned],
            rejection_events=rejection, complete_bundle_and_one_receipt_durable=True,
            exact_retry_no_commit_or_delivery=True, cold_replay_unchanged=True)
        self.assertIsInstance(caught, OSError)
        self.assertIn('already-paid fallback encoding', str(caught))
        self.assertIsNone(returned)
        self.assertEqual(rejection, [])

    def test_purchased_gift_replace_denial_returns_failure_ack_from_real_coordinator(self):
        from static import test_career_session_integration as fixture
        from static.test_native_gifts import request as use_request
        from static.test_native_mall import request as purchase_request

        self.assertEqual(os.name, 'nt')
        started = time.perf_counter()
        case = fixture.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        session = case.session
        self.addCleanup(session.close)
        role = session.roles.roles[0]
        case.select(session, role)
        mall, store = session.active[2], session.active[2].store
        product = mall.catalog.products[PRODUCT]
        self.assertEqual(product['items'], [dict(template_id=SOURCE, count=1)])
        self.assertEqual(product['off_sell'], 0)
        before_buy = deepcopy(store.state.wallets)
        purchased = session.handle_request(0x3a6b, purchase_request(
            [(PRODUCT, 1, product['effective_base_price'], product['currency_id'])],
            tick=925, actor=role['actor_id']))
        buy_ack, = [p for p in purchased if fixture.op(p) == 0x3a6c]
        self.assertEqual(int.from_bytes(buy_ack[12:16], 'big', signed=True), 0,
                         [event for event in case.events if event[0] == ('mall_purchase',)])
        self.assertEqual(product['effective_base_price'], 100)
        currency = {0:'points', 1:'bound_points', 2:'score'}[product['currency_id']]
        self.assertEqual(before_buy[currency]-store.state.wallets[currency], 100)
        source, = [i for i in store.state.items if i.template_id == SOURCE]
        self.assertEqual(source.count, 1)
        raw = use_request(tick=926, slot=source.position, actor=role['actor_id'], batch=1)
        raw = raw[:-4]+struct.pack('>i', CALLBACK)

        invalid = use_request(tick=927, slot=source.position, actor=role['actor_id'], batch=2)
        invalid = invalid[:-4]+struct.pack('>i', CALLBACK)
        rejected = session.handle_request(0x3e80, invalid)
        failure, = [p for p in rejected if fixture.op(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', failure, 12), (3, -120008, SOURCE, CALLBACK))
        baseline = (deepcopy(store.state), deepcopy(session.active[1].bag.items),
                    store.persisted_sha256, store.path.read_bytes())
        event_start = len(case.events)

        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                      ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle.restype = ctypes.c_int
        handle = kernel.CreateFileW(str(store.path), 0x80000000, 0x1 | 0x2, None, 3, 0x80, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            returned = session.handle_request(0x3e80, raw)
        finally:
            self.assertTrue(kernel.CloseHandle(handle))
        self.assertEqual([fixture.op(p) for p in returned], [0x3e81])
        self.assertEqual(struct.unpack_from('>BiIi', returned[0], 12), (3, -120008, SOURCE, CALLBACK))
        rejection, = [fields for args, fields in case.events[event_start:]
                      if args[0] == 'gift_use_rejected']
        self.assertIn('[WinError 5]', rejection['reason'])
        self.assertEqual((rejection['actor'], rejection['template_id']), (role['actor_id'], SOURCE))
        self.assertEqual((deepcopy(store.state), deepcopy(session.active[1].bag.items),
                          store.persisted_sha256, store.path.read_bytes()), baseline)
        names = [args[0] for args, fields in case.events[event_start:]]
        self.assertNotIn('gift_opened', names)
        self.assertNotIn('inventory_request', names)

        session.close()
        cold = case.fresh()
        self.addCleanup(cold.close)
        case.login(cold)
        case.select(cold, role)
        cold_store = cold.active[2].store
        self.assertEqual(sum(i.count for i in cold_store.state.items if i.template_id == SOURCE), 1)
        before_reward = sum(i.count for i in cold_store.state.items if i.template_id == REWARD)
        opened = cold.handle_request(0x3e80, raw)
        ack, = [p for p in opened if fixture.op(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', ack, 12), (3, 0, SOURCE, CALLBACK))
        successful = deepcopy(cold_store.state)
        saved = cold_store.path.read_bytes()
        repeated = cold.handle_request(0x3e80, raw)
        ack2, = [p for p in repeated if fixture.op(p) == 0x3e81]
        self.assertEqual(ack2, ack)
        self.assertEqual(cold_store.state, successful)
        self.assertEqual(cold_store.path.read_bytes(), saved)
        self.assertFalse(any(i.template_id == SOURCE for i in cold_store.state.items))
        self.assertEqual(sum(i.count for i in cold_store.state.items if i.template_id == REWARD)-before_reward, 100)
        OBSERVATIONS[self._testMethodName] = dict(
            coordinator_type=type(session).__qualname__, product_id=PRODUCT, source_id=SOURCE,
            purchase_native_error=0, charged_currency=currency, charged_amount=100,
            invalid_quantity_ack=failure.hex(), failed_use_request=raw.hex(),
            actual_os_replace_error_reason=rejection['reason'],
            coordinator_returned_packets=[p.hex() for p in returned],
            failed_use_state_disk_and_live_bag_unchanged=True,
            generic_inventory_handler_reached=False, cold_relogin_source_retained=True,
            cold_use_and_exact_replay_success=True,
            reward_id=REWARD, reward_delta=100,
            socket_behavior_tested=False, elapsed_seconds=round(time.perf_counter()-started, 3))


if __name__ == '__main__':
    from static.test_mall_gift_receipt_freshness_20261126 import temp_writes_only
    sys.addaudithook(temp_writes_only)
    before = {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in INPUTS}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(InventoryDispatchOwnerTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in INPUTS}
    print('FOLLOWUP_JSON='+json.dumps(dict(
        tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        observations=OBSERVATIONS, source_sha256_before=before, source_sha256_after=after,
        inputs_stable=before == after), ensure_ascii=False), flush=True)
    raise SystemExit(not result.wasSuccessful())
