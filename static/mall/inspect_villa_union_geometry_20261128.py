"""读取原共建地块连接及允许形状表，不执行客户端。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.decode_common_reward_ptt_20261112 import path_hash

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = Path(__file__).with_name('villa_union_geometry_contract_20261128.json')


if __name__ == '__main__':
    archive = ROOT / 'SFC/TableBin.sfc'
    tables = {}
    with archive.open('rb') as stream:
        header = stream.read(24)
        count = struct.unpack_from('<I', header, 8)[0]
        index = stream.read(count*12)
        offsets = dict(struct.iter_unpack('<QI', index))
        for name in ('VillaUnionBuildTable', 'VillaUnionBuildTypeTable', 'VillaUnionBuildTypeAllowTable'):
            member = 'Data/Table/Villa/' + name + '.xml'
            key = path_hash(member)
            offset = offsets[key]
            stream.seek(offset)
            packed = stream.read(struct.unpack('<I', stream.read(4))[0])
            raw = zstd.decompress(packed)
            root = ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw))
            rows = [dict(row.attrib) for row in root.iter() if 'iId' in row.attrib]
            tables[name] = dict(member=member, path_hash=hex(key), entry_offset=offset,
                compressed_bytes=len(packed), compressed_sha256=sha256(packed).hexdigest(),
                decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest(), rows=rows)
            print(name, len(rows))
    report = dict(schema='villa-union-original-geometry-v1', archive=str(archive),
        index_sha256=sha256(index).hexdigest(), tables=tables,
        limits=['These tables identify original connection slots and border objects, not root EntityCreate transforms.'])
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
