"""公摊草皮/地面实际像素宽高、紧排行距与固定wire容量的原指令探针。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import native
from static.mall.test_housing_placement_protocol import native_decode


def dimensions(kind, width, height):
    cpu = interpreter.CPU(b'')
    row, frame = interpreter.OUTPUT+0x100000, interpreter.STACK+0x60000
    cpu.write(row+8, width, 4);cpu.write(row+12, height, 4)
    cpu.reg.update(rsi=row, rbp=frame)
    if kind == 'grass':
        paths = ((0x2E1E7CA, 0x2E1E7CF, 0x2E1E7D2, 0x2E1E7E9, width),
                 (0x2E1E7E9, 0x2E1E7EE, 0x2E1E7F1, 0x2E1E802, height))
    else:
        paths = ((0x2E13AEE, 0x2E13AF3, 0x2E13AF6, 0x2E13B11, width),
                 (0x2E13B11, 0x2E13B16, 0x2E13B19, 0x2E13B2A, height))
    for start, multiply, resume, end, extent in paths:
        run_window(cpu, start, {multiply})
        product = cpu.get('eax')*extent
        cpu.put('eax', product & 0xFFFFFFFF);cpu.put('edx', product >> 32)
        run_window(cpu, resume, {end})
    got = ((cpu.read(frame+0x77, 4), cpu.read(frame-0x41, 8)) if kind == 'grass'
           else (cpu.read(frame-0x61, 8), cpu.read(frame-0x59, 8)))
    step = 200 if kind == 'grass' else 100
    if got != (width//step, height//step):
        raise ValueError(('native paint dimensions', kind, width, height, got))
    return dict(kind=kind, extent=[width, height], grid=list(got), instructions=cpu.steps,
        active_packed_bytes=got[0]*got[1]//2,
        modeled='one-operand positive signed IMUL at the two named boundaries; quotient shifts/correction interpreted')


def footprint(kind, width, height, index):
    cpu = interpreter.CPU(b'')
    frame, row = interpreter.STACK+0x60000, interpreter.OUTPUT+0x100000
    cpu.put('rbp', frame)
    cpu.write(frame+0x77, width, 4)
    if kind == 'grass':
        start, call, resume, accept, reject = 0x2E1EDB1, 0x2E1EDB7, 0x2E1EDBD, 0x2E1EDE7, 0x2E1F00E
        cpu.put('eax', index);cpu.put('r12', height)
        cpu.write(frame-0x41, height, 8)
    else:
        start, call, resume, accept, reject = 0x2E140C0, 0x2E140CC, 0x2E140D2, 0x2E140F6, 0x2E14286
        cpu.put('r12', index)
        cpu.write(frame-0x61, width, 8);cpu.write(frame-0x59, height, 8)
    run_window(cpu, start, {call})
    numerator, divisor = cpu.get('ecx'), cpu.get('edx')
    if (numerator, divisor) != (index*2, width):
        raise ValueError(('native paint division ABI', kind, numerator, divisor, index, width))
    y, x = divmod(numerator, divisor)
    cpu.put('rax', y | x << 32)
    reached = run_window(cpu, resume, {accept, reject})
    accepted = reached == accept
    if accepted != (index*2 < width*height):
        raise ValueError(('native active footprint', kind, width, height, index, reached))
    result = dict(kind=kind, grid=[width, height], byte_index=index, accepted=accepted,
        modeled_division=dict(site=hex(call), numerator=numerator, divisor=divisor, quotient=y, remainder=x))
    if accepted:
        cpu.put('rdi', 0)
        if kind == 'grass':
            bitmap = interpreter.OUTPUT+0x110000
            cpu.write(bitmap+8+index, 0xA5, 1)
            cpu.write(frame-0x6D, 0, 2);cpu.write(frame-0x69, index, 8)
            cpu.write(cpu.get('rsp')+0x40, bitmap, 8)
            cpu.reg.update(rcx=x, rbx=y, r15=row+6)
            run_window(cpu, 0x2E1EECF, {0x2E1EEF5})
            low = list(struct.unpack('<HHB', cpu.bytes(row, 5)))
            cpu.reg.update(rcx=x, rbx=y, rsi=row+6)
            run_window(cpu, 0x2E1EFE7, {0x2E1F00A})
            high = list(struct.unpack('<HHB', cpu.bytes(row, 5)))
            expected = ([x, y, 5], [x+1, y, 10])
        else:
            message = interpreter.OUTPUT+0x10000
            cpu.write(message+8, 5, 4)
            for channel, value in enumerate((0xF1, 0xE2, 0xD3, 0xC4, 0xB5)):
                cpu.write(message+0x10+channel*0x450C+index, value, 1)
            cpu.write(frame+0x6F, message, 8);cpu.write(frame-0x7D, 0, 2)
            cpu.write(cpu.get('rsp')+0x30, index, 8)
            cpu.reg.update(rsi=row+10, r13=x, rbx=y, r12=index)
            run_window(cpu, 0x2E141ED, {0x2E14286})
            low = list(struct.unpack('<HH5B', cpu.bytes(row, 9)))
            cpu.reg.update(rsi=row+10, r13=x+1, rbx=y)
            run_window(cpu, 0x2E143A8, {0x2E14446})
            high = list(struct.unpack('<HH5B', cpu.bytes(row, 9)))
            expected = ([x, y, 1, 2, 3, 4, 5], [x+1, y, 15, 14, 13, 12, 11])
        if (low, high) != expected:
            raise ValueError(('native compact paint stride/nibbles', kind, index, low, high, expected))
        result.update(low=low, high=high)
    result['instructions'] = cpu.steps
    return result


def ground_length(length):
    cpu = interpreter.CPU(b'')
    message = interpreter.OUTPUT
    cpu.write(message+8, 1, 4);cpu.write(message+12, length, 4)
    cpu.reg.update(r14=message, rdi=0)
    result = run_window(cpu, 0x2E13B46, {0x2E13B7A, 0x2E144CD})
    accepted = result == 0x2E13B7A
    if accepted != (length == 17672):
        raise ValueError(('ground exact bitmap length changed', length, accepted))
    return dict(length=length, accepted_by_original_consumer=accepted, instructions=cpu.steps)


if __name__ == '__main__':
    extents = sorted({(int(row['iLengthX']), int(row['iLengthY'])) for row in catalog.lands().values()})
    dims = [dimensions(kind, *extent) for kind in ('grass', 'ground') for extent in extents]
    probes = []
    for record in dims:
        width, height = record['grid'];capacity = 4418 if record['kind'] == 'grass' else 17672
        for index in sorted({0, width//2, width*height//2-1, width*height//2, capacity-1}):
            probes.append(footprint(record['kind'], width, height, index))
    lengths = [ground_length(size) for size in (8, 376, 17671, 17672)]
    protocol = []
    for kind, mid, size in (('grass', 0x71BE, 4418), ('ground', 0x71C2, 17672)):
        body = struct.pack('>Qi', 0x7300000000000021, 1)
        body += (struct.pack('>ii', 1, size) if kind == 'grass' else struct.pack('>i', size))+bytes(size)
        if native_decode(mid, body) != (0, len(body)):
            raise ValueError(('native public full paint packet', kind))
        protocol.append(dict(kind=kind, mid=hex(mid), length=len(body), sha256=sha256(body).hexdigest()))
    windows = [window(a, b) for a, b in ((0x2E1E7CA, 0x2E1E802), (0x2E13AEE, 0x2E13B2A),
        (0x2E13B46, 0x2E13B7A), (0x2E1EDB1, 0x2E1EDE7),
        (0x2E140C0, 0x2E140F6), (0x2E1EECF, 0x2E1EEF5), (0x2E1EFE7, 0x2E1F00A),
        (0x2E141ED, 0x2E14286), (0x2E143A8, 0x2E14446))]
    report = dict(schema='villa-public-paint-contract-v1', as_of='2026-12-02',
        scope=dict(offline_only=True, game_started=False, production_character_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows, dimensions=dims, compact_stride_and_nibble_probes=probes,
        original_ground_length_gate=lengths, original_protocol_probes=protocol,
        confirmed=['草皮实际网格为私地94x94、公摊94x2/2x94/2x2；地面为188x188、188x4/4x188/4x4。',
            '原低/高半字节的坐标按实际宽度解商/余数，公摊不是私地94/188固定行距。',
            '地面消费者每个显式通道仍严格要求17672字节；公摊可用像素之后的字节被宽高边界过滤。',
            '完整grass4418和ground17672字节原协议均可解码；短草皮层是否被整个渲染链接受不作推断。'],
        limitations=['只解释声明窗口，不运行游戏、GPU或完整渲染器；不计为应用单元测试。',
            '尺寸路径的单操作数IMUL显式建模；像素入口的保护除法按既有商低32/余数高32 ABI建模，未恢复保护导入。',
            '草皮和地面像素拷贝使用显式解码后布局/缓存fixture，协议解码另外独立执行原字节。'],
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    out = Path(__file__).with_name('villa_public_paint_contract_20261202.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(out), dimensions=len(dims), pixel_probes=len(probes), length_gates=lengths,
        protocol_probes=len(protocol)), ensure_ascii=False))
