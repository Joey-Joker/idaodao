"""恢复原 AffixTable 全字段并关联生成组；只保留证据，不执行筛选或随机生成。"""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import math
import struct
import sys

from Crypto.Cipher import AES
from compression import zstd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.decode_common_reward_ptt_20261112 import Reader, path_hash

SOURCE = Path('D:/天涯明月刀/SFC/TableBin.sfc')
NAME = 'Cache/Data/Table/AffixTable/AffixTable_Retail.bin'
CLASS = 'AffixTable'
SNAPSHOT = ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_pools.json'
FIELDS = [
    ('iID', 'i32', 0), ('iAffixID', 'i32', 4), ('iLevel', 'i32', 8),
    ('szName', 'qstring', 0x10), ('szCondition', 'qstring', 0x20),
    ('szDescription', 'qstring', 0x30), ('szIcon2D', 'qstring', 0x40),
    ('enumQuality', 'enum', 0x50), ('bSpecial', 'bool', 0x54),
    ('bNeedLearn', 'bool', 0x55), ('bRevise', 'bool', 0x56),
    ('iEquipType', 'i32', 0x58), ('enPartType', 'enum', 0x5c),
    ('enCareer', 'enum', 0x60), ('iMinEquipLevel', 'i32', 0x64),
    ('enSkillType', 'enum', 0x68), ('iProficiencyLevel', 'i32', 0x6c),
    ('iQualityLevel', 'i32', 0x70), ('fProb', 'f32', 0x74),
    ('fResetProb', 'f32', 0x78), ('bNormalUpgrade', 'bool', 0x7c),
    ('iUpgradeItemIdArray', 'vector', 0x80),
    ('iUpgradeItemCountArray', 'vector', 0x98),
    ('iEquipAdditionIDArray', 'vector', 0xb0),
    ('fEquipAdditionWeightArray', 'fvector', 0xc8),
    ('nResetWeightArray', 'vector', 0xe0),
    ('enumMinEquipQuality', 'enum', 0xf8), ('iStuntID', 'i32', 0xfc),
    ('nResetQuality', 'i32', 0x100), ('FybattleOnly', 'bool', 0x104),
]
# 原 6ddc40：向量递归到元素类型；float 元数据 68097b0 对应返回 0xb。
MARKERS = {'i32': 61, 'vector': 61, 'qstring': 97, 'enum': 612,
           'bool': 613, 'f32': 11, 'fvector': 11}
SCHEMA_HASH = math.prod(MARKERS[kind] for _, kind, _ in FIELDS) & 0x3fffffff
IV = (str(SCHEMA_HASH)+CLASS).encode('ascii')[:16]
CONDITION_FIELDS = ['szCondition', 'iEquipType', 'enPartType', 'enCareer',
                    'iMinEquipLevel', 'enSkillType', 'iProficiencyLevel',
                    'iQualityLevel', 'enumMinEquipQuality', 'enumQuality',
                    'bSpecial', 'bNeedLearn', 'bRevise', 'bNormalUpgrade',
                    'iStuntID', 'FybattleOnly']


def parse(plain):
    reader = Reader(plain)
    if (reader.qname(), reader.qname(), reader.number('<H')) != (CLASS, CLASS, 1):
        raise ValueError('Original AffixTable header mismatch')
    count = reader.number('<I')
    rows = []
    for index in range(count):
        offset = reader.pos
        if reader.number('<H') != len(FIELDS):
            raise ValueError(f'AffixItem {index} field count at {offset}')
        row = {}
        for name, kind, _ in FIELDS:
            if kind == 'f32':
                value = reader.number('<f')
            elif kind == 'fvector':
                value = [reader.number('<f') for _ in range(reader.number('<I'))]
            else:
                value = reader.field('i32' if kind == 'enum' else kind)
            row[name] = value
        row.update(_offset=offset, _size=reader.pos-offset)
        rows.append(row)
    if len({row['iID'] for row in rows}) != count:
        raise ValueError('Duplicate original AffixItem IDs')
    end = reader.pos
    if (reader.qname(), reader.number('<H'), reader.number('<I')) != ('QSSplitTableBase', 1, 0):
        raise ValueError('Original AffixTable split-table tail mismatch')
    if (reader.qname(), reader.number('<H'), reader.field('qstring')) != (
            'GameObj', 2, 'Data.Table.AffixTable.AffixTable_Retail'):
        raise ValueError('Original AffixTable object tail mismatch')
    flags = reader.number('<I')
    if reader.pos != len(plain):
        raise ValueError('Unconsumed original AffixTable bytes')
    return rows, end, flags


