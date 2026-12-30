"""Reproduce offline evidence for ordinary-map player PK protection."""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import struct
from unittest.mock import patch
from xml.etree import ElementTree

from identity_fishing_regions import contains_row, plane_eligible
from static.mall import emulate_empty_actor as oracle
from static.mall.emulate_empty_actor import CPU, OUTPUT, m as native


ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / 'static'
AREA_FLAGS = ('SafeArea', 'MainCitySafeArea', 'PKArea', 'ForceFightArea')


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def xml(path):
    return ElementTree.fromstring(path.read_bytes().replace(b'[XlsProp]', b'XlsProp'))


def audit_regions():
    folder = STATIC / 'calendar'
    config = json.loads((folder / 'resources_force_area_extra_sources.json').read_bytes())
    geometry = json.loads((STATIC / 'identity/fishing_region_sources.json').read_bytes())
    maps = {}
    for source in config['rows']:
        if not source['path'].endswith('RegionBasic.xml'):
            continue
        mid = source['map_id']
        original = source['path'].removesuffix('RegionBasic.xml') + 'AreaCfg.xml'
        area, = [row for row in geometry['rows'] if row['map_id'] == mid and row['path'] == original]
        basic_path = folder / source['file']
        area_path = STATIC / 'identity' / area['file']
        assert digest(basic_path) == source['sha256']
        assert digest(area_path) == area['sha256']
        regions = [node.attrib for node in xml(basic_path).iter() if 'ID' in node.attrib and
                   any(node.attrib.get(flag) == 'true' for flag in AREA_FLAGS)]
        instances = [node.attrib for node in xml(area_path).iter() if 'AreaID' in node.attrib]
        counts = Counter()
        rows = []
        for region in regions:
            flags = [flag for flag in AREA_FLAGS if region.get(flag) == 'true']
            counts.update(flags)
            circles = []
            for node in instances:
                if node['AreaID'] != region['ID']:
                    continue
                assert node['TemplateFlag'] == 'None'
                assert node['TemplateOffsetX'] == node['TemplateOffsetY'] == '0'
                assert node['AreaType'] == 'AREA_SHAPE_CIRCLE'
                x, y, radius = (int(Decimal(node[key])) for key in ('PosX', 'PosY', 'LRange'))
                layer = int(node['AlignedLayer'])
                circle = dict(shape=node['AreaType'], instance_id=int(node['InstanceID']),
                              x=x, y=y, radius=radius, group_plane=layer)
                assert radius > 1 and contains_row(circle, (x, y))
                assert contains_row(circle, (x + radius - 1, y))
                assert not contains_row(circle, (x + radius, y))
                assert not contains_row(circle, (x + radius + 1, y))
                assert plane_eligible(layer, layer) and not plane_eligible(layer, layer + 1)
                circles.append(circle)
            assert circles, (mid, region['ID'])
            rows.append(dict(area_id=int(region['ID']), name=region['C_BaseInstanceName'],
                             open=region['IsOpen'] == 'true', region_plane=int(region['PlaneID']),
                             priority=int(region['Priority']), flags=flags, geometry=circles))
        maps[mid] = dict(flags=dict(counts), regions=rows, region_basic=source, area_config=area)
    return maps


def audit_native():
    captures = {}
    for name, va, size in (
        ('level_registration', 0x75ee0c, 0x42),
        ('level_switch_check', 0x243afea, 0x35),
        ('attack_maincity', 0x1a644dc, 0x1f),
        ('attack_level', 0x1a64639, 0x50),
        ('attack_actor_protection', 0x1a647c6, 0x2e),
        ('actor579_maincity', 0x1d09890, 0x20),
        ('actor_update_type6_maincity', 0x1d172ef, 0x0c),
        ('area_safe_pk_force_fields', 0x308617a, 0xd0),
        ('area_maincity_field', 0x30867ac, 0x41),
        ('maincity_setter', 0x2f92e10, 0x1a),
        ('status_registration', 0x1b1dc29, 0x22),
        ('status_dispatch', 0x1a105b0, 0x48),
        ('status_flag_store', 0x1a10aa7, 0x0a),
    ):
        code = native.rd(va, size)
        assert len(code) == size
        captures[name] = dict(va=hex(va), size=size, sha256=hashlib.sha256(code).hexdigest())

    for previous in (0, 1):
        for new in (0, 1):
            cpu = CPU(b'')
            cpu.put('dl', new)
            cpu.write(OUTPUT + 0x1a9, previous - 0x25, 1)
            cpu.run(0x2f92e10)
            assert (cpu.read(OUTPUT + 0x1a9, 1) + 0x25) & 255 == new
            assert cpu.read(OUTPUT + 8, 4) == int(previous != new)

    status = 0x22
    status_table = STATIC / 'mall/fashion_resources/original_status_table_20261111.xml'
    status_rows = [node for node in xml(status_table).iter()
                   if node.attrib.get('m_enStatus') == 'E_ST_PK_PROTECT']
    assert len(status_rows) == 1 and status_rows[0].attrib['m_enCategory'] == 'E_SCG_BUFF'
    assert native.rd(0x1b1dc45, 6) == bytes.fromhex('c70022000000')
    table_slot = native.rd(0x1a10b04 + status - 0xc, 1)[0]
    offset, = struct.unpack('<I', native.rd(0x1a10ae0 + table_slot * 4, 4))
    assert native.IB + offset == 0x1a10aa7
    assert native.rd(0x1a10aaa, 7) == bytes.fromhex('4088a8cc150000')
    return captures


