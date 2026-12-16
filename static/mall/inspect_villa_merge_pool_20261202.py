"""解释原合并池邻居查找和角度门槛；不替尚未恢复的间接函数猜取整规则。"""
from hashlib import sha256
import json
from pathlib import Path
import random
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window

DIRECTIONS = {1: (1, 0), 2: (1, 1), 4: (0, 1), 8: (-1, 1),
              16: (-1, 0), 32: (-1, -1), 64: (0, -1), 128: (1, -1)}
NODE_VTABLE = 0x56B8B40


def pool_fixture(key, step, records, orientation=0):
    cpu = CPU(b'')
    provider, query = OUTPUT+0x10000, OUTPUT+0x20000
    # 原树中当前key<查找key时走+0，反向时走+8。
    ordered = sorted(records, key=lambda k: (k[1], k[2], k[0], k[3], k[4]))
    addresses = {}
    cursor = 0
    def build(rows):
        nonlocal cursor
        if not rows:
            return 0
        pivot = len(rows)//2
        current = rows[pivot]
        node = OUTPUT+0x40000+cursor*0x100
        cursor += 1
        addresses[current] = node
        larger = build(rows[pivot+1:]); smaller = build(rows[:pivot])
        cpu.write(node, larger, 8); cpu.write(node+8, smaller, 8)
        raw = struct.pack('<Q4i', *current)
        for at, value in enumerate(raw):
            cpu.write(node+0x20+at, value, 1)
            cpu.write(node+0x40+at, value, 1)
        cpu.write(node+0x38, NODE_VTABLE, 8)
        cpu.write(node+0x58, records[current], 4)
        cpu.write(node+0x5C, step, 4)
        return node
    tree = build(ordered)
    cpu.write(provider, 0x56B8B70, 8)
    cpu.write(provider+0x40, tree, 8)
    cpu.write(query, NODE_VTABLE, 8)
    for index, value in enumerate(struct.pack('<Q4i', *key)):
        cpu.write(query+8+index, value, 1)
    cpu.write(query+0x24, step, 4)
    cpu.write(query+0x20, orientation, 4)
    return cpu, provider, query, addresses


def neighbor_probe(template, step, direction, *, difference=None, empty=False, root=0x7F00000000000001):
    plane, x, y = 1, -20, 30
    key = (root, template, plane, x, y)
    dx, dy = DIRECTIONS[direction]
    expected = (root, template, plane, x+dx*step, y+dy*step)
    candidate = list(expected)
    if difference is not None:
        candidate[difference] += 1
    candidate = tuple(candidate)
    # 两侧的干扰行强制执行原树的多层比较，包含命名空间及有符号坐标。
    records = {candidate: 0}
    for index in range(5):
        for delta in (-2, 2):
            other = list(expected); other[index] += delta
            records[tuple(other)] = 0
    if empty:
        records = {}
    cpu, provider, query, addresses = pool_fixture(key, step, records)
    original = cpu.bytes(query, 0x28)
    cpu.reg.update(rcx=provider, rdx=query, r8=direction)
    cpu.run(0x2E25E50)
    wanted = addresses[expected]+0x38 if expected in addresses else 0
    if cpu.get('rax') != wanted or cpu.bytes(query, 0x28) != original:
        raise ValueError(('原合并池查找结果错误', key, expected, difference, cpu.get('rax'), wanted))
    calls = [row[:2] for row in cpu.calls]
    required = {'0x6af800', '0xf753d0', '0x2e254b0', '0x2e4d2d0'}
    if not required <= {row[1] for row in calls}:
        raise ValueError(('原虚接口或树查询没有执行', calls))
    return dict(template=template, step=step, direction=direction, key=list(key), target=list(expected),
                candidate_difference=difference, empty_tree=empty, found=bool(wanted),
                node_count=len(records), query_unchanged=True, calls=calls, interpreted_instructions=cpu.steps)


