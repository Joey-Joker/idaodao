"""只读校核原表行500、当前资格阻断和完整转职提交边界。"""
import ast
from compression import zstd
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT.parents[1]
STEM = Path(__file__).parent / 'career_transfer_qualification_500_original_followup_20261126'
REPORT, LOG, MANIFEST = [STEM.with_suffix(s) for s in ('.json', '.log', '.sha256')]
COMMAND = 'E:/Python315/python.exe -B -X utf8 static/mall/verify_career_transfer_qualification_500_original_20261126.py'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


if __name__ == '__main__':
    assert sys.dont_write_bytecode, '必须使用-B，避免写共享源码缓存'
    for output in (REPORT, LOG, MANIFEST):
        if output.exists():
            raise FileExistsError(f'保留已有证据，不覆盖：{output}')
    started = datetime.now().astimezone().isoformat()
    names = ['career_transfer_rules.py', 'career_transfer_protocol.py', 'career_transfer_store.py',
             'career_session.py', 'story_opening.py', 'build_create_role_probe.py',
             'skill_protocol.py', 'native_items.py', 'weekly_calendar_state.py',
             'static/mall/career_transfer_original_tables_20261119.json',
             'static/mall/career_transfer_foundation_verification_20261119.json',
             'static/mall/career_transfer_commit_rule_boundary_20261126.json',
             'static/mall/career_transfer_confirmation_followup_20261126.json',
             str(Path(__file__).resolve().relative_to(ROOT))]
    before = {name: sha(ROOT / name) for name in names}
    original = json.loads((ROOT / names[9]).read_bytes())
    foundation = json.loads((ROOT / names[10]).read_bytes())
    summary_path = ROOT / 'static/mall/six_agent_repair_continuation_20261126.json'
    summary_bytes = summary_path.read_bytes()
    summary = json.loads(summary_bytes)
    checks, resources = [], {}
    archive = GAME / original['archive']
    stat_before = (archive.stat().st_size, archive.stat().st_mtime_ns)
    with archive.open('rb') as stream:
        for key in ('basic', 'upgrade'):
            meta = original[key]
            stream.seek(meta['offset'])
            prefix = stream.read(4)
            compressed_size = struct.unpack('<I', prefix)[0]
            compressed = stream.read(compressed_size)
            assert len(compressed) == compressed_size
            raw = zstd.decompress(compressed)
            digest = hashlib.sha256(raw).hexdigest()
            assert len(raw) == meta['size'] and digest == meta['sha256']
            resources[key] = dict(resource=meta['path'], offset_of_u32le_length=meta['offset'],
                                  compressed_size=compressed_size, decompressed_size=len(raw),
                                  stored_block_sha256=hashlib.sha256(prefix + compressed).hexdigest(),
                                  decompressed_sha256=digest, matches_reference=True)
            checks.append(key + '_original_block_identity')
    offset, table_names = 0, []
    for _ in range(2):
        length = raw[offset]
        offset += 1
        table_names.append(raw[offset:offset + length].decode('ascii'))
        offset += length
    version, count = struct.unpack_from('<HI', raw, offset)
    offset += 6
    assert table_names == ['ZhuanzhiUpgradeTable'] * 2 and version == 1
    rows = []
    for index in range(count):
        start = offset
        assert struct.unpack_from('<H', raw, offset)[0] == 7
        offset += 2
        row = dict(zip(('nId', 'Career', 'enumUpgradeType', 'QGroupId', 'QuestId'),
                       struct.unpack_from('<5i', raw, offset)))
        offset += 20
        for key in ('EventIdsArray', 'PlotIdsArray'):
            length = struct.unpack_from('<i', raw, offset)[0]
            offset += 4
            assert 0 <= length <= 100
            row[key] = list(struct.unpack_from('<' + str(length) + 'i', raw, offset))
            offset += 4 * length
        rows.append(row)
        if row['nId'] == 500:
            row500 = dict(index_zero_based=index, decompressed_start=start,
                          decompressed_end_exclusive=offset, byte_length=offset - start,
                          raw_hex=raw[start:offset].hex(), fields=row)
    assert rows == original['upgrade']['rows'] and offset == original['upgrade']['end_of_rows']
    assert row500['fields'] == dict(nId=500, Career=10, enumUpgradeType=0, QGroupId=0, QuestId=0,
                                    EventIdsArray=[18596, 18597, 18598], PlotIdsArray=[3282, 3283, 3284])
    checks.append('all_609_upgrade_rows_and_row500_bytes_match')
    methods, nodes = {}, {}
    for filename, name in [('career_transfer_rules.py', 'qualification_issue'),
                           ('career_transfer_protocol.py', 'TransferRequest'),
                           ('career_transfer_protocol.py', 'decode_request'),
                           ('career_session.py', 'confirm_career_transfer'),
                           ('story_opening.py', 'rows'),
                           ('career_transfer_store.py', 'prepare_and_commit')]:
        source = (ROOT / filename).read_text(encoding='utf-8-sig')
        found = [n for n in ast.walk(ast.parse(source))
                 if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name]
        assert len(found) == 1
        n = nodes[name] = found[0]
        methods[name] = dict(path=filename, line_start=n.lineno, line_end=n.end_lineno,
                             ast_sha256=hashlib.sha256(ast.dump(n, include_attributes=False).encode()).hexdigest(),
                             source=ast.get_source_segment(source, n))
    fields = [n.target.id for n in nodes['TransferRequest'].body if isinstance(n, ast.AnnAssign)]
    assert fields == ['uid', 'actor_id', 'career', 'model', 'unlock_ids']
    checks.append('current_request_fields_match_historical_native_description')
    calls = [ast.unparse(n.func) for n in ast.walk(nodes['confirm_career_transfer']) if isinstance(n, ast.Call)]
    assert not any(n.endswith('prepare_and_commit') for n in calls)
    assert 'store.assert_current_save' in calls
    assert '完整转职与转回尚未接通，丹药未消耗。' in methods['confirm_career_transfer']['source']
    checks.append('current_confirmation_commit_disabled_and_freshness_guard_retained')
    sys.path.insert(0, str(ROOT))
    from career_transfer_rules import qualification_issue
    vectors = []
    for level, career, expected in [(79, 10, -120008), (80, 10, -211507), (80, 12, -211506)]:
        result = qualification_issue(dict(level=level, career=career), SimpleNamespace(story_opening=None), 1795700000)
        assert result[0] == expected, result
        vectors.append(dict(level=level, career=career, story_opening=None, now=1795700000,
                            expected_code=expected, actual=list(result), result='PASS'))
        checks.append(f'pure_qualification_level{level}_career{career}')
    after = {name: sha(ROOT / name) for name in names}
    changed = [name for name in names if before[name] != after[name]]
    assert not changed, changed
    assert stat_before == (archive.stat().st_size, archive.stat().st_mtime_ns)
    completed = datetime.now().astimezone().isoformat()
    report = dict(
        schema='career-transfer-qualification-500-original-followup-v1', started_at=started, completed_at=completed,
        conclusion=dict(status='original_server_predicate_missing_no_production_change', confirmed_production_defect=False,
                        full_transfer_verified=False, production_patch=None,
                        summary='原包行500列明3个见闻及3个剧情ID；缺少完成值、状态owner、组合谓词。当前-211507是缺规则阻断，确认入口仍不扣丹/提交；不足以支持解除阻断。'),
        input_identities={name: dict(before_sha256=before[name], after_sha256=after[name]) for name in names},
        inputs_stable=True, changed_files=[],
        summary_context=dict(path=str(summary_path), recorded_at=summary['recorded_at'],
                             reported_store_version=summary['store_version'],
                             version_authority='仅引用汇总字段，本轮没有运行Store，不将其当实际Store测试身份。',
                             before_sha256=hashlib.sha256(summary_bytes).hexdigest(), after_sha256=sha(summary_path),
                             relevant_pending=[s for s in summary['remaining_verified_gaps'] if '转职' in s]),
        original_resources=dict(archive=str(archive), archive_size=stat_before[0], archive_stat_stable=True,
                                whole_archive_sha256_recomputed=False, blocks=resources,
                                historical_index_sha256_not_recomputed=original['archive_index_sha256'],
                                upgrade_row_count=count, all_rows_match=True, end_of_rows=offset,
                                trailer_size=len(raw) - offset, row500=row500,
                                provenance='客户端发布原包资源，非原服务器执行代码；仅两块身份，不是全SFC哈希。'),
        request_boundary=dict(historical_native_decoder=foundation['native_decoders']['0x78B5'],
                              authority='20261119历史报告；本轮反编译失败，未新确认原生控制流。',
                              current_fields=fields, event_or_plot_completion_payload=False,
                              inference='当前请求不携带权威事件/剧情完成状态；历史原协议字段说明与之相符。',
                              not_full_transfer='心法查询/查询回执/双职业78BB..78C2均不算完整转职。'),
        rea_attempt=dict(target=str(GAME / 'XVersion/WuXia_Client_dx12.exe'),
                         opened_target_sha256='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
                         provider='ida', open_succeeded=True,
                         analyze_function_0x3CAFBF0='execution_failure: fetch failed',
                         search_strings_ZhuanzhiUpgradeTable='execution_failure: fetch failed',
                         remediation='Check the configured upstream MCP registration and selected target; see docs/ida-provider.md.',
                         unchanged_requests_retried=False, close_binary_succeeded=True,
                         limitation='没有本轮新伪代码或xref；工具失败不能证明目标不存在。'),
        current_methods=methods, current_confirmation_calls=calls,
        verification=dict(command=COMMAND, cwd=str(ROOT), python=sys.version,
                          checks=[dict(name=n, result='PASS') for n in checks], passed_checks=len(checks), vectors=vectors,
                          vector_boundary='仅实际qualification_issue的三个无状态内存拒绝向量；SimpleNamespace仅提供story_opening=None；非原资格成功路径或Store集成测试。',
                          integration_tests_run=0, prior_suites_rerun=[], formal_saves_opened=False,
                          store_created=False, service_restarted=False, full_mall_audit_run=False),
        minimum_missing_evidence=dict(
            artifact='原服务器/可信原脚本消费ZhuanzhiUpgradeTable enumUpgradeType=0/nId500的资格函数及状态读取定义。',
            event_ids=[18596, 18597, 18598], plot_ids=[3282, 3283, 3284],
            required=['持久化/运行时状态owner与读取接口', '事件/剧情完成值及比较方式',
                      '数组内部与事件/剧情间组合谓词', '正向/转回适用阶段与提交前重检时点'],
            next_action='取得这个消费者后映射真实状态owner，使用临时角色逐ID和组合边界验证；取得前保留-211507和未接通提交边界。',
            still_missing_for_full_transfer='prepare_progress、enumUpgradeType1/2和技能/师妹/称号/成就迁移契约仍须独立恢复。'),
        actual_write_set=[str(p.resolve()) for p in (Path(__file__), REPORT, LOG, MANIFEST)],
        production_source_changed=False, existing_files_overwritten=False,
        backup_required=False, backup_reason='仅新建证据产物，没有生产源/既有报告修改。')
    LOG.write_text('\n'.join([f'command={COMMAND}', f'cwd={ROOT}', f'started_at={started}',
                               *('PASS ' + n for n in checks), f'inputs={len(names)} stable=True',
                               'REA upstream fetch failed; no retry; session closed.',
                               f'completed_at={completed}', 'exit_code=0']) + '\n', encoding='utf-8', newline='\n')
    report['verification']['log_sha256'] = sha(LOG)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    MANIFEST.write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (REPORT, LOG, Path(__file__))), encoding='utf-8', newline='\n')
    print(json.dumps(dict(exit_code=0, passed_checks=len(checks), inputs_stable=True, report=str(REPORT),
                         report_sha256=sha(REPORT), log_sha256=sha(LOG), script_sha256=sha(Path(__file__)),
                         manifest_sha256=sha(MANIFEST)), ensure_ascii=False, indent=2))
