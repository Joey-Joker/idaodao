"""复核三个未开放消费链；只允许测试写临时目录和本脚本的证据文件。"""
import ast
from compression import zstd
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT.parents[1]
REPORT = Path(__file__).with_name('career_mall_transaction_chain_results.json')
TEMP = Path(tempfile.gettempdir()).resolve()
TESTS = [
    'static.test_career_session_integration.CareerSessionTests.test_gender_change_unavailable_preserves_the_role_and_paid_orders',
    'static.test_career_session_integration.CareerSessionTests.test_yanwu_checkout_and_panel_preserve_timed_pills_and_unopened_box',
    'static.test_career_session_integration.CareerSessionTests.test_transfer_precheck_reports_unfinished_story_without_mutation',
    'static.test_career_session_integration.CareerSessionTests.test_native_transfer_confirmation_checks_signed_in_owner_in_scene_and_lobby',
    'static.test_career_session_integration.CareerSessionTests.test_transfer_role_list_recovers_interrupted_role_write_and_preserves_pill_count',
    'static.mall.test_career_transfer_foundation.CareerTransferFoundation.test_return_pill_delivery_start_and_expiry_without_opening_shop_gate',
    'static.mall.test_career_transfer_foundation.CareerTransferFoundation.test_return_confirmation_checks_cooldown_expiry_and_original_gender',
    'static.mall.test_career_transfer_foundation.CareerTransferFoundation.test_transfer_commit_boundaries_and_reversible_provenance_survive_reload',
]
SOURCES = [
    'career_transfer_rules.py', 'career_transfer_store.py', 'career_transfer_protocol.py',
    'native_role_face.py', 'career_session.py', 'actor_experience_rewards.py',
    'native_mall_catalog.py', 'native_mall.py', 'native_purchase_store.py',
    'native_gifts.py', 'offline_prototype.py', 'audit_mall_all.py',
    'static/mall/career_transfer_original_tables_20261119.json',
    'static/mall/gender_change_original_contract_20261120.json',
    'static/mall/yanwu_pill_original_contract_20261120.json',
]
WRITES = set()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_write(path):
    if isinstance(path, int):
        return
    path = Path(os.fsdecode(path)).resolve()
    if path != REPORT and not path.is_relative_to(TEMP):
        raise AssertionError(f'核验越界写入：{path}')
    WRITES.add(str(path))


