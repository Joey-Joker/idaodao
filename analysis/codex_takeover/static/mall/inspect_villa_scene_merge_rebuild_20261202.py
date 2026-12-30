"""解释Delete/Modify场景池重建及墙门重叠；实体枚举和资源边界明确fixture。"""
from hashlib import sha256
from math import cos, pi, sin
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import entity, info_bytes, put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native, current_vtable_evidence
from static.mall.inspect_villa_intersection_output_20261202 import list_fixture, original_tables, interpreted
from static.mall import inspect_villa_blocking_coverage_20261202 as coverage
from static.mall import inspect_villa_blocking_set_20261202 as blocking_set
from static.mall import inspect_villa_native_math_paths_20261202 as mathematics

ROOT_A, ROOT_B = 0x7300000000000001, 0xF300000000000004
FUNCTIONS = [function_evidence(address) for address in (0x2E23E50, 0x2E24CE0, 0x2E252F0,
    0xA71A80, 0xA7C2A0, 0x2E4D1B0, 0x2E53C40, 0x2E230B0, 0x2E23120, 0x2106DC0,
    0x2E256F0, 0x2E4D2D0, 0x2E25B00, 0x2E20410, 0x2E25F00)]
ROWS = [instruction for evidence in FUNCTIONS for row in evidence['instructions']
        for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
SOURCE, VARIANTS, SHAPES, BLOCKED = original_tables()


def record(rid, template, x, y, *, root=ROOT_A, angle=0, flags=3, old_merge=0):
    raw = info_bytes(entity(rid, template=template, parent=root,
        position=(1000.+x*50., 2000.+y*50., 3000.),
        rotation=(0., 0., sin(angle*pi/360), cos(angle*pi/360))))
    raw[0x60:0x62] = bytes((flags & 1, (flags >> 1) & 1))
    struct.pack_into('<i4f', raw, 0x4C, old_merge, 0., 0., 0., 1.)
    return dict(rid=rid, template=template, x=x, y=y, root=root, angle=angle, flags=flags,
        raw=raw.hex(), old_merge=old_merge)


def rebuild(records, excluded, *, kind='delete', cached=(ROOT_A, ROOT_B), planes=None):
    planes = {ROOT_A: 1, ROOT_B: 2} if planes is None else planes
    roots = sorted(planes)
    initial, context = coverage.coverage_fixture((0., 0., 0., 1.), (0., 0., 0., 1.), 0)
    manager, allocator = context['manager'], context['allocator']
    ordinary, blockers, scene = OUTPUT+0x130000, OUTPUT+0x1A0000, OUTPUT+0x1C0000
    allocations, scene_queries, scene_frees, resources = [], [], [], []
    def prepare(cpu):
        modeled = initial(cpu)
        set_modeled, set_allocations, set_frees = blocking_set.allocator_fixture(cpu, blockers, allocator)
        context.update(set_allocations=set_allocations, set_frees=set_frees)
        modeled.update(set_modeled)
        def build(sentinel, keys, base, payload):
            nodes = {key: base+index*0x100 for index, key in enumerate(sorted(keys))}
            def visit(values, parent):
                if not values:
                    return 0
                pivot = len(values)//2
                key = values[pivot]
                node = nodes[key]
                cpu.write(node, visit(values[pivot+1:], node), 8)
                cpu.write(node+8, visit(values[:pivot], node), 8)
                cpu.write(node+0x10, parent, 8)
                cpu.write(node+0x20, key, 8)
                payload(node, key)
                return node
            keys = sorted(keys)
            cpu.write(sentinel, nodes[keys[-1]] if keys else sentinel, 8)
            cpu.write(sentinel+8, nodes[keys[0]] if keys else sentinel, 8)
            cpu.write(sentinel+0x10, visit(keys, sentinel), 8)
            return nodes
        root_nodes = build(manager+0x30, roots, OUTPUT+0x140000, lambda node, root: None)
        frames = build(manager+8, sorted(set(roots) & set(cached)), OUTPUT+0x150000,
            lambda node, root: put_bytes(cpu, node+0x28,
                struct.pack('<i3f4f', planes[root], 1000., 2000., 3000., 0., 0., 0., 1.)))
        context['frames'] = {root: node+0x28 for root, node in frames.items()}
        build(manager+0x98, excluded, OUTPUT+0x160000, lambda node, rid: None)
        for offset, value in ((0, ordinary), (8, ordinary), (0x10, 0), (0x20, 0)):
            cpu.write(ordinary+offset, value, 8 if offset != 0x20 else 4)
        cpu.write(ordinary+0x18, 0, 1)
        def enumerate_scene():
            root = cpu.get('rdx')
            if (root not in root_nodes or cpu.get('r8') != root_nodes[root]+0x28 or cpu.get('r9d') != 2
                    or cpu.read(cpu.get('rsp')+0x20, 1) != 0):
                raise ValueError('原场景查询参数错误')
            rows = [row for row in records if row['root'] == root]
            start = OUTPUT+0x100000+roots.index(root)*0x2000
            raw = b''.join(bytes.fromhex(row['raw'])+bytes(4) for row in rows)
            put_bytes(cpu, start, raw)
            destination = cpu.get('rcx')
            put_bytes(cpu, destination, struct.pack('<3Q', start, start+len(raw), start+len(raw)))
            cpu.put('rax', destination)
            scene_queries.append(dict(root=root, returned_rids=[row['rid'] for row in rows], query_kind=2, include_flag=0))
        def normalized_root():
            cpu.put('rax', cpu.read(cpu.get('rdx')+0x20, 8))
        def logical():
            tid = cpu.get('edx')
            if tid not in (801, 815):
                raise ValueError(('本探针未配置该原资源类型', tid))
            cpu.put('eax', tid)
        def special():
            tid = cpu.get('edx')
            resources.append(dict(query='IsBlockingObject', template=tid))
            cpu.put('eax', int(tid == 815))
        def allocate_coverage():
            size = cpu.get('rdx')
            if size % 24 or cpu.get('r8d') != 8:
                raise ValueError('覆盖分配规格错误')
            address = OUTPUT+0x80000+len(context['allocations'])*0x1000
            context['allocations'].append(dict(address=address, bytes=size, capacity=size//24))
            cpu.put('rax', address)
        def allocate_ordinary():
            if cpu.get('rdx') != 0xE0 or cpu.get('r8d') != 8:
                raise ValueError('原普通合并节点规格错误')
            address = OUTPUT+0x1B0000+len(allocations)*0x100
            key = struct.unpack('<Q4i', cpu.bytes(cpu.get('rsi'), 24))
            allocations.append(dict(address=address, key=key))
            put_bytes(cpu, address, bytes.fromhex('a5')*0xE0)
            cpu.put('rax', address)
        for address in (0x2E23EC9, 0x2E24D58):
            modeled[address] = enumerate_scene
        for address in (0x2E23FEA, 0x2E2407A, 0x2E241DC, 0x2E24E88, 0x2E24F16, 0x2E24FE1, 0x2E228F4):
            modeled[address] = lambda: cpu.put('rax', scene)
        for address in (0x2E23FF3, 0x2E24E90):
            modeled[address] = special
        for address in (0x2E2345D, 0x2E24070, 0x2E24F0C, 0x2E22840):
            modeled[address] = normalized_root
        for address in (0x2E24064, 0x2E24F01, 0x2E22835):
            modeled[address] = lambda: cpu.put('rax', manager)
        for address in (0x2E24083, 0x2E24F1E, 0x2E228FC):
            modeled[address] = logical
        for address in (0x2E241EC, 0x2E24FF0):
            modeled[address] = lambda: cpu.put('eax', 2)
        modeled[0x2E23546] = allocate_coverage
        modeled[0x2E53CC5] = lambda: cpu.put('rcx', allocator)
        modeled[0x2E53CDA] = allocate_ordinary
        for load, free in ((0x2E2402A, 0x2E2403A), (0x2E24EC6, 0x2E24ED6)):
            modeled[load] = lambda: cpu.put('rcx', allocator)
            modeled[free] = lambda: context['frees'].append(cpu.get('rdx'))
        for load, free in ((0x2E23F3C, 0x2E23F4C), (0x2E242F2, 0x2E24302),
                           (0x2E24DCD, 0x2E24DDD), (0x2E250EC, 0x2E250FC)):
            modeled[load] = lambda: cpu.put('rcx', allocator)
            modeled[free] = lambda: scene_frees.append(cpu.get('rdx'))
        for address in (0x2E2424D, 0x2E25051):
            modeled[address] = lambda: cpu.put('rax', scene)
        for address in (0x2E24270, 0x2E25074):
            modeled[address] = lambda: None
        cpu.reg.update(rcx=manager, rdx=ordinary, r8=blockers)
        return modeled
    previous = mathematics.ROWS
    mathematics.ROWS = [*previous, *coverage.ROWS, *ROWS]
    try:
        cpu, calls, sites = mathematics.run(0x2E23E50 if kind == 'delete' else 0x2E24CE0, historical=False, prepare=prepare)
    finally:
        mathematics.ROWS = previous
    expected_blockers, expected_nodes = set(), {}
    for root in roots:
        for row in records:
            if row['root'] != root or root not in cached or row['flags'] != 3 or row['rid'] in excluded:
                continue
            if kind == 'modify' and row['angle'] not in (0, 90, 180):
                continue
            if row['template'] == 815:
                if row['angle'] == 0:
                    expected_blockers.update((root, 815, planes[root], row['x']+dx, row['y']) for dx in range(-21, 22, 2))
                elif row['angle'] == 90:
                    expected_blockers.update((root, 815, planes[root], row['x'], row['y']+dy) for dy in range(-21, 22, 2))
            else:
                key = root, 801, planes[root], row['x'], row['y']
                expected_nodes.setdefault(key, row)
    actual_blockers = blocking_set.tree_rows(cpu, blockers)
    actual_keys = blocking_set.tree_rows(cpu, ordinary)
    order = lambda key: (key[1], key[2], key[0], key[3], key[4])
    if actual_blockers != sorted(expected_blockers, key=order) or actual_keys != sorted(expected_nodes, key=order):
        raise ValueError(('原场景重建键错误', kind, actual_blockers, sorted(expected_blockers, key=order), actual_keys, sorted(expected_nodes, key=order)))
    nodes = {tuple(row['key']): row['address'] for row in allocations}
    copied_fields = ((0, 0xC), (0x10, 0x2A), (0x2C, 0x39), (0x3C, 0x6C))
    for key, row in expected_nodes.items():
        node = nodes[key]+0x38
        actual_info, expected_info = cpu.bytes(node+0x38, 0x6C), bytes.fromhex(row['raw'])
        if (cpu.bytes(node+8, 24) != struct.pack('<Q4i', *key) or cpu.read(node+0x24, 4) != 2
                or cpu.read(node+0x28, 1) != 0 or cpu.read(node+0x30, 8) != 0
                or any(actual_info[start:end] != expected_info[start:end] for start, end in copied_fields)):
            raise ValueError(('原场景普通节点基础信息/旧merged复制错误', key,
                cpu.bytes(node+8, 24).hex(), cpu.read(node+0x24, 4), cpu.read(node+0x28, 1),
                cpu.read(node+0x30, 8), cpu.bytes(node+0x38, 0x6C).hex(), row['raw']))
    if sorted(context['frees']) != sorted(row['address'] for row in context['allocations']):
        raise ValueError('原场景临时覆盖释放不完整')
    if len(context['set_allocations'])-len(context['set_frees']) != len(actual_blockers):
        raise ValueError('原场景重叠门集合查重未正确释放')
    report = dict(kind=kind, input_records=records, excluded_rids=excluded, cached_roots=cached,
        root_planes=planes, scene_queries=scene_queries, blocker_keys=actual_blockers,
        ordinary_keys=actual_keys, ordinary_source_rids={str(key): row['rid'] for key, row in expected_nodes.items()},
        blocker_node_allocations=len(context['set_allocations']), duplicate_blocker_frees=len(context['set_frees']),
        ordinary_node_allocations=len(allocations), modeled_sites=sites, interpreted_instructions=cpu.steps,
        imported_calls=calls, executed_calls=sorted({row[1] for row in cpu.calls}))
    return cpu, dict(context, ordinary=ordinary, blockers=blockers, nodes=nodes), report


if __name__ == '__main__':
    source = coverage.resources()
    door = record(0x7E00000000000001, 815, -23, 0)
    overlapping = record(0xFE00000000000002, 815, -23, 0)
    walls = [record(0x7E00000000000003, 801, 0, 0, old_merge=802),
             record(0x7E00000000000004, 801, 2, 0)]
    cases = []
    for kind in ('delete', 'modify'):
        for excluded in ([], [door['rid']], [overlapping['rid']], [door['rid'], overlapping['rid']]):
            for reverse in (False, True):
                records = [door, overlapping, *walls]
                _, _, result = rebuild(records[::-1] if reverse else records, excluded, kind=kind)
                cases.append(result)
        for root in (ROOT_A, ROOT_B):
            for angle in (0, 45, 90, 180):
                for flags in range(4):
                    records = [door, record(overlapping['rid'], 815, -23, 0, root=root, angle=angle, flags=flags), *walls]
                    _, _, result = rebuild(records, [door['rid']], kind=kind)
                    cases.append(result)
        for cached in ((), (ROOT_A,), (ROOT_B,), (ROOT_A, ROOT_B)):
            records = [door, record(overlapping['rid'], 815, -23, 0, root=ROOT_B), *walls]
            _, _, result = rebuild(records, [], kind=kind, cached=cached)
            cases.append(result)
        for order in (0, 1):
            same = record(0x7E00000000000005, 801, 0, 0, old_merge=803)
            records = [*walls, same] if order == 0 else [same, *walls]
            _, _, result = rebuild(records, [], kind=kind)
            cases.append(result)
    output = Path(__file__).with_name('villa_scene_merge_rebuild_contract_20261202.json')
    predecessors = [Path(__file__).with_name('villa_'+name+'_contract_20261202.json') for name in
        ('blocking_coverage', 'blocking_set', 'blocking_lifecycle')]
    report = dict(schema='villa-scene-merge-rebuild-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), resource=source, functions=FUNCTIONS,
        dependencies=[dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest()) for path in predecessors],
        scene_cases=cases, observations=['Delete/Modify均按builder登记根枚举原BasicInfo，跳过动作RID集合中的对象。',
            'Delete场景路径只检查两个动作标志，Modify还调用角度资格；不能统一成一个角度过滤。',
            '删除一扇重叠815后，另一扇仍生成同样的22个阻挡键；全删后为空。重叠未删除时实际原集合分配44次并释放22个重复节点。',
            '普通家具按完整根/类型/层/XY键入池，只保留场景顺序中第一件，保留其基础信息与旧merged；初始标记0且动作指针0。',
            '缺根帧只跳过该根，其他根继续；场景查询及root/frame树迭代、RID排除、覆盖/查重/普通节点分配和原复制均已执行。'],
        limitations=['场景实体枚举、根/type过滤集合及动作RID集合由明确fixture给出，不声称已执行实际引擎场景索引。',
            '布局/逻辑类型/步长、归一化根及共享句柄/TLS/日志/内存分配边界为fixture；仅覆盖801与815。',
            'DX12数学仍使用已声明跨版本绑定及当前真实CRT；全局单位姿态依据静态初始化，非运行态捕获。',
            '本报告尚未接入脏键标记和最终墙体外观输出，不证明完整自动融合或游戏画面。'],
        production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('场景重建报告读回不符')
    print(json.dumps(dict(report=str(output), cases=len(cases), max_steps=max(row['interpreted_instructions'] for row in cases)), ensure_ascii=False))
