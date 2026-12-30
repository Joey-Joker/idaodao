"""提取成就引用的原EntityTable行，保留操作条件和动作。"""
from collections import Counter
import hashlib
import json
import mmap
from pathlib import Path
import re
import sys
import struct
import xml.etree.ElementTree as ET
from compression import zstd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from achievement_catalog import event_requirements
sys.path.insert(0, str(HERE.parent / 'world_mobs'))
from probe_original_sources import path_hash

source = HERE.parents[3] / 'analysis/server_build/out/tablebin_decomp.bin'
targets = {row['iAchvReqParam1'] for row in event_requirements()[148]}
pattern = re.compile(rb'<m_vecEntity\s+m_nID="(?:' +
                     b'|'.join(str(tid).encode() for tid in sorted(targets)) + rb')"[^>]+/>')
rows = {}
with source.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
    for match in pattern.finditer(data):
        raw = match[0]
        row = dict(ET.fromstring(raw).attrib)
        tid = int(row['m_nID'])
        if tid in rows:
            assert rows[tid]['attributes'] == row, tid
            continue
        rows[tid] = dict(attributes=row, offset=match.start(), bytes=len(raw),
                         sha256=hashlib.sha256(raw).hexdigest())
inventory_path = HERE.parent / 'world_mobs/source_inventory.json'
inventory = json.loads(inventory_path.read_bytes())
maps = {}
with (HERE.parents[3] / 'Cache/otherbin.sfc').open('rb') as stream:
    magic, version, count = struct.unpack('<4sII', stream.read(12))
    assert magic == b'SFC\x1a' and version == 4
    raw_index = stream.read(count * 12)
    index = dict(struct.iter_unpack('<QI', raw_index))
    for world in inventory['wild_maps']:
        path = 'Data\\Server\\' + world['root_dir'] + '\\' + world['config_subdir'] + '\\EntityPointConfig.xml'
        key = path_hash(path)
        if key not in index:
            continue
        offset = index[key]
        stream.seek(offset)
        length, = struct.unpack('<I', stream.read(4))
        raw = zstd.ZstdDecompressor().decompress(stream.read(length), max_length=64 * 1024 * 1024)
        tree = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        points = [dict(node.attrib) for node in tree.iter('PointCfg')
                  if int(node.attrib.get('TypeId', 0)) in targets]
        if not points:
            continue
        for point in points:
            assert point['mIsEntity'] == 'true'
            assert point['TemplateFlag'] == 'None'
            assert point['TemplateOffsetX'] == point['TemplateOffsetY'] == '0'
        maps[world['map_id']] = dict(points=points, path=path, path_hash=f'{key:016x}',
                                     archive='Cache/otherbin.sfc', offset=offset,
                                     bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
placed = {int(point['TypeId']) for world in maps.values() for point in world['points']}
document = dict(schema='original-achievement-entities-v1', source=str(source.relative_to(HERE.parents[3])),
                rows=rows, missing=sorted(targets - rows.keys()), maps=maps, unplaced=sorted(targets-placed),
                mapconfig_inventory_sha256=hashlib.sha256(inventory_path.read_bytes()).hexdigest(),
                archive_index_sha256=hashlib.sha256(raw_index).hexdigest())
(HERE / 'entity_conditions.json').write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
print('entities', len(rows), 'missing', document['missing'])
print('maps/placements', {mid:len(world['points']) for mid,world in maps.items()}, 'unplaced', document['unplaced'])
for field in ('m_szCondition','m_szVisibleCondition','m_szPreAction','m_szPostAction','m_bCollectable','m_nCollectTime'):
    counts = Counter(re.sub(r'[0-9]+', '#', row['attributes'].get(field,'')) for row in rows.values())
    print(field, counts)
