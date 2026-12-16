"""冻结源上的35项会话验证及6项child交互复核，只写本批证据。"""
from datetime import datetime
import hashlib
import importlib
import json
from pathlib import Path
import sys
import time
import traceback
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
MANIFEST = 'static/mall/purchase_repair_five_agents_20261126.phase5.json'
MANIFEST_SHA = 'a295216909b86434873fceffa5b93de5dd696643d4a74006b3e69d25e2c45a79'
FASHION_SHA = '4afadbe13cef7ddc0bc3dfb3c91762459de386f1c7a3db527d385a6806c82076'
PREFIX = Path(__file__).with_suffix('')
GROUPS = (
    ('gender_session_rules', 'static.mall.test_gender_session_rules_20261127',
     'GenderSessionRulesTests', 20),
    ('supported_session', 'static.mall.test_mall_gender_change_supported_session_20261127',
     'GenderChangeSupportedSessionTests', 13),
    ('deferred_scheduler', 'static.mall.test_mall_gender_change_deferred_scheduler_20261127',
     'GenderChangeDeferredSchedulerTests', 2),
    ('child_gender_interaction', 'static.mall.career_shared_delta_review_phase7_20261127',
     'ChildGenderDeltaTests', 6),
)
EXTRA = (
    'child_combined_combat.py', 'native_children.py', 'fashion_child_delivery.py',
    'static/mall/career_shared_delta_review_phase7_20261127.py',
    'backups/official_five_20261126/child_combined/round2/career_session.py',
    'static/test_native_gifts.py', 'build_create_role_probe.py', 'build_scene_probe.py',
    'cooldown_protocol.py', 'family_protocol.py', 'native_role_protocol.py',
    'role_appearance_store.py', 'fashion_youyu_peers.py',
)
PROTECTED = (
    MANIFEST, 'static/mall/purchase_repair_five_agents_20261126.json',
    '../mall_purchase_repair_five_agents_20261126/verification_phase5.log',
    'static/mall/career_shared_delta_review_phase7_20261127.json',
    'static/mall/career_shared_delta_review_phase7_20261127.log',
    'static/mall/career_shared_delta_review_phase7_20261127.postcheck.json',
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(names):
    values = {}
    for name in names:
        path = ROOT / name
        value = digest(path)
        stat = path.stat()
        values[name] = {
            'sha256': value, 'length': stat.st_size,
            'mtime': datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(),
        }
    return values


def differences(left, right):
    return [name for name in left if left[name]['sha256'] != right[name]['sha256']]


def main():
    report_path, log_path = PREFIX.with_suffix('.json'), PREFIX.with_suffix('.log')
    if report_path.exists() or log_path.exists():
        raise FileExistsError('本批证据已存在，禁止覆盖或自动重跑')
    manifest_path = ROOT / MANIFEST
    if digest(manifest_path) != MANIFEST_SHA:
        raise ValueError('第五阶段77文件清单身份不符')
    historical = json.loads(manifest_path.read_text(encoding='utf-8'))['source_hashes']
    if len(historical) != 77:
        raise ValueError('第五阶段清单必须恰为77项')
    names = list(dict.fromkeys((*historical, *EXTRA, str(Path(__file__).relative_to(ROOT)).replace('\\', '/'))))
    protected_before = snapshot(PROTECTED)
    started = time.perf_counter()
    report = {
        'schema': 'career-shared-delta-gender-review-phase8-v1',
        'started_at': datetime.now().astimezone().isoformat(),
        'manifest': {'path': MANIFEST, 'sha256': MANIFEST_SHA, 'entries': 77},
        'expected_fashion_sha256': FASHION_SHA,
        'required_child_sources': list(EXTRA[:3]),
        'monitored_source_count': len(names),
        'groups': [], 'status': 'RUNNING',
        'old_235_rerun': False, 'production_source_edits': [],
        'phase7_main_called': False, 'automatic_reruns': 0,
        'write_set': [str(Path(__file__)), str(log_path), str(report_path)],
        'scope': '仅三组35项照性资格/会话/延迟调度和原6项组件交互；不验收next6共享CD整体，不扩大照性门派或实体范围。',
        'fixture_boundary': '会话套件使用真实临时Store、登录/选角/路由，原生状态为TerrainBridge接受的明确外部边界夹具，非实机采样；6项保留原调度组件夹具，非完整socket消费测试。',
    }
    with log_path.open('x', encoding='utf-8', buffering=1) as log:
        def announce(message):
            print(message, flush=True)
            print(message, file=log, flush=True)

        try:
            report['stability_probe'] = snapshot(names)
            time.sleep(2)
            before = report['source_before'] = snapshot(names)
            report['preflight_drift'] = differences(report['stability_probe'], before)
            report['historical_phase5_differences'] = [
                {'path': name, 'phase5_sha256': old, 'current_sha256': before[name]['sha256']}
                for name, old in historical.items() if old != before[name]['sha256']
            ]
            if report['preflight_drift']:
                report['status'] = 'NOT_RUN_SOURCE_UNSTABLE'
                announce('PREFLIGHT_SOURCE_DRIFT ' + repr(report['preflight_drift']))
            elif before['native_fashion_summons.py']['sha256'] != FASHION_SHA:
                report['status'] = 'NOT_RUN_FASHION_IDENTITY_CHANGED'
                announce('PREFLIGHT_FASHION_IDENTITY_CHANGED')
            else:
                announce('PREFLIGHT_STABLE files=' + str(len(names)) + ' fashion=' + FASHION_SHA)
                for label, module_name, class_name, expected in GROUPS:
                    boundary = snapshot(names)
                    drift = differences(before, boundary)
                    if drift:
                        report['stopped_before_group'] = label
                        report['group_boundary_drift'] = drift
                        announce('STOP_SOURCE_DRIFT ' + repr(drift))
                        break
                    announce('GROUP_START ' + label + ' expected=' + str(expected))
                    group_started = time.perf_counter()
                    module = importlib.import_module(module_name)
                    suite = unittest.defaultTestLoader.loadTestsFromTestCase(getattr(module, class_name))
                    count = suite.countTestCases()
                    if count != expected:
                        raise ValueError((label, '测试数量变化', count, expected))
                    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
                    outcome = {
                        'name': label, 'module': module_name, 'class': class_name,
                        'expected': expected, 'tests': result.testsRun,
                        'failures': len(result.failures), 'errors': len(result.errors),
                        'skipped': len(result.skipped),
                        'expected_failures': len(result.expectedFailures),
                        'unexpected_successes': len(result.unexpectedSuccesses),
                        'seconds': round(time.perf_counter() - group_started, 6),
                        'successful': result.wasSuccessful(),
                    }
                    report['groups'].append(outcome)
                    announce('GROUP_RESULT ' + json.dumps(outcome, ensure_ascii=False))
        except Exception:
            report['runner_exception'] = traceback.format_exc()
            announce(report['runner_exception'])
        finally:
            report['source_after'] = snapshot(names)
            report['source_drift_during_run'] = differences(
                report.get('source_before', report['stability_probe']), report['source_after'])
            report['protected_before'] = protected_before
            report['protected_after'] = snapshot(PROTECTED)
            report['protected_evidence_drift'] = differences(protected_before, report['protected_after'])
            report['tests_run'] = sum(group['tests'] for group in report['groups'])
            report['failures'] = sum(group['failures'] for group in report['groups'])
            report['errors'] = sum(group['errors'] for group in report['groups'])
            report['skipped'] = sum(group['skipped'] for group in report['groups'])
            report['finished_at'] = datetime.now().astimezone().isoformat()
            report['seconds'] = round(time.perf_counter() - started, 6)
            if report['status'] == 'RUNNING':
                if report.get('runner_exception'):
                    report['status'] = 'RUNNER_ERROR'
                elif report['source_drift_during_run'] or report.get('group_boundary_drift'):
                    report['status'] = 'MEASURED_RESULTS_PRESERVED_SOURCE_DRIFT'
                elif report['protected_evidence_drift']:
                    report['status'] = 'MEASURED_RESULTS_PRESERVED_OLD_EVIDENCE_DRIFT'
                elif report['tests_run'] == 41 and all(group['successful'] and not group['skipped'] for group in report['groups']):
                    report['status'] = 'PASSED_41_CURRENT_SOURCE_SNAPSHOT_STABLE'
                else:
                    report['status'] = 'TEST_FAILURE_OR_INCOMPLETE'
            report['exit_code'] = 0 if report['status'] == 'PASSED_41_CURRENT_SOURCE_SNAPSHOT_STABLE' else 1
            report['log_sha256'] = digest(log_path)
            with report_path.open('x', encoding='utf-8', newline='\n') as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
    print('FINAL ' + json.dumps({key: report[key] for key in (
        'status', 'tests_run', 'failures', 'errors', 'skipped', 'seconds',
        'source_drift_during_run', 'protected_evidence_drift', 'exit_code')}, ensure_ascii=False), flush=True)
    print('REPORT_SHA256 ' + digest(report_path), flush=True)
    return report['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
