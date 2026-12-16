"""当前宠物用品事务窄测；复用真实Store，测试写入仅系统Temp。"""
from datetime import datetime
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'static/mall'
PREFIX = 'pet_transaction_current_20261126'
REPORT, LOG, MANIFEST = [OUT / (PREFIX + suffix) for suffix in ('.json', '.log', '.sha256')]
BACKUP = 'backups/mall_six_agents_20261125/identity_pet_items_io_reply_20261126/native_identity_pet_items.py'
BASELINE_SHA = '332b7cd7684c94c96572d897384a38fbd674e5cac0e87b7285928523b982b6fb'
EXPECTED_CURRENT = '92a3c0720973f21555c72a6e84dcf04f31417e8e8a68702e0982045ee9f9d8d0'
INPUTS = (
    'native_identity_pet_items.py', 'identity_transaction.py', 'native_identity.py',
    'native_identity_pets.py', 'native_purchase_store.py', 'native_inventory_store.py',
    'pet_lifetime.py', 'vitality_state.py', 'achievement_progress.py',
    'identity_pet_item_protocol.py', 'identity_pet_management_protocol.py',
    'identity_hunting_pet_protocol.py', 'career_session.py', 'role_appearance_store.py',
    'static/test_mall_identity_pet_receipt_freshness_20261126.py',
    'static/test_mall_partner_receipt_freshness_20261126.py',
    'static/identity/test_native_identity_pet_items.py', 'static/identity/test_native_identity_pets.py',
    'static/identity/test_native_identity_contracts.py', 'static/test_career_session_integration.py',
    'static/test_native_gifts.py', 'static/identity/pet_item_native_audit_20261112.json',
    'static/mall/identity_pet_receipt_freshness_20261126.json',
    'static/test_mall_pet_transaction_current_20261126.py', BACKUP,
)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def worker(target):
    sys.path[:0] = [str(ROOT), str(ROOT / 'static')]
    import test_mall_identity_pet_receipt_freshness_20261126 as old
    sys.addaudithook(old.receipt.temp_write_guard)
    selections = (
        (old.PetItemDiskFailureReplies, 'test_both_disk_failures_preserve_item_pet_clock_receipt_then_retry'),
        (old.PetItemDiskFailureReplies, 'test_life_extension_keeps_the_reached_old_age_achievement'),
        (old.FoodReceiptFreshness, 'test_external_pending_replay_must_recover_and_reject_old_pet_and_bag'),
        (old.LifeReceiptFreshness, 'test_reloaded_store_same_receipt_namespace_uses_current_pet_and_bag'),
        (old.LifeReceiptFreshness, 'test_registered_live_pending_recovers_and_allows_current_receipt'),
        (old.CareerPetItemIOReplies, 'test_new_request_write_failure_returns_native_ack_and_retry_once'),
        (old.CareerPetItemIOReplies, 'test_paid_replay_read_failure_returns_native_ack_without_snapshots'),
    )
    cases = []
    class Result(unittest.TextTestResult):
        def startTest(self, test):
            self.started = time.monotonic()
            super().startTest(test)
        def stopTest(self, test):
            failed = any(t is test or getattr(t, 'test_case', None) is test
                         for t, trace in self.failures + self.errors)
            cases.append(dict(test=test.id(), result='FAIL_OR_ERROR' if failed else 'PASS',
                              elapsed_seconds=round(time.monotonic() - self.started, 3)))
            super().stopTest(test)
    try:
        suite = unittest.TestSuite(cls(name) for cls, name in selections)
        result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(suite)
    finally:
        from emulate_empty_actor import m
        m.DUMP.close()
    facts = dict(tests_run=result.testsRun, success=result.wasSuccessful(), cases=cases,
                 failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
                 errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
                 evidence=old.EVIDENCE, store_version=old.saves.VERSION,
                 system_temp_only_enforced=True, fixture_mapping_closed=m.DUMP.closed,
                 write_destinations=sorted(old.receipt.WRITES), real_store_class=old.PurchaseStore.__module__ + '.' + old.PurchaseStore.__name__,
                 store_guards_bypassed=False, production_overlay=False)
    target.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


