"""原墙门覆盖循环；未知全局姿态显式参数化，DX12数学沿用跨版本绑定。"""
from compression import zstd
from hashlib import sha256
import json
from math import cos, pi, sin, sqrt
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
import housing_villa_placement as placement
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.emulate_empty_actor import OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import entity, info_bytes, f32, put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall import inspect_villa_native_math_paths_20261202 as mathematics

FUNCTIONS = [function_evidence(address) for address in (0x2E231E0, 0x2E2CA00)]
ROWS = [instruction for evidence in FUNCTIONS for row in evidence['instructions']
        for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
PAIR = []
for row in native.MD.disasm(native.rd(0xA9C120, 0x60), 0xA9C120):
    PAIR.append(dict(address=hex(row.address), bytes=row.bytes.hex(), asm=(row.mnemonic+' '+row.op_str).strip()))
    if row.mnemonic == 'ret':
        break
if PAIR[-1]['address'] != '0xa9c14a' or native.string(0x56B63B0) != 'Logic.GamePlay.Villa.MergeConfig.IsBlockingObject':
    raise ValueError('原覆盖构造或Lua调用名称改变')
THUNK = native.rd(0x40B076E, 6)
if THUNK[:2] != bytes.fromhex('ff25') or 0x40B0774+struct.unpack('<i', THUNK[2:])[0] != 0x4EB1EC0:
    raise ValueError('覆盖角度跳板不再指向已对照的数学槽')


def resources():
    archive = Path(__file__).resolve().parents[4]/'SFC/TableBin.sfc'
    member = 'Data/Table/Home2/FurnitureItemTable.xml'
    with archive.open('rb') as stream:
        header = stream.read(24)
        index_raw = stream.read(struct.unpack_from('<I', header, 8)[0]*12)
        index = dict(struct.iter_unpack('<QI', index_raw))
        stream.seek(index[path_hash(member)])
        packed = stream.read(struct.unpack('<I', stream.read(4))[0])
    raw = zstd.decompress(packed)
    furniture = catalog.furniture()[815]
    rows = [row.attrib for row in ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp')).iter()
            if row.get('mID') == furniture['iLayoutId']]
    if len(rows) != 1:
        raise ValueError('墙门原始布局行不唯一')
    layout, = rows
    source_path = Path(__file__).with_name('villa_water_grid_contract_20261128.json')
    lua_record = json.loads(source_path.read_bytes())['lua']
    lua = lua_record['source']
    if sha256(lua.encode()).hexdigest() != lua_record['decoded_sha256']:
        raise ValueError('原MergeConfig哈希变化')
    section = lua.split('blockingObject =', 1)[1].split('blockedObject =', 1)[0]
    blocking = {int(tid): list(map(int, re.findall(r'\d+', body)))
                for tid, body in re.findall(r'\[(\d+)\]\s*=\s*\{([^{}]*)\}', section)}
    if blocking != {815: [801]} or (layout['mSizeX'], layout['mSizeY']) != ('44', '2'):
        raise ValueError(('原墙门阻挡配置改变', blocking, layout))
    return dict(archive=str(archive), member=member, member_offset=index[path_hash(member)],
        archive_index_sha256=sha256(index_raw).hexdigest(), compressed_sha256=sha256(packed).hexdigest(),
        decoded_sha256=sha256(raw).hexdigest(), furniture=furniture, layout=layout, blocking=blocking,
        lua_source_report=str(source_path), lua_source_report_sha256=sha256(source_path.read_bytes()).hexdigest(),
        lua_decoded_sha256=lua_record['decoded_sha256'])


def coverage_fixture(root_rotation, global_rotation, angle, *, root=0x7300000000000001, plane=2,
          offset=(100., -150., 200.), dimensions=(44, 2), scale=1.):
    manager, output, info, frame, tls, allocator = (OUTPUT+value for value in
        (0x10000, 0x20000, 0x30000, 0x40000, 0x50000, 0x60000))
    origin = (1000., 2000., 3000.)
    root_rotation, global_rotation = tuple(map(f32, root_rotation)), tuple(map(f32, global_rotation))
    position = tuple(f32(a+b) for a, b in zip(origin, offset))
    half = angle*pi/360
    rotation = tuple(map(f32, placement._rotation_product(root_rotation, (0., 0., sin(half), cos(half)))))
    allocations, frees, angles, queries = [], [], [], []
    def prepare(cpu):
        original_bytes = cpu.bytes
        def fixture_bytes(address, size):
            if 0x6EDCF8C <= address and address+size <= 0x6EDCF9C:
                start = address-0x6EDCF8C
                return struct.pack('<4f', *global_rotation)[start:start+size]
            return original_bytes(address, size)
        cpu.bytes = fixture_bytes
        put_bytes(cpu, info, info_bytes(entity(0x7E00000000000001, template=815, parent=root,
            position=position, rotation=rotation)))
        cpu.write(info+0x38, int.from_bytes(struct.pack('<f', scale), 'little'), 4)
        put_bytes(cpu, frame, struct.pack('<i3f4f', plane, *origin, *root_rotation))
        put_bytes(cpu, output, bytes.fromhex('a5')*24)
        cpu.write(tls, tls+0x100, 8)
        cpu.write(allocator, allocator+0x100, 8)
        cpu.reg.update(rcx=manager, rdx=output, r8=info, r9=frame)
        def angle_math():
            argument = struct.unpack('<f', (cpu.get('xmm0') & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
            returned = mathematics.APIS['acosf'](argument)
            angles.append(dict(argument=argument, returned=returned, argument_f32=struct.pack('<f', argument).hex(),
                returned_f32=struct.pack('<f', returned).hex()))
            cpu.put('xmm0', int.from_bytes(struct.pack('<f', returned), 'little'))
        def size_query():
            if cpu.get('r8d') != 815:
                raise ValueError('覆盖范围未按墙门模板查询布局尺寸')
            put_bytes(cpu, cpu.get('rdx'), struct.pack('<2i', *dimensions))
            cpu.put('rax', cpu.get('rdx'))
        def root_query():
            if cpu.get('rdx') != info:
                raise ValueError('覆盖根查询的BasicInfo指针错误')
            queries.append('root')
            cpu.put('rax', root)
        def logical_type():
            if cpu.get('edx') != 815:
                raise ValueError('墙门覆盖逻辑类型查询模板错误')
            queries.append('logical')
            cpu.put('eax', 815)
        def allocate():
            size = cpu.get('rdx')
            if cpu.get('r8d') != 8 or size % 24:
                raise ValueError('覆盖向量分配参数错误')
            address = OUTPUT+0x80000+len(allocations)*0x10000
            allocations.append(dict(address=address, bytes=size, capacity=size//24))
            cpu.put('rax', address)
        def free():
            frees.append(cpu.get('rdx'))
        def multiply(row):
            a, b = cpu.get('rax'), cpu.value(row.operands[0], row)
            if a & 2**63:
                a -= 2**64
            if b & 2**63:
                b -= 2**64
            product = a*b
            cpu.put('rax', product)
            cpu.put('rdx', product >> 64)
        modeled = {0x2E2331F: angle_math, 0x2E23327: lambda: cpu.put('rax', manager),
            0x2E23335: size_query, 0x2E233CC: lambda: cpu.put('rax', manager),
            0x2E2342C: lambda: cpu.put('rax', tls),
            0x2E23452: lambda: cpu.put('rax', manager), 0x2E2345D: root_query,
            0x2E23467: lambda: cpu.put('rax', manager), 0x2E23470: logical_type,
            0x2E23546: allocate, 0x2E235AD: free, 0x2E23663: free, 0x2E234EE: free,
            0x2E235DB: lambda: cpu.flags(0, 0, 32), 0x2E23603: lambda: None}
        for address in (0x2E234E1, 0x2E23536, 0x2E2359D, 0x2E23656):
            modeled[address] = lambda: cpu.put('rcx', allocator)
        for row in ROWS:
            if row.mnemonic == 'cdq':
                modeled[row.address] = lambda: cpu.put('edx', 0xFFFFFFFF if cpu.get('eax') & 2**31 else 0)
            elif row.mnemonic == 'movabs':
                modeled[row.address] = lambda row=row: cpu.store(row.operands[0], row, row.operands[1].imm)
            elif row.mnemonic == 'imul' and len(row.operands) == 1:
                modeled[row.address] = lambda row=row: multiply(row)
        return modeled
    return prepare, dict(manager=manager, output=output, info=info, frame=frame, allocator=allocator,
        root_rotation=root_rotation, global_rotation=global_rotation, position=position,
        allocations=allocations, frees=frees, angles=angles, queries=queries)


def probe(root_rotation, global_rotation, angle, *, root=0x7300000000000001, plane=2,
          offset=(100., -150., 200.), dimensions=(44, 2), scale=1.):
    prepare, context = coverage_fixture(root_rotation, global_rotation, angle, root=root, plane=plane,
        offset=offset, dimensions=dimensions, scale=scale)
    manager, output, info, frame, allocator = (context[name] for name in ('manager', 'output', 'info', 'frame', 'allocator'))
    allocations, frees, angles, queries = (context[name] for name in ('allocations', 'frees', 'angles', 'queries'))
    root_rotation, global_rotation, position = (context[name] for name in ('root_rotation', 'global_rotation', 'position'))
    previous = mathematics.ROWS
    mathematics.ROWS = [*previous, *ROWS]
    try:
        cpu, calls, sites = mathematics.run(0x2E231E0, historical=False, prepare=prepare)
    finally:
        mathematics.ROWS = previous
    begin, end, capacity = struct.unpack('<3Q', cpu.bytes(output, 24))
    if cpu.get('rax') != output or (end-begin) % 24:
        raise ValueError('原覆盖返回向量格式错误')
    actual = list(struct.iter_unpack('<Q4i', cpu.bytes(begin, end-begin)))
    center = tuple(int(row['returned']) for row in calls if row['name'] == 'roundf')
    if len(center) != 2 or len(angles) != 1:
        raise ValueError('原覆盖数学调用数量改变')
    theta = angles[0]['returned']
    epsilon = struct.unpack('<f', native.rd(0x582E364, 4))[0]
    # 下面两个原比较常量分别是180.0和float32(pi/2)，不将前者擅自改成pi。
    straight = abs(theta) < epsilon or abs(f32(theta-180.)) < epsilon
    swap = not straight and abs(f32(theta-f32(pi/2))) < epsilon
    accepted = straight or swap
    sizes = dimensions[::-1] if swap else dimensions
    dx, dy = (int(value/2)-1 for value in sizes)
    expected = [(root, 815, plane, x, y)
        for x in range(center[0]-dx, center[0]+dx+1, 2)
        for y in range(center[1]-dy, center[1]+dy+1, 2)] if accepted else []
    if actual != expected or queries != ['root', 'logical']*len(expected):
        raise ValueError(('原覆盖网格不符', root_rotation, global_rotation, angle, dimensions, actual, expected))
    expected_capacities = [2**power for power in range((len(expected)-1).bit_length()+1)] if expected else []
    if [row['capacity'] for row in allocations] != expected_capacities or frees != [row['address'] for row in allocations[:-1]]:
        raise ValueError(('原覆盖扩容/释放次序错误', allocations, frees, len(expected)))
    if expected and (capacity-begin)//24 != expected_capacities[-1]:
        raise ValueError('原覆盖最终容量不符')
    if not expected and (begin, end, capacity) != (0, 0, 0):
        raise ValueError('原空覆盖未归零输出向量')
    return dict(root=root, plane=plane, root_rotation_fixture=root_rotation, global_rotation_fixture=global_rotation,
        relative_degrees=angle, input_dimensions_fixture=dimensions, scale_field=scale, position=position,
        grid_center=center, angle_import=angles[0], accepted=accepted, dimensions_swapped=swap, keys=actual,
        allocations=allocations, frees=frees, imported_calls=calls, modeled_sites=sites, interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    source = resources()
    half = sqrt(.5)
    roots = ((0., 0., 0., 1.), (0., 0., half, half), (half, 0., 0., half), (.5, .5, .5, .5))
    globals_ = ((0., 0., 0., 1.), (0., 0., 1., 0.), (0., 0., half, half))
    angles = (-180, -90, -45, -.1, 0, .1, 45, 90, 135, 180, 270, 360)
    probes = [probe(root, global_, angle) for root in roots for global_ in globals_ for angle in angles]
    boundaries = [probe(roots[0], globals_[0], angle, dimensions=size, root=root, plane=plane, offset=offset, scale=scale)
        for size in ((2, 2), (4, 6), (5, 3), (1, 2), (0, 0)) for angle in (0, 90, 180)
        for root, plane, offset, scale in ((0x7300000000000001, 0, (25., -75., 0.), 1.),
            (0xF300000000000004, 5, (-25., 75., 0.), 50.))]
    output = Path(__file__).with_name('villa_blocking_coverage_contract_20261202.json')
    report = dict(schema='villa-blocking-coverage-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), resource=source, functions=FUNCTIONS,
        coordinate_pair_leaf=PAIR, angle_thunk=dict(address='0x40b076e', bytes=THUNK.hex(), slot='0x4eb1ec0'),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump_sha256=sha256(native.DUMP).hexdigest(), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        math_binding_report=dict(path=str(mathematics.BINDING_PATH), sha256=sha256(mathematics.BINDING_PATH.read_bytes()).hexdigest()),
        coverage_probes=probes, boundary_probes=boundaries,
        static_initializer_report=dict(path=str(Path(__file__).with_name('villa_blocking_global_contract_20261202.json')),
            sha256=sha256(Path(__file__).with_name('villa_blocking_global_contract_20261202.json').read_bytes()).hexdigest()),
        observations=['2e2ca00按精确Lua名称IsBlockingObject判定；原配置仅815阻挡801，不是全部大件家具的通用面积分支。',
            '815原布局141016/141016_qiang_016为44x2；轴向接受时登记22个步长2的(root,815,plane,X,Y)键。',
            '覆盖循环先投影中心，再按整数尺寸/2减1形成两轴闭区间；近pi/2交换尺寸。',
            '覆盖不读取BasicInfo的缩放字段，44x2尺寸来自资源查询边界；不可自行按scale扩大覆盖。',
            '原比较存在180.0与pi/2两种常量；在acosf绑定假设及identity全局fixture下，反向输入返回空覆盖，尚不能认定或修复原客户端缺陷。',
            '输出向量原始扩容/复制/释放均执行，最终容量为足够容纳键的最小2次幂。'],
        limitations=['全局四元数6edcf8c未取得同版本运行值，明确参数化；另有617ff0初始化器静态证明正常初始化写入identity。',
            'DX12 acosf/roundf使用跨版本53槽强对应假设和真实当前CRT，不是当前DX12 IAT直接观测。',
            '根选择、逻辑类型、布局尺寸查询、分配器及TLS/日志边界为显式fixture。',
            '尚未串联Delete/Modify旧新根的脏键生命周期，不证明完整自动融合或真实画面。'],
        current_dx12_direct_iat_resolution=False, production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    readback = json.loads(output.read_bytes())
    if readback['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('墙门覆盖报告producer读回不符')
    print(json.dumps(dict(report=str(output), coverage_cases=len(probes), boundary_cases=len(boundaries),
        max_steps=max(row['interpreted_instructions'] for row in probes+boundaries)), ensure_ascii=False))
