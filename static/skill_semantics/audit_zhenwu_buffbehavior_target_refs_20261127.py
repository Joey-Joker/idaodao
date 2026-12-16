"""Verify complete BuffBehaviorZW target byte hits and their decoded rows."""
from hashlib import sha256
import json
from pathlib import Path
import struct

import audit_zhenwu_buff_replace_181538 as audit

HERE = Path(__file__).resolve().parent
REPORT = HERE / 'zhenwu_buffbehavior_target_refs_20261127.json'
TARGETS = (18108001, 18108005, 181538)
EXPECTED_HITS = {18108001: [9487, 18018, 35251], 18108005: [35255], 181538: [34799]}
EXPECTED_ROWS = {
    180006: (9003, 10609, 'dee7e3a862af97ca8a776674251dba5c312ed524ab51eef1a0f0ac3259227459'),
    180011: (17531, 18757, '89ba1309af4a98bc7592f2c2f5a5d3e853d81500072092ba984843ce3eea3222'),
    181538: (34797, 35990, '9c43363a816ff1002dfd7a3424fa1b3dbf34403037e17391e5728892b0c3cbb6'),
}


def main():
    audit.install_local_schema()
    raw, source = audit.decode_table()
    reader_type = audit.buff_reader.YouyuReader
    prefix_bytes = 2 * (raw[0] + 1)
    version, declared_rows = struct.unpack_from('<HI', raw, prefix_bytes)
    assert (version, declared_rows) == (1, 31)
    hits = {}
    for target in TARGETS:
        encoded = struct.pack('<I', target)
        offsets = [off for off in range(len(raw) - 3) if raw[off:off + 4] == encoded]
        assert offsets == EXPECTED_HITS[target]
        text = str(target).encode('ascii')
        text_offsets = [off for off in range(len(raw) - len(text) + 1) if raw[off:off + len(text)] == text]
        assert not text_offsets
        hits[str(target)] = {'u32le_offsets': offsets, 'ascii_decimal_offsets': text_offsets}

    rows = []
    for row_id, (start, end, digest) in EXPECTED_ROWS.items():
        reader = reader_type(raw, start)
        row = reader.record('buff_element')
        assert row['mID'] == row_id and reader.offset == end
        assert row['_serialized_sha256'] == digest == sha256(raw[start:end]).hexdigest()
        assert struct.unpack_from('<H', raw, end)[0] == 5
        next_reader = reader_type(raw, end + 6)
        next_name = next_reader.string('szName')
        actions = []
        target_fields = []
        active_other_counts = []
        for case_index, case in enumerate(row['mBehaviorCases']):
            for section in ('addSection', 'persistSection', 'removeSection'):
                active_other_counts.append({
                    'case': case_index, 'section': section,
                    'm_kActiveOtherBuffByStateBehaviorSet': len(case[section]['m_kActiveOtherBuffByStateBehaviorSet']),
                })
                for field, values in case[section].items():
                    if not isinstance(values, list) or not values:
                        continue
                    actions.append({'case': case_index, 'section': section, 'action': field, 'entries': values})
                    for entry_index, entry in enumerate(values):
                        for key, value in entry.items():
                            if key.startswith('_') or not isinstance(value, int) or value not in TARGETS:
                                continue
                            assert field == 'm_kReplaceBehaviorSet'
                            assert key in ('m_nSrcSkillId', 'm_nDestSkillId')
                            entry_start = entry['_serialized_offset']
                            offset = entry_start + (9 if key == 'm_nSrcSkillId' else 13)
                            assert struct.unpack_from('<I', raw, offset)[0] == value
                            target_fields.append({
                                'case': case_index, 'section': section, 'action': field,
                                'entry_index': entry_index, 'field': key, 'value': value,
                                'field_offset': offset, 'entry_offset': entry_start,
                                'entry_sha256': entry['_serialized_sha256'],
                            })
        own_id_hits = [start + 2] if row_id == 181538 else []
        expected_row_hits = sorted(off for offsets in EXPECTED_HITS.values() for off in offsets if start <= off < end)
        assert sorted(own_id_hits + [field['field_offset'] for field in target_fields]) == expected_row_hits
        assert all(item['m_kActiveOtherBuffByStateBehaviorSet'] == 0 for item in active_other_counts)
        rows.append({
            'id': row_id, 'name': row['szName'], 'start': start, 'end_exclusive': end,
            'bytes': end - start, 'sha256': digest, 'complete_schema_parse': True,
            'next_row_id': struct.unpack_from('<i', raw, end + 2)[0], 'next_row_name': next_name,
            'target_fields': target_fields, 'all_nonempty_action_vectors': actions,
            'activate_other_buff_vector_counts': active_other_counts,
            'direct_add_or_activation_of_181538_verified': False,
        })

    reader = reader_type(raw, prefix_bytes + 6)
    try:
        reader.record('buff_element')
    except ValueError as exc:
        first_parse_gap = str(exc)
        assert first_parse_gap == 'NEED_SCHEMA m_vecDisappearSet count1 at912'
    else:
        raise AssertionError('Expected previously established whole-table schema gap changed')

    report = {
        'schema': 'zhenwu-buffbehavior-target-reference-audit-v1',
        'source': source,
        'validation': {
            'result': 'PASS', 'index_hash_and_member_plaintext_hash_verified': True,
            'all_target_byte_offsets_accounted_for': True,
            'all_three_matching_rows_parsed_to_next_row_boundary': True,
        },
        'coverage': {
            'table_version': version, 'declared_rows': declared_rows,
            'bytes_scanned': len(raw), 'raw_scan_complete': True,
            'encodings_scanned': ['u32 little endian, every byte offset', 'ASCII decimal'],
            'matching_rows_fully_parsed': [row['id'] for row in rows],
            'whole_table_schema_parse_complete': False, 'first_schema_gap': first_parse_gap,
            'other_tables_scanned_in_this_audit': [],
        },
        'target_hits': hits, 'rows': rows,
        'conclusion': {
            'direct_add_or_activation_of_181538_verified': False,
            'table_local_observation': 'The only u32le 181538 occurrence is row 181538 mID at 34799. No action parameter in this table contains literal u32le 181538; ASCII decimal 181538 is absent.',
            'replacement_is_grant_evidence': False,
            'global_absence_established': False,
            'remaining_gap': 'The grantor, runtime trigger and any computed or indirect activation path remain unresolved. Nonmatching rows have not all been schema-decoded.',
        },
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'result': 'PASS', 'report': str(REPORT),
        'report_sha256': sha256(REPORT.read_bytes()).hexdigest(),
        'table_bytes': len(raw), 'declared_rows': declared_rows,
        'matching_rows': [row['id'] for row in rows], 'hits': hits,
        'verified_direct_181538_grant_actions': 0,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
