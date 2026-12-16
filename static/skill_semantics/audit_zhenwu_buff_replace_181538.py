"""Audit Zhenwu BuffBehaviorZW replacement evidence from TableBin.sfc."""
from hashlib import sha256
import json
from pathlib import Path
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
import parse_youyu_fixed_original_behaviors as buff_reader

ARCHIVE = HERE.parents[3] / 'SFC/TableBin.sfc'
SAMPLE = HERE / 'BuffBehaviorZW_daquying_original_20261119.json'
REPORT = HERE / 'zhenwu_buff_replace_181538_audit.json'
TABLE_NAME = 'Data.Table.BuffBehavior.MenPai.BuffBehaviorZW'
INDEX_SHA256 = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
TABLE_SHA256 = '2a3b7d568d16ecd8e5a0930805d8c3fa003d0ba994f7584fb3d2ef3bfc950e5d'
TABLE_OFFSET = 331231287
AES_KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)

ROWS = {
    181538: {
        'offset': 34797, 'length': 1193,
        'sha256': '9c43363a816ff1002dfd7a3424fa1b3dbf34403037e17391e5728892b0c3cbb6',
        'src_skill': 18108001, 'dest_skill': 18108005,
        'entry_offset': 35242,
        'entry_sha256': '38699901311f094ee56a036303501df4a462c714cf173d01700a5057480a47be',
    },
    181541: {
        'offset': 42758, 'length': 1211,
        'sha256': 'c211ffb111e6f1431a3f6c30d78b9357e348fd8c804be25be28d4999411d4163',
        'src_skill': 18150001, 'dest_skill': 18150003,
        'entry_offset': 43221,
        'entry_sha256': '3630e4c97d2cbb849a98c1e50d75d4af2ddc44001435b9b8f5722e2d5cb0683b',
    },
    181545: {
        'offset': 49536, 'length': 1211,
        'sha256': 'a0fa1823696b06249184683371112e50d7758239b37c4ea58bb2a534ac991395',
        'src_skill': 18150010, 'dest_skill': 18150012,
        'entry_offset': 49999,
        'entry_sha256': '057eb2c978e416db3406bcfa166043b0e83f3957b227c05e3c2aa83d665ab308',
    },
}


def decode_table():
    with ARCHIVE.open('rb') as stream:
        assert struct.unpack('<III', stream.read(12)) == (0x1a434653, 4, 11011)
        index_bytes = stream.read(11011 * 12)
        assert sha256(index_bytes).hexdigest() == INDEX_SHA256
        index = dict(struct.iter_unpack('<QI', index_bytes))
        archive_offset = index[path_hash('Cache\\' + TABLE_NAME.replace('.', '\\') + '.bin')]
        assert archive_offset == TABLE_OFFSET
        stream.seek(archive_offset)
        compressed_size, = struct.unpack('<I', stream.read(4))
        carrier = zstd.ZstdDecompressor().decompress(stream.read(compressed_size), max_length=8 * 1024 * 1024)

    prefix = carrier[:carrier[0] + 1]
    iv = (b'0' + prefix[1:]).ljust(16, b'\0')[:16]
    decrypted = AES.new(AES_KEY, AES.MODE_CBC, iv=iv).decrypt(carrier[len(prefix) + 384:])
    padding = decrypted[-1]
    assert 1 <= padding <= 16 and decrypted[-padding:] == bytes([padding]) * padding
    table = decrypted[:-padding]
    assert table.startswith(prefix + prefix)
    assert sha256(table).hexdigest() == TABLE_SHA256
    source = {
        'archive': 'SFC/TableBin.sfc',
        'index_sha256': INDEX_SHA256,
        'table_name': TABLE_NAME,
        'archive_offset': archive_offset,
        'compressed_bytes': compressed_size,
        'carrier_bytes': len(carrier),
        'carrier_sha256': sha256(carrier).hexdigest(),
        'plaintext_bytes': len(table),
        'plaintext_sha256': TABLE_SHA256,
    }
    return table, source


def install_local_schema():
    base = buff_reader.base
    base.SCHEMAS['replace'] = [
        {'field': 'm_nSignature', 'constructor': '0x70bcf0'},
        {'field': 'mEnable', 'constructor': '0x70c1c0'},
        {'field': 'm_fLeftTime', 'constructor': '0x70bb60'},
        {'field': 'm_nSrcSkillId', 'constructor': '0x70bf50'},
        {'field': 'm_nDestSkillId', 'constructor': '0x70bf50'},
        {'field': 'm_bRefreshSkillInput', 'constructor': '0x70c1c0'},
    ]
    base.ATOM_TYPES['m_kReplaceBehaviorSet'] = 'replace'


def replacement_entries(row):
    return [
        (section_name, entry)
        for case in row['mBehaviorCases']
        for section_name in ('addSection', 'persistSection', 'removeSection')
        for entry in case[section_name]['m_kReplaceBehaviorSet']
    ]


