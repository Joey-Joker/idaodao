"""用真实本地CRT执行另一版本原数学路径；DX12对照明确采用跨版本绑定假设。"""
import ctypes
from functools import lru_cache
from hashlib import sha256
import json
from math import cos, pi, sin, sqrt
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_placement as placement
from static.mall import emulate_empty_actor as interpreter
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import f32, put_bytes, entity, info_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted
from static.mall import inspect_villa_world_merge_rotation_20261202 as world


BINDING_PATH = Path(__file__).with_name('villa_math_binding_contract_20261202.json')
BINDING = json.loads(BINDING_PATH.read_bytes())
SNAPSHOT_PATH = Path(BINDING['identity']['snapshot'])
SNAPSHOT = SNAPSHOT_PATH.read_bytes()
if sha256(SNAPSHOT).hexdigest() != BINDING['identity']['snapshot_sha256']:
    raise ValueError('另版本完整转储已改变')
CRT_PATH = Path(BINDING['identity']['crt'])
if sha256(CRT_PATH.read_bytes()).hexdigest() != BINDING['identity']['crt_sha256']:
    raise ValueError('当前CRT已改变')
LIBRARY = ctypes.CDLL(str(CRT_PATH))
APIS = {}
for name in ('roundf', 'sqrtf', 'sinf', 'cosf', 'acosf'):
    function = getattr(LIBRARY, name)
    function.argtypes = [ctypes.c_float]
    function.restype = ctypes.c_float
    APIS[name] = function
MAPPINGS = {int(row['current_range'][0], 16): row for row in BINDING['core_function_correspondence']}
ROWS, OLD_ROWS, ADDRESSES = [], [], {}
for start, match in MAPPINGS.items():
    evidence = function_evidence(start)
    if evidence['historical_sha256'] != match['current_historical_sha256']:
        raise ValueError('当前历史函数已改变')
    other_start, other_end = (int(value, 16) for value in match['snapshot_range'])
    current_rows = [instruction for row in evidence['instructions'] for instruction in
                    native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
    old_rows = list(native.MD.disasm(SNAPSHOT[other_start-native.IB:other_end-native.IB], other_start))
    ROWS.extend(current_rows)
    OLD_ROWS.extend(old_rows)
    ADDRESSES.update((current.address, old.address) for current, old in zip(current_rows, old_rows))
ELIGIBILITY_EVIDENCE = [function_evidence(address) for address in (0x2E22820, 0x2E2286D, 0x2E2293D)]
ROWS.extend(instruction for evidence in ELIGIBILITY_EVIDENCE for row in evidence['instructions']
            for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))


class SnapshotCPU(CPU):
    def bytes(self, address, size):
        if native.IB <= address and address+size <= native.IB+len(SNAPSHOT):
            return SNAPSHOT[address-native.IB:address-native.IB+size]
        return super().bytes(address, size)


@lru_cache(None)
def old_instruction(address):
    return next(native.MD.disasm(SNAPSHOT[address-native.IB:address-native.IB+15], address, count=1))


