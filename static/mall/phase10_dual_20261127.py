"""9733权威owner定点取证及照性漂移回归，只写本批证据和系统临时档。"""
import ast
from datetime import datetime
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PREFIX = Path(__file__).with_suffix('')
REPORT, LOG = PREFIX.with_suffix('.json'), PREFIX.with_suffix('.log')
TEMP = Path(tempfile.gettempdir()).resolve()
PHASE9 = ROOT / 'static/mall/purchase_repair_five_agents_20261126.phase9.json'
INDEX = ROOT / 'static/mall/server_source_probe_phase8_indexed_20261127/report.json'
SOURCES = (
    'career_session.py', 'career_transfer_protocol.py', 'career_transfer_rules.py',
    'career_transfer_store.py', 'native_role_store.py', 'native_purchase_store.py',
    'native_mall.py', 'native_mall_catalog.py', 'native_gifts.py', 'native_role_face.py',
    'gender_session_rules.py', 'career_profiles.py', 'native_gameplay.py',
    'native_entry_skills.py', 'native_career_public_combat.py', 'native_dungeon_units.py',
    'npc_terrain.py', 'native_local_server.py', 'native_children.py',
    'child_combined_combat.py', 'fashion_child_delivery.py', 'native_fashion_summons.py',
    'fashion_youyu_cast.py', 'static/test_career_session_integration.py',
    'static/mall/test_gender_session_rules_20261127.py',
    'static/mall/test_mall_gender_change_supported_session_20261127.py',
    'static/mall/phase10_dual_20261127_test.py', 'static/mall/phase10_dual_20261127.py',
)
TESTS = (
    'static.mall.phase10_dual_20261127_test.DualBoundaryTests',
    'static.mall.test_gender_session_rules_20261127.GenderSessionRulesTests',
    'static.mall.test_mall_gender_change_supported_session_20261127.GenderChangeSupportedSessionTests.test_2796_points_unbound_purchase_use_projection_cold_login_cd_and_replay',
    'static.mall.test_mall_gender_change_supported_session_20261127.GenderChangeSupportedSessionTests.test_2797_bound_points_bound_purchase_use_projection_cold_login_cd_and_replay',
    'static.mall.test_mall_gender_change_supported_session_20261127.GenderChangeSupportedSessionTests.test_missing_stale_battle_disguise_states_deny_buy_use_and_mixed_cart_atomically',
)
WRITES = set()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_write(path):
    if isinstance(path, int):
        return
    resolved = Path(os.fsdecode(path)).resolve()
    if resolved not in (REPORT, LOG) and not resolved.is_relative_to(TEMP):
        raise AssertionError('phase10写入越界: ' + str(resolved))
    WRITES.add(str(resolved))


