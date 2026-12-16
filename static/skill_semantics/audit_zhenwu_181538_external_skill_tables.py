"""Scan current TableBin skill tables outside the Zhenwu school tables."""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent
FASHION = STATIC / 'mall/fashion_resources'
sys.path.insert(0, str(STATIC))
sys.path.insert(0, str(FASHION))
from mall.decode_common_reward_ptt_20261112 import path_hash
from parse_skill_logical_source import Reader as LogicalReader, schema as logical_schema
import parse_youyu_fixed_original_behaviors as behavior_reader

ARCHIVE = HERE.parents[3] / 'SFC/TableBin.sfc'
REPORT = HERE / 'zhenwu_181538_external_skill_tables_audit.json'
LOGICAL_NAME_INVENTORY = STATIC / 'calendar/resources_collectskill_logical_names.json'
INDEX_SHA256 = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
AES_KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
TARGET_BUFF = 181538
TARGET_SKILLS = (18108001, 18108005)


class BehaviorParseFailure(ValueError):
    def __init__(self, cause, parsed_rows, failed_row_index, failed_offset):
        super().__init__(f'{type(cause).__name__}: {cause}')
        self.parsed_rows = parsed_rows
        self.failed_row_index = failed_row_index
        self.failed_offset = failed_offset


def archive_index(stream):
    if struct.unpack('<III', stream.read(12)) != (0x1a434653, 4, 11011):
        raise ValueError('Current TableBin header changed')
    raw = stream.read(11011 * 12)
    digest = sha256(raw).hexdigest()
    if digest != INDEX_SHA256:
        raise ValueError('Current TableBin index SHA-256 changed: ' + digest)
    entries = dict(struct.iter_unpack('<QI', raw))
    if len(entries) != 11011:
        raise ValueError('TableBin index contains duplicate path hashes')
    return entries, digest


def member(stream, entries, object_name, cached):
    path = ('Cache\\' if cached else '') + object_name.replace('.', '\\') + ('.bin' if cached else '.xml')
    key = path_hash(path)
    if key not in entries:
        return None
    offset = entries[key]
    stream.seek(offset)
    compressed_bytes, = struct.unpack('<I', stream.read(4))
    if not 0 < compressed_bytes <= 8 * 1024 * 1024:
        raise ValueError(f'Compressed member bound failed: {path} at {offset}')
    frame = stream.read(compressed_bytes)
    if len(frame) != compressed_bytes:
        raise ValueError(f'Partial compressed member: {path} at {offset}')
    carrier = zstd.ZstdDecompressor().decompress(frame, max_length=64 * 1024 * 1024)
    result = dict(object=object_name, path=path, archive_offset=offset,
                  compressed_bytes=compressed_bytes, compressed_sha256=sha256(frame).hexdigest(),
                  carrier_bytes=len(carrier), carrier_sha256=sha256(carrier).hexdigest())
    if cached:
        prefix = carrier[:carrier[0] + 1]
        iv = (b'0' + prefix[1:]).ljust(16, b'\0')[:16]
        decrypted = AES.new(AES_KEY, AES.MODE_CBC, iv=iv).decrypt(carrier[len(prefix) + 384:])
        padding = decrypted[-1]
        if not 1 <= padding <= 16 or decrypted[-padding:] != bytes([padding]) * padding:
            raise ValueError(f'AES padding mismatch: {path} at {offset}')
        raw = decrypted[:-padding]
        if not raw.startswith(prefix + prefix):
            raise ValueError(f'Cached table prefix mismatch: {path} at {offset}')
        result.update(plaintext_bytes=len(raw), plaintext_sha256=sha256(raw).hexdigest())
    else:
        raw = carrier
        result.update(xml_bytes=len(raw), xml_sha256=sha256(raw).hexdigest())
    return raw, result


def manifest_names(raw, root):
    names = [item.decode('ascii') for item in re.findall(rb'RefObj="([^"]+)"', raw)]
    prefix = root + '.'
    return sorted({name for name in names if name.startswith(prefix)})