def intersection_reference(orientation, neighbors):
    axes = ((1, 16), (2, 32), (4, 64), (128, 8))
    def spread(direction):
        return direction | ((direction << 1) & 255) | (direction >> 7) | (direction >> 1) | ((direction & 1) << 7)
    def get(position, direction):
        dx, dy = DIRECTIONS[direction]
        return position[0]+dx, position[1]+dy
    mask = blocked = 0
    for direction in axes[orientation]:
        if neighbors.get(get((0, 0), direction)) == orientation:
            mask |= direction; blocked |= spread(direction)
    world = {(0, 0): orientation, **neighbors}
    for direction in (*axes[orientation], *DIRECTIONS):
        point = get((0, 0), direction)
        if point not in neighbors or blocked & direction:
            continue
        other = neighbors[point]
        aligned = other == (list(DIRECTIONS).index(direction) % 4)
        if not aligned:
            if direction not in axes[orientation]:
                continue
            opposite = ((direction << 4) | (direction >> 4)) & 255
            occupied = 0
            for candidate in axes[other]:
                target = get(point, candidate)
                if target not in world:
                    continue
                if other in (1, 3):
                    if world[target] != other:
                        continue
                elif candidate == opposite:
                    continue
                occupied |= spread(candidate)
            if occupied & opposite:
                continue
        mask |= direction; blocked |= spread(direction)
    return mask


def intersection_probe(orientation, neighbors):
    key = (0x7F00000000000001, 801, 1, 0, 0)
    records = {(key[0], key[1], key[2], x*2, y*2): facing for (x, y), facing in neighbors.items()}
    cpu, provider, query, _ = pool_fixture(key, 2, records, orientation)
    algorithm = OUTPUT+0x30000
    cpu.write(algorithm+8, provider, 8)
    cpu.reg.update(rcx=algorithm, rdx=query)
    start = 0x2E20990
    extensions = 0
    while True:
        site = run_window(cpu, start, {0x2E2031F, 0x2E20C29})
        if site == 0x2E20C29:
            break
        # 原解释器不含CDQE；仅在原站点实现EAX到RAX的有符号扩展。
        value = cpu.get('eax')
        cpu.put('rax', value-2**32 if value & 0x80000000 else value)
        extensions += 1
        start = 0x2E20321
    actual, expected = cpu.get('eax'), intersection_reference(orientation, neighbors)
    if actual != expected:
        raise ValueError(('原墙体掩码与指令重建不一致', orientation, neighbors, actual, expected))
    return dict(orientation=orientation, neighbors=[[x, y, value] for (x, y), value in sorted(neighbors.items())],
                mask=actual, reference_mask=expected, cdqe_modeled_at='0x2e2031f',
                cdqe_visits=extensions, interpreted_instructions=cpu.steps)


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def float_bits(value):
    return int.from_bytes(struct.pack('<f', value), 'little')