def run(start, *, historical, prepare):
    cpu = SnapshotCPU(b'') if historical else CPU(b'')
    rows = OLD_ROWS if historical else ROWS
    previous_rows = world.ROWS
    world.ROWS = rows
    try:
        modeled, _ = world.fixture(cpu, (1., 0., 1., 1.))
    finally:
        world.ROWS = previous_rows
    if historical:
        modeled = {ADDRESSES.get(address, address): callback for address, callback in modeled.items()}
    active = {row.address for row in rows}
    modeled = {address: callback for address, callback in modeled.items() if address in active}
    events = []
    def mathematical(name, site):
        argument = struct.unpack('<f', (cpu.get('xmm0') & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        returned = APIS[name](argument)
        cpu.put('xmm0', int.from_bytes(struct.pack('<f', returned), 'little'))
        events.append(dict(name=name, site=hex(site), argument=argument, returned=returned,
            argument_f32=struct.pack('<f', argument).hex(), return_f32=struct.pack('<f', returned).hex()))
    for binding in BINDING['import_correspondence']:
        site = int(binding['snapshot_call_site'] if historical else binding['current_call_site'], 16)
        name, = binding['inferred_export_names']
        modeled[site] = lambda name=name, site=site: mathematical(name, site)
    if not historical:
        for site, name in ((0x2E228DC, 'acosf'), (0x2E2290C, 'roundf'), (0x2E22940, 'roundf')):
            modeled[site] = lambda site=site, name=name: mathematical(name, site)
        modeled[0x2E2294A] = lambda: cpu.put('edx', 0xFFFFFFFF if cpu.get('eax') & 0x80000000 else 0)
    def convert(row):
        value = struct.unpack('<f', (cpu.value(row.operands[1], row) & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        cpu.store(row.operands[0], row, int(value))
    def minimum(row):
        values = [struct.unpack('<f', (cpu.value(op, row) & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
                  for op in row.operands]
        previous = cpu.value(row.operands[0], row)
        cpu.store(row.operands[0], row, (previous & ~0xFFFFFFFF) |
            int.from_bytes(struct.pack('<f', min(values)), 'little'))
    for row in rows:
        if row.mnemonic == 'cvttss2si':
            modeled[row.address] = lambda row=row: convert(row)
        elif row.mnemonic == 'minss':
            modeled[row.address] = lambda row=row: minimum(row)
    modeled.update(prepare(cpu))
    original = interpreter.instruction
    if historical:
        interpreter.instruction = old_instruction
    try:
        sites = interpreted(cpu, ADDRESSES[start] if historical else start, modeled)
    finally:
        interpreter.instruction = original
    return cpu, events, sites


def paired(start, prepare, extract):
    results = []
    for historical in (True, False):
        cpu, calls, sites = run(start, historical=historical, prepare=prepare)
        results.append(dict(output=extract(cpu), calls=calls, modeled_sites=sites,
            interpreted_instructions=cpu.steps,
            binding_basis='53-slot historical CRT export-profile match' if historical
                else 'explicit cross-version binding assumption; not direct DX12 IAT observation'))
    first, second = results
    same_calls = lambda rows: [(row['name'], row['argument_f32'], row['return_f32']) for row in rows]
    if first['output'] != second['output'] or same_calls(first['calls']) != same_calls(second['calls']):
        raise ValueError(('另版本与条件DX12路径输出不一致', hex(start), results))
    return results


def grid_probe(rotation, origin, offset):
    frame, point, output = OUTPUT+0x10000, OUTPUT+0x20000, OUTPUT+0x30000
    rotation, origin = tuple(map(f32, rotation)), tuple(map(f32, origin))
    position = tuple(f32(a+b) for a, b in zip(origin, offset))
    def prepare(cpu):
        put_bytes(cpu, frame, struct.pack('<i3f4f', 2, *origin, *rotation))
        put_bytes(cpu, point, struct.pack('<3f', *position))
        cpu.reg.update(rcx=output, rdx=point, r8=frame)
        return {}
    results = paired(0x2E33C30, prepare, lambda cpu: list(struct.unpack('<2i', cpu.bytes(output, 8))))
    displacement = tuple(f32(a-b) for a, b in zip(position, origin))
    projections = [sum(a*b for a, b in zip(displacement, placement._rotate(rotation, axis)))/50.
                   for axis in ((1., 0., 0.), (0., 1., 0.))]
    calls = results[0]['calls']
    if len(calls) != 2 or any(row['name'] != 'roundf' or abs(row['argument']-expected) > .00002*max(1., abs(expected))
            for row, expected in zip(calls, projections)):
        raise ValueError(('原投影参数不符', rotation, position, calls, projections))
    return dict(root=rotation, origin=origin, point=position, analytic_projections=projections, paths=results)


def world_probe(root, angle):
    frame, output = OUTPUT+0x10000, OUTPUT+0x20000
    root = tuple(map(f32, root))
    def prepare(cpu):
        put_bytes(cpu, frame, struct.pack('<i3f4f', 2, 0., 0., 0., *root))
        cpu.reg.update(rdx=output, r8=frame, r9=angle & 0xFFFFFFFF)
        return {}
    results = paired(0x2E25A00, prepare, lambda cpu: list(struct.unpack('<4f', cpu.bytes(output, 16))))
    axis = placement._rotate(root, (0., 0., 1.))
    norm = sqrt(sum(value*value for value in axis))
    half_angle = f32(f32(f32(float(angle))*f32(pi))/180.)*.5
    delta = (*(value*sin(half_angle)/norm for value in axis), cos(half_angle)) if norm > f32(.000001) else (0., 0., 0., 1.)
    product = placement._rotation_product(delta, root)
    length = sqrt(sum(value*value for value in product))
    expected = tuple(value/length for value in product) if length else product
    if any(abs(a-b) > .000003 for a, b in zip(results[0]['output'], expected)):
        raise ValueError(('原真实数学世界姿态不符', root, angle, results, expected))
    return dict(root=root, degrees=angle, analytic_quaternion=expected, paths=results)


def orientation_probe(root, angle):
    frame, object_rotation = OUTPUT+0x10000, OUTPUT+0x20000
    root = tuple(map(f32, root))
    half = angle*pi/360
    rotation = tuple(map(f32, placement._rotation_product(root, (0., 0., sin(half), cos(half)))))
    def prepare(cpu):
        put_bytes(cpu, frame, struct.pack('<i3f4f', 2, 0., 0., 0., *root))
        put_bytes(cpu, object_rotation, struct.pack('<4f', *rotation))
        cpu.reg.update(rcx=object_rotation, rdx=frame)
        return {}
    results = paired(0x2E25380, prepare, lambda cpu: cpu.get('eax'))
    if results[0]['output'] not in range(4):
        raise ValueError(('原朝向不在四方向', root, angle, results))
    return dict(root=root, relative_degrees=angle, object_quaternion=rotation, paths=results)


def eligibility_probe(root, angle, template, has_frame):
    frame, info, manager = OUTPUT+0x10000, OUTPUT+0x20000, OUTPUT+0x30000
    root = tuple(map(f32, root))
    half = angle*pi/360
    rotation = tuple(map(f32, placement._rotation_product(root, (0., 0., sin(half), cos(half)))))
    logical = 801
    def prepare(cpu):
        put_bytes(cpu, frame, struct.pack('<i3f4f', 2, 0., 0., 0., *root))
        put_bytes(cpu, info, info_bytes(entity(0x7E00000000000001, template=template,
            parent=0x7F00000000000001, rotation=rotation)))
        cpu.reg.update(rcx=manager, rdx=info)
        def logical_type():
            if cpu.get('edx') != template:
                raise ValueError('原朝向门槛未使用实体模板')
            cpu.put('eax', logical)
        return {0x2E22835: lambda: cpu.put('rax', manager),
                0x2E22840: lambda: cpu.put('rax', 0x7F00000000000001),
                0x2E2284C: lambda: cpu.put('rax', frame if has_frame else 0),
                0x2E228F4: lambda: cpu.put('rax', manager), 0x2E228FC: logical_type}
    cpu, calls, sites = run(0x2E22820, historical=False, prepare=prepare)
    if not has_frame:
        expected, fraction_error = False, None
        if calls:
            raise ValueError('缺附着帧仍调用数学函数')
    else:
        rounded = next(row for row in calls if row['name'] == 'roundf')
        fraction_error = abs(f32(rounded['argument']-rounded['returned']))
        expected = fraction_error < f32(.001) and abs(int(rounded['returned'])) % 2 == int(logical != template)
        if sum(row['name'] == 'roundf' for row in calls) != (2 if fraction_error < f32(.001) else 1):
            raise ValueError('原严格角度门槛/二次取整路径不符')
    if bool(cpu.get('al')) != expected:
        raise ValueError(('原完整角度门槛不符', root, angle, template, calls, expected))
    return dict(root=root, relative_degrees=angle, entity_template=template, logical_type_fixture=logical,
        frame_available_fixture=has_frame, eligible=expected, normalized_angle_error=fraction_error,
        imported_calls=calls, modeled_sites=sites, interpreted_instructions=cpu.steps,
        binding_basis='explicit cross-version binding assumption; not direct DX12 IAT observation')


if __name__ == '__main__':
    half = sqrt(.5)
    valid_roots = [(0., 0., 0., 1.), (0., 0., half, half), (half, 0., 0., half), (.5, .5, .5, .5)]
    roots = valid_roots+[(1., 1., 1., 1.), (0., 0., 0., 0.)]
    offsets = [(-125., -75., 0.), (-25., 25., 0.), (0., 0., 0.), (75., 125., -50.),
        (24.999998092651367, 25.000001907348633, 0.),
        (-24.999998092651367, -25.000001907348633, 0.), (1200., -2350., 75.), (10., -20., 30.)]
    grids = [grid_probe(root, origin, offset) for root in roots
             for origin in ((0., 0., 0.), (86400., 316800., 50117.375)) for offset in offsets]
    worlds = [world_probe(root, angle) for root in roots+[(0., 0., 0., half)]
              for angle in (-720, -360, -180, -135, -90, -45, 0, 45, 90, 135, 180, 360, 720)]
    orientations = [orientation_probe(root, angle) for root in valid_roots
                    for angle in (-360, -180, -135, -90, -45, 0, 45, 90, 135, 180, 225, 270, 315, 360)]
    eligibility = [eligibility_probe(root, angle, template, has_frame) for root in valid_roots
        for angle in (-180, -90.05, -90., -89.96, -45.05, -45., -44.96, -.05, -.04, 0., .04, .05,
                      44.95, 44.96, 45., 45.04, 45.05, 89.95, 89.96, 90., 90.04, 90.05, 180., 270.)
        for template in (801, 808) for has_frame in (False, True)]
    output = Path(__file__).with_name('villa_native_math_paths_contract_20261202.json')
    report = dict(schema='villa-native-math-paths-cross-version-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        binding_evidence=dict(path=str(BINDING_PATH), sha256=sha256(BINDING_PATH.read_bytes()).hexdigest()),
        reused_sse_producer=dict(path=str(Path(world.__file__)), sha256=sha256(Path(world.__file__).read_bytes()).hexdigest()),
        grid_probes=grids, world_rotation_probes=worlds, orientation_probes=orientations,
        conditional_dx12_eligibility_probes=eligibility, eligibility_functions=ELIGIBILITY_EVIDENCE,
        observations=['另一版本原指令在真实当前CRT数学调用下执行网格投影、世界融合姿态和四向分类。',
            '网格覆盖正负半格及float32相邻值、倾斜/非单位根和大世界坐标；世界姿态覆盖负角、多周、零根与近零轴。',
            '条件DX12路径使用明确的跨版本数学绑定假设，两版输出字节及数学参数/返回float32字节逐项相同。'],
        limitations=['SSE/转换由既有显式站点模型解释；未执行原二进制机器码。',
            '当前系统CRT函数真实执行，另版本绑定依赖53槽导出轮廓；DX12的直接IAT仍未恢复。',
            '完整角度门槛探针仅解释条件DX12路径，根选择/帧查询/逻辑类型为显式fixture；不声称这一函数也与另版本整段唯一对应。',
            '这些探针不计生产回归测试，不代表完整自动融合、物理附着或游戏画面已验收。'],
        current_dx12_direct_iat_resolution=False, production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('原数学路径producer读回不符')
    print(json.dumps(dict(report=str(output), grid_pairs=len(grids), world_pairs=len(worlds),
        orientation_pairs=len(orientations), conditional_eligibility=len(eligibility),
        interpreted_runs=2*(len(grids)+len(worlds)+len(orientations))+len(eligibility)), ensure_ascii=False))
