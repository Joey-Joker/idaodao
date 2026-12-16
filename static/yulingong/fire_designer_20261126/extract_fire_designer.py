"""Extract the three fire-map DesignerStats entries by exact SFC path hash."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
GAME = ROOT.parents[1]
ARCHIVE = GAME / 'Cache/otherbin.sfc'
OUT = Path(__file__).resolve().parent
MAPS = {43001: 44301, 43002: 44302, 43003: 44303}
EVENT_MAP = ROOT / 'static/dungeons/event_chain/GenericSceneMapCfg_2322693467.xml'
PLANE_TABLE = ROOT / 'static/dungeons/Data.Table.Plane.PlaneTable.PlaneTable_DLYLG_1352885954.xml'
sys.path.insert(0, str(ROOT.parent / 'server_build/src'))
from compression import zstd


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value = (value * 0x43 + byte) & 0xffffffffffffffff
    return value


def extract():
    event_raw = EVENT_MAP.read_bytes()
    event_root = ET.fromstring(event_raw)
    event_links = {int(row.findtext('map_id')): int(row.findtext('logic_id'))
                   for row in event_root.findall('.//generic_sc_map')}
    plane_raw = PLANE_TABLE.read_bytes()
    plane_root = ET.fromstring(plane_raw.replace(b'[XlsProp]', b'XlsProp'))
    planes = {int(row.get('dwPlaneId')): row.attrib for row in plane_root.iter('m_Planes')
              if row.get('dwPlaneId') is not None}
    for map_id, logic_id in MAPS.items():
        if event_links.get(map_id) != logic_id:
            raise ValueError(f'event map link changed for {map_id}: {event_links.get(map_id)}')
        plane = planes[map_id]
        if plane['dwMapId'] != str(map_id):
            raise ValueError(f'plane/map identity mismatch for {map_id}: {plane}')
    with ARCHIVE.open('rb') as stream:
        header = stream.read(12)
        magic, version, count = struct.unpack('<III', header)
        if (magic, version) != (0x1a434653, 4):
            raise ValueError(f'unexpected SFC header: {header.hex()}')
        index_raw = stream.read(count * 12)
        rows = list(struct.iter_unpack('<QI', index_raw))
        if len(rows) != count or any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
            raise ValueError('SFC index is incomplete or not uniquely sorted')
        index = {key: (ordinal, offset) for ordinal, (key, offset) in enumerate(rows)}
        results = []
        for map_id, logic_id in MAPS.items():
            original_path = (f'Data\\Server\\level_025YL\\planes_{map_id}'
                             '\\DesignerStats.xml')
            key = path_hash(original_path)
            if key not in index:
                raise KeyError(f'no Cache/otherbin.sfc index entry for {original_path} ({key:016x})')
            ordinal, offset = index[key]
            stream.seek(offset)
            compressed_length, = struct.unpack('<I', stream.read(4))
            compressed = stream.read(compressed_length)
            if len(compressed) != compressed_length:
                raise ValueError(f'truncated frame for {original_path}')
            raw = zstd.decompress(compressed)
            root = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            if root.tag != 'DesignerStats':
                raise ValueError(f'{original_path}: unexpected root {root.tag}')
            items = list(root.iter('DesignerItem'))
            output_name = f'otherbin_designer_{offset + 4}.bin'
            results.append(dict(map_id=map_id, logic_id=logic_id, original_path=original_path,
                                path_hash=f'{key:016x}', index_ordinal=ordinal,
                                index_record_offset=12 + ordinal * 12, archive_offset=offset,
                                frame=offset + 4, compressed_length=compressed_length,
                                compressed_sha256=sha(compressed), output=output_name,
                                bytes=len(raw), sha256=sha(raw), designer_items=len(items),
                                map_ids=dict(sorted(Counter(i.get('MapID', '') for i in items).items())),
                                object_types=dict(sorted(Counter(i.get('ObjectType', '') for i in items).items())),
                                raw=raw))
        return dict(archive_bytes=ARCHIVE.stat().st_size, archive_header=header.hex(),
                    index_entries=count, index_sha256=sha(index_raw),
                    source_hashes=dict(event_map=sha(event_raw), plane_table=sha(plane_raw)),
                    maps=results)


def contract(report):
    lines = [
        '离火地图 DesignerStats 原件提取契约（2026-11-26）',
        '',
        '来源：D:/天涯明月刀/Cache/otherbin.sfc；SFC v4 的精确路径哈希索引。',
        '索引范围：仅读取索引表，并按三个已知键读取对应压缩帧；未遍历归档帧。',
        '路径哈希算法与 static/audit_story_bamboo_10200_completion.py 的 path_hash 一致。',
        f"归档字节数={report['archive_bytes']}；头={report['archive_header']}；"
        f"索引项={report['index_entries']}；索引SHA256={report['index_sha256']}。",
        '',
        '地图表映射：GenericSceneMapCfg_2322693467.xml 给出 43001→44301、43002→44302、43003→44303；',
        'PlaneTable_DLYLG_1352885954.xml 将三者分别列为 PlaneId/MapId，且每行dwMapId等于dwPlaneId。',
        f"  GenericSceneMapCfg SHA256={report['source_hashes']['event_map']}；"
        f"PlaneTable SHA256={report['source_hashes']['plane_table']}。",
        '',
    ]
    for row in report['maps']:
        lines.extend([
            f"地图 {row['map_id']} / 逻辑 {row['logic_id']}：",
            f"  原路径：{row['original_path']}",
            f"  path_hash={row['path_hash']}；index ordinal={row['index_ordinal']}；"
            f"index record offset={row['index_record_offset']}；archive offset={row['archive_offset']}；"
            f"frame={row['frame']}。",
            f"  压缩长度={row['compressed_length']}；压缩SHA256={row['compressed_sha256']}。",
            f"  原件={row['output']}；字节数={row['bytes']}；SHA256={row['sha256']}。",
            f"  XML根={row['root']}；DesignerItem={row['designer_items']}；"
            f"MapID分布={row['map_ids']}；ObjectType分布={row['object_types']}。",
            '',
        ])
    lines.extend([
        '提取保持解压后的原始 XML 字节；[XlsProp] 仅在内存解析时替换，不改写原件。',
        '该契约证明路径与归档帧的对应及 DesignerStats 内容摘要；不单独证明服务端如何消费这些点位。',
        '',
    ])
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--write', action='store_true')
    mode.add_argument('--check', action='store_true')
    args = parser.parse_args()
    report = extract()
    for row in report['maps']:
        row['root'] = 'DesignerStats'
    contract_text = contract(report)
    contract_path = OUT / 'fire_designer_contract_20261126.txt'
    if args.write:
        for row in report['maps']:
            (OUT / row['output']).write_bytes(row.pop('raw'))
        contract_path.write_text(contract_text, encoding='utf8', newline='\n')
    else:
        for row in report['maps']:
            raw = row.pop('raw')
            asset = OUT / row['output']
            if not asset.is_file() or asset.read_bytes() != raw:
                raise AssertionError(f'extracted original differs: {asset}')
        if contract_path.read_text(encoding='utf8') != contract_text:
            raise AssertionError(f'contract differs: {contract_path}')
    print(f"{'write' if args.write else 'check'} PASS: " + ', '.join(
        f"{r['map_id']}={r['output']} sha256={r['sha256']}" for r in report['maps']))


if __name__ == '__main__':
    main()
