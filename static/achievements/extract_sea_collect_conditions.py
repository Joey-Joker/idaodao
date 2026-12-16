"""提取原航海图鉴类别，并核对原枚举注册与条件读取。"""
from contextlib import redirect_stdout
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parent))
import current_listen_static as native


def extract():
    source = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    offset, length = 780171316, 228061
    with source.open('rb') as stream:
        stream.seek(offset)
        data = stream.read(length)
    assert data.startswith(b'<NewObj ObjName="Data.Table.SeaCollect.SeaCollectTable"')
    assert data.endswith(b'</NewObj>')
    enums = {}
    for address in (0x30893cb, 0x3089435, 0x308949f, 0x3089509,
                    0x3089573, 0x30895dd, 0x3089647):
        code = native.rd(address, 12)
        assert code[:3] == b'\x48\x8d\x15' and code[7] == 0xb9
        name = native.string(address + 7 + struct.unpack_from('<i', code, 3)[0])
        enums[name] = struct.unpack_from('<I', code, 8)[0]
    rows = {}
    for row in re.findall(rb'<mSeaCollectRes [^>]+>', data):
        fields = {key.decode(): value.decode('utf8')
                  for key, value in re.findall(rb'([A-Za-z0-9_]+)="([^"]*)"', row)}
        if 'iId' in fields:
            rows[int(fields['iId'])] = dict(type=enums[fields['eCollectType']],
                                            name=fields['szName'])
    assert len(rows) == 145 and max(rows) < 1024
    document = dict(schema='original-sea-collect-conditions-v1',
                    source=dict(path=str(source.relative_to(ROOT)), offset=offset,
                                bytes=length, sha256=hashlib.sha256(data).hexdigest()),
                    enums=enums, rows=rows)
    (HERE / 'sea_collect_types.json').write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    with (HERE / 'sea_collect_condition_checks.txt').open('w', encoding='utf8') as output:
        with redirect_stdout(output):
            print('Historical saved DX12 instructions; no live client execution.')
            print('type243 compares original SeaCollect type, then counts unlocked bits by collect id.')
            native.dis(0x1f0d9f2, 0x3e)
            native.dis(0x32c8eb0, 0x97)
            native.dis(0x308930c, 0x361)
    print(len(rows), enums)


if __name__ == '__main__':
    extract()