def parse_logical(raw, object_name):
    reader = LogicalReader(raw)
    reader.prefix('stSkillLogicalTable')
    reader.prefix('stSkillLogicalTable')
    reader.count(1)
    row_count = reader.scalar('I')
    fields = logical_schema()
    rows = [reader.record(fields) for _ in range(row_count)]
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    if reader.scalar('I') != 0:
        raise ValueError('Nonempty logical split-table footer')
    reader.prefix('GameObj')
    reader.count(2)
    footer_name = reader.string()
    flags = reader.scalar('I')
    if footer_name != object_name or flags not in (0x400, 0x401) or reader.offset != len(raw):
        raise ValueError(f'Logical footer mismatch: {footer_name}, flags={flags}, end={reader.offset}/{len(raw)}')
    return rows, dict(footer_name=footer_name, footer_flags=flags, footer_end=reader.offset)


def parse_behavior(raw, object_name):
    header = LogicalReader(raw)
    header.prefix('stSkillBehaviorTable')
    header.prefix('stSkillBehaviorTable')
    header.count(2)
    header_version = header.scalar('I')
    row_count = header.scalar('I')
    rows_reader = behavior_reader.YouyuReader(raw, header.offset)
    rows = []
    for row_index in range(row_count):
        try:
            rows.append(rows_reader.record('skill'))
        except Exception as error:
            raise BehaviorParseFailure(error, rows, row_index, rows_reader.offset) from error
    footer = LogicalReader(raw, rows_reader.offset)
    footer.prefix('QSSplitTableBase')
    footer.count(1)
    if footer.scalar('I') != 0:
        raise ValueError('Nonempty behavior split-table footer')
    footer.prefix('GameObj')
    footer.count(2)
    footer_name = footer.string()
    flags = footer.scalar('I')
    if footer_name != object_name or flags not in (0x400, 0x401) or footer.offset != len(raw):
        raise ValueError(f'Behavior footer mismatch: {footer_name}, flags={flags}, end={footer.offset}/{len(raw)}')
    return rows, dict(header_version=header_version, footer_name=footer_name,
                      footer_flags=flags, footer_end=footer.offset)


def logical_hits(rows, object_name):
    hits = []
    for row in rows:
        fields = row['fields']
        skill_id = fields['m_nSkillID']
        cast_group = fields['m_nCastGroupID']
        subskills = fields['m_kSubSkillsArray']
        matched = {
            'row_skill_id': skill_id in TARGET_SKILLS,
            'cast_group_id': cast_group in TARGET_SKILLS,
            'subskill_ids': [value for value in subskills if value in TARGET_SKILLS],
        }
        if matched['row_skill_id'] or matched['cast_group_id'] or matched['subskill_ids']:
            hits.append(dict(table=object_name, row_id=skill_id, offset=row['offset'],
                             length=row['length'], sha256=row['sha256'],
                             cast_group_id=cast_group, cast_group_sn=fields['m_nCastGroupSN'],
                             subskill_ids=subskills, matches=matched,
                             behavior_id=fields['m_nBehaviorID']))
    return hits


def buff_actions(value):
    if isinstance(value, dict):
        if value.get('m_nBuffID') == TARGET_BUFF and '_serialized_offset' in value:
            yield value
        for key, child in value.items():
            if key != 'm_nBuffID':
                yield from buff_actions(child)
    elif isinstance(value, list):
        for child in value:
            yield from buff_actions(child)


def behavior_hits(rows, object_name):
    hits = []
    for row in rows:
        actions = list(buff_actions(row.get('mBehaviorElements', [])))
        if actions:
            hits.append(dict(table=object_name, row_id=row['mID'],
                             offset=row['_serialized_offset'], length=row['_serialized_bytes'],
                             sha256=row['_serialized_sha256'],
                             actions=[{key: action[key] for key in action
                                       if key.startswith('m_') or key in ('_serialized_offset',
                                           '_serialized_bytes', '_serialized_sha256')}
                                      for action in actions]))
    return hits


