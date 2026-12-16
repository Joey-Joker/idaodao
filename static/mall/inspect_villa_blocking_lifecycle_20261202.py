"""串联墙门Add/Delete/Modify的原覆盖与旧新脏键路径；集合边界显式fixture。"""
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import entity, info_bytes, put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted, list_fixture
from static.mall import inspect_villa_blocking_coverage_20261202 as coverage
from static.mall import inspect_villa_native_math_paths_20261202 as mathematics
from static.mall import inspect_villa_blocking_set_20261202 as blocking_set

FUNCTIONS = [function_evidence(address) for address in (0x2E236E0, 0x2E2C630, 0x2E23970,
    0x2E23C00, 0x2E24390, 0x2E24520, 0x2E249D0, 0x2E252F0, 0xA71A80, 0xA7C2A0)]
ROWS = [instruction for evidence in FUNCTIONS for row in evidence['instructions']
        for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
if native.string(0x56B63E8) != 'Logic.GamePlay.Villa.MergeConfig.GetBlockingTid':
    raise ValueError('脏键展开不再调用原GetBlockingTid')


def dirty_fixture(cpu, manager, allocator, allocations, frees, types, events):
    def blocking_types():
        tid = cpu.get('r8d')
        events.append(dict(template=tid, types=list(types)))
        list_fixture(cpu, cpu.get('rdx'), types)
    def allocate():
        size = cpu.get('rdx')
        if size % 24 or cpu.get('r8d') != 8:
            raise ValueError('原脏键向量分配参数错误')
        address = OUTPUT+0x80000+len(allocations)*0x10000
        allocations.append(dict(address=address, bytes=size, capacity=size//24))
        cpu.put('rax', address)
    def signed_multiply(row):
        a, b = cpu.get('rax'), cpu.value(row.operands[0], row)
        if a & 2**63:
            a -= 2**64
        if b & 2**63:
            b -= 2**64
        cpu.put('rax', a*b)
        cpu.put('rdx', (a*b) >> 64)
    modeled = {0x2E2370F: lambda: cpu.put('rax', manager), 0x2E2371C: blocking_types,
        0x2E23817: lambda: cpu.put('rcx', allocator), 0x2E23827: allocate,
        0x2E2388A: lambda: cpu.put('rcx', allocator),
        0x2E23897: lambda: frees.append(cpu.get('rdx')), 0x2E2393F: lambda: None}
    for row in ROWS:
        if row.mnemonic == 'movabs':
            modeled[row.address] = lambda row=row: cpu.store(row.operands[0], row, row.operands[1].imm)
        elif row.mnemonic == 'imul' and len(row.operands) == 1:
            modeled[row.address] = lambda row=row: signed_multiply(row)
    return modeled


def dirty_probe(keys, types, existing=(), initial_capacity=0):
    cpu = CPU(b'')
    manager, allocator, vector, data, seeded = (OUTPUT+at for at in (0x10000, 0x20000, 0x30000, 0x40000, 0x50000))
    cpu.write(allocator, allocator+0x100, 8)
    put_bytes(cpu, data, b''.join(struct.pack('<Q4i', *key) for key in keys))
    put_bytes(cpu, vector, struct.pack('<3Q', data, data+24*len(keys), data+24*len(keys)))
    if existing or initial_capacity:
        if initial_capacity < len(existing):
            raise ValueError('初始fixture容量不足')
        put_bytes(cpu, seeded, b''.join(struct.pack('<Q4i', *key) for key in existing))
        put_bytes(cpu, manager+0x80, struct.pack('<3Q', seeded, seeded+24*len(existing), seeded+24*initial_capacity))
    allocations, frees, events = [], [], []
    modeled = dirty_fixture(cpu, manager, allocator, allocations, frees, types, events)
    cpu.reg.update(rcx=manager, rdx=815, r8=vector)
    sites = interpreted(cpu, 0x2E236E0, modeled)
    begin, end, capacity = struct.unpack('<3Q', cpu.bytes(manager+0x80, 24))
    actual = list(struct.iter_unpack('<Q4i', cpu.bytes(begin, end-begin)))
    expected = [*existing, *((key[0], tid, *key[2:]) for tid in sorted(types) for key in keys)]
    if actual != expected or events != [dict(template=815, types=list(types))]:
        raise ValueError(('原阻挡脏键展开错误', actual, expected, events))
    return dict(input_keys=keys, blocking_types_fixture=types, existing_keys=existing, initial_capacity=initial_capacity,
        output_keys=actual, capacity=(capacity-begin)//24, allocations=allocations, frees=frees,
        modeled_sites=sites, interpreted_instructions=cpu.steps)


def lifecycle(kind, *, old_root=0x7300000000000001, new_root=0xF300000000000004,
              old_flags=3, new_flags=3, old_cached=True, new_cached=True,
              old_angle=0, new_angle=90, entity_found=True):
    identity = (0., 0., 0., 1.)
    prepare_coverage, context = coverage.coverage_fixture(identity, identity, new_angle, root=new_root)
    manager, info, frame, allocator = (context[name] for name in ('manager', 'info', 'frame', 'allocator'))
    action, old_info, old_frame, dirty_data, extra, scene, unit = (OUTPUT+at for at in
        (0x160000, 0x170000, 0x180000, 0x190000, 0x1A0000, 0x1B0000, 0x1C0000))
    roots = {old_root: old_cached, new_root: new_cached} if old_root != new_root else {old_root: old_cached and new_cached}
    raw_old = info_bytes(entity(0x7E00000000000001, template=815, parent=old_root,
        position=(1500., 2500., 3000.), rotation=(0., 0., 0., 1.)))
    from math import sin, cos, pi
    struct.pack_into('<4f', raw_old, 0x3C, 0., 0., sin(old_angle*pi/360), cos(old_angle*pi/360))
    raw_old[0x60:0x62] = bytes((old_flags & 1, (old_flags >> 1) & 1))
    actions, resources, queried_roots = [], [], []
    def prepare(cpu):
        modeled = prepare_coverage(cpu)
        raw_new = bytearray(cpu.bytes(info, 0x6C))
        raw_new[0x60:0x62] = bytes((new_flags & 1, (new_flags >> 1) & 1))
        cpu.write(action, 0x7E00000000000001, 8)
        put_bytes(cpu, action+8, raw_new)
        put_bytes(cpu, old_info, raw_old)
        put_bytes(cpu, unit, struct.pack('<4f', *identity))
        put_bytes(cpu, old_frame, struct.pack('<i3f4f', 5, 1000., 2000., 3000., *identity))
        frame_bytes = {old_root: cpu.bytes(old_frame, 32), new_root: cpu.bytes(frame, 32)}
        sentinel = manager+8
        nodes = {rid: OUTPUT+0x150000+index*0x100 for index, rid in enumerate(sorted(rid for rid, cached in roots.items() if cached))}
        def tree(rids, parent):
            if not rids:
                return 0
            pivot = len(rids)//2
            rid = rids[pivot]
            node = nodes[rid]
            cpu.write(node, tree(rids[pivot+1:], node), 8)
            cpu.write(node+8, tree(rids[:pivot], node), 8)
            cpu.write(node+0x10, parent, 8)
            cpu.write(node+0x20, rid, 8)
            put_bytes(cpu, node+0x28, frame_bytes[rid])
            return node
        ordered = sorted(nodes)
        cpu.write(sentinel+0x10, tree(ordered, sentinel), 8)
        cpu.write(sentinel, nodes[ordered[-1]] if ordered else sentinel, 8)
        cpu.write(sentinel+8, nodes[ordered[0]] if ordered else sentinel, 8)
        put_bytes(cpu, manager+0x80, struct.pack('<3Q', dirty_data, dirty_data, dirty_data+24*100))
        set_modeled, _, _ = blocking_set.allocator_fixture(cpu, extra, allocator)
        modeled.update(set_modeled)
        def root_query():
            address = cpu.get('rdx')
            rid = cpu.read(address+0x20, 8)
            queried_roots.append(rid)
            cpu.put('rax', rid)
        def get_blocking():
            if cpu.get('edx') != 815:
                raise ValueError('动作不是原815阻挡家具')
            resources.append('IsBlockingObject')
            cpu.put('eax', 1)
        def copy_old():
            if cpu.get('rdx') != cpu.read(action, 8):
                raise ValueError('Modify未用动作RID获取旧BasicInfo')
            put_bytes(cpu, cpu.get('r8'), raw_old)
            cpu.put('eax', int(entity_found))
        def save_action():
            if cpu.get('rcx') != manager+0x98 or cpu.get('r9') != action:
                raise ValueError('动作登记不是当前builder及原动作指针')
            actions.append(cpu.get('r9'))
        modeled.update(dirty_fixture(cpu, manager, allocator, context['allocations'], context['frees'], (801,), resources))
        modeled[0x2E2345D] = root_query
        for address in (0x2E239C3, 0x2E23C4F, 0x2E24585, 0x2E24A1B, 0x2E22835):
            modeled[address] = lambda: cpu.put('rax', manager)
        for address in (0x2E239CF, 0x2E23C5B, 0x2E24591, 0x2E24A26, 0x2E22840):
            modeled[address] = root_query
        for address in (0x2E239EC, 0x2E23C3E, 0x2E245AE, 0x2E24A43, 0x2E228F4, 0x2E2441A):
            modeled[address] = lambda: cpu.put('rax', scene)
        for address in (0x2E239F4, 0x2E23C46, 0x2E245B6, 0x2E24A4B):
            modeled[address] = get_blocking
        modeled[0x2E228FC] = lambda: cpu.put('eax', 815)
        for address in (0x2E23CA6, 0x2E245F2):
            modeled[address] = save_action
        for load, free in ((0x2E23A3C, 0x2E23A49), (0x2E23CB6, 0x2E23CC3),
                           (0x2E24615, 0x2E24625), (0x2E24A80, 0x2E24A8D)):
            modeled[load] = lambda: cpu.put('rcx', allocator)
            modeled[free] = lambda: context['frees'].append(cpu.get('rdx'))
        modeled[0x2E243D4] = lambda: put_bytes(cpu, cpu.get('rcx'), bytes(16))
        for address in (0x2E243F1, 0x2E24400):
            modeled[address] = lambda: cpu.put('rax', unit)
        modeled[0x2E24445] = copy_old
        cpu.reg.update(rcx=manager, rdx=action, r8=extra, r9=extra)
        return modeled
    previous = mathematics.ROWS
    mathematics.ROWS = [*previous, *coverage.ROWS, *ROWS]
    try:
        cpu, calls, sites = mathematics.run({'add': 0x2E23970, 'delete': 0x2E23C00, 'modify': 0x2E24390}[kind],
            historical=False, prepare=prepare)
    finally:
        mathematics.ROWS = previous
    begin, end, _ = struct.unpack('<3Q', cpu.bytes(manager+0x80, 24))
    dirty = list(struct.iter_unpack('<Q4i', cpu.bytes(begin, end-begin)))
    pool = blocking_set.tree_rows(cpu, extra)
    expected_new_branch = new_flags == 3 and roots[new_root] and new_angle in (0, 90, 180)
    expected_new = expected_new_branch and new_angle != 180
    expected_old = old_flags == 3 and roots[old_root] and old_angle in (0, 90)
    if kind == 'modify' and not entity_found:
        expected_new = expected_old = False
        expected_new_branch = False
    new_keys = [(new_root, 815, 2, 2, y) for y in range(-24, 19, 2)] if new_angle == 90 else [
        (new_root, 815, 2, x, -3) for x in range(-19, 24, 2)]
    old_plane = 2 if old_root == new_root else 5
    old_keys = [(old_root, 815, old_plane, x, 10) for x in range(-11, 32, 2)] if old_angle == 0 else [
        (old_root, 815, old_plane, 10, y) for y in range(-11, 32, 2)]
    if kind == 'delete':
        expected_dirty = new_keys if expected_new else []
        expected_pool, expected_actions = [], [action] if new_flags == 3 and roots[new_root] else []
        expected_return = new_flags == 3 and roots[new_root]
    elif kind == 'add':
        expected_dirty = new_keys if expected_new else []
        expected_pool, expected_actions = expected_dirty, []
        expected_return = new_flags == 3
    else:
        expected_dirty = [*(new_keys if expected_new else []), *(old_keys if expected_old else [])]
        expected_pool, expected_actions = new_keys if expected_new else [], [action] if expected_new_branch else []
        expected_return = entity_found
    expected_dirty = [(key[0], 801, *key[2:]) for key in expected_dirty]
    if dirty != expected_dirty or pool != expected_pool or actions != expected_actions or bool(cpu.get('al')) != expected_return:
        raise ValueError(('原墙门动作生命周期不符', kind, old_root, new_root, old_flags, new_flags,
            old_cached, new_cached, old_angle, new_angle, dirty, expected_dirty, pool, expected_pool, actions, expected_actions))
    actual_calls = {row[1] for row in cpu.calls}
    if expected_dirty and not {'0x2e231e0', '0x2e236e0', '0x2e33c30', '0x2e252f0'} <= actual_calls:
        raise ValueError('覆盖/脏键/原投影/真实帧树未完整执行')
    if expected_pool and not {'0x2e4dc70', '0x2e53eb0', '0x733fc0'} <= actual_calls:
        raise ValueError('阻挡有序集合的原查找/插入/平衡未执行')
    if kind in ('add', 'delete') and '0x2e22820' in actual_calls:
        raise ValueError('Add/Delete出现此前未观察到的角度门槛')
    if sorted(context['frees']) != sorted(row['address'] for row in context['allocations']):
        raise ValueError('动作调用方未恰好释放每个临时覆盖向量分配')
    return dict(kind=kind, old_root=old_root, new_root=new_root, old_flags=old_flags, new_flags=new_flags,
        old_cached=old_cached, new_cached=new_cached, old_degrees=old_angle, new_degrees=new_angle,
        entity_found_fixture=entity_found, returned=expected_return, dirty_keys=dirty, blocker_pool_added=pool,
        action_pointer_records=actions, resource_queries=resources, root_queries=queried_roots,
        modeled_sites=sites, interpreted_instructions=cpu.steps, imported_calls=calls)


if __name__ == '__main__':
    source = coverage.resources()
    keys = [(0x7300000000000001, 815, 2, -21+2*index, 0) for index in range(22)]
    dirty_cases = [dirty_probe(values, types, existing, capacity)
        for values in ([], keys[:1], keys, [keys[0], keys[0]])
        for types in ((), (801,), (849, 801, 833))
        for existing, capacity in (((), 0), ((keys[0],), 100))]
    cases = [lifecycle(kind, new_flags=mask, new_cached=cached, new_angle=angle)
        for kind in ('add', 'delete') for mask in range(4) for cached in (False, True) for angle in (0, 90, 180)]
    cases += [lifecycle('modify', old_flags=old, new_flags=new, old_cached=oc, new_cached=nc)
        for old in range(4) for new in range(4) for oc in (False, True) for nc in (False, True)]
    cases += [lifecycle('modify', old_root=root, old_angle=old, new_angle=new, entity_found=found)
        for root in (0x7300000000000001, 0xF300000000000004) for old, new in ((0, 0), (90, 90), (45, 0), (0, 45), (180, 0), (0, 180))
        for found in (False, True)]
    output = Path(__file__).with_name('villa_blocking_lifecycle_contract_20261202.json')
    predecessor = Path(coverage.__file__).with_name('villa_blocking_coverage_contract_20261202.json')
    report = dict(schema='villa-blocking-lifecycle-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), resource=source,
        coverage_producer=dict(path=coverage.__file__, sha256=sha256(Path(coverage.__file__).read_bytes()).hexdigest()),
        coverage_report=dict(path=str(predecessor), sha256=sha256(predecessor.read_bytes()).hexdigest()),
        static_initializer_report=dict(path=str(Path(__file__).with_name('villa_blocking_global_contract_20261202.json')),
            sha256=sha256(Path(__file__).with_name('villa_blocking_global_contract_20261202.json').read_bytes()).hexdigest()),
        blocking_set_report=dict(path=str(Path(__file__).with_name('villa_blocking_set_contract_20261202.json')),
            sha256=sha256(Path(__file__).with_name('villa_blocking_set_contract_20261202.json').read_bytes()).hexdigest()),
        functions=FUNCTIONS, dirty_cases=dirty_cases, lifecycle_cases=cases,
        observations=['原GetBlockingTid将815覆盖中的逻辑类型替换成801，root/plane/XY不变；多类型按树顺序展开。',
            '2e236e0追加全部脏键且保留重复项，不在此处去重；已有脏键保持不变。',
            'Add向有序集合插入新位置阻挡覆盖并刷新相同位置801；Delete不插入阻挡覆盖，但登记动作并刷新其覆盖的801。',
            'Modify先处理新BasicInfo，再处理按RID取得的旧BasicInfo；两个根各自查帧并保留，不被合成同一根。',
            'Modify新旧两个分支独立受标志/资格/帧门槛约束；外层取得旧实体后即返回true，不代表两个分支均更新。'],
        limitations=['全局四元数采用另有617ff0静态初始化证据的identity fixture；未取得当前DX12同版本真实运行值。',
            'DX12数学沿用跨版本53槽绑定假设，真实当前CRT执行；当前DX12直接IAT仍未观察。',
            '资源与实体查询/归一化根为fixture；帧树查找、角度资格、覆盖和脏键展开执行原指令。',
            '阻挡集合已执行原查重/前驱/插入/红黑平衡并核对树不变量，仅内存分配为fixture；动作登记集合仍仅核对调用参数，场景重建和最终输出尚未串联。',
            '跨根隔离不等于共建土地间已可自动融合；尚未证明完整批次和用户画面。'],
        current_dx12_direct_iat_resolution=False, production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('墙门生命周期报告读回不符')
    print(json.dumps(dict(report=str(output), dirty_cases=len(dirty_cases), lifecycle_cases=len(cases),
        max_steps=max(row['interpreted_instructions'] for row in dirty_cases+cases)), ensure_ascii=False))
