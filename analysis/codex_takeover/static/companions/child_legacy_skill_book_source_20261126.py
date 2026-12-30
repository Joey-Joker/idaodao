"""仅核查两本旧书指向的当前完整ChildSkill原成员，不接入生产。"""
from collections import Counter
from hashlib import sha256
import json
import mmap
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

from compression import zstd

HERE = Path(__file__).resolve().parent
BUSINESS = HERE.parents[1]
sys.path.insert(0, str(BUSINESS))
from static.mall.decode_common_reward_ptt_20261112 import Reader, path_hash

OUT = HERE / 'child_legacy_skill_book_source_20261126'
BOOKS = HERE / 'child_mall_skill_books_original_20261119.json'
PROGRESSION = HERE / 'child_skill_progression_original_20261119.json'
ARCHIVE = BUSINESS.parents[1] / 'SFC/TableBin.sfc'
MEMBER = 'Cache/Data/Table/Child/ChildSkillTable.bin'
INDEX_SHA = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
FRAME_SHA = '1bfb594ce2e6f4cabd7633042d84d7ec3fc178575eae93f1c3dd309ca339300f'
MEMBER_SHA = '33c437e081d0e12462000a492a428e101ab120cef9a80285d3274139d0b19f4c'
PAIRS = ((1083303, 30301), (1083306, 30601))
FIELDS = [
    ('mShiMeiSkillIDName', 'qstring'), ('mShiMeiSkillID', 'i32'),
    ('mShiMeiSkillLvGroupIDName', 'qstring'), ('mShiMeiSkillLvGroupID', 'i32'),
    ('mShiMeiSkillLv', 'i32'), ('mActorSkillID', 'i32'), ('mEquipAdditionalID', 'i32'),
    ('mUpGradeExp', 'i32'), ('mSuiYinExpend', 'i32'),
    ('mItemExpendArray', 'vector'), ('mItemNumExpendArray', 'vector'),
    ('mTupoItemExpendArray', 'vector'), ('mTupoItemNumExpendArray', 'vector'),
    ('mSkillBookItemId', 'i32'), ('mCollectValue', 'i32'),
    ('mTips', 'qstring'), ('mAdditionTips', 'qstring'), ('fAttrTransRatio', 'float'),
]


def stamp(path):
    digest = sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(65536):
            digest.update(chunk)
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest.hexdigest())


def bounded_read(stream, at, size):
    stream.seek(at)
    parts = []
    while size:
        chunk = stream.read(min(size, 65536))
        assert chunk, ('truncated original source', stream.tell(), size)
        parts.append(chunk)
        size -= len(chunk)
    return b''.join(parts)


def encode_field(kind, value):
    if kind == 'qstring':
        body = value.encode('utf8')
        extra = next(i for i in range(4) if len(body) < 1 << (6 + 8 * i))
        return bytes([((3 - extra) << 6) | (len(body) & 63)]) + (len(body) >> 6).to_bytes(extra, 'little') + body
    if kind == 'vector':
        return struct.pack('<I' + 'i' * len(value), len(value), *value)
    return struct.pack('<f' if kind == 'float' else '<i', value)


def parse_member(raw):
    assert sha256(raw).hexdigest() == MEMBER_SHA
    reader = Reader(raw)
    assert reader.qname() == reader.qname() == 'QSShiMeiSkillTable'
    assert reader.number('<H') == 1
    assert reader.number('<I') == 1120
    rows = []
    for ordinal in range(1120):
        start = reader.pos
        assert reader.number('<H') == 18
        fields, spans = {}, {}
        for name, kind in FIELDS:
            at = reader.pos
            fields[name] = reader.number('<f') if kind == 'float' else reader.field(kind)
            spans[name] = [at, reader.pos]
        body = raw[start:reader.pos]
        rebuilt = struct.pack('<H', 18) + b''.join(encode_field(kind, fields[name]) for name, kind in FIELDS)
        assert rebuilt == body, ('original row roundtrip', ordinal)
        rows.append(dict(ordinal_zero_based=ordinal, member_span=[start, reader.pos],
                         sha256=sha256(body).hexdigest(), fields=fields, field_byte_spans=spans))
    records_end = reader.pos
    assert reader.qname() == 'GameObj'
    assert reader.number('<H') == 2
    assert reader.field('qstring') == 'Data.Table.Child.ChildSkillTable'
    assert reader.number('<I') == 1024
    assert reader.pos == len(raw)
    assert len({r['fields']['mShiMeiSkillID'] for r in rows}) == 1120
    return rows, dict(offset=records_end, bytes=len(raw) - records_end,
        hex=raw[records_end:].hex(), class_name='GameObj', field_count=2, flags=1024,
        consumed_all_member_bytes=True, split_table_base_present=False, external_split_references=[])