def scan_tables(stream, entries, object_names, kind):
    records, errors, hits = [], [], []
    for object_name in object_names:
        data = member(stream, entries, object_name, cached=True)
        if data is None:
            records.append(dict(object=object_name, indexed_cache_member=False))
            continue
        raw, source = data
        record = dict(indexed_cache_member=True, source=source)
        try:
            rows, metadata = (parse_logical(raw, object_name) if kind == 'logical'
                              else parse_behavior(raw, object_name))
        except Exception as error:
            record.update(parsed=False, error=f'{type(error).__name__}: {error}')
            if kind == 'behavior':
                raw_offsets = []
                marker = struct.pack('<I', TARGET_BUFF)
                start = 0
                while (offset := raw.find(marker, start)) >= 0:
                    raw_offsets.append(dict(offset=offset, context_hex=raw[max(0, offset - 12):offset + 16].hex()))
                    start = offset + 1
                if isinstance(error, BehaviorParseFailure):
                    prefix_rows = error.parsed_rows
                    record.update(parsed_prefix_rows=len(prefix_rows),
                                  failed_row_index=error.failed_row_index,
                                  failed_offset=error.failed_offset,
                                  raw_buff_id_181538_occurrences=raw_offsets)
                    hits.extend(behavior_hits(prefix_rows, object_name))
                else:
                    record['raw_buff_id_181538_occurrences'] = raw_offsets
            errors.append(dict(table=object_name, error=record['error'],
                               plaintext_sha256=source['plaintext_sha256'],
                               parsed_prefix_rows=record.get('parsed_prefix_rows', 0),
                               failed_row_index=record.get('failed_row_index'),
                               failed_offset=record.get('failed_offset'),
                               raw_buff_id_181538_occurrences=record.get('raw_buff_id_181538_occurrences', [])))
        else:
            record.update(parsed=True, row_count=len(rows), **metadata)
            hits.extend(logical_hits(rows, object_name) if kind == 'logical'
                        else behavior_hits(rows, object_name))
        records.append(record)
    return records, hits, errors