def audit(event, args):
    if event == 'open':
        path, mode, flags = args
        if (mode and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            check_write(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        check_write(args[0])
    elif event == 'os.rename':
        check_write(args[0])
        check_write(args[1])
    elif event in ('subprocess.Popen', 'os.system'):
        raise AssertionError('本批有界验证不启动额外进程')


def source_authority():
    pattern = re.compile(r'DUAL_CAREER_REQUESTS|decode_dual_career_request|iUnlock_slot_num|iSlot_num|0x78[bB][dD]|0x78[cC]1|dual_career|DualCareer')
    candidates, references = [], []
    for path in sorted(ROOT.glob('*.py')):
        if path.name.startswith(('test_', 'verify_', 'audit_')):
            continue
        source = path.read_text(encoding='utf-8-sig')
        lines = [{'line': n, 'text': line.strip()} for n, line in enumerate(source.splitlines(), 1) if pattern.search(line)]
        if lines:
            candidates.append({'path': path.name, 'sha256': digest(path), 'matches': lines})
    tree = ast.parse((ROOT/'career_session.py').read_text(encoding='utf-8-sig'))
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and ast.unparse(node.test) == 'mid in DUAL_CAREER_REQUESTS':
            references.append({'line': node.lineno, 'end_line': node.end_lineno, 'source': ast.unparse(node)})
    return {'scope': '仅根目录生产Python直接命名；不据此排除动态或外部服务实现',
            'matches': candidates, 'current_request_route': references,
            'authoritative_initialization_or_success_owner_established': False,
            'not_dual_career': ['native_yanwu.py: 演武区', 'fashion_dual_idle.py: 双人待机']}


def indexed_sources():
    index = json.loads(INDEX.read_bytes())
    source = Path(index['source'])
    terms = (b'DualCareer', b'dual_career', b'dualcareer', b'ChangeCareer',
             b'iUnlock_slot_num', b'nReselectItemID', b'150304', b'2491031',
             b'0x78C1', b'0x78c1', b'YanWu', b'Yanwu', '衍武'.encode(), '衍武'.encode('gb18030'))
    matches, checked = [], []
    source_hash = digest(source)
    if source_hash != index['source_sha256']:
        raise ValueError('phase8索引的原VFS身份已变化')
    with source.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for row in index['payload_index']:
            start = row['block_offset'] + 16
            decoder = zlib.decompressobj()
            raw = decoder.decompress(data[start:start+2*1024*1024], 2*1024*1024)
            sha = hashlib.sha256(raw).hexdigest()
            if not decoder.eof or len(raw) != row['decoded_size'] or sha != row['decoded_sha256']:
                raise ValueError(('原脚本块与索引不符', row['block_offset']))
            found = [term.hex() for term in terms if term.lower() in raw.lower()]
            checked.append({'block_offset': row['block_offset'], 'size': len(raw), 'sha256': sha})
            if found:
                matches.append({'block_offset': row['block_offset'], 'terms_hex': found, 'modules': row['module_names']})
    return {'index': str(INDEX), 'index_sha256': digest(INDEX), 'vfs': str(source),
            'vfs_sha256': source_hash, 'indexed_payload_count': len(checked),
            'decoded_bytes': sum(row['size'] for row in checked),
            'terms_hex': [term.hex() for term in terms], 'matches': matches,
            'identity_verified_payloads': checked,
            'scope': '新查衍武命名/150304/2491031；只重新读取既有608个文本前缀筛选块，不重新枚举VFS，不执行源码。未入索引编码仍未知。'}


def main():
    if not sys.dont_write_bytecode:
        raise ValueError('请使用-B')
    if REPORT.exists() or LOG.exists():
        raise FileExistsError('本批证据已有结果，请保留原件')
    started = time.perf_counter()
    report = {'schema': 'mall-phase10-dual-authority-gender-drift-v1',
              'started_at': datetime.now().astimezone().isoformat(),
              'command': 'E:/Python315/python.exe -B -u -X utf8 static/mall/phase10_dual_20261127.py',
              'production_edits': [], 'new_products_supported': [],
              'formal_save_comparison_to_history_performed': False,
              'phase9_282_acceptance_applied_to_current': False,
              'initial_attempt': '监控清单误写不存在的fashion_youyu_owner.py，源摘要阶段FileNotFoundError；测试未启动、无报告或交易写入。已改为实际fashion_youyu_cast.py。',
              'process_attach_or_game_start': False, 'service_restart': False,
              'test_scope': '当前有界临时档；原生资格用明确TerrainBridge外部边界夹具，不是实机观测。',
              'selected_tests': list(TESTS)}
    before = report['source_before'] = {name: digest(ROOT/name) for name in SOURCES}
    history = json.loads(PHASE9.read_bytes())['source_hashes']
    report['phase9_drift_in_monitored_sources'] = [
        {'path': name, 'phase9': history[name], 'current': value}
        for name, value in before.items() if name in history and history[name] != value]
    report['local_source_authority'] = source_authority()
    report['indexed_lua_source_check'] = indexed_sources()
    sys.addaudithook(audit)
    with LOG.open('x', encoding='utf-8', buffering=1) as log:
        suite = unittest.defaultTestLoader.loadTestsFromNames(TESTS)
        report['tests_discovered'] = suite.countTestCases()
        print('START selected=' + str(report['tests_discovered']), flush=True)
        outcome = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    report['tests'] = {'run': outcome.testsRun, 'successful': outcome.wasSuccessful(),
                       'failures': [{'test': str(test), 'traceback': trace} for test, trace in outcome.failures],
                       'errors': [{'test': str(test), 'traceback': trace} for test, trace in outcome.errors],
                       'skipped': [{'test': str(test), 'reason': reason} for test, reason in outcome.skipped]}
    after = report['source_after'] = {name: digest(ROOT/name) for name in SOURCES}
    report['source_drift_during_run'] = [name for name in before if before[name] != after[name]]
    report['write_destinations'] = sorted(WRITES)
    report['transaction_writes_temp_only'] = all(Path(path).is_relative_to(TEMP) or Path(path) == LOG for path in WRITES)
    report['log_sha256'] = digest(LOG)
    report['finished_at'] = datetime.now().astimezone().isoformat()
    report['seconds'] = round(time.perf_counter()-started, 6)
    report['status'] = 'PASSED_CURRENT_SCOPED_TESTS' if outcome.wasSuccessful() and not outcome.skipped and not report['source_drift_during_run'] else 'RESULTS_REQUIRE_REVIEW'
    report['remaining'] = ['9733仍缺权威槽位初始化、0x78c1完整前后状态/费用/CD及完整0x78bd生产者；不创建假owner。',
                           '本轮未复跑282联合或全目录；正式档已被其他任务预先修改，不作历史一致声明。']
    with REPORT.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({key: report[key] for key in ('status', 'tests', 'seconds', 'source_drift_during_run')}, ensure_ascii=False), flush=True)
    return 0 if report['status'] == 'PASSED_CURRENT_SCOPED_TESTS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
