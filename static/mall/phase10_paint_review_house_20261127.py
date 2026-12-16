"""家园时间入锁交叉审查；生产源只读，交易仅系统临时档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import difflib
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory, gettempdir
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import housing_construction as construction
import housing_legacy_protocol as protocol
import native_purchase_store as persistence
from role_appearance_store import store_path
from skill_protocol import response
from static.mall import phase10_house_20261127_test as owner_tests
from static import test_housing_settlement_consistency_20261125 as settlement_tests

OUTPUT = Path(__file__).with_suffix('.json')
TEMP_ROOT = Path(gettempdir()).resolve()
OBSERVATIONS = []


def temporary_transactions_only(event, args):
    paths = []
    if event == 'open':
        path, mode, flags = args
        if ((isinstance(mode, str) and any(c in mode for c in 'wax+'))
                or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event in ('os.rename', 'os.replace'):
        paths = args[:2]
    for path in paths:
        if isinstance(path, (str, bytes, os.PathLike)):
            resolved = Path(os.fsdecode(path)).resolve()
            if not resolved.is_relative_to(TEMP_ROOT) and resolved != OUTPUT:
                raise PermissionError('house review writes are limited to Temp and its own report: ' + str(path))


class SaveGuardDeadlineReview(unittest.TestCase):
    def test_global_save_guard_wait_cannot_charge_or_cancel_elapsed_phase(self):
        for mid, level in ((protocol.HOUSE_SPEED_REQ, 0), (protocol.HOUSE_CANCEL_REQ, 4)):
            with self.subTest(opcode=hex(mid)), TemporaryDirectory(prefix='phase10_paint_review_house_') as temporary:
                now = [1795250000]
                store = persistence.PurchaseStore(store_path(Path(temporary), 123), 123, {},
                    initial_wallets={'bound_points': 1000}, wall_clock=lambda: now[0])
                project = dict(rid=456, house=1003, level=level, started=now[0], speedup=0)
                deadline = construction.due(project)
                draft = deepcopy(store.state)
                draft.legacy_house['active'] = project
                store._commit(draft)
                now[0] = deadline - 1
                before = store.path.read_bytes(), deepcopy(store.state)
                events = []
                mall = SimpleNamespace(store=store, emit=lambda *args, **kwargs: events.append((args, kwargs)),
                    money=lambda: response(0x6CD, b''))
                waiting = Event()

                class ObservedRealGuard:
                    def __enter__(self):
                        waiting.set()
                        persistence.purchase_save_guard.acquire()

                    def __exit__(self, *error):
                        persistence.purchase_save_guard.release()

                with patch.object(protocol, 'purchase_save_guard', ObservedRealGuard()):
                    with ThreadPoolExecutor(max_workers=1) as worker:
                        with persistence.purchase_save_guard:
                            pending = worker.submit(protocol._mutate, mall, mid, None, None, None, rid=456)
                            self.assertTrue(waiting.wait(10), 'request did not reach real global save guard')
                            self.assertFalse(pending.done())
                            now[0] = deadline
                        packets = pending.result(timeout=10)
                result = struct.unpack_from('>i', packets[0], 12)[0]
                self.assertEqual(result, protocol.HOUSE_STATUS_INCORRECT)
                self.assertEqual((store.path.read_bytes(), store.state), before)
                self.assertEqual(events, [])
                self.assertTrue(construction.poll(mall))
                cold = persistence.PurchaseStore(store.path, 123, {}, wall_clock=lambda: now[0])
                self.assertEqual(cold.state.legacy_house, store.state.legacy_house)
                if level == 4:
                    self.assertIsNone(cold.state.legacy_house['active'])
                    self.assertEqual(len(cold.state.legacy_house['mail']), 1)
                else:
                    self.assertEqual(cold.state.legacy_house['active']['level'], 1)
                self.assertEqual(construction.poll(mall), [])
                OBSERVATIONS.append(dict(opcode=hex(mid), level=level, lock='real purchase_save_guard',
                    result=result, no_debit_or_cancel_while_elapsed=True, next_poll_settled_once=True,
                    cold_reload_matches=True, clock='controlled due-1 -> due', system_temp_only=True))


if __name__ == '__main__':
    sys.addaudithook(temporary_transactions_only)
    paths = ['housing_legacy_protocol.py', 'housing_construction.py', 'housing_deed_placement.py',
        'native_purchase_store.py', 'native_items.py', 'vitality_state.py',
        'static/mall/phase10_house_20261127_report.json', 'static/mall/phase10_house_20261127_test.py',
        'static/test_housing_settlement_consistency_20261125.py']
    before = {path: sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}
    owner = json.loads((ROOT / paths[6]).read_bytes())
    original = ROOT / 'static/mall/phase10_house_20261127_housing_legacy_protocol.py.before'
    current = ROOT / paths[0]
    actual_diff = ''.join(difflib.unified_diff(original.read_text(encoding='utf-8').splitlines(True),
        current.read_text(encoding='utf-8').splitlines(True),
        fromfile='housing_legacy_protocol.py.before', tofile='housing_legacy_protocol.py'))
    assert before[paths[0]] == owner['production_after_sha256']
    assert actual_diff == owner['production_diff']
    suite = unittest.TestSuite([
        SaveGuardDeadlineReview('test_global_save_guard_wait_cannot_charge_or_cancel_elapsed_phase'),
        owner_tests.HouseDeadlineTests('test_waiting_for_save_lock_cannot_charge_or_cancel_an_elapsed_phase'),
        owner_tests.HouseMaterialBoundaryTests('test_speedup_and_cancel_still_work_before_deadline'),
        owner_tests.HouseMaterialBoundaryTests('test_optional_wire_quality_and_tags_cannot_authorize_material_consumption'),
        settlement_tests.HousingSettlementConsistencyTests('test_due_phase_and_completion_keep_same_tick_land_ownership_changes'),
    ])
    start = datetime.now(timezone.utc)
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    end = datetime.now(timezone.utc)
    after = {path: sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}
    report = dict(schema='phase10-paint-review-house-20261127-v1', started_at=start.isoformat(),
        finished_at=end.isoformat(), duration_seconds=(end-start).total_seconds(),
        tests=outcome.testsRun, passed=outcome.wasSuccessful(),
        failures=[dict(test=str(test), traceback=trace) for test, trace in outcome.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in outcome.errors],
        new_independent_test_methods=1, reused_test_methods=4,
        substantive_findings=[], global_save_guard_observations=OBSERVATIONS,
        production_diff_matches_owner=True, source_hashes_before=before, source_hashes_after=after,
        changed_inputs=[path for path in paths if before[path] != after[path]],
        review_conclusions=[
            'Time is sampled after both transaction_lock and purchase_save_guard are acquired.',
            'The due<=now guard precedes speedup debit and cancellation; poll remains the settlement producer.',
            'Before-deadline cancellation does not refund or consume materials/vitality; speedup debits its existing price.',
            'Settlement, deed mail, land settlement, RNG and achievements are outside the one-line production diff.',
            'use_fs still rejects before material/vitality debit and new project allocation; earlier ordinary poll may settle an already due phase as before.',
        ], constraints=dict(production_sources_edited=False, formal_roles_opened_or_written=False,
            bounded_tests_only=True, game_started_or_attached=False, extra_process_parallelism=False,
            maximum_worker_threads=1, historical_282_claimed_current=False),
        hash_scope='listed inputs during this bounded review only; no whole-workspace or historic-role identity claim',
        actual_command='E:/Python315/python.exe -B -X utf8 static/mall/phase10_paint_review_house_20261127.py')
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(report=str(OUTPUT), tests=report['tests'], passed=report['passed'],
        seconds=report['duration_seconds'], substantive_findings=[], changed_inputs=report['changed_inputs']),
        ensure_ascii=False), flush=True)
    sys.exit(not outcome.wasSuccessful())