def audit(event, args):
    if event == 'open':
        path, mode, flags = args
        if (mode and any(c in mode for c in 'wax+')) or flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            check_write(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        check_write(args[0])
    elif event == 'os.rename':
        check_write(args[0])
        check_write(args[1])


if __name__ == '__main__':
    assert sys.dont_write_bytecode, '使用 -B，禁止写共享源码缓存'
    if REPORT.exists():
        raise FileExistsError(f'保留已有证据：{REPORT}')
    sys.path.insert(0, str(ROOT))
    sources_before = {name: digest(ROOT / name) for name in SOURCES}
    saves = sorted({p for pattern in ('offline_roles.json', 'offline_inventory*.json',
                                    'offline_role_inventory*.json') for p in ROOT.glob(pattern)})
    saves_before = {str(p.relative_to(ROOT)): digest(p) for p in saves}
    started = datetime.now().astimezone().isoformat()
    sys.addaudithook(audit)
    original = json.loads((ROOT / SOURCES[12]).read_bytes())
    blocks = {}
    with (GAME / original['archive']).open('rb') as stream:
        for key in ('basic', 'upgrade'):
            meta = original[key]
            stream.seek(meta['offset'])
            prefix = stream.read(4)
            size, = struct.unpack('<I', prefix)
            compressed = stream.read(size)
            assert len(compressed) == size
            raw = zstd.decompress(compressed)
            sha = hashlib.sha256(raw).hexdigest()
            assert len(raw) == meta['size'] and sha == meta['sha256']
            blocks[key] = dict(path=meta['path'], offset=meta['offset'],
                               decompressed_size=len(raw), sha256=sha, matches_reference=True)
    historical = {}
    archive = GAME / 'analysis/server_build/out/tablebin_decomp.bin'
    with archive.open('rb') as stream:
        for filename, key, begin, end, expected in (
                ('gender_change_original_contract_20261120.json', 'gender_change',
                 1310905167, 1310909450,
                 'f76a038a16846fbcb224fdf85dd97d0c62f12d5a2de4a86e5f79fed9b19c8735'),
                ('yanwu_pill_original_contract_20261120.json', 'dual_career',
                 597042231, 597043326,
                 '0c2d6bef27219b331e3689d84361684297963222728d1a06e2a3ed50ce32132d')):
            stream.seek(begin)
            raw = stream.read(end - begin)
            sha = hashlib.sha256(raw).hexdigest()
            assert len(raw) == end - begin and sha == expected, (key, sha)
            historical[key] = dict(archive=str(archive), start=begin, end_exclusive=end,
                                   sha256=sha, matches_reference=True,
                                   semantic_interpretation='historical_report_not_new_server_code',
                                   reference='static/mall/' + filename)
    references = []
    for path in sorted(ROOT.glob('*.py')):
        source = path.read_text(encoding='utf-8-sig')
        if 'career_transfer_store' not in source and 'prepare_and_commit' not in source:
            continue
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == 'career_transfer_store':
                references.append(dict(file=path.name, line=node.lineno,
                                       imported=[alias.name for alias in node.names]))
            if isinstance(node, ast.Call):
                target = node.func.id if isinstance(node.func, ast.Name) else (
                    node.func.attr if isinstance(node.func, ast.Attribute) else '')
                if target == 'prepare_and_commit':
                    references.append(dict(file=path.name, line=node.lineno, call=target))
    print('原始资源块身份校验通过；开始8项隔离测试。', flush=True)
    suite = unittest.defaultTestLoader.loadTestsFromNames(TESTS)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sources_after = {name: digest(ROOT / name) for name in SOURCES}
    saves_after = {str(p.relative_to(ROOT)): digest(p) for p in saves}
    report = dict(
        schema='career-mall-transaction-chain-review-v1', started_at=started,
        finished_at=datetime.now().astimezone().isoformat(),
        products=[8309, 9733, 2796, 2797], production_changes=[],
        suspended_operation=dict(tool='functions.exec -> mcp__rea__binary_session', args={},
                                 outcome='user_aborted_no_result', approval_reason=None),
        original_blocks=blocks, archived_blocks=historical,
        production_reference_scope='root-level Python modules; direct import/call names only; no dynamic-call proof',
        production_transfer_references=references,
        tests=dict(selected=TESTS, run=result.testsRun, successful=result.wasSuccessful(),
                   failures=[dict(test=str(t), traceback=tb) for t, tb in result.failures],
                   errors=[dict(test=str(t), traceback=tb) for t, tb in result.errors],
                   skipped=[dict(test=str(t), reason=why) for t, why in result.skipped]),
        source_identities={name: dict(before=sources_before[name], after=sources_after[name])
                           for name in SOURCES},
        sources_stable=sources_before == sources_after,
        formal_save_identities={name: dict(before=saves_before[name], after=saves_after[name])
                                for name in saves_before},
        formal_saves_stable=saves_before == saves_after,
        writes_before_report=sorted(WRITES), test_write_scope='system_temp_only',
        remaining=['完整转职资格谓词与prepare_progress迁移规则',
                   '衍武初始槽位、主辅门派状态owner和扩充/重置/切换成功事务',
                   '照性当前主辅门派体型限制、冷却、关联数据迁移及成功刷新',
                   '真实客户端成功操作至重登验收'],
        validation_limit='现有隔离回归含历史订单/预置迁移；不证明新交易已开放或实际客户端成功。')
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(report=str(REPORT), tests_run=result.testsRun,
                          successful=result.wasSuccessful(), sources_stable=report['sources_stable'],
                          formal_saves_stable=report['formal_saves_stable']), ensure_ascii=False), flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