def compare_xml(rows, raw):
    root = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
    assert root.attrib == dict(ObjName='Data.Table.Child.ChildSkillTable', Version='1')
    assert [node.tag for node in root] == ['QSShiMeiSkillTable', 'GameObj']
    assert root.find('./GameObj').attrib == dict(mName='Data.Table.Child.ChildSkillTable',
        mFullName='Data.Table.Child.ChildSkillTable', mFlags='1024')
    original = root.findall('./QSShiMeiSkillTable/mSkills/mSkills')
    assert len(original) == len(rows) == 1120
    for native, node in zip(rows, original, strict=True):
        for name, kind in FIELDS:
            value = native['fields'][name]
            if kind == 'vector':
                expected = [int(child.attrib['v']) for child in node.findall(name + '/' + name)]
                assert value == expected, (native['ordinal_zero_based'], name)
            elif kind == 'qstring':
                normalized = value.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
                normalized = normalized.replace(chr(10), ' ').replace(chr(9), ' ')
                assert normalized == node.attrib[name], (native['ordinal_zero_based'], name)
            elif name in node.attrib:
                expected = float(node.attrib[name]) if kind == 'float' else int(node.attrib[name])
                assert encode_field(kind, value) == encode_field(kind, expected), (native['ordinal_zero_based'], name)
            else:
                assert value == 0, ('omitted XML attribute must match explicit original zero', name)
    return len(original)


def exact_book_rows(path):
    result = {}
    with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for tid, group in PAIRS:
            marker = ('"' + str(tid) + '": {').encode('ascii')
            hit = data.find(marker)
            assert hit >= 0 and data.find(marker, hit + len(marker)) < 0
            start = hit + len(marker) - 1
            at, depth, quoted, escaped = start, 0, False, False
            while at < len(data):
                byte = data[at]
                if quoted:
                    if escaped:
                        escaped = False
                    elif byte == 92:
                        escaped = True
                    elif byte == 34:
                        quoted = False
                elif byte == 34:
                    quoted = True
                elif byte == 123:
                    depth += 1
                elif byte == 125:
                    depth -= 1
                    if depth == 0:
                        break
                at += 1
            assert depth == 0 and at - start < 65536
            raw = data[start:at + 1]
            row = json.loads(raw)
            assert row['id'] == tid and row['other_effect'] == f'LearnChildSkill({group})'
            assert f'CanLearnChildSkill({group})~=true' in row['condition']
            result[str(tid)] = dict(item=row, requested_group=group,
                original_source=dict(path=str(path), json_pointer=f'/items/{tid}',
                    byte_span=[start, at + 1], sha256=sha256(raw).hexdigest()))
    return result


