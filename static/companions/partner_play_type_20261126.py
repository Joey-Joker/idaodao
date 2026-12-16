"""Validate the bounded bPlay_type evidence already retained by prior stages."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
EVIDENCE = HERE / 'partner_accessory_play_type_20261126'
CONSUMER = HERE / 'partner_effect_consumer_20261126.json'
STEM = HERE / 'partner_play_type_20261126'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def compact_instruction(rows, address):
    return next(row for row in rows if row['va'] == address)


def source_lines(path, pattern):
    found = []
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if re.search(pattern, line):
            found.append({'line': number, 'text': line.rstrip()})
    return found


def build():
    consumer = json.loads(CONSUMER.read_text(encoding='utf-8'))
    codec_path = EVIDENCE / 'codec_complete.json'
    resources_path = EVIDENCE / 'resource_classification.json'
    prior_report_path = EVIDENCE / 'findings.txt'
    codec = json.loads(codec_path.read_text(encoding='utf-8'))
    resources = json.loads(resources_path.read_text(encoding='utf-8'))

    encoder = next(row for row in codec if row['source']['va'] == 0x3927AC0)
    decoder = next(row for row in codec if row['source']['va'] == 0x3927C70)
    encoder_field = compact_instruction(encoder['instructions'], 59931670)
    decoder_field = compact_instruction(decoder['instructions'], 59932158)
    assert encoder_field['operands'] == 'eax, byte ptr [rbx + 0x64]'
    assert decoder_field['operands'] == 'byte ptr [r11 + 0x64], cl'
    assert resources['play_named_attributes'] == []
    assert resources['enum_scope'] == 'AccessoryTable.eType resource/UI classification; NOT bPlay_type enum'

    expected_owners = {
        '0x33381b0': 'a5d4c59e92451fe273d78164e08b4d05fbc28558511584c401114e7e11936760',
        '0x3345060': '1a1072e54decad5a214453c44655b96fea3a224a424eff242445e20aca3c5821',
        '0x334c7f0': '149f822e84d9eaf2a4b7ddadcdd9725b4d6b342feae2e31223cc03c687def079',
        '0x358d1e0': 'c26586a10eaf7d20a2be1ccf0b9db09ff4425faf1469e415c65990b5d0d43e0f',
        '0x3589310': 'd0a26b39b02c5685d53e9e6c98b6d20653796b6e7eba41498c91369fdbf3a95f',
        '0x3589fd0': '0a21f3be44e124a743f50b06327b29db103392746918e137f651f3af50568d21',
    }
    owners = {row['va']: row for row in consumer['full_owner_spans']}
    assert {key: owners[key]['sha256'] for key in expected_owners} == expected_owners
    for trace in consumer['row_pointer_traces']:
        assert not trace['array_hits'], trace['seed']
        assert not [access for access in trace['row_relative_accesses']
                    if any(100 <= offset <= 103 for offset in access['offsets'])], trace['seed']

    growth_path = CORE / 'native_partner_growth.py'
    protocol_path = CORE / 'partner_protocol.py'
    effects_path = CORE / 'partner_equipment_effects.py'
    growth_lines = source_lines(growth_path, r"play_type=0|bPlay_type")
    protocol_lines = source_lines(protocol_path, r"row\['play_type'\]")
    effect_lines = source_lines(effects_path, r"play_type|bPlay_type")
    assert any('play_type=0' in row['text'] for row in growth_lines)
    assert any("struct.pack('>B', row['play_type'])" in row['text'] for row in protocol_lines)

    inputs = [CONSUMER, codec_path, resources_path, prior_report_path,
              growth_path, protocol_path, effects_path]
    input_hashes = {str(path): digest(path) for path in inputs}
    report = {
        'schema': 'partner-play-type-20261126-v1',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Only existing accessory/play-type evidence and the six previously retained typed-array owners; no new binary scan.',
        'conclusion': {
            'wire_field': 'One unsigned byte at accessory record offset +0x64, named bPlay_type by the original saved-code debug formatter.',
            'original_semantics': 'Not established. No authoritative enum values, assignment rule, or gameplay dispatch was recovered.',
            'resource_relation': 'The retained AccessoryTable classification is eType at +0x28 and nSubType at +0x2C; the resource extraction has no play-named fields and explicitly excludes eType from bPlay_type.',
            'codec': 'The saved original client encoder writes the existing +0x64 byte to the stream; its decoder copies one stream byte into +0x64. This establishes transport preservation, not the value producer or meaning.',
            'offline_zero': 'Current offline projection explicitly supplies play_type=0; partner_protocol emits it as U8. This is an offline placeholder, not an original-server value claim.',
            'consumer_boundary': 'None of the selected owner traces has a direct fixed-offset +0x64..+0x67 access or a traced +0xC50/+0xD58 array hit. This is bounded static evidence, not proof that no indirect or unexamined consumer exists.',
        },
        'original_codec': {
            'carrier': 'Historical saved client_text_nr2.bin; not asserted same-build with current disk PE.',
            'record_length': 0x65,
            'field_offset': 0x64,
            'encoder': {'entry_va': '0x3927ac0', 'span_length': encoder['length'],
                        'span_sha256': encoder['sha256'], 'field_instruction': encoder_field},
            'decoder': {'entry_va': '0x3927c70', 'span_length': decoder['length'],
                        'span_sha256': decoder['sha256'], 'field_instruction': decoder_field},
            'field_debug_name': {'va': '0x392804b', 'label': '[bPlay_type]',
                                 'note': 'Prior bounded accessory evidence records this label at the saved debug site; the label is not an enum definition.'},
        },
        'resource_evidence': {
            'enum_scope': resources['enum_scope'],
            'play_named_attributes': resources['play_named_attributes'],
            'source_members': resources['sources'],
            'counts': {'accessory_rows': 517, 'equipment_templates': 208,
                       'new_templates': resources['new_templates'],
                       'legacy_templates': resources['legacy_templates']},
        },
        'six_typed_array_owners': [
            {'entry_va': va, 'length': owners[va]['length'], 'sha256': owners[va]['sha256']}
            for va in expected_owners
        ],
        'selected_row_consumers': [{
            'seed_va': row['seed'], 'owner': row['owner'],
            'direct_bPlay_type_byte_offsets': sorted({
                offset for access in row['row_relative_accesses'] for offset in access['offsets']
                if 100 <= offset <= 103}),
            'typed_array_hits': row['array_hits'],
            'classification': next((item for item in consumer['classification']
                                    if row['seed'] in item.get('sites', [])), None),
        } for row in consumer['row_pointer_traces']],
        'offline_projection_and_wire': {
            'growth_source': {'path': str(growth_path), 'sha256': digest(growth_path),
                              'matching_lines': growth_lines},
            'protocol_source': {'path': str(protocol_path), 'sha256': digest(protocol_path),
                                'matching_lines': protocol_lines},
            'effects_source': {'path': str(effects_path), 'sha256': digest(effects_path),
                               'matching_lines': effect_lines},
        },
        'evidence_inputs': input_hashes,
        'minimum_missing_evidence': [
            'A same-version authoritative producer for accessory+0x64: the original server/equipment generation or load path that assigns bPlay_type before serialization.',
            'A reachable gameplay consumer/dispatcher that reads this typed field and shows its enum/branch or routes to a play-specific handler. The existing six owners are query, description, preview, or related typed-array owners; none establishes this edge.',
            'To prove a wire instance value only, a retained original equipment-list response body with known template and accessory IDs, decoded by the matching record codec. Such a sample would not by itself recover the general assignment rule.',
        ],
        'limitations': [
            'The consumer traces are intraprocedural fixed-offset pointer analyses and preserve indirect calls, aliases, unknown arithmetic, and unexamined functions as boundaries.',
            'The historical code bytes and current disk PE metadata are separate carriers; no live execution or same-build identity was established.',
            'No full-binary keyword scan, client launch, server launch, GM, or Ghidra was used in this stage.',
        ],
        'checks': {'codec_offsets': True, 'six_owner_hashes': True,
                   'selected_traces_without_direct_field_or_typed_array_hits': True,
                   'offline_projection_is_explicit_zero': True,
                   'original_assignment_or_gameplay_dispatch_proved': False},
    }
    text = [
        '伙伴装备 bPlay_type 定点收敛报告（2026-11-26）',
        '',
        '结论：现有可信材料证明 bPlay_type 是伙伴装备词缀记录 +0x64 的一个 U8 传输字段；不能证明它的原始枚举、赋值来源或玩法效果。因此生产离线投影中的 play_type=0 仍是占位约定，不是原值还原。',
        '',
        '直接证据',
        '- 原保存代码记录长0x65。编码器入口0x3927AC0在0x3927C16读取[rbx+0x64]并写入流；解码器入口0x3927C70在0x3927DFA读流一字节、0x3927DFE写入[r11+0x64]。这是原样传递，没有由资源字段推算。',
        '- 既有定点装备证据记录保存调试点0x392804B引用[bPlay_type]；它只提供字段标签，不提供枚举定义。',
        '- 原资源分类链是AccessoryTable行+0x28的eType及+0x2C的nSubType；资源证据的play_named_attributes为空，并明确声明eType分类不是bPlay_type枚举。高级/神思池成员ID也不提供该字节的赋值规则。',
        '',
        '六个既有 typed-array owner 的边界',
    ]
    for va in expected_owners:
        owner = owners[va]
        text.append(f"- {va}..0x{int(va,16)+owner['length']:x}，长度{owner['length']}，SHA-256 {owner['sha256']}。")
    text += [
        '- 已记录的行查询/属性提示/特殊说明与远征评分/锻造预览调用点中，没有固定行偏移+0x64..+0x67访问，也没有到+c50 Buff或+d58 Deco typed array的已跟踪命中。正对照原行复制函数可以识别+c50/d58，故这组“未命中”限定于所列 owner 和行指针传播范围。',
        '- 已确认的分类读取路径使用资源eType/nSubType构造UI类型字段；它与wire尾字节不是同一字段。相关上层owner没有证明按玩法类型分派。',
        '',
        '为什么当前写0',
        f"- {growth_path.name}显式为基础及特殊词缀行设置play_type=0（精确行号见JSON）。partner_protocol.py将row['play_type']按>B写入原字段（精确行号见JSON）。当前路径没有从资源或词缀消费者导出play_type。",
        '- 原客户端codec只负责读/写这个字节；目前材料没有命中装备生成/载入端的原字段writer，也没有达到玩法处理器的直接可信读取/分派边。不能把0解释为“无玩法”，也不能按eType、池类型或名称填值。',
        '',
        '停止边与最小缺口',
        '- 本阶段停止在codec边界：field +0x64 -> 原客户端序列化/反序列化。最近可信下游是UI查询/描述/预览消费者；未连至玩法分派。',
        '- 恢复通用取值规则至少需要同版本权威装备词缀生成/载入producer中对+0x64的赋值及其分支上下文；恢复玩法需另有同版本读取该字段并分派处理器的调用边或条件分支。单个真实回包最多证明某个样本的值。',
        '- 所以保留现有离线0投影，不据本轮证据修改生产行为。',
        '',
        '边界：所有结论只覆盖保存证据中列出的编码/解码函数、资源字段和六个owner。指针分析不证明间接别名或其他未检查函数不存在。未运行客户端、服务、GM或Ghidra。',
        '',
        '复现：E:/Python315/python.exe -B analysis/codex_takeover/static/companions/partner_play_type_20261126.py',
    ]
    report_path = STEM.with_suffix('.json')
    text_path = STEM.with_suffix('.txt')
    log_path = STEM.with_suffix('.log')
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    text_path.write_text('\n'.join(text) + '\n', encoding='utf-8')
    log_path.write_text(
        'partner_play_type_20261126 evidence validation: PASS\n'
        f"encoder=0x3927AC0 field_read=0x{encoder_field['va']:X}\n"
        f"decoder=0x3927C70 field_write=0x{decoder_field['va']:X}\n"
        f"typed_array_owners={len(expected_owners)} selected_row_traces={len(consumer['row_pointer_traces'])}\n"
        'direct_play_type_assignment_proved=NO\n'
        'gameplay_consumer_or_dispatch_proved=NO\n'
        f"offline_projection_zero=YES matches={len(growth_lines)}\n"
        f"input_files_hashed={len(input_hashes)}\n", encoding='utf-8')
    assert all(digest(path) == input_hashes[str(path)] for path in inputs)
    return report_path, text_path, log_path


if __name__ == '__main__':
    for path in build():
        print(path)
