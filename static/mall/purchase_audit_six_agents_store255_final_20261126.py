"""仅执行一次现有全商城购买审计，记录Store255及七个正式档身份。"""
import ast
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import difflib
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
REPORT = Path(__file__).with_suffix('.json')
LOG = Path(__file__).with_suffix('.log')
PREVIOUS = ROOT / 'static/mall/purchase_audit_six_agents_store254_final_20261126.json'
BASELINE = ROOT / 'backups/mall_six_agents_20261125/baseline_formal_save_hashes.json'
EXTRA = ('yulingong_state.py', 'travel_state.py')
REQUESTED_STORE_HASH = '8b127d5376e68220d96e85c08eccc7d0762caeff1809fac504b1ea7327ac07a4'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(names):
    return {str(Path(name)): digest(ROOT / name) for name in names}


def main():
    if REPORT.exists() or LOG.exists():
        raise FileExistsError('本封装只允许运行一次；不覆盖已有255报告或日志。')
    sys.path.insert(0, str(ROOT))
    audit_path = ROOT / 'audit_mall_all.py'
    tree = ast.parse(audit_path.read_text(encoding='utf8'))
    sources = next(ast.literal_eval(node.value) for node in tree.body
                   if isinstance(node, ast.Assign) and any(
                       isinstance(target, ast.Name) and target.id == 'PURCHASE_SOURCES'
                       for target in node.targets))
    baseline_raw = BASELINE.read_bytes()
    baseline = json.loads(baseline_raw)
    previous_raw = PREVIOUS.read_bytes()
    previous = json.loads(previous_raw)
    before = snapshot(sources)
    extra_before = snapshot(EXTRA)
    saves_before = snapshot(baseline)
    temp_root = Path(tempfile.gettempdir()).resolve()
    outputs = {REPORT.resolve(), LOG.resolve()}
    write_targets = set()

    def temp_write_audit(event, args):
        paths = []
        if event == 'open':
            path, mode, flags = args
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (
                    os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                paths = [path]
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
            paths = args[:1]
        elif event in ('os.rename', 'os.replace'):
            paths = args[:2]
        for path in paths:
            if isinstance(path, (str, bytes, os.PathLike)):
                resolved = Path(os.fsdecode(path)).resolve()
                if resolved not in outputs and not resolved.is_relative_to(temp_root):
                    raise PermissionError('Store255审计禁止写入系统临时目录外：' + str(resolved))
                write_targets.add(str(resolved))

    started = datetime.now().astimezone().isoformat()
    clock = time.perf_counter()
    error = None
    audit_calls = 0
    exit_code = 0
    module_identity = {}
    with LOG.open('x', encoding='utf8', buffering=1) as log:
        sys.addaudithook(temp_write_audit)
        with redirect_stdout(log), redirect_stderr(log):
            print(json.dumps(dict(event='before', started=started, source_hashes=before,
                                  extra_source_hashes=extra_before, formal_saves=saves_before),
                             ensure_ascii=False), flush=True)
            try:
                assert len(sources) == 43, '购买依赖数量不是43'
                assert len(baseline) == 7, '正式档基线数量不是7'
                assert saves_before == baseline, '正式档已偏离父流程基线'
                audit = importlib.import_module('audit_mall_all')
                store = importlib.import_module('native_purchase_store')
                module_identity = {
                    name: dict(path=str(Path(sys.modules[name].__file__).resolve()),
                               versions={key: value for key, value in vars(sys.modules[name]).items()
                                         if key.endswith('SAVE_VERSION') and isinstance(value, int)})
                    for name in ('native_purchase_store', 'yulingong_state', 'travel_state')}
                assert store.VERSION == 255, ('实际Store版本', store.VERSION)
                assert tuple(audit.PURCHASE_SOURCES) == tuple(sources)
                audit.PURCHASE_DEST = REPORT
                sys.argv = [str(audit_path), '--purchase-only']
                audit_calls += 1
                audit.main()
            except (Exception, SystemExit) as caught:
                error = dict(type=type(caught).__name__, message=str(caught),
                             traceback=traceback.format_exc())
                exit_code = 1
                traceback.print_exc()
            after = snapshot(sources)
            extra_after = snapshot(EXTRA)
            saves_after = snapshot(baseline)
            changed = [name for name in before if before[name] != after[name]]
            extra_changed = [name for name in extra_before if extra_before[name] != extra_after[name]]
            saves_changed = [name for name in saves_before if saves_before[name] != saves_after[name]]
            previous_stable = digest(PREVIOUS) == hashlib.sha256(previous_raw).hexdigest()
            baseline_stable = digest(BASELINE) == hashlib.sha256(baseline_raw).hexdigest()
            native = json.loads(REPORT.read_bytes()) if REPORT.exists() else dict(
                schema='tianya-mall-purchase-audit-failed-v1')
            native_sources_match = native.get('source_hashes') == before
            stable = (not changed and not extra_changed and not saves_changed
                      and saves_after == baseline and baseline_stable and previous_stable)
            if (not stable or not native_sources_match or native.get('products') != 7486
                    or native.get('failures') or audit_calls != 1):
                exit_code = 1
            old_sources = previous['source_hashes']
            source_delta = {name: dict(store254=old_sources.get(name), store255=after[name])
                            for name in after if old_sources.get(name) != after[name]}
            old_rows = {row['id']: row for row in previous['product_details']}
            new_rows = {row['id']: row for row in native.get('product_details', [])}
            changed_products = [product for product in sorted(old_rows.keys() | new_rows.keys())
                                if old_rows.get(product) != new_rows.get(product)]
            store_backup = ROOT / 'backups/yulingong_forge_progress_20261126/native_purchase_store.py'
            store_diff = ''.join(difflib.unified_diff(
                store_backup.read_text(encoding='utf8').splitlines(True),
                (ROOT / 'native_purchase_store.py').read_text(encoding='utf8').splitlines(True),
                fromfile='store254_backup', tofile='current_store255', n=2))
            verification = dict(
                result='PASS' if exit_code == 0 else 'FAIL', exit_code=exit_code,
                started=started, finished=datetime.now().astimezone().isoformat(),
                seconds=round(time.perf_counter() - clock, 3), audit_main_calls=audit_calls,
                command='E:/Python315/python.exe -B ' + str(Path(__file__).resolve()),
                native_command='audit_mall_all.py --purchase-only',
                destination_override=str(REPORT), wrapper_sha256=digest(Path(__file__)),
                log_path=str(LOG), exception=error,
                requested_store_hash=REQUESTED_STORE_HASH,
                initial_store_matches_requested=before['native_purchase_store.py'] == REQUESTED_STORE_HASH,
                source_count=len(sources), source_hashes_before=before, source_hashes_after=after,
                sources_changed_during_run=changed, sources_stable=not changed,
                native_report_source_hashes_match_wrapper_before=native_sources_match,
                extra_source_hashes_before=extra_before, extra_source_hashes_after=extra_after,
                extra_sources_changed_during_run=extra_changed, module_identity=module_identity,
                formal_save_baseline_path=str(BASELINE),
                formal_save_baseline_sha256=hashlib.sha256(baseline_raw).hexdigest(),
                formal_save_baseline_hashes=baseline, formal_save_count=len(baseline),
                formal_save_hashes_before=saves_before, formal_save_hashes_after=saves_after,
                formal_saves_changed_during_run=saves_changed, formal_saves_match_baseline=saves_after == baseline,
                baseline_manifest_unchanged=baseline_stable,
                all_inventory_writes_system_temp=True,
                write_audit_allowed_non_temp_outputs=sorted(map(str, outputs)),
                observed_write_targets=sorted(write_targets),
                comparison_store254=dict(
                    path=str(PREVIOUS), sha256=hashlib.sha256(previous_raw).hexdigest(),
                    previous_report_unchanged=previous_stable,
                    store_version_before=previous['store_version'], store_version_after=native.get('store_version'),
                    source_hash_changes=source_delta,
                    products_before=previous['products'], products_after=native.get('products'),
                    product_counts_before=previous['product_counts'], product_counts_after=native.get('product_counts'),
                    transactions_before=previous['purchase_transactions'], transactions_after=native.get('purchase_transactions'),
                    changed_product_ids=changed_products, product_details_identical=old_rows == new_rows,
                    store254_backup_sha256=digest(store_backup), native_purchase_store_diff=store_diff))
            native['store255_final_verification'] = verification
            REPORT.write_text(json.dumps(native, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
            print(json.dumps(dict(event='finished', result=verification['result'],
                                  seconds=verification['seconds'], products=native.get('products'),
                                  transactions=native.get('purchase_transactions'),
                                  sources_changed=changed, extra_changed=extra_changed, formal_saves_changed=saves_changed,
                                  changed_products=changed_products, report_sha256=digest(REPORT)),
                             ensure_ascii=False), flush=True)
    print(json.dumps(dict(report=str(REPORT), report_sha256=digest(REPORT),
                          log=str(LOG), log_sha256=digest(LOG), exit_code=exit_code), ensure_ascii=False))
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