def audit():
    books = json.loads(BOOKS.read_bytes())
    metadata = books['skill_table']
    xml_path = (BUSINESS / metadata['path']).resolve()
    with xml_path.open('rb') as stream:
        xml = bounded_read(stream, metadata['offset'], metadata['length'])
    assert sha256(xml).hexdigest() == metadata['sha256']
    item_path = BUSINESS / books['item_source']['path']
    assert stamp(item_path)['sha256'] == books['item_source']['sha256']
    protected_paths = [BOOKS, PROGRESSION, item_path, HERE / 'child_mall_passive_rank_rows_20261119.json',
        HERE / 'child_combined_book_original_20261123.json', HERE / 'extract_combined_book.py',
        HERE / 'extract_child_resources.py', HERE / 'extract_companion_combat.py',
        BUSINESS / 'child_skill_books.py', BUSINESS / 'child_skill_progression.py']
    before = [stamp(path) for path in protected_paths]
    with ARCHIVE.open('rb') as stream:
        assert struct.unpack('<III', bounded_read(stream, 0, 12)) == (0x1a434653, 4, 11011)
        index = bounded_read(stream, 12, 11011 * 12)
        assert sha256(index).hexdigest() == INDEX_SHA
        matches = [at for key, at in struct.iter_unpack('<QI', index) if key == path_hash(MEMBER)]
        assert matches == [249847390]
        frame_size, = struct.unpack('<I', bounded_read(stream, matches[0], 4))
        assert frame_size == 16446
        frame = bounded_read(stream, matches[0] + 4, frame_size)
    assert sha256(frame).hexdigest() == FRAME_SHA
    raw = zstd.decompress(frame)
    rows, tail = parse_member(raw)
    xml_checked = compare_xml(rows, xml)
    progression = json.loads(PROGRESSION.read_bytes())
    projected = []
    for row in rows:
        f = row['fields']
        projected.append([f['mShiMeiSkillID'], f['mShiMeiSkillLvGroupID'], f['mUpGradeExp'], f['mSuiYinExpend'],
            [list(pair) for pair in zip(f['mItemExpendArray'], f['mItemNumExpendArray'], strict=True)],
            [list(pair) for pair in zip(f['mTupoItemExpendArray'], f['mTupoItemNumExpendArray'], strict=True)],
            f['mCollectValue']])
    assert projected == progression['ranks']
    by_skill = {r['fields']['mShiMeiSkillID']: r for r in rows}
    for key, book in books['books'].items():
        assert by_skill[book['skill_id']]['fields']['mSkillBookItemId'] == int(key)
    selected = exact_book_rows(item_path)
    for key, book in selected.items():
        target = book['requested_group']
        hits = dict(skill_id=[r['ordinal_zero_based'] for r in rows if r['fields']['mShiMeiSkillID'] == target],
                    group_id=[r['ordinal_zero_based'] for r in rows if r['fields']['mShiMeiSkillLvGroupID'] == target],
                    book_id=[r['ordinal_zero_based'] for r in rows if r['fields']['mSkillBookItemId'] == int(key)])
        assert not any(hits.values())
        book['original_row_matches'] = hits
        book['listed_in_current_nine_book_snapshot'] = key in books['books']
    groups = Counter(r['fields']['mShiMeiSkillLvGroupID'] for r in rows)
    assert len(groups) == 29
    assert [stamp(path) for path in protected_paths] == before
    return dict(schema='child-legacy-skill-book-source-20261126-v1',
        conclusion='当前完整原ChildSkill成员缺少30301/30601；没有读错分表或遗漏可用映射的证据，不应修补或借用其他组。',
        inputs=before, original_xml=dict(path=str(xml_path), **{k: v for k, v in metadata.items() if k != 'path'}),
        archive=dict(path=str(ARCHIVE), member=MEMBER, path_hash=hex(path_hash(MEMBER)),
            index_sha256=INDEX_SHA, unique_index_match=True, length_field_offset=249847390,
            frame_offset=249847394, compressed_bytes=frame_size, compressed_sha256=FRAME_SHA,
            decompressed_bytes=len(raw), decompressed_sha256=MEMBER_SHA, directly_serialized=True, aes_decryption=False),
        field_order=FIELDS, table_footer=tail, books=selected, group_counts=dict(sorted(groups.items())),
        validation=dict(original_rows=1120, original_groups=29, original_fields_per_row=18,
            original_rows_reencoded_identically=1120, xml_rows_field_compared=xml_checked,
            progression_rows_identical=1120, current_book_positive_controls=9,
            exact_member_only=True, full_archive_scan=False, adjacent_tables_opened=0,
            production_modified=False, old_evidence_modified=False, source_inputs_unchanged=True,
            maximum_physical_read=65536, target_starts=0, service_starts=0, gm_starts=0, ghidra_starts=0),
        remaining_boundary='两书旧脚本仍引用不存在的当前等级组；缺少可供学习、成长、装配的原等级行及其原属性引用。当前载体内没有资源补法；若未来提供同版本权威补丁表，可仅核其30301/30601完整行。此次不追邻表、不据文案推导数值。'), xml, raw, rows