def main():
    assert sys.dont_write_bytecode, '必须-B运行'
    if len(sys.argv) == 3 and sys.argv[1] == '--worker':
        target = Path(sys.argv[2]).resolve()
        assert target.is_relative_to(Path(tempfile.gettempdir()).resolve())
        return worker(target)
    for output in (REPORT, LOG, MANIFEST):
        if output.exists():
            raise FileExistsError(f'保留已有运行产物：{output}')
    started = datetime.now().astimezone().isoformat()
    before = {name: sha(ROOT / name) for name in INPUTS}
    raw = (ROOT / BACKUP).read_bytes()
    head, tail = raw.rsplit(b'except ValueError as error:', 1)
    baseline = head + b'except (ValueError,OSError) as error:' + tail
    assert hashlib.sha256(baseline).hexdigest() == BASELINE_SHA
    current = (ROOT / 'native_identity_pet_items.py').read_bytes()
    diff = ''.join(difflib.unified_diff(baseline.decode('utf-8-sig').splitlines(True),
                                        current.decode('utf-8-sig').splitlines(True),
                                        fromfile='verified_332b', tofile='current_source'))
    run_dir = Path(tempfile.mkdtemp(prefix='mall_pet_transaction_current_'))
    target = run_dir / 'worker_results.json'
    args = [sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve()), '--worker', str(target)]
    process = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    after = {name: sha(ROOT / name) for name in INPUTS}
    changed = [name for name in INPUTS if before[name] != after[name]]
    facts = json.loads(target.read_bytes()) if target.exists() else None
    success = process.returncode == 0 and facts is not None and facts['success'] and not changed
    log = '\n'.join([f'started_at={started}', f'cwd={ROOT}', 'command=' + subprocess.list2cmdline(args),
                      'STDOUT:', process.stdout, 'STDERR:', process.stderr,
                      f'worker_exit_code={process.returncode}', f'changed_inputs={changed}'])
    LOG.write_text(log + '\n', encoding='utf-8', newline='\n')
    report = dict(
        schema='pet-transaction-current-20261126-v1', started_at=started,
        completed_at=datetime.now().astimezone().isoformat(),
        scope='仅宠物口粮/续命丹当前提交、精确已付重放、pending恢复、读写OSError；复用7个关键方法，未扫描27模块或全库。',
        status='no_new_defect_reproduced_in_tested_boundaries' if success else 'needs_result_diagnosis',
        confirmed_new_defects=[], production_source_changed=False,
        source_drift=dict(old_sha256=BASELINE_SHA, current_sha256=before['native_identity_pet_items.py'],
                          matches_requested_92a3=before['native_identity_pet_items.py'] == EXPECTED_CURRENT,
                          old_identity_method='只读36e备份，在内存中仅将末尾use的except ValueError替换为旧IO补丁，SHA精确复原332b；未改运行源码。',
                          diff=diff,
                          meaning='新增消费前pet_life_stages采样并传入事务计划；已有重放assert_current_save及ValueError/OSError失败应答保留。'),
        input_identities={name: dict(before_sha256=before[name], after_sha256=after[name]) for name in INPUTS},
        inputs_stable=not changed, changed_inputs=changed, worker_command=args,
        worker_exit_code=process.returncode, verification=facts,
        worker_artifact=dict(path=str(target), sha256=sha(target) if target.exists() else None),
        log_sha256=sha(LOG),
        interpretation=dict(
            contract='既有测试的消费/重试/回执/原子性断言不变；故障注入只在磁盘IO边界，使用当前真实PurchaseStore及其真实校验。',
            covered=['两物品新请求写失败：唯一48DC/-120008且无状态/磁盘改变，恢复后只扣一次，同请求重放不二次扣物。',
                     '续命前已达年龄阶段成就经失败、成功、精确重放和冷重载保持。',
                     '口粮已付请求遇独立进程真实family pending，恢复后拒绝旧会话宠物/背包快照。',
                     '续命已付回执经外部提交和重建Store，返回当前快照、不二次扣物。',
                     '同进程已注册Store的合法pending恢复可继续回执，不一概拒绝查询/重读。',
                     '完整CareerSession两物品新写盘失败与已付重放读盘失败均回唯一原生失败ACK，恢复后重试/重放无重复扣物。'],
            limits=['没有验证未覆盖的任意IO故障点、并发交错或实景客户端；未重跑原生协议CPU解码、全部历史14+5/8+2套件或全商城审计。',
                    '7方法/子场景与历史计数不相加，不把当前通过等同全部27模块验证。'],
            original_play_algorithm_changed_or_inferred=False),
        actual_write_set=[str(p.resolve()) for p in (Path(__file__), REPORT, LOG, MANIFEST)],
        formal_saves_opened=False, shared_service_restarted=False)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    MANIFEST.write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (REPORT, LOG, Path(__file__))), encoding='utf-8', newline='\n')
    print(json.dumps(dict(exit_code=0 if success else 1, worker_exit_code=process.returncode,
                         tests_run=facts['tests_run'] if facts else 0, success=success,
                         sources_stable=not changed, report=str(REPORT), report_sha256=sha(REPORT),
                         log_sha256=sha(LOG), script_sha256=sha(Path(__file__))), ensure_ascii=False, indent=2))
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
