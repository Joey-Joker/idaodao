"""Build the original public-map main-city geometry from exact archive members."""

import argparse
from compression import zstd
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import struct
from xml.etree import ElementTree

from identity_fishing_regions import contains_row
from static.world_mobs.probe_original_sources import path_hash


CORE = Path(__file__).resolve().parents[2]
GAME = CORE.parents[1]
INVENTORY = 'static/world_mobs/source_inventory.json'
ARCHIVE = 'Cache/otherbin.sfc'


def member(package, path, offset):
    package.seek(offset)
    length, = struct.unpack('<I', package.read(4))
    if not 0 < length <= 16 * 1024 * 1024:
        raise ValueError(f'Invalid original archive member size: {path}')
    raw = zstd.ZstdDecompressor().decompress(package.read(length), max_length=64 * 1024 * 1024)
    source = dict(path=path, path_hash=f'{path_hash(path):016x}', offset=offset,
                  compressed_bytes=length, sha256=hashlib.sha256(raw).hexdigest())
    tree = ElementTree.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"', b'', raw))
    return tree, source


def shape(node):
    values = node.attrib
    if (values['TemplateFlag'] != 'None'
        or values['TemplateOffsetX'] != '0' or values['TemplateOffsetY'] != '0'):
        raise ValueError(f'Main-city geometry requires its original template transform: {values["AreaID"]}')
    x, y = (int(Decimal(values[key])) for key in ('PosX', 'PosY'))
    row = dict(shape=values['AreaType'], instance_id=int(values['InstanceID']),
               x=x, y=y, group_plane=int(values['AlignedLayer']))
    if row['shape'] == 'AREA_SHAPE_CIRCLE':
        radius = row['radius'] = int(Decimal(values['LRange']))
        assert radius > 0 and contains_row(row, (x + radius - 1, y))
        assert not contains_row(row, (x + radius, y))
    elif row['shape'] == 'AREA_SHAPE_RECTANGLE':
        row['half_x'], row['half_y'] = (int(Decimal(values[key])) for key in ('LHeight', 'LWidth'))
        bx, by = x + row['half_x'], y + row['half_y']
        assert row['half_x'] > 0 and row['half_y'] > 0 and contains_row(row, (bx, by))
        assert not contains_row(row, (bx + 1, by))
        assert not contains_row(row, (bx, by + 1))
    else:
        raise ValueError(f'Unsupported original main-city shape: {row["shape"]}')
    return row


def build():
    inventory = (CORE / INVENTORY).read_bytes()
    maps = json.loads(inventory)['wild_maps']
    proven = {}
    unresolved = []
    with (GAME / ARCHIVE).open('rb') as package:
        magic, version, count = struct.unpack('<III', package.read(12))
        if (magic, version) != (0x1a434653, 4):
            raise ValueError('Unexpected original map archive header')
        raw_index = package.read(count * 12)
        index = dict(struct.iter_unpack('<QI', raw_index))
        for entry in maps:
            map_id = entry['map_id']
            base = f'Data\\Server\\{entry["root_dir"]}\\{entry["config_subdir"]}\\'
            paths = [base + name for name in ('RegionBasic.xml', 'AreaCfg.xml')]
            keys = [path_hash(path) for path in paths]
            if any(key not in index for key in keys):
                unresolved.append(map_id)
                continue
            (basic, basic_source), (areas, area_source) = [
                member(package, path, index[key]) for path, key in zip(paths, keys, strict=True)]
            if (basic.tag, areas.tag) != ('ResAreaFuncCfg', 'ResAreaCfg'):
                raise ValueError(f'Unexpected original region roots: {map_id}')
            rows = []
            for node in basic.iter():
                attrs = node.attrib
                if attrs.get('MainCitySafeArea') != 'true' or attrs['IsOpen'] != 'true':
                    continue
                if attrs['SafeArea'] != 'true' or attrs['TemplateFlag'] != 'None':
                    raise ValueError(f'Unsupported original main-city region: {map_id}:{attrs["ID"]}')
                geometry = [shape(area) for area in areas.iter() if area.attrib.get('AreaID') == attrs['ID']]
                if not geometry:
                    raise ValueError(f'Original main-city geometry missing: {map_id}:{attrs["ID"]}')
                rows.append(dict(area_id=int(attrs['ID']), region_plane=int(attrs['PlaneID']),
                                 geometry=geometry))
            proven[map_id] = dict(region_basic=basic_source, area_config=area_source, regions=rows)
    return dict(schema='original-maincity-regions-v1',
                map_inventory=dict(path=INVENTORY, sha256=hashlib.sha256(inventory).hexdigest()),
                archive=dict(path=ARCHIVE, index_sha256=hashlib.sha256(raw_index).hexdigest()),
                maps=proven, unresolved_map_ids=sorted(unresolved))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    data = build()
    all_regions = [row for entry in data['maps'].values() for row in entry['regions']]
    all_shapes = [shape for row in all_regions for shape in row['geometry']]
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                           encoding='utf-8')
    print(f'{len(data["maps"])} map source pairs, {len(all_regions)} main-city regions, '
          f'{len(all_shapes)} geometric instances, {len(data["unresolved_map_ids"])} unresolved maps')


if __name__ == '__main__':
    main()