def main():
    report, xml, raw, rows = audit()
    if sys.argv[1:] == ['--verify']:
        stored = json.loads((OUT / 'evidence.json').read_bytes())
        assert stored == json.loads(json.dumps(report, ensure_ascii=False))
        assert (OUT / 'ChildSkillTable.original.xml').read_bytes() == xml
        assert (OUT / 'ChildSkillTable.member.bin').read_bytes() == raw
        assert json.loads((OUT / 'original_rows.json').read_bytes()) == rows
        manifest = json.loads((OUT / 'manifest.json').read_bytes())
        assert all(stamp(Path(item['path'])) == item for item in manifest['files'])
        print(json.dumps(dict(verification='passed', **report['validation']), ensure_ascii=False))
        return
    assert not sys.argv[1:]
    OUT.mkdir(exist_ok=True)
    for name, body in [('ChildSkillTable.original.xml', xml), ('ChildSkillTable.member.bin', raw)]:
        with (OUT / name).open('xb') as stream:
            stream.write(body)
    for name, value in [('evidence.json', report), ('original_rows.json', rows)]:
        with (OUT / name).open('x', encoding='utf8') as stream:
            print(json.dumps(value, ensure_ascii=False, indent=2), file=stream)
    lines = [
        '两本旧师妹技能书当前原资源核查（2026-11-26）', '', report['conclusion'], '',
        '1083303《青梅·伤》原脚本LearnChildSkill(30301)；1083306《青梅·卸》原脚本LearnChildSkill(30601)。',
        '两书item_source与当前九书快照记录的SHA一致；精确JSON源跨度、原condition/other_effect见evidence.json。未据文案重建技能。',
        'ChildSkill既有完整明文：'+str(report['original_xml']),
        '精确原SFC成员：'+MEMBER+'，长度字段249847390，frame249847394，16446bytes。',
        'Zstd后419290bytes，SHA256='+MEMBER_SHA+'；直接序列化，不是AES加密载荷。',
        'QSShiMeiSkillTable表头声明1120条；1120条18字段逐行重新编码均与原字节相同，并与完整明文逐字段相同；成长快照1120投影逐项一致。',
        '原成员读完1120行后直接是GameObj（2字段，表名Data.Table.Child.ChildSkillTable、flags1024），随即到达文件尾；无QSSplitTableBase或外部分表引用。',
        '29组计数：'+str(report['group_counts']),
        '按原skill ID、原group ID和原mSkillBookItemId三路核对，两书全部零行；九本现行书的原book→skill绑定全部正向核实。', '',
        '最小处置：保留两书当前拒绝学习且不消耗的契约。没有可据此交付的生产补丁；不借用301/302/304/305组，不从旧书提示文字生成数值。',
        report['remaining_boundary'], '',
        '范围：仅原SFC索引和一个精确成员、元数据给出的完整明文段与其既有快照；未扫全包、未开相邻表。生产、共享、旧交付均未写。未启动客户端、服务、GM或Ghidra。', '',
        '复现：E:/Python315/python.exe -B static/companions/child_legacy_skill_book_source_20261126.py --verify',
    ]
    with (OUT / 'findings.txt').open('x', encoding='utf8') as stream:
        print(chr(10).join(lines), file=stream)
    result = dict(evidence=str(OUT / 'evidence.json'), **report['validation'])
    with (OUT / 'run.log').open('x', encoding='utf8') as stream:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=stream)
    files = [Path(__file__).resolve(), *sorted(OUT.iterdir())]
    with (OUT / 'manifest.json').open('x', encoding='utf8') as stream:
        print(json.dumps(dict(files=[stamp(path) for path in files]), ensure_ascii=False, indent=2), file=stream)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
