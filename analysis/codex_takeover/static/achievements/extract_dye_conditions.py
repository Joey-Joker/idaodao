"""从本机原包提取染色成就使用的整套部件与颜色范围。"""
import hashlib
import json
from pathlib import Path
import struct
import sys

from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'mall'))
from decode_common_reward_ptt_20261112 import Reader, SOURCE, path_hash


def main():
    with SOURCE.open('rb') as source:
        header = source.read(12)
        assert header[:4] == b'SFC\x1a'
        version, count = struct.unpack_from('<II', header, 4)
        assert version == 4
        index = dict(struct.iter_unpack('<QI', source.read(count * 12)))

        def read(name):
            offset = index[path_hash('Cache/Data/Table/' + name + '.bin')]
            source.seek(offset)
            size = struct.unpack('<I', source.read(4))[0]
            return offset, zstd.decompress(source.read(size))

        offset, encoded = read('Fashion/FashionSetTable')
        schema = json.loads((HERE.parent / 'mall/fashion_set_purchase_achievement_source_20261118.json').read_bytes())
        prefix = b'\x0fFashionSetTable'
        assert encoded.startswith(prefix)
        cipher = encoded[len(prefix) + 384:]
        key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
        iv = bytes(a ^ b for a, b in zip(AES.new(key, AES.MODE_ECB).decrypt(cipher[:16]), prefix))
        data = AES.new(key, AES.MODE_CBC, iv=iv).decrypt(cipher)
        padding = data[-1]
        assert 1 <= padding <= 16 and data[-padding:] == bytes([padding]) * padding
        data = data[:-padding]
        assert offset == schema['offset'] and hashlib.sha256(data).hexdigest() == schema['sha256']
        reader = Reader(data)
        assert reader.qname() == reader.qname() == 'FashionSetTable'
        assert reader.number('<H') == 1
        assert reader.number('<I') == schema['rows']
        sets = {}
        for _ in range(schema['rows']):
            assert reader.number('<H') == len(schema['fields'])
            row = {name: reader.field(kind) for name, kind in schema['fields']}
            sets[row['nFashionSetID']] = dict(name=row['szName'], parts=row['szEquipsArray'])
        assert reader.qname() == 'QSSplitTableBase'
        assert reader.number('<H') == 1 and reader.number('<I') == 0
        assert reader.qname() == 'GameObj' and reader.number('<H') == 2
        assert reader.field('qstring') == 'Data.Table.Fashion.FashionSetTable'
        assert reader.number('<I') == 1024 and reader.pos == len(data)
        set_source = dict(offset=offset, sha256=hashlib.sha256(data).hexdigest(), rows=len(sets))

        offset, data = read('DyeTable/DyeColorRangeTable')
        reader = Reader(data)
        assert reader.qname() == reader.qname() == 'DyeColorRangeTable'
        assert reader.number('<H') == 1
        count = reader.number('<I')
        ranges = {}
        for _ in range(count):
            assert reader.number('<H') == 9
            rid = reader.number('<i')
            ranges[rid] = [[reader.number('<f'), reader.number('<f')] for _ in range(4)]
        assert reader.qname() == 'GameObj' and reader.number('<H') == 2
        assert reader.field('qstring') == 'Data.Table.DyeTable.DyeColorRangeTable'
        assert reader.number('<I') == 1024 and reader.pos == len(data)
        range_source = dict(offset=offset, sha256=hashlib.sha256(data).hexdigest(), rows=len(ranges))

    fashions = json.loads((HERE.parent / 'mall/fashion_resources/fashion_catalog.json').read_bytes())['fashions']
    for row in sets.values():
        # 原22b6020会跳过FashionTable中不存在的部件编号。
        row['parts'] = [fid for fid in row['parts'] if str(fid) in fashions]
    sys.path.insert(0, str(HERE.parents[1]))
    from achievement_catalog import catalog
    used = {r['iAchvReqParam1'] for r in catalog()['requirements'].values()
            if r['eAchvReqType'] in (193, 194)}
    for sid in used:
        parts = sets[sid]['parts']
        # 原哈希表四个元素时有五桶；这些套装没有冲突，按桶号遍历。
        assert len(parts) == 4 and len({fid % 5 for fid in parts}) == 4
        sets[sid]['check_order'] = sorted(parts, key=lambda fid: fid % 5)
    result = dict(schema='achievement-dye-original-v1', fashion_sets_source=set_source,
                  color_ranges_source=range_source, sets=sets, ranges=ranges)
    output = HERE / 'dye_catalog.json'
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf8')
    print(json.dumps(dict(path=str(output), sets=len(sets), ranges=len(ranges)), ensure_ascii=False))


if __name__ == '__main__':
    main()
