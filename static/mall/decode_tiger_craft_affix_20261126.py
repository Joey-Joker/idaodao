"""只读恢复原 AffixGenTable；不推断普通制造映射或好运概率公式。"""
from pathlib import Path
import hashlib
import json
import struct
import sys

from Crypto.Cipher import AES
from compression import zstd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.decode_common_reward_ptt_20261112 import Reader, path_hash

SOURCE = Path('D:/天涯明月刀/SFC/TableBin.sfc')
NAME = 'Cache/Data/Table/AffixTable/AffixGenTable.bin'
CLASS = 'AffixGenTable'
FIELDS = [('iID', 'i32'), ('iAffix1Prob', 'i32'), ('iAffix2Prob', 'i32'),
          ('iAffix1IDArray', 'vector'), ('iAffix2IDArray', 'vector')]
SCHEMA_HASH = pow(61, len(FIELDS), 1 << 30)
IV = (str(SCHEMA_HASH) + CLASS).encode('ascii')[:16]


def parse(plain):
    reader = Reader(plain)
    if (reader.qname(), reader.qname(), reader.number('<H')) != (CLASS, CLASS, 1):
        raise ValueError('Original AffixGenTable header mismatch')
    count = reader.number('<I')
    rows = []
    for index in range(count):
        offset = reader.pos
        if reader.number('<H') != len(FIELDS):
            raise ValueError(f'AffixGen row {index} field count at {offset}')
        row = {name: reader.field(kind) for name, kind in FIELDS}
        row.update(_offset=offset, _size=reader.pos-offset)
        rows.append(row)
    if len({row['iID'] for row in rows}) != count:
        raise ValueError('Duplicate original AffixGen IDs')
    records_end = reader.pos
    if (reader.qname(), reader.number('<H'), reader.number('<I')) != ('QSSplitTableBase', 1, 0):
        raise ValueError('Original AffixGen split-table tail mismatch')
    if (reader.qname(), reader.number('<H'), reader.field('qstring'), reader.number('<I')) != (
            'GameObj', 2, 'Data.Table.AffixTable.AffixGenTable', 1024):
        raise ValueError('Original AffixGen object tail mismatch')
    if reader.pos != len(plain):
        raise ValueError('Unconsumed original AffixGen bytes')
    return rows, records_end


def recover(source=SOURCE):
    with Path(source).open('rb') as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:4] != b'SFC'+bytes([26]):
            raise ValueError('Original SFC header mismatch')
        version, count = struct.unpack_from('<II', header, 4)
        if version != 4:
            raise ValueError('Original SFC version mismatch')
        index = stream.read(count*12)
        matches = [offset for name_hash, offset in struct.iter_unpack('<QI', index)
                   if name_hash == path_hash(NAME)]
        if len(matches) != 1:
            raise ValueError('Original AffixGen SFC index is not unique')
        stream.seek(matches[0])
        compressed_size = struct.unpack('<I', stream.read(4))[0]
        compressed = stream.read(compressed_size)
        if len(compressed) != compressed_size:
            raise ValueError('Truncated original AffixGen SFC block')
    encoded = zstd.ZstdDecompressor().decompress(compressed, max_length=2*1024*1024)
    prefix = bytes([len(CLASS)])+CLASS.encode('ascii')
    if not encoded.startswith(prefix):
        raise ValueError('Original AffixGen envelope class mismatch')
    ciphertext = encoded[len(prefix)+384:]
    key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
    plain = AES.new(key, AES.MODE_CBC, iv=IV).decrypt(ciphertext)
    padding = plain[-1]
    if not 1 <= padding <= 16 or plain[-padding:] != bytes([padding])*padding:
        raise ValueError('Original AffixGen padding mismatch')
    rows, records_end = parse(plain[:-padding])
    return dict(logical_name=NAME, path_hash=hex(path_hash(NAME)), sfc_offset=matches[0],
                index_count=count, index_sha256=hashlib.sha256(index).hexdigest(),
                compressed_size=compressed_size, compressed_sha256=hashlib.sha256(compressed).hexdigest(),
                encoded_size=len(encoded), encoded_sha256=hashlib.sha256(encoded).hexdigest(),
                signature_envelope_size=384, signature_verified=False,
                schema_hash=SCHEMA_HASH, iv_hex=IV.hex(), schema_hash_independently_derived=True,
                plaintext_size=len(plain)-padding,
                plaintext_sha256=hashlib.sha256(plain[:-padding]).hexdigest(),
                read_to_eof=True, records_end=records_end, tail_hex=plain[records_end:-padding].hex(),
                row_count=len(rows), rows=rows)


if __name__ == '__main__':
    result = recover()
    print(json.dumps({key: value for key, value in result.items() if key != 'rows'}, ensure_ascii=False))