def audit_attack_conditions(level):
    class ConfigCPU(CPU):
        def read(self, address, size):
            if address == 0x67ed3e0 and size == 8:
                return OUTPUT + 0x7000
            return super().read(address, size)

    # Interpret each original condition slice up to its observed accept/deny branch.
    def allowed(cpu, start, continued):
        denied = 0x1a64829
        exits = {va: next(native.MD.disasm(b'\xc3', va)) for va in (denied, continued)}
        saved = oracle.instruction
        with patch.object(oracle, 'instruction', side_effect=lambda va: exits[va] if va in exits else saved(va)):
            cpu.run(start)
        branch = int(cpu.tail[-1][0], 16)
        assert branch in exits
        return branch == continued

    levels = [(level + 1, level, 3, 1, True), (level - 1, level, 3, 1, False),
              (level, level - 1, 3, 1, False), (level, level, 3, 1, True),
              (level, level, 5, 1, False), (level, level, 3, 5, False)]
    for a, b, a_mode, b_mode, expected in levels:
        cpu = ConfigCPU(b'')
        cpu.write(OUTPUT + 0x73cc, level, 4)
        for register, offset, current, mode in (('r13', 0, a, a_mode), ('rsi', 0x2000, b, b_mode)):
            ptr = OUTPUT + offset
            cpu.put(register, ptr)
            cpu.write(ptr + 0x100, current - 0x25, 1)
            cpu.write(ptr + 0x19c, mode - 0x25, 1)
        assert allowed(cpu, 0x1a64639, 0x1a6468e) is expected

    flags = [(0, 0, True), (1, 0, False), (0, 1, False)]
    for a, b, expected in flags:
        cpu = CPU(b'')
        cpu.put('r13', OUTPUT)
        cpu.put('rsi', OUTPUT + 0x2000)
        cpu.write(OUTPUT + 0x1a9, a - 0x25, 1)
        cpu.write(OUTPUT + 0x21a9, b - 0x25, 1)
        assert allowed(cpu, 0x1a644dc, 0x1a644fb) is expected

    restrictions = [(0, 0, 0, 0, True), (1, 0, 0, 0, False), (0, 1, 0, 0, False),
                    (0, 0, 1, 0, False), (0, 0, 0, 1, False), (2, 2, 0, 0, True)]
    for a_rule, b_rule, a_buff, b_buff, expected in restrictions:
        cpu = CPU(b'')
        cpu.put('r13', OUTPUT)
        cpu.put('rsi', OUTPUT + 0x2000)
        cpu.put('rbp', OUTPUT + 0x5000)
        cpu.write(cpu.get('rsp') + 0x30, OUTPUT, 8)
        cpu.write(OUTPUT + 0x5067, OUTPUT + 0x2000, 8)
        cpu.write(OUTPUT + 0x1b4, a_rule - 0x25, 1)
        cpu.write(OUTPUT + 0x21b4, b_rule - 0x25, 1)
        cpu.write(OUTPUT + 0x15cc, a_buff, 1)
        cpu.write(OUTPUT + 0x35cc, b_buff, 1)
        assert allowed(cpu, 0x1a647c6, 0x1a647f4) is expected
    return dict(level_and_mode=len(levels), maincity=len(flags), rule_and_buff=len(restrictions))


def main():
    arguments = argparse.ArgumentParser()
    arguments.add_argument('--output', required=True, type=Path)
    path = arguments.parse_args().output
    config = {p.relative_to(ROOT).as_posix(): dict(sha256=digest(p),
              mPKminLevel=int(xml(p).find('GeRuntimeConfig').attrib['mPKminLevel']))
              for p in sorted(STATIC.glob('config_GeRuntimeConfig_*.xml'))}
    assert len(config) == 2 and {row['mPKminLevel'] for row in config.values()} == {40}
    regions = audit_regions()
    native_ranges = audit_native()
    conditions = audit_attack_conditions(40)
    status_table = STATIC / 'mall/fashion_resources/original_status_table_20261111.xml'
    data = dict(schema='ordinary-pk-protection-evidence-v1', config=config, map_regions=regions,
                status_source=dict(path=status_table.relative_to(ROOT).as_posix(), sha256=digest(status_table)),
                capture_sha256=digest(native.DUMP_PATH), pe_sha256=digest(native.EXE_PATH),
                native_ranges=native_ranges, cache_setter_cases=4, native_condition_cases=conditions,
                original_client_executed=False, ordinary_pk_enabled=False)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print({mid: (len(row['regions']), sum(len(r['geometry']) for r in row['regions']))
           for mid, row in regions.items()}, '4 cache setter cases, PK minimum level 40', conditions)


if __name__ == '__main__':
    main()
