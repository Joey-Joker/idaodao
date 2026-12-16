"""读取本地原始别业表及历史客户端指令，不执行客户端。"""
from pathlib import Path
import json
import mmap
import re
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE / 'static'))
ROOT = HERE.parents[1]


def table(offset):
    with (ROOT / 'analysis/server_build/out/tablebin_decomp.bin').open('rb') as stream:
        stream.seek(offset)
        raw = stream.read(4 * 1024 * 1024)
    name = re.match(rb'<(\w+)', raw)[1]
    if raw[:raw.index(b'>')].endswith(b'/'):
        raw = raw[:raw.index(b'>') + 1]
    else:
        end_tag = b'</' + name + b'>'
        raw = raw[:raw.index(end_tag) + len(end_tag)]
    xml = re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw)
    node = ET.fromstring(xml)
    rows = [dict(node.attrib)]
    return rows


if __name__ == '__main__':
    if sys.argv[1] == 'catalog':
        output = {}
        with (ROOT / 'analysis/server_build/out/tablebin_decomp.bin').open('rb') as stream:
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                for name in ('VillaBidTable', 'VillaCfgTable', 'LandResTable', 'VillaLevelTable'):
                    marker = b'<' + name.encode() + b'>'
                    start = data.find(marker)
                    assert start >= 0, name
                    end_tag = b'</' + name.encode() + b'>'
                    end = data.find(end_tag, start) + len(end_tag)
                    assert start < end < start + 4*1024*1024, (name, start, end)
                    raw = data[start:end]
                    from hashlib import sha256
                    node = ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw))
                    rows = [dict(row.attrib) for row in node.iter() if any(k.startswith(('i', 'sz', 'enum')) for k in row.attrib)]
                    output[name] = dict(offset=start, length=len(raw), sha256=sha256(raw).hexdigest(), rows=rows)
                    print(name, start, len(rows), rows[:1])
        path = HERE / 'static/mall/villa_original_catalog_20261128.json'
        path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    elif sys.argv[1] == 'furniture':
        from hashlib import sha256

        output = dict(tables=[], rows={})
        with (ROOT / 'analysis/server_build/out/tablebin_decomp.bin').open('rb') as stream:
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                position = 0
                while True:
                    start = data.find(b'<BuildingEntityTable>', position)
                    if start < 0:
                        break
                    end = data.find(b'</BuildingEntityTable>', start) + len(b'</BuildingEntityTable>')
                    assert start < end < start+32*1024*1024, (start, end)
                    raw = data[start:end]
                    node = ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw))
                    rows = [dict(row.attrib) for row in node.iter() if 'iEntityId' in row.attrib]
                    source = dict(offset=start, length=len(raw), sha256=sha256(raw).hexdigest(), count=len(rows))
                    output['tables'].append(source)
                    for row in rows:
                        tid = row['iEntityId']
                        assert tid not in output['rows'] or output['rows'][tid] == row, tid
                        output['rows'][tid] = row
                    print(source)
                    position = end
        (HERE / 'static/mall/villa_furniture_original_20261128.json').write_text(
            json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
        print('entities', len(output['rows']))
    elif sys.argv[1] == 'native':
        sys.path.insert(0, str(HERE))
        from static.mall.emulate_empty_actor import CPU, STREAM, NeedString
        output = {}
        for mid in (0x7293, 0x7294, 0x7295, 0x7297, 0x729F, 0x72A0, 0x72A3, 0x72A4, 0x72CF, 0x72C8, 0x72C9):
            wire = bytearray(50000)
            for _ in range(50):
                cpu = CPU(wire)
                cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
                try:
                    status, size = cpu.run(0x3BAC610)
                    output[hex(mid)] = dict(status=status, size=size, calls=cpu.calls[:20], body=wire[:size].hex())
                    print(hex(mid), status, size, cpu.calls[:5])
                    break
                except NeedString as error:
                    wire[error.args[0]:error.args[0]+4] = (1).to_bytes(4, 'big')
        (HERE / 'static/mall/villa_directory_codec_20261128.json').write_text(json.dumps(output, indent=2), encoding='utf-8')
    elif sys.argv[1] == 'terms':
        for relative in ('XVersion/WuXia_Client_dx12.exe', 'analysis/server_build/out/tablebin_decomp.bin'):
            with (ROOT / relative).open('rb') as stream:
                with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                    for term in (b'EnumVilla', b'EnumLand', b'VillaLand', b'VillaStatus', b'LandState'):
                        start = 0
                        for _ in range(8):
                            at = data.find(term, start)
                            if at < 0:
                                break
                            print(relative, term.decode(), at, repr(data[max(0, at-50):at+180]))
                            start = at+len(term)
    elif sys.argv[1] == 'tables':
        for offset in (460854218, 1658545138):
            rows = table(offset)
            print(json.dumps(dict(offset=offset, count=len(rows), rows=rows[:2]), ensure_ascii=False))
    else:
        import current_listen_static as client
        for selector in sys.argv[1:]:
            address, size = selector.split(':')
            client.dis(int(address, 16), int(size, 0))