def alignment_probe(angle_units, returned_integer, diagonal):
    # 入口在第一次未知间接调用之后；其返回值是显式fixture，未声称已识别该函数。
    cpu = CPU(b'')
    angle_units = f32(angle_units)
    cpu.put('xmm6', float_bits(angle_units))
    cpu.put('xmm0', float_bits(returned_integer))
    cpu.put('ebx', int(diagonal))
    boundaries = {0x2E2291D, 0x2E22921, 0x2E2292D, 0x2E22934, 0x2E22938,
                  0x2E22940, 0x2E22946, 0x2E2294A, 0x2E22971, 0x2E22983}
    start = 0x2E22912
    modeled = []
    while True:
        # CPU.run在每个窗口重置flags；仅在显式建模COMISS后恢复其结果供原JBE读取。
        instruction = interpreter.instruction
        flags = dict(cpu.f) if start == 0x2E2293B else None
        def preserve_comiss(address):
            if address == 0x2E2293B and flags is not None:
                cpu.f = dict(flags)
            return instruction(address)
        interpreter.instruction = preserve_comiss
        try:
            site = run_window(cpu, start, boundaries)
        finally:
            interpreter.instruction = instruction
        if site in (0x2E22971, 0x2E22983):
            break
        if site == 0x2E2291D:
            left = struct.unpack('<f', cpu.get('xmm1').to_bytes(16, 'little')[:4])[0]
            right = struct.unpack('<f', cpu.get('xmm0').to_bytes(16, 'little')[:4])[0]
            cpu.put('xmm1', float_bits(left-right)); start = 0x2E22921
        elif site == 0x2E22921:
            value = struct.unpack('<f', cpu.get('xmm1').to_bytes(16, 'little')[:4])[0]
            cpu.put('xmm2', int.from_bytes(struct.pack('<d', value), 'little')); start = 0x2E22925
        elif site == 0x2E2292D:
            mask = int.from_bytes(native.PE.get_data(0x58314A0-native.IB, 16), 'little')
            cpu.put('xmm2', cpu.get('xmm2') & mask); start = 0x2E22934
        elif site == 0x2E22934:
            value = struct.unpack('<d', cpu.get('xmm2').to_bytes(16, 'little')[:8])[0]
            cpu.put('xmm3', float_bits(value)); start = 0x2E22938
        elif site == 0x2E22938:
            left = struct.unpack('<f', cpu.get('xmm1').to_bytes(16, 'little')[:4])[0]
            right = struct.unpack('<f', cpu.get('xmm3').to_bytes(16, 'little')[:4])[0]
            cpu.f = dict(z=left == right, c=left < right, s=False, o=False)
            start = 0x2E2293B
        elif site == 0x2E22940:
            cpu.put('xmm0', float_bits(returned_integer)); start = 0x2E22946
        elif site == 0x2E22946:
            value = struct.unpack('<f', cpu.get('xmm0').to_bytes(16, 'little')[:4])[0]
            cpu.put('eax', int(value)); start = 0x2E2294A
        else:
            cpu.put('edx', 0xFFFFFFFF if cpu.get('eax') & 0x80000000 else 0)
            start = 0x2E2294B
        modeled.append(hex(site))
    tolerance = struct.unpack('<f', native.PE.get_data(0x582E3E4-native.IB, 4))[0]
    difference = f32(abs(f32(angle_units-f32(returned_integer))))
    expected = difference < tolerance and abs(returned_integer) % 2 == int(diagonal)
    actual = bool(cpu.get('al'))
    if actual != expected:
        raise ValueError(('原角度门槛错误', angle_units, returned_integer, diagonal, actual, expected))
    return dict(angle_units=angle_units, function_return_fixture=returned_integer, diagonal=diagonal,
                allowed=actual, error_units=difference, strict_tolerance=tolerance,
                modeled_sse_or_call_sites=modeled, interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    prior_path = Path(__file__).with_name('villa_merge_neighbors_contract_20261201.json')
    prior = json.loads(prior_path.read_bytes())
    pool = [neighbor_probe(row['entity'], row['cached_step'], direction, difference=difference)
            for row in prior['dimensions'] for direction in DIRECTIONS for difference in (None, 0, 1, 2, 3, 4)]
    pool += [neighbor_probe(801, 2, direction, empty=True) for direction in DIRECTIONS]
    pool += [neighbor_probe(801, 2, direction, root=0xF700000000000001) for direction in DIRECTIONS]
    angular = [alignment_probe(integer+offset, integer, diagonal)
               for integer in range(5) for offset in (-.002, -.001, -.0005, 0., .0005, .001, .002)
               if 0 <= integer+offset <= 4 for diagonal in (False, True)]
    walls = [intersection_probe(orientation, {point: other})
             for orientation in range(4) for point in DIRECTIONS.values() for other in range(4)]
    for orientation in range(4):
        for present in range(256):
            for pattern in range(2):
                neighbors = {point: (index % 4 if pattern == 0 else orientation)
                             for index, point in enumerate(DIRECTIONS.values()) if present & (1 << index)}
                walls.append(intersection_probe(orientation, neighbors))
    rng = random.Random(20261202)
    for orientation in range(4):
        for _ in range(64):
            neighbors = {(x, y): rng.randrange(4) for x in range(-2, 3) for y in range(-2, 3)
                         if (x, y) != (0, 0) and rng.randrange(2)}
            walls.append(intersection_probe(orientation, neighbors))
    functions = [function_evidence(a) for a in (0x2E25E50, 0x2E4D2D0, 0x2E22820, 0x2E2286D, 0x2E2293D,
                                               0x2E20990, 0x2E20C40, 0x2E20CE4, 0x2E20E58)]
    callback = functions[-1]
    callback['instructions'] = [r for r in callback['instructions'] if int(r['address'], 16) < 0x2E20E87]
    callback['code_ranges'] = [['0x2e20e58', '0x2e20e87']]
    callback['embedded_data'] = [dict(range=['0x2e20e88', '0x2e20f1c'],
                                      bytes=native.rd(0x2E20E88, 0x94).hex(), description='jump table and selector bytes')]
    leaves = [window(a, b) for a, b in ((0x6AF800, 0x6AF805), (0xF753D0, 0xF753D4),
                                       (0x6DABE0, 0x6DABE4), (0x2E54660, 0x2E5466B),
                                       (0x2E20310, 0x2E2036A))]
    vtable = current_vtable_evidence(NODE_VTABLE, 5)
    if vtable['complete_object_locator']['type_name'] != '.?AUMergeObject@PlaceObjectMergeDetail@@':
        raise ValueError('原合并节点类型变化')
    lua = json.loads(Path(__file__).with_name('villa_water_grid_contract_20261128.json').read_bytes())['lua']
    constants = {hex(a): dict(bytes=native.PE.get_data(a-native.IB, size).hex(),
                             source='current PE data, not historical runtime memory')
                 for a, size in ((0x582E3E4, 4), (0x582F6E8, 4), (0x582F064, 4), (0x58314A0, 16))}
    candidates = []
    for region in native.MAP['regions']:
        code = native.DUMP[region['off']:region['off']+region['size']]
        offset = 0
        while (offset := code.find(bytes.fromhex('ff15'), offset)) >= 0:
            address = region['va']+offset
            if offset+6 <= len(code) and address+6+struct.unpack_from('<i', code, offset+2)[0] == 0x4EB1F08:
                candidates.append(hex(address))
            offset += 1
    output = Path(__file__).with_name('villa_merge_pool_contract_20261202.json')
    report = dict(schema='villa-merge-pool-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
                      dump_sha256=sha256(native.DUMP).hexdigest(), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        previous_contract=dict(path=str(prior_path), sha256=sha256(prior_path.read_bytes()).hexdigest()),
        functions=functions, leaves=leaves, merge_object_vtable=vtable, current_pe_constants=constants,
        original_lua=dict(member=lua['member'], sha256=lua['decoded_sha256']),
        native_pool_probes=pool, conditional_alignment_probes=angular,
        native_wall_intersection_probes=walls,
        unknown_indirect_slot=dict(address='0x4eb1f08', current_pe_bytes=native.PE.get_data(0x4EB1F08-native.IB, 8).hex(),
            candidate_call_sites=candidates, recognition='bounded FF15 displacement scan; not a whole-function instruction-boundary proof',
            function_identified=False),
        observations=['原2e25e50实际执行节点虚接口、按查询节点step偏移键及2e4d2d0多层树比较；仅完全相同root/逻辑类型/AttachPlaneType/X/Y命中。',
                      '普通墙步长2、地砖步长8来自既有已核原尺寸报告；本轮扩大到真实provider+树查询，未只测试坐标加减。',
                      '原2e22820将旋转基向量的点积限幅为[-1,1]，经40b076e调用后乘4/pi；不据此认定该导入名字。未知间接调用后的原门槛要求绝对差严格小于float32(0.001)。',
                      '门槛通过后检查返回整数的绝对值奇偶：逻辑类型不同的斜向实体要求奇数，普通实体要求偶数。',
                      '原2e20990及其lambda完整执行墙体方向选择；先检查同朝向直线，再按顺序检查本轴和八方向，已接受连接屏蔽相邻方向。',
                      '未同向但位于本轴的邻居还会查它自己的两个轴向邻居，不能将独立方向结果简单按位或。'],
        limitations=['角度探针从第一次未知间接调用返回后开始，其两次返回值均为明确fixture；未据此识别round/floor/trunc。',
                     'SSE算术/比较/转换在列出的站点显式建模；分支、寄存器复制、绝对整数值及奇偶指令由原有CPU解释。',
                     '邻居查询不执行运行态root获取或世界到网格的未知间接函数；合并池是明确构建的内存fixture。',
                     '墙体掩码探针只对2e2031f的CDQE扩展解释器；未替换原墙体算法、虚接口、树比较、lambda或邻居查询。',
                     '墙体掩码尚未接到原Lua的具体连接件编号/旋转输出，不构成完整自动融合验收。'],
        remaining=['4eb1f08导入名字仍不能作为明文名称读取，FF15候选调用点不证明数学函数身份。',
                   '共建底板之间的附着网格变换、完整动作可合并标志来源及最终自动融合输出仍需继续恢复。'],
        production_behavior_changed=False, scope=dict(offline_only=True, game_started=False,
            official_services_contacted=False, production_saves_modified=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    reread = json.loads(output.read_bytes())
    if reread['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('producer drift')
    print(json.dumps(dict(report=str(output), pool_probes=len(pool), conditional_angle_probes=len(angular),
                         wall_intersection_probes=len(walls),
                         production_behavior_changed=False), ensure_ascii=False))
