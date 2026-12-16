"""解释原体素构造器的真实容量及三维清位边界，不运行客户端。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_nonwater_voxel_20261202 import cube_apply_probe


def constructor_probe():
    voxel = interpreter.OUTPUT+0x100000
    allocator = voxel+0x8000
    site = next(native.MD.disasm(native.rd(0x2E2EAAE, 7), 0x2E2EAAE))
    allocator_global = site.address+site.size+site.operands[1].mem.disp
    class ProbeCPU(interpreter.CPU):
        def bytes(self, address, size):
            if address == allocator_global and size == 8:
                return struct.pack('<Q', allocator)
            return super().bytes(address, size)
    cpu = ProbeCPU(b'')
    cpu.write(allocator, allocator+0x1000, 8)
    cpu.reg.update(rcx=voxel)
    start, heap = 0x2E2EB50, voxel+0x10000
    allocations = []
    while True:
        boundary = run_window(cpu, start, {0x2E2EABE, 0x2E2EBF9, 0x2E2EC59})
        if boundary == 0x2E2EC59:
            break
        size = cpu.get('rdx')
        allocations.append(dict(site=hex(boundary), bytes=size, alignment=cpu.get('r8')))
        for offset in range(size+16):
            cpu.write(heap+offset, 0xA5, 1)
        cpu.put('rax', heap+8)
        heap += 0x20000
        start = boundary+3
    dimensions = [cpu.read(voxel+offset, 8) for offset in (0x50, 0x58, 0x60)]
    bit_count = cpu.read(voxel+0x48, 8)
    sizes = []
    for offset, allocation in zip((0x30, 0x68), allocations):
        begin, end, capacity = (cpu.read(voxel+offset+delta, 8) for delta in (0, 8, 16))
        if end-begin != allocation['bytes'] or capacity != end or any(cpu.bytes(begin, end-begin)):
            raise ValueError(('original constructor allocation/zeroing', offset))
        if cpu.bytes(begin-8, 8) != b'\xa5'*8 or cpu.bytes(end, 8) != b'\xa5'*8:
            raise ValueError('constructor wrote outside allocated vector')
        sizes.append(end-begin)
    if dimensions != [47, 47, 15] or bit_count != 33135 or sizes != [4142, 2209]:
        raise ValueError(('original constructor dimensions', dimensions, bit_count, sizes))
    return dict(window=['0x2e2eb50', '0x2e2ec59'], dimensions=dimensions,
        bit_count=bit_count, vector_sizes=sizes, allocations=allocations,
        buffers_zeroed=True, allocation_canaries_intact=True, instructions=cpu.steps,
        modeled=['全局分配器指针及两次分配返回地址；实际尺寸、字段写入和清零循环均由原指令计算。'],
        scope='执行到第二个容器构造完成；不执行后续场景对象或GPU初始化。')


def main():
    functions = [function_evidence(address) for address in
        (0x2E30890, 0x2E2EB50, 0x2E2EAA0, 0x2E2FF80, 0x2E30010)]
    asm = {row['address']: row['asm'] for f in functions for row in f['instructions']}
    checks = {'0x2e30a00': 'call 0x2e2eb50', '0x2e2ebb4': 'lea rbx, [rcx + 0x30]',
        '0x2e2ebbf': 'call 0x2e2eaa0', '0x2e2ebc4': 'mov qword ptr [rbx + 0x20], 0x2f',
        '0x2e2ebcc': 'mov qword ptr [rbx + 0x28], 0x2f', '0x2e2ebd4': 'mov r14d, 0xf',
        '0x2e2ebda': 'mov qword ptr [rbx + 0x30], r14', '0x2e2eaa9': 'mov edx, 0x102e',
        '0x2e2eb33': 'mov qword ptr [rbx + 0x18], 0x816f', '0x2e2ebf0': 'mov edx, 0x8a1'}
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    constructor = constructor_probe()
    land = 0x7300000000000001
    applications = []
    for z in (0, 1, 14):
        rows = [(land, 3, 4, 0, 1, 2), (land, 3, 4, z, 2, 0), (land, 3, 4, z, 0, 0)]
        result = cube_apply_probe(rows)
        if result['voxel_bits'] or result['pool_styles'] != ([] if z == 0 else [[3, 4, 2]]):
            raise ValueError(('original 3D clear/water isolation', z, result))
        applications.append(result)
    sources = [Path(__file__).resolve(), native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH,
        Path(sys.modules[function_evidence.__module__].__file__).resolve(),
        Path(sys.modules[run_window.__module__].__file__).resolve(),
        Path(sys.modules[cube_apply_probe.__module__].__file__).resolve()]
    report = dict(schema='villa-upper-voxel-contract-v1', as_of='2026-12-03',
        sources=[dict(path=str(p), sha256=sha256(p.read_bytes()).hexdigest()) for p in sources],
        functions=functions, instruction_checks=checks, constructor=constructor,
        native_applications=applications,
        confirmed=['原土地体素创建入口调用真实构造器，固定47×47×15；位图4142字节，33135有效位。',
                   '原7216三维清位仅在z=0清水样式；上层清位保留平面水。',
                   '公摊XY使用土地资源真实宽高；原构造器底层槽距固定47，不能用窄公摊宽度解码原位索引。'],
        boundaries=['历史转储指令与当前PE逐函数分别留hash，不声称实时字节一致。',
                    '未运行游戏、鼠标发送链、真实物理或GPU；现有base brush只生成z=0。',
                    '15层是原构造器内存契约；不据此宣称原UI能编辑每一层。'])
    path = Path(__file__).with_name('villa_upper_voxel_contract_20261203.json')
    path.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf8'))
    if json.loads(path.read_bytes()) != report:
        raise ValueError('upper voxel contract readback differs')
    print(json.dumps(dict(path=str(path), assertions=len(checks), constructor=constructor,
        native_applications=len(applications)), ensure_ascii=False))


if __name__ == '__main__':
    main()
