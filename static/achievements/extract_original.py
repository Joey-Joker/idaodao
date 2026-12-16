"""从本机 TableBin.sfc 提取完整成就定义和条件，保留原表校验记录。"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys

from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
MALL = HERE.parent / 'mall'
sys.path.insert(0, str(MALL))
from decode_common_reward_ptt_20261112 import Reader, SOURCE, path_hash
from decode_wardrobe_requirements_20261118 import read_table


def extract():
    evidence = json.loads((MALL / 'dangjian_gongli_achievement_source_20261118.json').read_bytes())
    fields = json.loads((MALL / 'achievement_purchase_source_definitions_20261118.json').read_bytes())['fields']
    definitions = {}
    tables = []
    with SOURCE.open('rb') as stream:
        magic, version, count = struct.unpack('<4sII', stream.read(12))
        assert magic == b'SFC\x1a' and version == 4
        index = dict(struct.iter_unpack('<QI', stream.read(count * 12)))
        for source in evidence['achievement_tables']:
            stream.seek(source['offset'])
            size, = struct.unpack('<I', stream.read(4))
            encoded = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=2**24)
            prefix = b'\x10AchievementTable'
            assert encoded.startswith(prefix)
            ciphertext = encoded[len(prefix) + 384:]
            key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
            first = AES.new(key, AES.MODE_ECB).decrypt(ciphertext[:16])
            iv = bytes(a ^ b for a, b in zip(first, prefix[:16]))
            assert iv.decode('ascii').split('Achievement')[0].isdigit()
            padded = AES.new(key, AES.MODE_CBC, iv).decrypt(ciphertext)
            padding = padded[-1]
            assert 1 <= padding <= 16 and padded[-padding:] == bytes([padding]) * padding
            data = padded[:-padding]
            assert hashlib.sha256(data).hexdigest() == source['sha256']
            reader = Reader(data)
            assert reader.qname() == reader.qname() == 'AchievementTable'
            assert reader.number('<H') == 1
            count = reader.number('<I')
            assert count == source['rows']
            for _ in range(count):
                assert reader.number('<H') == len(fields)
                row = {name: reader.field(kind) if kind in ('qstring', 'bool') else reader.number(kind)
                       for name, kind in fields}
                aid = row['dwAchvId']
                assert aid not in definitions, aid
                definitions[aid] = row
            assert reader.qname() == 'QSSplitTableBase' and reader.number('<H') == 1
            assert reader.number('<I') == 0
            assert reader.qname() == 'GameObj' and reader.number('<H') == 2
            assert reader.field('qstring') == source['name']
            flags = reader.number('<I')
            assert reader.pos == len(data)
            tables.append(dict(source, flags=flags))
        requirements, requirement_source = read_table(stream, index, 'Retail', 0x1400800)
        glamour, glamour_source = read_table(stream, index, 'glamour', 0x400)
    assert all(requirements[rid] == row for rid, row in glamour.items())
    assert all(row[f'dwAchvReqId{i}'] in requirements for row in definitions.values()
               for i in range(1, 17) if row[f'dwAchvReqId{i}'])
    level_path = 'Cache\\Data\\Table\\Achievement\\AchievementLevelTable.bin'
    with SOURCE.open('rb') as stream:
        offset = index[path_hash(level_path)]
        stream.seek(offset)
        data = zstd.ZstdDecompressor().decompress(stream.read(struct.unpack('<I', stream.read(4))[0]), max_length=2**22)
    reader = Reader(data)
    assert reader.qname() == reader.qname() == 'AchievementLevelTable'
    assert reader.number('<H') == 1
    count = reader.number('<I')
    level_fields = [('enLine', 'i32'), ('iLv', 'i32'), ('iNeedScore', 'i32'),
                    ('szName', 'qstring'), ('szIconPath', 'qstring')]
    level_fields += [(name, kind) for i in range(1, 6)
                     for name, kind in ((f'enRewardType{i}', 'i32'), (f'dwRewardParm{i}Array', 'vector'))]
    level_fields.append(('dwShopItemIdArray', 'vector'))
    levels = []
    for _ in range(count):
        assert reader.number('<H') == len(level_fields)
        levels.append({name: reader.field(kind) for name, kind in level_fields})
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == 'Data.Table.Achievement.AchievementLevelTable'
    level_flags = reader.number('<I')
    assert reader.pos == len(data)
    doc = dict(schema='original-achievement-catalog-v1', tables=tables,
               requirement_tables=[requirement_source, glamour_source],
               level_table=dict(path=level_path, offset=offset, sha256=hashlib.sha256(data).hexdigest(), flags=level_flags),
               definitions=definitions, requirements=requirements, levels=levels)
    target = HERE / 'catalog.json'
    target.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf8')
    rewards = Counter(row[f'eAchvRewardType{i}'] for row in definitions.values()
                      for i in range(1, 6) if row[f'eAchvRewardType{i}'])
    print(json.dumps(dict(achievements=len(definitions), requirements=len(requirements),
                         rewards=rewards, lines=Counter(row['eAchvLineType'] for row in definitions.values()),
                         types=Counter(row['eAchvReqType'] for row in requirements.values())), ensure_ascii=False))


if __name__ == '__main__':
    extract()