def recover(source=SOURCE):
    with Path(source).open('rb') as stream:
        header = stream.read(12)
        if header[:4] != b'SFC'+bytes([26]):
            raise ValueError('Original SFC header mismatch')
        version, count = struct.unpack_from('<II', header, 4)
        if version != 4:
            raise ValueError('Original SFC version mismatch')
        index = stream.read(count*12)
        matches = [offset for name_hash, offset in struct.iter_unpack('<QI', index)
                   if name_hash == path_hash(NAME)]
        if len(matches) != 1:
            raise ValueError('Original AffixTable index is not unique')
        stream.seek(matches[0])
        size = struct.unpack('<I', stream.read(4))[0]
        compressed = stream.read(size)
        if len(compressed) != size:
            raise ValueError('Truncated original AffixTable SFC block')
    encoded = zstd.ZstdDecompressor().decompress(compressed, max_length=8*1024*1024)
    prefix = bytes([len(CLASS)])+CLASS.encode('ascii')
    if not encoded.startswith(prefix):
        raise ValueError('Original AffixTable envelope class mismatch')
    ciphertext = encoded[len(prefix)+384:]
    key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
    # 两个固定原 QName 给出独立已知明文校验，不用它替代字段哈希。
    known = (prefix*2)[:16]
    derived_iv = bytes(a ^ b for a, b in zip(AES.new(key, AES.MODE_ECB).decrypt(ciphertext[:16]), known))
    if derived_iv != IV:
        raise ValueError('AffixTable schema IV differs from original QName proof')
    padded = AES.new(key, AES.MODE_CBC, iv=IV).decrypt(ciphertext)
    padding = padded[-1]
    if not 1 <= padding <= 16 or padded[-padding:] != bytes([padding])*padding:
        raise ValueError('Original AffixTable padding mismatch')
    plain = padded[:-padding]
    rows, end, flags = parse(plain)
    proof = dict(logical_name=NAME, path_hash=hex(path_hash(NAME)), sfc_offset=matches[0],
                 index_count=count, index_sha256=hashlib.sha256(index).hexdigest(),
                 schema_hash=SCHEMA_HASH, schema_hash_independently_derived=True,
                 iv_hex=IV.hex(), known_qnames_iv_equal=True, signature_envelope_size=384,
                 signature_verified=False, read_to_eof=True, row_count=len(rows),
                 fields=[list(field) for field in FIELDS], markers=MARKERS, records_end=end, object_flags=flags,
                 tail_hex=plain[end:].hex())
    blobs = {'AffixTable_Retail.zstd': compressed, 'AffixTable_Retail.encoded.bin': encoded,
             'AffixTable_Retail.plain.bin': plain}
    proof['raw_resources'] = {name: dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
                              for name, data in blobs.items()}
    return rows, proof, blobs


def compare_snapshot(rows, snapshot=SNAPSHOT):
    previous = {row['id']: row for row in json.loads(Path(snapshot).read_bytes())['rows']}
    if set(previous) != {row['iID'] for row in rows}:
        raise ValueError('Original AffixTable and retained snapshot IDs differ')
    counts = Counter(rows=len(rows))
    for row in rows:
        old = previous[row['iID']]
        raw = bytes.fromhex(old['raw_hex'])
        for name, kind, offset in FIELDS:
            value = row[name]
            if kind in ('i32', 'enum', 'f32', 'bool'):
                fmt = '<B' if kind == 'bool' else '<f' if kind == 'f32' else '<i'
                packed = struct.pack(fmt, value)
                equal = packed == raw[offset:offset+len(packed)]
                counts['scalar_bits_equal'] += 1
            elif kind in ('vector', 'fvector'):
                begin, end = struct.unpack_from('<QQ', raw, offset)
                equal = end-begin == len(value)*4
                counts['vector_lengths_equal'] += 1
                if name in old:
                    fmt = '<f' if kind == 'fvector' else '<i'
                    equal = equal and b''.join(struct.pack(fmt, v) for v in value) == b''.join(
                        struct.pack(fmt, v) for v in old[name])
                    counts['vector_values_equal'] += 1
            else:
                text = value.encode('utf8')
                if len(text) <= 15:
                    equal = raw[offset:offset+len(text)] == text and raw[offset+15] == 15-len(text)
                    counts['inline_strings_equal'] += 1
                else:
                    equal = struct.unpack_from('<I', raw, offset+8)[0] == len(text)
                    counts['long_string_lengths_equal'] += 1
            if not equal:
                raise ValueError(f'Retained AffixItem {row["iID"]} differs at {name}')
    return dict(counts, mismatch_count=0, long_string_content_compared=False)


def associate(rows, groups):
    by_id = {row['iID']: row for row in rows}
    linked = []
    all_refs = set()
    for group in groups:
        ids = sorted(set(group['iAffix1IDArray']+group['iAffix2IDArray']))
        candidates = [by_id[key] for key in ids]
        all_refs.update(ids)
        linked.append(dict(iID=group['iID'], iAffix1IDArray=group['iAffix1IDArray'],
                           iAffix2IDArray=group['iAffix2IDArray'], candidate_row_count=len(ids),
                           raw_field_values={name: sorted({row[name] for row in candidates})
                                             for name in CONDITION_FIELDS}))
    waist = [row for row in rows if row['enSkillType'] == 7 and not row['FybattleOnly']]
    return dict(schema='original-affix-condition-association-only-v1',
                filtering_applied=False, roll_implemented=False, group_count=len(groups),
                referenced_row_count=len(all_refs), referenced_ids=sorted(all_refs), groups=linked,
                normal_waist_raw_ids=[row['iID'] for row in waist],
                normal_waist_referenced_ids=[row['iID'] for row in waist if row['iID'] in all_refs],
                normal_waist_raw_field_counts={name: dict(Counter(str(row[name]) for row in waist))
                                             for name in CONDITION_FIELDS},
                ordinary_recipe_7007_group_verified=False, pet_500_consumer_verified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='新建专用证据资源目录；默认只读核验')
    args = parser.parse_args()
    rows, proof, blobs = recover()
    proof['snapshot_comparison'] = compare_snapshot(rows)
    groups = json.loads((ROOT/'static/mall/tiger_craft_affix_20261126.json').read_bytes())['affix_gen']['rows']
    linked = associate(rows, groups)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in blobs.items():
            (args.output/name).write_bytes(data)
        for name, value in [('AffixTable_Retail.decoded.json', rows),
                            ('AffixTable_Retail.provenance.json', proof),
                            ('AffixGen_candidate_conditions.json', linked)]:
            (args.output/name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(row_count=len(rows), schema_hash=SCHEMA_HASH,
                          condition_counts=dict(Counter(row['szCondition'] for row in rows)),
                          group_count=linked['group_count'], referenced_rows=linked['referenced_row_count'],
                          snapshot_comparison=proof['snapshot_comparison']), ensure_ascii=False))


if __name__ == '__main__':
    main()
