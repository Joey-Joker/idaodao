"""Extract original SkillLogical rows reachable from partner AI actions."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from compression import zstd
from Crypto.Cipher import AES

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ARCHIVE = ROOT.parents[1] / 'SFC' / 'TableBin.sfc'
AI_SOURCE = HERE / 'companion_combat_sources_20261123.json'
LOOKUP = HERE / 'companion_skill_lookup_20261123.json'
OUTPUT = HERE / 'partner_ai_skill_resources_20261124.json'
INDEX_SHA = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
ADDITIONAL_TABLES = {
    'Data.Table.SkillLogical.SkillLogical_PartnerEquip': dict(
        archive_member='Cache\\Data\\Table\\SkillLogical\\SkillLogical_PartnerEquip.bin',
        archive_length_offset=386472463,
        frame_sha256='d4c5d809072a7b450206b6f321778645363d8e6403299ed5e0c20908dc295fe6',
        decrypted_sha256='0c0f603ef0de019c1531443355c88d365075c08b7d189a61c9651bbdb8160606',
        row_count=279),
}

sys.path.insert(0, str(ROOT / 'static' / 'mall' / 'fashion_resources'))
from parse_skill_logical_source import Reader, schema


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.replace('/', '\\').upper().encode('ascii'):
        value = (value * 67 + byte) & 0xffffffffffffffff
    return value


def literal_cast_skills(function):
    if function is None:
        return []
    result = []
    for frame in function['frames']:
        if frame['conditions']:
            continue
        for operation in frame['operations']:
            args = operation['arguments']
            if (operation['operation_name'] == 'CastSkill' and len(args) >= 3
                    and args[0] == dict(flag=1, value='EventSource')
                    and args[1] in (dict(flag=1, value='EventTarget'), dict(flag=1, value='EventSource'))
                    and args[2]['flag'] == 0 and args[2]['value'].isdecimal()):
                result.append(int(args[2]['value']))
    return result


def references(fields):
    return [*fields['m_kSubSkillsArray'], *literal_cast_skills(fields['LogicFunc'])]


def parse_table(raw, name, expected_rows):
    reader = Reader(raw)
    reader.prefix('stSkillLogicalTable')
    reader.prefix('stSkillLogicalTable')
    reader.count(1)
    count = reader.scalar('I')
    if count != expected_rows:
        raise ValueError(f'{name}: expected {expected_rows} rows, got {count}')
    field_schema = schema()
    rows = {}
    for ordinal in range(count):
        row = reader.record(field_schema)
        skill = row['fields']['m_nSkillID']
        value = dict(table=name, ordinal=ordinal, offset=row['offset'], length=row['length'],
                     sha256=row['sha256'], spans=row['spans'], fields=row['fields'])
        previous = rows.get(skill)
        if previous is not None and previous['sha256'] != value['sha256']:
            raise ValueError(f'{name}: duplicate skill id with different source rows: {skill}')
        rows[skill] = value
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    if reader.scalar('I') != 0:
        raise ValueError(f'{name}: split-table footer changed')
    reader.prefix('GameObj')
    reader.count(2)
    if reader.string() != name or reader.scalar('I') != 0x400 or reader.offset != len(raw):
        raise ValueError(f'{name}: original footer mismatch')
    return rows


def decode_table(stream, index, name, metadata):
    member = 'Cache\\' + name.replace('.', '\\') + '.bin'
    offset = index[path_hash(member)]
    if offset != metadata['archive_length_offset'] or member != metadata['archive_member']:
        raise ValueError(f'{name}: archive index changed')
    stream.seek(offset)
    size, = struct.unpack('<I', stream.read(4))
    frame = stream.read(size)
    if sha256(frame).hexdigest() != metadata['frame_sha256']:
        raise ValueError(f'{name}: compressed frame changed')
    encoded = zstd.ZstdDecompressor().decompress(frame, max_length=8 * 1024 * 1024)
    prefix = encoded[:encoded[0] + 1]
    if not prefix or len(prefix) != prefix[0] + 1:
        raise ValueError(f'{name}: original member prefix changed')
    encrypted = encoded[len(prefix) + 384:]
    plain = AES.new(KEY, AES.MODE_CBC, iv=(b'0' + prefix[1:]).ljust(16, b'\0')[:16]).decrypt(encrypted)
    padding = plain[-1]
    if not 1 <= padding <= 16 or plain[-padding:] != bytes([padding]) * padding:
        raise ValueError(f'{name}: invalid source padding')
    raw = plain[:-padding]
    if sha256(raw).hexdigest() != metadata['decrypted_sha256']:
        raise ValueError(f'{name}: decrypted table changed')
    return raw, dict(member=member, archive_offset=offset, compressed_bytes=size,
                      frame_sha256=sha256(frame).hexdigest(), decrypted_bytes=len(raw),
                      decrypted_sha256=sha256(raw).hexdigest())


def main():
    ai_data = json.loads(AI_SOURCE.read_text(encoding='utf-8'))
    old = json.loads(LOOKUP.read_text(encoding='utf-8'))
    roots_by_ai = {
        ai_id: sorted({skill for action in ai['actions'] for skill in action['params']})
        for ai_id, ai in ai_data['partner_ai'].items()
    }
    roots = set().union(*(set(values) for values in roots_by_ai.values()))
    source_rows = {}
    table_evidence = {}
    if set(old['tables']) & set(ADDITIONAL_TABLES):
        raise ValueError('additional SkillLogical source is already in the base lookup')
    with ARCHIVE.open('rb') as stream:
        if struct.unpack('<III', stream.read(12)) != (0x1a434653, 4, 11011):
            raise ValueError('Original TableBin.sfc header changed')
        raw_index = stream.read(11011 * 12)
        index_sha = sha256(raw_index).hexdigest()
        if index_sha != INDEX_SHA:
            raise ValueError('Original TableBin.sfc index changed')
        index = dict(struct.iter_unpack('<QI', raw_index))
        for name, metadata in {**old['tables'], **ADDITIONAL_TABLES}.items():
            raw, evidence = decode_table(stream, index, name, metadata)
            table_evidence[name] = evidence
            for skill, row in parse_table(raw, name, metadata['row_count']).items():
                if skill in source_rows and source_rows[skill]['sha256'] != row['sha256']:
                    raise ValueError(f'duplicate skill id has different original rows: {skill}')
                source_rows[skill] = row

    resolved_roots = roots & source_rows.keys()
    unresolved_roots = sorted(roots - resolved_roots)
    queue = list(sorted(resolved_roots))
    selected = set()
    unresolved_edges = set()
    while queue:
        skill = queue.pop()
        if skill in selected:
            continue
        row = source_rows.get(skill)
        if row is None:
            saved = old['skills'].get(str(skill))
            if saved is None:
                unresolved_edges.add(skill)
                continue
            fields = saved['fields']
            selected.add(skill)
            queue.extend(references(fields))
            continue
        selected.add(skill)
        queue.extend(references(row['fields']))

    retained = {}
    for skill in sorted(selected):
        row = source_rows.get(skill)
        if row is None:
            saved = old['skills'][str(skill)]
            retained[str(skill)] = dict(
                source_table=saved['source_table'], record_ordinal_zero_based=saved['record_ordinal_zero_based'],
                offset=saved['offset'], length=saved['length'], sha256=saved['sha256'],
                field_byte_spans=saved['field_byte_spans'], fields=saved['fields'],
                retained_lookup=True)
        else:
            retained[str(skill)] = dict(
                source_table=row['table'], record_ordinal_zero_based=row['ordinal'],
                offset=row['offset'], length=row['length'], sha256=row['sha256'],
                field_byte_spans={name: [start, end] for name, (start, end) in row['spans'].items()},
                fields=row['fields'])

    result = dict(
        schema='partner-ai-skill-resources-original-v1',
        created_date='2026-11-24',
        scope='原伙伴AI动作技能及其原声明子技能、无条件字面CastSkill闭包；解析companion_skill_lookup登记的16张SkillLogical表及本脚本固定校验的PartnerEquip表。',
        source=dict(path=str(ARCHIVE), index_sha256=index_sha,
                    ai_tree_sha256=sha256(AI_SOURCE.read_bytes()).hexdigest(),
                    existing_lookup_sha256=sha256(LOOKUP.read_bytes()).hexdigest(),
                    tables=table_evidence),
        action_roots_by_ai=roots_by_ai,
        unresolved_action_roots=unresolved_roots,
        unresolved_dependency_ids=sorted(unresolved_edges),
        skills=retained)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(action_roots=len(roots), recovered_action_roots=len(resolved_roots),
                          unresolved_action_roots=unresolved_roots, dependency_rows=len(retained),
                          unresolved_dependency_ids=sorted(unresolved_edges), output_bytes=OUTPUT.stat().st_size),
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
