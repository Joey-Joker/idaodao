"""非空水格的原独立修边发送器；缓存与数学边界显式建模，不发送网络。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall import emulate_empty_actor as interpreter
from static.mall import inspect_villa_world_merge_rotation_20261202 as arithmetic
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted, list_fixture


def probe(width, height, mode, *, wet=None):
    cpu = CPU(b'')
    manager, voxel, styles, buckets = (OUTPUT+n for n in
        (0x100000, 0x110000, 0x120000, 0x130000))
    cells = {(x, y) for x in range(width) for y in range(height)} if wet is None else set(wet)
    indices = sorted(y*47+x for x, y in cells)
    for offset, value in ((0xF8, width), (0xFC, height), (0x90, 257)):
        cpu.write(voxel+offset, value, 4)
    cpu.write(voxel+0x68, styles, 8)
    cpu.write(voxel+0x88, buckets, 8)
    for x, y in cells:
        cpu.write(styles+y*47+x, 1, 1)
    for offset, value in ((0xC0, 86400.), (0xC4, 316800.), (0xC8, 50117.375),
            (0xCC, 1.), (0xD0, 0.), (0xD4, 0.), (0xD8, 0.), (0xDC, 1.), (0xE0, 0.)):
        cpu.write(voxel+offset, int.from_bytes(struct.pack('<f', value), 'little'), 4)
    # 这里只给发送器一个明确的预计算缓存，不将其误作本次执行了EdgeMerge。
    if mode in ('create', 'replace'):
        for ordinal, index in enumerate(indices):
            node = OUTPUT+0x140000+ordinal*0x60
            slot = buckets+(index % 257)*8
            cpu.write(node, index, 4)
            cpu.write(node+8, 1058, 4)
            cpu.write(node+12, 0, 4)
            cpu.write(node+0x50, cpu.read(slot, 8), 8)
            cpu.write(slot, node, 8)
    old = indices if mode in ('delete', 'replace') else ()
    list_fixture(cpu, voxel+0x120, old)
    for ordinal in range(len(old)):
        node = OUTPUT+0xA1000+ordinal*0x80
        index = cpu.read(node+0x20, 4)
        cpu.write(node+0x28, 0x7D00000000000000+index+1, 8)

    rows = [row for a, b in ((0x2E32490, 0x2E329F0), (0x2E30790, 0x2E3088F))
            for row in native.MD.disasm(native.rd(a, b-a), a)]
    previous_rows = arithmetic.ROWS
    arithmetic.ROWS = rows
    try:
        fixtures, _ = arithmetic.fixture(cpu, (1., 0., 1., 1.))
    finally:
        arithmetic.ROWS = previous_rows
    counter = [0xABCDEFCC00000001]
    sent = {}
    lookups = []
    protected_divisions = []

    def divide():
        divisor = cpu.get('r9')
        quotient, remainder = divmod(cpu.get('rdx') << 64 | cpu.get('rax'), divisor)
        cpu.put('rax', quotient)
        cpu.put('rdx', remainder)

    def protected_divide():
        numerator, divisor = cpu.get('ecx'), cpu.get('edx')
        quotient, remainder = divmod(numerator, divisor)
        protected_divisions.append([numerator, divisor])
        cpu.put('rax', quotient | remainder << 32)

    def lookup():
        lookups.append(cpu.get('rdx'))
        cpu.put('rax', voxel)

    def allocate():
        counter[0] = cpu.get('rax')

    def quaternion():
        if cpu.get('edx') != 0:
            raise ValueError('fixture only provides a zero-degree cache')
        address = cpu.get('rcx')
        for offset, value in enumerate(struct.pack('<4f', 0., 0., 0., 1.)):
            cpu.write(address+offset, value, 1)
        cpu.put('rax', address)

    def capture():
        message = cpu.get('r8')
        count = cpu.read(message+0x2AF, 4)
        borders = [struct.unpack('<iQi7fB', cpu.bytes(message+0x2B3+i*45, 45))
                   for i in range(count)]
        sent.update(mid=cpu.get('edx'), native_size=cpu.get('r9d'),
            land_count=cpu.read(message, 4), land=cpu.read(message+4, 8),
            dirty=cpu.read(message+12, 4), operation=cpu.read(message+16, 4),
            version=cpu.read(message+20, 4), cube_type=cpu.read(message+24, 1),
            cubes=cpu.read(message+25, 4), pools=cpu.read(message+0x11D, 2),
            borders=[list(row) for row in borders])

    fixtures.update({
        0x2E32497: lambda: None,  # 原stack probe，入口RAX已是0x20CB0。
        0x2E32506: lambda: cpu.put('rax', manager),
        0x2E32511: lookup,
        0x2E307B2: divide,
        0x2E327A2: lambda: cpu.put('rax', cpu.get('eax')),
        0x2E327C6: lambda: cpu.put('r8', counter[0]),
        0x2E327D1: allocate,
        0x2E32803: protected_divide, 0x2E32814: protected_divide,
        0x2E328D3: quaternion,
        0x2E324DA: capture,
    })
    cpu.reg.update(rdx=0x7300000000000001, rax=0x20CB0)
    interpreted(cpu, 0x2E32490, fixtures)
    if lookups != [0x7300000000000001]:
        raise ValueError(('repair lookup identity', lookups))
    expected = dict(mid=0x71B9, native_size=0x20C89, land_count=1, land=0,
        dirty=1, operation=0, version=0, cube_type=0, cubes=0, pools=0)
    if {key: sent[key] for key in expected} != expected:
        raise ValueError(('repair outgoing header', sent))
    borders = sent['borders']
    operations = Counter(row[-1] for row in borders)
    requested = Counter(row[0] for row in borders)
    perimeter = {y*47+x for x, y in cells
                 if x in (0, width-1) or y in (0, height-1)}
    desired_ops = {'none': set(), 'create': {1}, 'delete': {2}, 'replace': {1, 2}}[mode]
    if set(operations) != (desired_ops if width+height > 2 and perimeter else set()):
        raise ValueError(('repair operation branch', mode, operations))
    for index, rid, template, *tail in borders:
        *transform, operation = tail
        if operation == 2 and rid != 0x7D00000000000000+index+1:
            raise ValueError('repair delete changed old identity')
        if operation == 1:
            x, y = index % 47, index // 47
            if (template, *transform) != (1058, 86400.+x*400+200,
                    316800.+y*400+200, 50117.375, 0., 0., 0., 1.):
                raise ValueError(('repair border serialization', index, transform))
    payload = (struct.pack('>iQiiiBiHi', 1, 0, 1, 0, 0, 0, 0, 0, len(borders))
               +b''.join(struct.pack('>iQi7fB', *row) for row in borders))
    decoder = CPU(payload)
    decoder.reg.update(rdx=0x71B9, r8=STREAM)
    result = decoder.run(0x3BB73C0)
    if (result == (0, len(payload))) != (len(borders) <= 256):
        raise ValueError(('repair native decoder capacity', len(borders), result))
    multiplier = 2 if mode == 'replace' else 1
    return dict(dimensions=[width, height], mode=mode, wet_cells=len(cells),
        sent=sent, steps=cpu.steps, native_decoder=dict(result=list(result),
            body_bytes=len(payload), accepted=result == (0, len(payload))),
        operation_counts=dict(operations), unique_indices=len(requested),
        repeated_indices={str(index): count for index, count in requested.items()
                          if count > multiplier},
        unvisited_wet_perimeter=sorted(perimeter-requested.keys()) if desired_ops else [],
        protected_division_count=len(protected_divisions),
        temporary_ids_allocated=counter[0]-0xABCDEFCC00000001)


def main():
    previous_decoder, previous_rows = interpreter.instruction, arithmetic.ROWS
    cases = [probe(width, height, mode) for width, height in
             ((47, 47), (47, 1), (1, 47), (1, 1))
             for mode in ('none', 'create', 'delete', 'replace')]
    cases.extend(probe(47, 47, mode, wet={(3, 4)})
                 for mode in ('create', 'delete', 'replace'))
    if interpreter.instruction is not previous_decoder or arithmetic.ROWS is not previous_rows:
        raise ValueError('repair probe left shared interpreter adapters changed')
    report = dict(schema='villa-dirty-repair-edges-contract-v1', as_of='2026-12-03',
        goal_status='active', producer=dict(path=str(Path(__file__)),
            sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=[window(a, b) for a, b in ((0x2E32490, 0x2E329F0),
            (0x2E30790, 0x2E3088F), (0x7EAB40, 0x7EAB6C), (0x7F5260, 0x7F529C))],
        cases=cases, case_count=len(cases), adapters_restored=True,
        boundaries=['管理器与土地查询返回本次voxel fixture。',
            '水格、预计算边缓存及旧RID树为明确输入；本次不执行EdgeMerge生产缓存。',
            '保护除法槽按商低32位/余数高32位ABI建模；SSE按float32算术解释。',
            '临时RID分配器与零度四元数为显式fixture；不读取或改写实时进程。'],
        scope=dict(offline_only=True, game_started=False, network_send_executed=False,
                   production_modules_modified=False, production_saves_modified=False))
    output = Path(__file__).with_name('villa_dirty_repair_edges_contract_20261203.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(output=str(output), cases=len(cases),
        max_steps=max(row['steps'] for row in cases),
        native_decoder_rejections=sum(not row['native_decoder']['accepted'] for row in cases),
        adapters_restored=True), ensure_ascii=False))


if __name__ == '__main__':
    main()