def main():
    with ARCHIVE.open('rb') as stream:
        entries, index_sha = archive_index(stream)
        logical_root = member(stream, entries, 'Data.Table.SkillLogical', cached=False)
        behavior_root = member(stream, entries, 'Data.Table.SkillBehavior', cached=False)
        if logical_root is None or behavior_root is None:
            raise ValueError('Current TableBin lacks one of the skill root manifests')
        logical_manifest, logical_manifest_source = logical_root
        behavior_manifest, behavior_manifest_source = behavior_root
        inventory_bytes = LOGICAL_NAME_INVENTORY.read_bytes()
        inventory = json.loads(inventory_bytes.decode('utf-8'))
        logical_names = sorted({item['name'] for item in inventory
                                if item['name'].startswith('Data.Table.SkillLogical.')
                                and '.SkillDecorator.' not in item['name']
                                and not item['name'].endswith('.SkillLogicalZW')})
        behavior_names = manifest_names(behavior_manifest, 'Data.Table.SkillBehavior')
        behavior_names = [name for name in behavior_names if not name.endswith('.SkillBehaviorZW')]
        logical_records, logical_hits_found, logical_errors = scan_tables(
            stream, entries, logical_names, 'logical')
        behavior_records, behavior_hits_found, behavior_errors = scan_tables(
            stream, entries, behavior_names, 'behavior')

    report = {
        'schema': 'zhenwu-181538-external-skill-table-audit-v1',
        'source': {'archive': str(ARCHIVE), 'archive_bytes': ARCHIVE.stat().st_size,
                   'index_sha256': index_sha,
                   'logical_name_inventory': str(LOGICAL_NAME_INVENTORY),
                   'logical_name_inventory_sha256': sha256(inventory_bytes).hexdigest(),
                   'logical_root_manifest_sha256': logical_manifest_source['xml_sha256']},
        'scope': {
            'manifests': [logical_manifest_source, behavior_manifest_source],
            'logical_inventory_candidates': len(logical_names),
            'logical_root_refobj_names': len(manifest_names(logical_manifest, 'Data.Table.SkillLogical')),
            'behavior_root_references': len(behavior_names),
            'excluded': ['Data.Table.SkillLogical.MenPai.SkillLogicalZW',
                         'Data.Table.SkillBehavior.MenPai.SkillBehaviorZW',
                         'all BuffLogical and BuffBehavior tables'],
            'coverage': 'Every non-Zhenwu, non-SkillDecorator SkillLogical name in the recorded current embedded-name inventory and every non-Zhenwu SkillBehavior RefObj in the current TableBin root manifest was checked for its exact Cache .bin path hash. Logical tables were parsed completely. Behavior tables are parsed row by row using the existing YouyuReader; successfully parsed row prefixes, first failing row/offset, plaintext hash, and raw 181538 integer byte occurrences are retained when an unsupported nested schema stops parsing. Raw byte occurrences are unclassified candidates, not proven Buff actions. This is bounded to those inventories and does not assert package-wide absence.',
            'search_fields': ['SkillLogical.m_nSkillID', 'SkillLogical.m_nCastGroupID',
                              'SkillLogical.m_kSubSkillsArray',
                              'SkillBehavior skill rows and nested serialized m_nBuffID actions'],
            'not_scanned': 'Other package archives, non-manifest paths, native/runtime code, and buff-side tables.',
        },
        'logical_tables': logical_records,
        'behavior_tables': behavior_records,
        'logical_link_hits': logical_hits_found,
        'buff_181538_actions_in_parsed_prefix_rows': behavior_hits_found,
        'behavior_raw_181538_integer_occurrences': sum(
            len(error.get('raw_buff_id_181538_occurrences', [])) for error in behavior_errors),
        'behavior_coverage_summary': {
            'referenced_tables': len(behavior_names),
            'fully_parsed_tables': sum(bool(r.get('parsed')) for r in behavior_records),
            'parsed_prefix_rows': sum(r.get('parsed_prefix_rows', 0) for r in behavior_records),
            'tables_stopped_at_schema_or_footer_error': len(behavior_errors),
            'confirmed_181538_actions_in_parsed_prefix_rows': len(behavior_hits_found),
            'raw_little_endian_181538_occurrences_in_complete_plaintext_bytes': sum(
                len(error.get('raw_buff_id_181538_occurrences', [])) for error in behavior_errors),
            'complete_behavior_action_result': 'not_determined',
        },
        'logical_parse_errors': logical_errors,
        'behavior_parse_errors': behavior_errors,
        'conclusion': {
            'direct_buff_grant_in_scanned_skill_behavior_tables': (
                True if behavior_hits_found else
                False if not behavior_errors else 'not_determined_in_incomplete_behavior_tables'),
            'skill_link_in_scanned_skill_logical_tables': bool(logical_hits_found),
            'concrete_fix_justified_by_this_scan': bool(behavior_hits_found or logical_hits_found),
            'reason': 'The fully parsed logical-table inventory has no links into the two target skills. The behavior scan is incomplete where current serialized schemas are missing, so its raw no-match status cannot establish absence or identify a grantor; this scan alone does not justify a concrete grant/trigger fix.',
        },
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'result': 'PASS' if not logical_errors and not behavior_errors else 'PARTIAL',
        'report': str(REPORT),
        'report_sha256': sha256(REPORT.read_bytes()).hexdigest(),
        'index_sha256': index_sha,
        'logical_references': len(logical_names),
        'logical_indexed_parsed': sum(r.get('indexed_cache_member') and r.get('parsed') for r in logical_records),
        'logical_unindexed': sum(not r.get('indexed_cache_member') for r in logical_records),
        'behavior_references': len(behavior_names),
        'behavior_fully_parsed_tables': sum(r.get('indexed_cache_member') and r.get('parsed') for r in behavior_records),
        'behavior_prefix_rows_parsed': sum(r.get('parsed_prefix_rows', 0) for r in behavior_records),
        'behavior_unindexed': sum(not r.get('indexed_cache_member') for r in behavior_records),
        'logical_parse_errors': len(logical_errors),
        'behavior_parse_errors': len(behavior_errors),
        'logical_link_hits': len(logical_hits_found),
        'confirmed_181538_actions_in_parsed_prefix_rows': len(behavior_hits_found),
        'raw_little_endian_181538_occurrences_in_full_behavior_plaintexts': sum(
            len(error.get('raw_buff_id_181538_occurrences', [])) for error in behavior_errors),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