def entry_signature(section_name, entry):
    return {
        'section': section_name,
        'offset': entry['_serialized_offset'],
        'length': entry['_serialized_bytes'],
        'sha256': entry['_serialized_sha256'],
        'fields': {key: entry[key] for key in (
            'm_nSignature', 'mEnable', 'm_fLeftTime', 'm_nSrcSkillId',
            'm_nDestSkillId', 'm_bRefreshSkillInput',
        )},
    }


def main():
    install_local_schema()
    table, source = decode_table()
    schema = buff_reader.base.SCHEMAS['buff_element']
    parsed = {}
    for skill_id, expected in ROWS.items():
        start = expected['offset']
        reader = buff_reader.YouyuReader(table, start)
        row = reader.record('buff_element')
        end = reader.offset
        assert row['mID'] == skill_id
        assert end - start == expected['length']
        assert sha256(table[start:end]).hexdigest() == expected['sha256']
        assert struct.unpack_from('<H', table, end)[0] == len(schema)
        entries = replacement_entries(row)
        assert len(entries) == 1
        section_name, entry = entries[0]
        assert section_name == 'persistSection'
        assert entry['_serialized_offset'] == expected['entry_offset']
        assert entry['_serialized_bytes'] == 18
        assert entry['_serialized_sha256'] == expected['entry_sha256']
        assert entry['m_nSrcSkillId'] == expected['src_skill']
        assert entry['m_nDestSkillId'] == expected['dest_skill']
        vector_offset = entry['_serialized_offset'] - 4
        assert struct.unpack_from('<I', table, vector_offset)[0] == 1
        fields = {key: entry[key] for key in (
            'm_nSignature', 'mEnable', 'm_fLeftTime', 'm_nSrcSkillId',
            'm_nDestSkillId', 'm_bRefreshSkillInput',
        )}
        assert fields == {
            'm_nSignature': 0, 'mEnable': 1, 'm_fLeftTime': 0.0,
            'm_nSrcSkillId': expected['src_skill'],
            'm_nDestSkillId': expected['dest_skill'],
            'm_bRefreshSkillInput': 0,
        }
        parsed[skill_id] = {
            'id': skill_id,
            'row': {'start': start, 'end_exclusive': end, 'length': end - start, 'sha256': expected['sha256']},
            'replacement_vector_count': {'offset': vector_offset, 'value': 1},
            'replacement': {
                **entry_signature(section_name, entry),
                'row_relative_range': [entry['_serialized_offset'] - start, entry['_serialized_offset'] - start + 18],
                'bytes_hex': table[entry['_serialized_offset']:entry['_serialized_offset'] + 18].hex(),
            },
        }

    samples = {row['mID']: row for row in json.loads(SAMPLE.read_text(encoding='utf-8-sig'))}
    sample_matches = []
    for skill_id in (181541, 181545):
        sample = samples[skill_id]
        assert sample['_serialized_offset'] == parsed[skill_id]['row']['start']
        assert sample['_serialized_bytes'] == parsed[skill_id]['row']['length']
        assert sample['_serialized_sha256'] == parsed[skill_id]['row']['sha256']
        sample_entries = replacement_entries(sample)
        assert len(sample_entries) == 1
        assert entry_signature(*sample_entries[0]) == {
            key: parsed[skill_id]['replacement'][key]
            for key in ('section', 'offset', 'length', 'sha256', 'fields')
        }
        sample_matches.append({'id': skill_id, 'row_and_replacement_match': True})

    report = {
        'schema': 'zhenwu-buff-replacement-source-audit-v1',
        'source': source,
        'rows': [parsed[skill_id] for skill_id in ROWS],
        'cross_checks': {
            'sample_file': SAMPLE.name,
            'matches': sample_matches,
        },
        'scope': {
            'finding': 'BuffBehaviorZW row 181538 contains replacement evidence for skill 18108001 to 18108005.',
            'grantor_confirmed': False,
            'trigger_confirmed': False,
            'unknowns': [
                'The buff or logic that grants or otherwise activates buff behavior 181538 is unconfirmed.',
                'The runtime trigger and conditions that apply the 18108001 to 18108005 replacement are unconfirmed.',
            ],
        },
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    REPORT.write_text(serialized, encoding='utf-8')
    print(json.dumps({
        'result': 'PASS',
        'report': REPORT.name,
        'report_sha256': sha256(REPORT.read_bytes()).hexdigest(),
        'table_plaintext_sha256': source['plaintext_sha256'],
        'rows_verified': [
            {'id': row['id'], 'start': row['row']['start'], 'end_exclusive': row['row']['end_exclusive'], 'sha256': row['row']['sha256']}
            for row in report['rows']
        ],
        'cross_checks': sample_matches,
        'grantor_confirmed': False,
        'trigger_confirmed': False,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
