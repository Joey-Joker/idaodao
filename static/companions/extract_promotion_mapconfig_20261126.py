"""从原包恢复MapConfig全部记录及六个晋升路径；只写独立证据。"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import struct
import sys

sys.dont_write_bytecode = True
import extract_child_combined_behavior as source
from parse_skill_logical_source import Reader

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
OUT = HERE / 'partner_promotion_event_sources_20261126'
MEMBER = 'Cache/Data/Table/MapConfig.bin'
TARGETS = set(range(517173, 517179))
SCALARS = {'0x70bf50': 'i', '0x70c1c0': 'B', '0x6dadf0': 'i'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class MapReader(Reader):
    def value(self, field):
        if field['constructor'] == '0x6dadf0':
            return self.scalar('i')
        return super().value(field)


def string_bytes(value):
    raw = value.encode('utf8')
    extra = next(n for n in range(4) if len(raw) < (1 << (6 + 8 * n)))
    return bytes([(3 - extra) * 64 + (len(raw) & 63)]) + (len(raw) >> 6).to_bytes(extra, 'little') + raw


def record_bytes(fields, row):
    output = bytearray(struct.pack('<H', len(fields)))
    for field in fields:
        value = row[field['field']]
        ctor = field['constructor']
        if ctor in SCALARS:
            output.extend(struct.pack('<' + SCALARS[ctor], value))
        elif ctor == '0x70c440':
            output.extend(string_bytes(value))
        elif ctor == '0x76bac0':
            output.extend(struct.pack('<I', len(value)))
            for item in value:
                output.extend(struct.pack('<i', item))
        else:
            raise ValueError('Unestablished MapConfig codec: ' + ctor)
    return bytes(output)


def main():
    OUT.mkdir(exist_ok=True)
    with source.ARCHIVE.open('rb') as handle:
        header = struct.unpack('<III', handle.read(12))
        assert header == (0x1a434653, 4, 11011), header
        index_raw = handle.read(header[2] * 12)
        assert sha(index_raw) == source.INDEX_SHA
        encoded, member = source.fetch(handle, dict(struct.iter_unpack('<QI', index_raw)), MEMBER)
    assert member['length_offset'] == 160573603
    assert member['frame_sha256'] == 'c6a201d1325189af3fa94b3267c699678423bee897a4f8df11932609f2124106'
    prefix = bytes([len('MapConfigTable')]) + b'MapConfigTable'
    assert encoded.startswith(prefix)
    ciphertext = encoded[len(prefix) + 384:]
    # CBC的第二块起不依赖IV。首块不作为已恢复原文输出。
    plain = source.AES.new(source.KEY, source.AES.MODE_CBC, iv=bytes(16)).decrypt(ciphertext)
    padding = plain[-1]
    assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding]) * padding
    raw = plain[:-padding]
    expected_prefix = prefix + prefix
    assert raw[16:30] == expected_prefix[16:]
    inferred_iv = bytes(a ^ b for a, b in zip(raw[:16], expected_prefix[:16]))
    assert inferred_iv == b'993124928MapConf'
    fields = []
    registrations = source.native_schema(0x4b3d520, 0x4b41eb4)
    assert len(registrations) == 76
    for field in registrations[2:]:
        if fields and field['field'] == fields[-1]['field']:
            continue
        fields.append(dict(field, ordinal=len(fields)))
    assert len(fields) == 70
    reader = MapReader(raw, 30)
    reader.count(1)
    assert reader.scalar('I') == 1487
    rows = []
    for ordinal in range(1487):
        row = reader.record(fields)
        start, end = row['offset'], row['offset'] + row['length']
        assert record_bytes(fields, row['fields']) == raw[start:end], (ordinal, start)
        rows.append(dict(ordinal=ordinal, **row))
    footer_start = reader.offset
    reader.prefix('GameObj')
    reader.count(2)
    assert reader.string() == 'Data.Table.MapConfig'
    flags = reader.scalar('I')
    assert flags == 0x200400 and reader.offset == len(raw)
    by_id = {row['fields']['m_dwMapId']: row for row in rows}
    assert len(by_id) == len(rows)
    captures = []
    bindings = [('map_id', 'm_dwMapId'), ('name', 'm_strName'), ('root_dir', 'm_strRootDir'),
                ('config_subdir', 'm_strConfigSubDir'), ('prmt_id', 'm_dwPrmtId')]
    for relative in ('static/dungeons/map_config_runtime_20261031_090206.json',
                     'static/dungeons/drop_rules/runtime_20261101_004223_d80a8e/map_config.json'):
        captured_raw = (CORE / relative).read_bytes()
        captured = json.loads(captured_raw)
        mapping = captured.get('map_config', captured)
        for old_row in mapping['rows']:
            actual = by_id[old_row['map_id']]['fields']
            for old_key, key in bindings:
                assert old_row[old_key] == actual[key], (relative, old_row['map_id'], key)
        captures.append(dict(file=relative, sha256=sha(captured_raw),
            reported_count=mapping['count'], compared_rows=len(mapping['rows']), compared_fields=bindings))
    prior_raw = (OUT / 'evidence.json').read_bytes()
    prior = json.loads(prior_raw)
    candidates = {item['map_id']: item for item in prior['designer_candidates']}
    targets = []
    for mid in sorted(TARGETS):
        row = by_id[mid]
        values = row['fields']
        path = f"Data\\Server\\{values['m_strRootDir']}\\{values['m_strConfigSubDir']}\\DesignerStats.xml"
        candidate = candidates[mid]
        assert source.path_hash(path) == source.path_hash(candidate['path'])
        designer_raw = (OUT / candidate['file']).read_bytes()
        assert sha(designer_raw) == candidate['sha256']
        targets.append(dict(map_id=mid, name=values['m_strName'], path=path,
            row_offset=row['offset'], row_bytes=row['length'], row_sha256=row['sha256'],
            field_spans={key: row['spans'][key] for key in ('m_dwMapId', 'm_strRootDir', 'm_strConfigSubDir')},
            designer_file=candidate['file'], designer_sha256=candidate['sha256'],
            designer_points=len(candidate['points']),
            status='original_MapConfig_binding_and_exact_package_path_verified'))
    body_file = OUT / 'mapconfig_known_body_20261126.bin'
    body_file.write_bytes(raw[16:])
    schema_bytes = source.reflection.s.rd(0x4b3d520, 0x4b41eb4 - 0x4b3d520)
    assert len(schema_bytes) == 0x4b41eb4 - 0x4b3d520
    schema_file = OUT / 'mapconfig_schema_20261126.bin'
    schema_file.write_bytes(schema_bytes)
    for address in (0x4b3dd39, 0x4b3e2df):
        assert source.reflection.s.rd(address, 5) == bytes.fromhex('b804000000')
    iv_code = source.reflection.s.rd(0x6ddeb0, 0xad)
    assert len(iv_code) == 0xad
    iv_file = OUT / 'mapconfig_iv_format_20261126.bin'
    iv_file.write_bytes(iv_code)
    result = dict(schema='promotion-mapconfig-original-20261126-v1',
        method='原SFC字节、保留原反射代码、离线CBC与全表往返校核；无游戏/正式服务启动或生产源码修改',
        archive=dict(path=str(source.ARCHIVE), header=header, index_sha256=sha(index_raw)),
        member=dict(**member, encoded_bytes=len(encoded), encoded_sha256=sha(encoded),
            signature_bytes=384, signature_sha256=sha(encoded[len(prefix):len(prefix) + 384])),
        plaintext=dict(known_start=16, known_bytes=len(raw) - 16, known_sha256=sha(raw[16:]),
            file=body_file.name, padding=padding, table_fields_offset=30, rows_offset=36,
            footer_offset=footer_start, footer_flags=flags, parsed_end=reader.offset),
        iv=dict(native_rule='6DDEB0: zero16; format %llu%s using6DDC40 type metadata and class; copy min16',
            native_file=iv_file.name, native_start='0x6ddeb0', native_bytes=len(iv_code), native_sha256=sha(iv_code),
            inferred_hex=inferred_iv.hex(), inferred_metadata_integer=993124928,
            inference='由外部类名及重复内部类名前16字节推导；未独立重算原类型元数据值。首16字节不当作已恢复原文。'),
        reflection=dict(start='0x4b3d520', end='0x4b41eb4', bytes=len(schema_bytes),
            file=schema_file.name, sha256=sha(schema_bytes), registrations=registrations, fields=fields,
            enums='两处原注册分别于4B3DD39/4B3E2DF明确使用4字节；全表每行70字段及往返一致',
            transport_vector='同一constructor/field_va连续注册两次，合并为单个int向量；全表边界与往返验证'),
        rows_count=len(rows), row_roundtrips=len(rows), historical_captures=captures,
        vector_sizes={f['field']: dict(Counter(len(row['fields'][f['field']]) for row in rows))
                      for f in fields if f['constructor'] == '0x76bac0'},
        prior_evidence=dict(file='evidence.json', sha256=sha(prior_raw)),
        targets=targets, rows=rows,
        limits=['CBC首块未独立恢复，RSA签名未验证；后续原文不依赖IV。',
                '六条原MapConfig行与原加载器路径格式已建立绑定，替代此前仅路径候选结论。',
                '地图路径绑定不提供服务端阶段调度、NPC生成时机或事件完成条件。'])
    output = OUT / 'mapconfig_full_20261126.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    summary = dict(rows=len(rows), roundtrips=len(rows), historical_rows=sum(c['compared_rows'] for c in captures),
        target_bindings=[dict(map_id=t['map_id'], path=t['path'], points=t['designer_points']) for t in targets],
        known_body_sha256=sha(raw[16:]), result_file=output.name, result_sha256=sha(output.read_bytes()))
    (OUT / 'mapconfig_full_20261126.txt').write_text(
        '原MapConfig全表1487行、70字段、1487次逐行字节往返通过。\n'
        + json.dumps(summary, ensure_ascii=False, indent=2) + '\n' + '\n'.join(result['limits']) + '\n', encoding='utf8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
