"""恢复本地原包奖励表，输出静态证据；不接入游戏事务。"""
from pathlib import Path
import hashlib
import json
import math
import struct

from Crypto.Cipher import AES
from compression import zstd

HERE = Path(__file__).resolve().parent / 'medal_resources'
SOURCE = Path(r'D:\天涯明月刀\SFC\TableBin.sfc')
NAME = 'Cache\\Data\\Table\\CommonRewardPttTable.bin'
CLASS = b'CommonRewardPttTable'
FIELDS = [
    ('m_nId', 'i32'), ('m_nFriendlyValue', 'i32'), ('m_eFriendlyValueOpType', 'i32'),
    ('m_iFriendlyValueOpId', 'i32'), ('m_nItemIdArray', 'vector'),
    ('m_nItemNumArray', 'vector'), ('m_nItemBindArray', 'vector'),
    ('m_nMoneyTypeArray', 'vector'), ('m_nMoneyNumArray', 'vector'),
    ('m_nXiuwei', 'i32'), ('m_nTitleIdArray', 'vector'), ('m_nAchvIdArray', 'vector'),
    ('m_nForceIdArray', 'vector'), ('m_nForcePointArray', 'vector'),
    ('RemarkForArt', 'qstring'), ('m_nTongXinExp', 'i32'),
    ('m_nMentorPointForAllMaster', 'i32'), ('m_nScoreTypeArray', 'vector'),
    ('m_nScoreNumArray', 'vector'), ('m_bNeedNotify', 'bool'),
]
SCHEMA_HASH = math.prod(612 if name in ('m_eFriendlyValueOpType', 'm_nScoreTypeArray')
                       else {'i32': 61, 'vector': 61, 'qstring': 97, 'bool': 613}[kind]
                       for name, kind in FIELDS) & 0x3fffffff
IV = (str(SCHEMA_HASH) + CLASS.decode('ascii')).encode('ascii')[:16]


def path_hash(name):
    value = 0x1712e27f4d2960db
    for byte in name.replace('/', '\\').upper().encode('ascii'):
        value = (value * 67 + byte) & 0xffffffffffffffff
    return value


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, size):
        end = self.pos + size
        if size < 0 or end > len(self.data):
            raise ValueError(f'Truncated resource at {self.pos}, need {size}')
        out = self.data[self.pos:end]
        self.pos = end
        return out

    def number(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def qname(self):
        return self.take(self.number('<B')).decode('utf8')

    def field(self, kind):
        if kind == 'i32':
            return self.number('<i')
        if kind == 'vector':
            count = self.number('<I')
            return list(struct.unpack(f'<{count}i', self.take(4*count)))
        if kind == 'qstring':
            first = self.number('<B')
            extra = 3 - (first >> 6)
            size = (first & 0x3f) + (int.from_bytes(self.take(extra), 'little') << 6)
            return self.take(size).decode('utf8')
        if kind == 'bool':
            value = self.number('<B')
            if value not in (0, 1):
                raise ValueError(f'Invalid boolean at {self.pos-1}: {value}')
            return bool(value)
        raise ValueError(kind)


def parse(data):
    reader = Reader(data)
    assert reader.qname() == CLASS.decode()
    assert reader.qname() == CLASS.decode()
    assert reader.number('<H') == 1
    count = reader.number('<I')
    rows = []
    for index in range(count):
        offset = reader.pos
        fields = reader.number('<H')
        if fields != len(FIELDS):
            raise ValueError(f'Record {index} at {offset}: {fields} fields, expected {len(FIELDS)}')
        row = {name: reader.field(kind) for name, kind in FIELDS}
        row['_offset'] = offset
        row['_size'] = reader.pos - offset
        rows.append(row)
    if len({row['m_nId'] for row in rows}) != count:
        raise ValueError('Duplicate reward IDs')
    records_end = reader.pos
    assert reader.qname() == 'QSSplitTableBase'
    assert reader.number('<H') == 1
    assert reader.number('<I') == 0
    assert reader.qname() == 'GameObj'
    assert reader.number('<H') == 2
    assert reader.field('qstring') == 'Data.Table.CommonRewardPttTable'
    assert reader.number('<I') == 0x400
    assert reader.pos == len(data)
    return rows, records_end, data[records_end:]


def main():
    target = path_hash(NAME)
    with SOURCE.open('rb') as source:
        header = source.read(12)
        assert header[:4] == b'SFC\x1a'
        version, count = struct.unpack_from('<II', header, 4)
        assert version == 4
        index = source.read(count*12)
        matches = [offset for name_hash, offset in struct.iter_unpack('<QI', index) if name_hash == target]
        assert len(matches) == 1
        offset = matches[0]
        source.seek(offset)
        compressed_size = struct.unpack('<I', source.read(4))[0]
        compressed = source.read(compressed_size)
        assert len(compressed) == compressed_size
    encoded = zstd.ZstdDecompressor().decompress(compressed, max_length=32*1024*1024)
    (HERE/'common_reward_ptt_indexed_20261112.bin').write_bytes(encoded)
    prefix = bytes([len(CLASS)]) + CLASS
    assert encoded.startswith(prefix)
    # 原6df480签名包长度尚未独立用公钥验签。384字节边界由完整结构验证支持。
    envelope_size = 384
    ciphertext = encoded[len(prefix)+envelope_size:]
    key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')  # 原6de001..6de019
    # 原6ddc40的字段类型标记乘积取低30位；6ddeb0取十进制哈希+类名前16字节。
    plain = AES.new(key, AES.MODE_CBC, iv=IV).decrypt(ciphertext)
    padding = plain[-1]
    assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding])*padding
    plain = plain[:-padding]
    rows, consumed, tail = parse(plain)
    (HERE/'common_reward_ptt_decoded_20261112.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    (HERE/'common_reward_ptt_decoded_20261112.bin').write_bytes(plain)
    report = dict(schema='original-common-reward-ptt-static-decode-v1', source=str(SOURCE),
                  logical_name=NAME, path_hash=hex(target), index_count=count, sfc_offset=offset,
                  index_sha256=hashlib.sha256(index).hexdigest(), compressed_size=compressed_size,
                  compressed_sha256=hashlib.sha256(compressed).hexdigest(),
                  encoded_size=len(encoded), encoded_sha256=hashlib.sha256(encoded).hexdigest(),
                  signature_envelope_size=envelope_size, signature_verified=False,
                  schema_hash=SCHEMA_HASH, schema_hash_independently_verified=True,
                  plain_size=len(plain), plain_sha256=hashlib.sha256(plain).hexdigest(),
                  fields=FIELDS, record_count=len(rows), records_end=consumed,
                  tail_hex=tail.hex(), runtime_enabled=False, inventory_writes=[])
    (HERE/'common_reward_ptt_decoding_20261112.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps({k: report[k] for k in ['record_count', 'plain_size', 'records_end', 'tail_hex', 'signature_verified', 'schema_hash_independently_verified']}))


if __name__ == '__main__':
    main()
