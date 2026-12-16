"""验证既有FightAI类型边界并生成条件入口停止证据。"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEM = HERE / 'partner_ai_condition_binding_20261126'
INPUTS = {
    'typed_rows': 'partner_ai_row_selector_20261126.json',
    'manager_candidates': 'partner_ai_row_selector_20261126_manager_candidates.json',
    'condition_access': 'partner_ai_condition_eval_20261126.json',
}


def file_stamp(path):
    raw = path.read_bytes()
    return {'path': str(path), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def verify_range(source, offset, size, expected_sha):
    with Path(source).open('rb') as stream:
        stream.seek(offset)
        raw = stream.read(size)
    assert len(raw) == size
    assert hashlib.sha256(raw).hexdigest() == expected_sha
    return raw


def main():
    reports = {k: json.loads((HERE / name).read_text(encoding='utf8'))
               for k, name in INPUTS.items()}
    row = reports['typed_rows']
    assert 'FightAITable registers m_vecFightAI at +0x78; stFightAI has astStates+0x38 and astMsgMap+0x50.' in row['observed']
    fight_table = next(s for s in row['code_ranges'] if s['va'] == '0x4945f50')
    row_helper = next(s for s in row['data_ranges'] if s['label'] == 'row_helper_vtable_pointer')

    candidates = reports['manager_candidates']
    candidate_vas = ('0x47f3750', '0x47f39b0', '0x4bda560', '0x4c6bb50')
    candidate_spans = {s['va']: s for s in candidates['spans']}
    assert set(candidate_vas) <= candidate_spans.keys()
    checked_candidates = []
    for va in candidate_vas:
        span = candidate_spans[va]
        raw = verify_range(span['carrier'], span['file_offset'], span['bytes'], span['sha256'])
        assert raw.hex() == span['raw_hex']
        checked_candidates.append({
            'va': span['va'], 'end': span['end'], 'bytes': span['bytes'],
            'carrier': span['carrier'], 'file_offset': span['file_offset'],
            'sha256': span['sha256'],
            'row_getter_anchors': [line for line in span['instructions']
                                   if 'call 0x7815d0' in line or 'call 0x781600' in line],
            'scope_result': 'reviewed candidate only; no typed FightAI root/astStates alias is established by this span',
        })

    condition = reports['condition_access']['condition_container']
    assert condition['type_name'].endswith('stAIConditionItem@@Vallocator@EAStlCustomAllocator@@@eastl@@@@')
    assert condition['vtable'] == '0x538c450'
    condition_getter = next(s for s in reports['condition_access']['code_spans']
                            if s['va'] == '0x82a3e0')
    getter_raw = verify_range(condition_getter['path'], condition_getter['offset'],
                              condition_getter['length'], condition_getter['sha256'])
    assert getter_raw.hex() == condition_getter['raw_hex']
    assert condition_getter['decoded_bytes'] == condition_getter['length']

    # Recheck the exact typed table and RTTI byte ranges already cited by the parent report.
    row_ranges = [fight_table, row_helper]
    for span in row_ranges:
        raw = verify_range(span['carrier'], span['file_offset'], span['bytes'], span['sha256'])
        span['raw_hex'] = raw.hex()

    input_stamps = [file_stamp(HERE / name) for name in
                    (*INPUTS.values(), 'partner_ai_row_selector_20261126.txt',
                     'partner_ai_condition_eval_20261126.txt')]
    source_ids = {item['path']: item for report in reports.values()
                  for item in report.get('sources', [])}
    evidence = {
        'title': 'Partner FightAI condition binding stop report',
        'date': '2026-11-26',
        'conclusion': 'No typed FightAI astStates -> stAIConditionItem direct consumer or predicate evaluator was found in the checked evidence.',
        'typed_root': {
            'FightAITable_vector_offset': '+0x78',
            'stFightAI_astStates_offset': '+0x38',
            'stFightAI_astMsgMap_offset': '+0x50',
            'source_report': INPUTS['typed_rows'],
            'FightAITable_registration_span': {k: fight_table[k] for k in ('va', 'end', 'carrier', 'file_offset', 'bytes', 'sha256')},
            'row_container_type_bytes': {k: row_helper[k] for k in ('label', 'va', 'carrier', 'file_offset', 'bytes', 'sha256')},
        },
        'typed_condition_storage': {
            'type_name': condition['type_name'], 'vtable': condition['vtable'],
            'typed_getter_va': '0x82a3e0',
            'getter_evidence': {k: condition_getter[k] for k in ('va', 'length', 'path', 'offset', 'sha256', 'raw_hex', 'provenance')},
            'interpretation': 'Typed storage/getter evidence only. This body obtains the vector begin/end and returns an element address or null; it does not consume condition fields or define a predicate.',
            'carrier_boundary': 'The RTTI/type name is from the current disk PE; the getter code bytes are from the historical saved dump and do not match current disk code.',
        },
        'reviewed_unbound_candidates': checked_candidates,
        'precise_stop': {
            'last_typed_edge': 'FightAITable row container and stFightAI field offsets are typed; the vector<stAIConditionItem> helper is separately typed.',
            'missing_edge': 'No checked direct caller/alias proves that a runtime stFightAI row pointer reaches astStates (+0x38), then the typed condition getter, and then a predicate evaluator.',
            'evaluator_va': None, 'missing_byte_range': None,
            'reason': 'All inspected candidate ranges are byte-covered. The unresolved item is the root-object/call edge, not an unexamined byte hole at a known evaluator address.',
            'minimum_new_evidence': 'An original runtime caller or equivalent typed alias carrying the stFightAI/astStates pointer into the condition-element consumer; then the direct call target/body that returns the predicate.',
        },
        'search_boundary': 'Reused only the typed FightAI row report, its four saved manager-candidate bodies, and the typed condition-container/getter evidence. No broad reflection-root search or stride/name-based attribution was performed in this task.',
        'source_identities': list(source_ids.values()),
        'parent_report_identities': input_stamps,
        'verification': {
            'candidate_spans_re_read_and_sha256_checked': len(checked_candidates),
            'typed_table_and_row_container_spans_re_read': len(row_ranges),
            'typed_condition_getter_re_read': True,
            'typed_root_to_predicate_binding_found': False,
            'target_execution': False,
        },
    }
    STEM.with_suffix('.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    lines = [
        'Partner FightAI条件入口停止报告（2026-11-26）',
        '',
        '结论：没有找到具有类型来源的 FightAI astStates → stAIConditionItem 直接消费者，也没有找到其 predicate evaluator。',
        '',
        '已闭合的两端类型证据仍彼此分离：FightAITable 的 m_vecFightAI 位于 +0x78，stFightAI 的 astStates 位于 +0x38、astMsgMap 位于 +0x50；条件向量另有 stAIConditionItem RTTI 和 0x82A3E0 typed getter。getter只返回元素地址/null，不读取条件字段或产生谓词。RTTI来自当前磁盘PE；getter代码来自历史dump，字节与当前磁盘代码不一致。',
        '',
        '精确停止点：复核的候选范围为 0x47F3750..0x47F399D、0x47F39B0..0x47F3BFD、0x4BDA560..0x4BDA6F1、0x4C6BB50..0x4C6BCF4（末端不含）。前两段含共享行getter调用；后两段含 +0x50/+0x78 访问及共享getter调用。它们的保存字节与SHA均复核通过，但没有候选体被证明持有 typed stFightAI root 并将 +0x38 的条件元素指针交给谓词函数，因此不据字段形状认作consumer。',
        '',
        '缺失的是 root-object/调用别名边，不是某个已知 evaluator VA 的字节区间；当前没有 evaluator VA，missing_byte_range=null。最小后续证据是一个带 stFightAI/astStates 类型来源的原始调用者或等价别名，连接到条件元素消费者，再保留直接谓词目标体。',
        '',
        '复核结果：'+json.dumps(evidence['verification'], ensure_ascii=False),
        '复核父报告与原字节范围的工具：partner_ai_condition_binding_20261126.py。未启动客户端、服务、GM或Ghidra；未修改生产、共享文件或旧证据。',
        '证据JSON：'+str(STEM.with_suffix('.json')),
    ]
    STEM.with_suffix('.txt').write_text('\n'.join(lines) + '\n', encoding='utf8')
    print(json.dumps(evidence['verification'], ensure_ascii=False))


if __name__ == '__main__':
    main()
