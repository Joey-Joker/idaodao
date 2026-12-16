"""Verify the original PK score table and client-side name color selection."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
from unittest.mock import patch

from static.mall import emulate_empty_actor as oracle
from static.skill_semantics.build_maincity_pk_regions import member
from static.world_mobs.probe_original_sources import path_hash


GAME = Path(__file__).resolve().parents[4]
ARCHIVE = 'SFC/TableBin.sfc'
VALUE_PATH = r'Data\Table\PKValue.xml'
PRISON_PATH = r'Data\Table\ShiJing\ShiJingPrisonTable.xml'
COLOR = {f'NAME_COLOR_{name}': number
         for number, name in enumerate(('WHITE', 'YELLOW', 'RED', 'PURPLE', 'BLUE', 'GRAY'))}


def installed_tables():
    with (GAME / ARCHIVE).open('rb') as package:
        magic, version, count = struct.unpack('<III', package.read(12))
        if (magic, version) != (0x1a434653, 4):
            raise ValueError('Unexpected original TableBin header')
        raw_index = package.read(count * 12)
        index = dict(struct.iter_unpack('<QI', raw_index))
        values, value_source = member(package, VALUE_PATH, index[path_hash(VALUE_PATH)])
        prisons, prison_source = member(package, PRISON_PATH, index[path_hash(PRISON_PATH)])
    fields = ('dwPKNameID', 'nMaxPKValue', 'nMinPKValue', 'nPKValuePerPerson',
              'nEquipEndurancePunish', 'dwPunishBuffID', 'nPunishBuffTime', 'enumNameColor', 'nDecPKValue')
    rows = [dict(zip(fields, [int(n.attrib.get(key, '0')) if key != 'enumNameColor'
                             else COLOR[n.attrib[key]] for key in fields], strict=True))
            for n in values.iter('mPKProperties') if 'dwPKNameID' in n.attrib]
    world_prison_fields = [dict(n.attrib) for n in prisons.iter('m_items') if 'prison_cnt' in n.attrib]
    return dict(path=ARCHIVE, index_sha256=hashlib.sha256(raw_index).hexdigest()), (value_source, rows), (
        prison_source, world_prison_fields)


def verify_lookup(rows):
    output = oracle.OUTPUT
    table, begin, cache, manager, destination = (output + i for i in (0x1000, 0x2000, 0x4000, 0x6000, 0x8000))
    stride = 36
    expected = [struct.pack('<9i', *row.values()) for row in rows]

    class EvidenceCPU(oracle.CPU):
        def read(self, address, size):
            if (address, size) == (0x6ee5058, 8):
                return manager
            return super().read(address, size)

    def run(score, *, temp_name=None):
        cpu = EvidenceCPU(b'')
        cpu.write(table + 0x78, begin, 8)
        cpu.write(table + 0x80, begin + len(expected) * stride, 8)
        for i, packed in enumerate(expected):
            for j, value in enumerate(packed):
                cpu.write(begin + i * stride + j, value, 1)
        if temp_name is None:
            cpu.put('rcx', table)
            cpu.put('edx', score)
            cpu.put('r8', destination)
            start = 0x30802c0
        else:
            cpu.put('rcx', cache)
            cpu.write(cache + 0x1a0, score ^ 0xa59cf5b6, 4)
            cpu.write(cache + 0x1ac, temp_name ^ 0xa59cf5b6, 4)
            cpu.write(manager + 0x3b8, table, 8)
            start = 0x2f8f7f6
        original = oracle.instruction

        def instruction(va):
            if va == 0x30802d3:
                # Capstone spells this register-immediate instruction movabs.
                cpu.put('rax', int.from_bytes(oracle.m.rd(va + 2, 8), 'little'))
                return next(oracle.m.MD.disasm(bytes.fromhex('662e0f1f840000000000'), va))
            if va == 0x30802e3:
                # Implement the actual one-operand signed imul rcx, absent from the reused interpreter.
                a, b = (struct.unpack('<q', struct.pack('<Q', cpu.get(reg)))[0] for reg in ('rax', 'rcx'))
                product = a * b
                cpu.put('rax', product)
                cpu.put('rdx', product >> 64)
                return next(oracle.m.MD.disasm(bytes.fromhex('0f1f00'), va))
            if va in (0x2f8f80e, 0x2f8f84a):
                # The color helper starts after its stack setup. Stop at its original epilogue.
                return next(oracle.m.MD.disasm(bytes.fromhex('c3'), va))
            return original(va)

        with patch.object(oracle, 'instruction', side_effect=instruction):
            result, _ = cpu.run(start)
        return result, cpu.bytes(destination, stride)

    assert oracle.m.rd(0x30802d3, 2) == bytes.fromhex('48b8')
    assert oracle.m.rd(0x30802e3, 3) == bytes.fromhex('48f7e9')
    cases = []
    for row, packed in zip(rows, expected, strict=True):
        for score in (row['nMinPKValue'], row['nMaxPKValue']):
            found, payload = run(score)
            assert found & 255 == 1 and payload == packed
            color, _ = run(score, temp_name=0)
            assert color == row['enumNameColor']
            cases.append(dict(score=score, tier=row['dwPKNameID'], color=color))
    for score in (-1, rows[-1]['nMaxPKValue'] + 1):
        assert run(score)[0] & 255 == 0
        cases.append(dict(score=score, tier=None))
    for row in rows:
        score = row['nMinPKValue']
        color, _ = run(score, temp_name=1)
        assert color == COLOR['NAME_COLOR_GRAY']
        cases.append(dict(score=score, temporary_name=1, color=color))
    return cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    archive, (score_source, rows), (prison_source, world_prison_fields) = installed_tables()
    cases = verify_lookup(rows)
    code = {f'{va:#x}': dict(bytes=size, sha256=hashlib.sha256(oracle.m.rd(va,size)).hexdigest())
            for va, size in ((0x307f764, 0x211), (0x307fc13, 0x250), (0x30802c0, 0x8b), (0x2f8f7f0, 0x60))}
    report = dict(schema='original-pk-score-client-evidence-v1', archive=archive, score_source=score_source,
                  rows=rows, prison_source=prison_source, world_prison_rows=world_prison_fields,
                  native_ranges=code, verified_classification_cases=cases,
                  limitation='Client score selection and name color only. Server kill awards and prison rules unverified.')
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(rows), 'score tiers;', len(cases), 'verified cases; ShiJing prison table indexed by prison count.')


if __name__ == '__main__':
    main()
