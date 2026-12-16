"""Extract source-authored 羽林宫 spawn regions from the cached resource frames."""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
GAME_ROOT = ROOT.parent.parent
TABLES = ROOT / 'tmp/yulingong_tables.json'
GROUP_RESPAWN = ROOT / 'static/npc/original_tables/GroupRespawnTable_0.xml'
ARCHIVE = GAME_ROOT / 'Cache/otherbin.sfc'
OUT = Path(__file__).with_name('area_catalog.json')
sys.path.insert(0, str(ROOT.parent / 'server_build/src'))
from sfc_unpack import scan_zstd_frames
from compression import zstd


def area_rows(raw, region_ids):
    result = {}
    for region_id in sorted(region_ids, key=int):
        marker = struct.pack('<I', int(region_id))
        offset = raw.find(marker)
        if offset < 2 or raw[offset - 2:offset] != b'\x11\x00':
            raise ValueError(f'羽林宫区域配置缺少AreaID {region_id}')
        area_type, = struct.unpack_from('<I', raw, offset + 4)
        x, y, z = struct.unpack_from('<3i', raw, offset + 8)
        region_height_2, radius, width, height = struct.unpack_from('<4I', raw, offset + 24)
        if area_type not in (0, 1):
            raise ValueError(f'羽林宫区域形状未支持: {region_id}={area_type}')
        result[region_id] = dict(shape=('circle' if area_type == 0 else 'rectangle'),
            x=x, y=y, z=z, radius=radius // 256, width=width // 256,
            height=height // 256, layer=0, region_height_2=region_height_2 // 256)
    return result


def build():
    tables = json.loads(TABLES.read_text(encoding='utf8'))
    table = {row['table_class']: [item['attr'] for item in row['rows']] for row in tables}
    node_planes = {row['PlaneId'] for row in table['YulingongMapNodeTable']}
    group_root = ET.fromstring(GROUP_RESPAWN.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    groups = {row.get('nID'): row.attrib for row in group_root.iter('m_Items')}
    area_ids = {plane: set() for plane in node_planes}
    for row in table['YulingongLevelRespawnTable']:
        plane = row['nPlaneID']
        if plane not in area_ids:
            continue
        for field in ('nGroupRespawnID', 'nBossGroupRespawnID'):
            for group_id in row.get(field, '').split(';'):
                if group_id:
                    area_ids[plane].add(groups[group_id]['nRegionID'])

    wanted = set(area_ids) - {plane for plane, ids in area_ids.items() if not ids}
    assets = {}
    frame_pattern = re.compile(rb'level_025YL\.planes_(\d+)\.AreaCfg', re.IGNORECASE)
    with ARCHIVE.open('rb') as stream:
        for position in scan_zstd_frames(ARCHIVE):
            stream.seek(position - 4)
            size, = struct.unpack('<I', stream.read(4))
            if not 0 < size <= 8 * 1024 * 1024:
                continue
            try:
                raw = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=48 * 1024 * 1024)
            except zstd.ZstdError:
                continue
            match = frame_pattern.search(raw)
            if match:
                plane = match.group(1).decode('ascii')
                if plane in wanted:
                    assets[plane] = dict(position=position, raw=raw)

    result = {}
    for plane in sorted(wanted, key=int):
        asset = assets.get(plane)
        if asset is None:
            continue
        raw = asset['raw']
        result[plane] = dict(frame=asset['position'],
            sha256=hashlib.sha256(raw).hexdigest(), areas=area_rows(raw, area_ids[plane]))
    return dict(schema='yulingong-area-catalog-v1',
        archive_sha256=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(), planes=result)


if __name__ == '__main__':
    catalog = build()
    OUT.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({plane: len(row['areas']) for plane, row in catalog['planes'].items()},
                     ensure_ascii=False))
