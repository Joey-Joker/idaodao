"""复用外观提取器恢复 stBuff 字段序，只输出本目录独立证据。"""
from pathlib import Path
import hashlib
import json
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
CORE = HERE.parents[2]
FASHION = CORE / 'static/mall/fashion_resources'
sys.path.insert(0, str(FASHION))
import extract_cylinder_binary_schemas as reflection
from parse_skill_logical_source import Reader
import extract_wood_buff_source_20261126 as wood_source

OUT = HERE / 'wood_buff_schema_reuse_20261128.json'
REG_START, REG_END = 0x48c2c90, 0x48c4ce4
REG_SHA = '22c735fdcd7dd0b75f3c225921dab0e30f49f35021dfb63fa71fc2851e859c4f'
TARGETS = (764001, 764002, 764017)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def reference(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def name_hash(name):
    value = 0xdada5151
    for byte in name.upper().encode('ascii'):
        value = (value * 0x47 + byte) & 0xffffffff
    return value


class BuffReader(Reader):
    def value(self, field):
        if field['field'] == 'eBcType':
            # 原注册配置总宽度 4；保留位值，不臆定广播枚举标签。
            return self.scalar('I')
        return super().value(field)


def recover_schema(traversal):
    native = reflection.s
    raw = native.rd(REG_START, REG_END - REG_START)
    assert sha(raw) == REG_SHA, '固定 Buff 注册范围身份不符'
    all_fields = reflection.schema(REG_START, REG_END)
    parents = [f for f in all_fields if f['field'] == 'm_vecBuff']
    children = [f for f in all_fields
                if f['field'] == 'CategoryArray' and f['constructor'] == '0x70bf50']
    assert len(all_fields) == 37 and len(parents) == 2 and len(children) == 1
    fields = [f for f in all_fields if f not in parents + children]
    assert len(fields) == len({f['field'] for f in fields}) == 34
    proof_labels = {'struct_ctor_whitelist', 'struct_binary_selector',
                    'struct_finalize_sort', 'hash_comparator', 'sort_entry',
                    'sort_partition_comparator_link', 'sort_small_inline_hash'}
    verified = []
    for span in traversal['native_segments']:
        if span['label'] in proof_labels:
            start, end = int(span['va'], 16), int(span['end'], 16)
            assert sha(native.rd(start, end - start)) == span['sha256'], span['label']
            verified.append(span['label'])
    assert set(verified) == proof_labels
    whitelist_names = set()
    for ins in native.MD.disasm(native.rd(0x710230, 0x71049a - 0x710230), 0x710230):
        for operand in ins.operands:
            if operand.type == native.X86_OP_MEM and operand.mem.base == native.X86_REG_RIP:
                whitelist_names.add(native.string(ins.address + ins.size + operand.mem.disp))
    assert 'stBuff' in whitelist_names, '未在原排序白名单中找到 stBuff'
    fields.sort(key=lambda f: name_hash(f['field']))
    assert len({name_hash(f['field']) for f in fields}) == 34
    for ordinal, field in enumerate(fields):
        field.update(ordinal=ordinal, name_hash=hex(name_hash(field['field'])))
        if field['field'].endswith('Func'):
            start, end = int(field['field_va'], 16), int(field['registration_va'], 16)
            calls = [ins for ins in native.MD.disasm(native.rd(start, end - start), start)
                     if ins.mnemonic == 'call' and ins.op_str == '0x70c770']
            assert len(calls) == 1, field['field']
            field['underlying_constructor'] = '0x70c770'
            field['underlying_constructor_va'] = hex(calls[0].address)
    clone = list(native.MD.disasm(native.rd(0x48c4b8d, REG_END - 0x48c4b8d), 0x48c4b8d))
    assert any(i.mnemonic == 'call' and i.op_str == '0x713b50' for i in clone)
    assert any(i.mnemonic == 'call' and i.op_str == 'qword ptr [rax + 0x1d0]' for i in clone)
    assert any(i.mnemonic == 'mov' and i.op_str == 'eax, 4' for i in clone)
    assert any(i.mnemonic == 'call' and i.op_str == '0x70cb30' for i in clone)
    return fields, dict(va=hex(REG_START), end_exclusive=hex(REG_END),
                        sha256=sha(raw), registrations=37, element_fields=34,
                        omitted_parent_fields=2, omitted_vector_child_fields=1,
                        original_sort_spans_verified=sorted(verified),
                        stBuff_in_original_sort_whitelist=True,
                        eBcType_codec='4-byte cloned template payload; raw u32, enum labels unknown')


def bound_row(raw, fields, ident, start, end, expected_sha):
    reader = BuffReader(raw, start)
    row = reader.record(fields)
    assert reader.offset == end, (ident, reader.offset, end)
    assert row['sha256'] == expected_sha, ident
    assert row['fields']['dwBuffID'] == ident, ident
    assert raw[end:end + 2] == struct.pack('<H', 34), ('下一行边界', ident)
    return row


def cross_check_qg(fields, original, definitions):
    link = original['sources']['link_logic']
    with wood_source.ARCHIVE.open('rb') as stream:
        assert struct.unpack('<III', stream.read(12)) == (0x1a434653, 4, 11011)
        index_raw = stream.read(11011 * 12)
        assert sha(index_raw) == wood_source.INDEX_SHA
        index = dict(struct.iter_unpack('<QI', index_raw))
        offset, compressed, encoded = wood_source.read_member(stream, index, link['path'])
    assert offset == link['archive_offset']
    assert definitions['source'] == link['path']
    plain, count, footer = wood_source.decrypt_table(encoded, 'Data.Table.BuffLogical.BuffLogicalQG')
    assert sha(plain) == link['plain_sha256']
    checked, named, expression_count = [], 0, 0
    aliases = {'id': 'dwBuffID', 'group': 'Group', 'behavior': 'dwBehaviorID',
               'param': 'Param', 'level': 'Level', 'maxStack': 'MaxStack'}
    flag_aliases = {'show': 'bShow', 'showSource': 'bShowTipBuffSrc',
                    'debuff': 'bDebuff', 'removable': 'bRemovable', 'highlight': 'bHighLight'}
    for ident, retained in link['records'].items():
        row = bound_row(plain, fields, int(ident), retained['offset'],
                        retained['end_exclusive'], retained['sha256'])
        values = row['fields']
        assert values['dwBehaviorID'] == retained['behavior'], ident
        expressions = {str(row['spans'][name][0]): value
                       for name, value in values.items() if name.endswith('Func') and value is not None}
        expected_expressions = retained.get('expressions', {})
        assert expressions == expected_expressions, ident
        expression_count += len(expressions)
        if ident in definitions['rows']:
            expected = definitions['rows'][ident]
            assert row['sha256'] == expected['raw_sha256']
            for alias, name in aliases.items():
                assert values[name] == expected[alias], (ident, alias)
            assert [values['Category' + str(i)] for i in range(1, 5)] == expected['categories']
            assert values['CategoryArray'] == expected['extra_categories']
            assert sorted(set(expected['categories'] + values['CategoryArray'])) == expected['all_categories']
            for alias, name in flag_aliases.items():
                assert values[name] == expected['flags'][alias], (ident, alias)
            assert {name for name in values if name.endswith('Func')} == set(expected['functions'])
            for name, function in expected['functions'].items():
                assert (values[name] is None) == function['null'], (ident, name)
                assert ([] if values[name] is None else values[name]['frames']) == function['frames']
            named += 1
        checked.append(dict(id=int(ident), offset=row['offset'], bytes=row['length'],
                            sha256=row['sha256'], behavior=values['dwBehaviorID'],
                            nonnull_functions=[name for name, value in values.items()
                                               if name.endswith('Func') and value is not None]))
    return dict(member=link['path'], archive_offset=offset, compressed_sha256=sha(compressed),
                encoded_sha256=sha(encoded), plain_sha256=sha(plain),
                definition_sha256_label=definitions['sha256'],
                definition_sha256_label_scope='未对应压缩成员、编码成员或明文摘要；不作载体身份依据，逐行核对 raw_sha256。',
                declared_rows=count, footer_offset=footer, checked_rows=checked,
                named_definition_controls=named, expression_controls=expression_count)


def main():
    inputs = {'wood_evidence': HERE / 'wood_buff_source_evidence.json',
              'wood_plain': HERE / 'BuffLogical_YLG_S4.decrypted.bin',
              'fashion_extractor': FASHION / 'extract_cylinder_binary_schemas.py',
              'reader': FASHION / 'parse_skill_logical_source.py',
              'sort_probe': FASHION / 'probe_skill_binary_member_traversal.py',
              'sort_evidence': FASHION / 'skill_binary_member_traversal_20261112.json',
              'qg_original': FASHION / 'holding_hands_flight_original_rows.json',
              'qg_definitions': FASHION / 'holding_hands_flight_buff_definitions.json',
              'wood_extractor': HERE / 'extract_wood_buff_source_20261126.py'}
    before = {name: reference(path) for name, path in inputs.items()}
    evidence = json.loads(inputs['wood_evidence'].read_bytes())
    plain = inputs['wood_plain'].read_bytes()
    assert sha(plain) == evidence['decrypted']['sha256']
    assert sha(plain) == '6ba310b63bb75067a2738519a01a843d9998bb4276a1dec5eaf403bc7b270c16'
    fields, native_proof = recover_schema(json.loads(inputs['sort_evidence'].read_bytes()))
    controls = cross_check_qg(fields, json.loads(inputs['qg_original'].read_bytes()),
                              json.loads(inputs['qg_definitions'].read_bytes()))
    retained = {row['id']: row for row in evidence['target_row_candidates']}
    rows = []
    for ident in TARGETS:
        candidate = retained[ident]
        assert bytes.fromhex(candidate['row_hex']) == plain[candidate['row_offset']:candidate['row_end']]
        row = bound_row(plain, fields, ident, candidate['row_offset'],
                        candidate['row_end'], candidate['sha256'])
        rows.append(dict(id=ident, **row, next_row_offset=candidate['row_end']))
    after = {name: reference(path) for name, path in inputs.items()}
    assert before == after, '只读输入在探测期间变化'
    result = dict(schema='original-wood-buff-schema-reuse-v1',
                  method='复用外观静态反射与原字段哈希序；轻功已知行交叉后只解析木系三行。',
                  inputs=before, native_sources={
                      'exe': reference(reflection.s.EXE_PATH),
                      'saved_text': reference(reflection.s.DUMP_PATH),
                      'saved_text_map': reference(reflection.s.MAP_PATH)},
                  registration=native_proof, field_order=fields, qg_cross_check=controls,
                  wood_member=evidence['member']['path'], rows=rows,
                  findings=['764017 的 dwBehaviorID 字段为 764015；九个 QS 回调均为空。',
                            '764001 原名树苗跑步，764002 原名树人宝宝跑步；两者 dwBehaviorID 均为 0。',
                            '三行 Group 各等于自身 ID，Level=1、MaxStack=1、Param=0；固定类别全零，CategoryArray 为空。'],
                  unknowns=['764015 的 BuffBehavior 内容不在本次解析范围，不能由其编号断言玩法效果。',
                            '回调为空不排除原生处理、BuffBehavior 或其他表的作用。',
                            '广播字段 eBcType 仅保留原始四字节值，枚举标签未解释。',
                            '未测量运行时效果，不由 Buff 名称推定移速、持续时间或捕获结算。'],
                  validation=dict(field_count=34, wood_rows=3,
                                  qg_rows=len(controls['checked_rows']),
                                  qg_named_definitions=controls['named_definition_controls'],
                                  qg_expressions=controls['expression_controls'],
                                  exact_row_end_and_sha256=True, inputs_unchanged=True),
                  probe=reference(Path(__file__).resolve()))
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(output=str(OUT), bytes=OUT.stat().st_size,
                          validation=result['validation'],
                          rows=[dict(id=row['id'], name=row['fields']['sName'],
                                     behavior=row['fields']['dwBehaviorID']) for row in rows]),
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
