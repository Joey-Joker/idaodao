"""原Add准备路径：线程与资源边界显式建模，执行实际类型集合控制流。"""
from hashlib import sha256
from math import cos, pi, sin
import json
from pathlib import Path
import struct

from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import entity, info_bytes, put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence
from static.mall.inspect_villa_intersection_output_20261202 import interpreted, list_fixture, original_tables
from static.mall import inspect_villa_native_math_paths_20261202 as mathematics
from static.mall import inspect_villa_world_merge_rotation_20261202 as world
from static.mall.inspect_villa_blocking_set_20261202 import tree_rows
from static.mall.inspect_villa_merge_pool_20261202 import intersection_reference


HERE = Path(__file__).resolve().parent
REPORT = HERE / 'villa_add_prepare_contract_20261203.json'
ROOT = 0x7300000000000001
RID = 0x7E00000000000001
FUNCTIONS = [function_evidence(address) for address in (0x2E22560, 0x2E23970, 0x2E25610,
    0x2E252F0, 0xA71A80, 0xA7C2A0, 0x2E4D1B0, 0x2E230B0, 0x2E23120, 0x14AF070,
    0x2106DC0, 0x2E256F0, 0x2E25B00, 0x2E25A00, 0x2E20410, 0x2E25F00, 0x2E22990)]
ROWS = [instruction for evidence in FUNCTIONS for row in evidence['instructions']
        for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
LUA_SOURCE, VARIANTS, SHAPES, BLOCKED = original_tables()


class LoopComplete(Exception):
    pass


def probe(mask=3, *, dispatch=False, count=1, phase='prepare', existing=0, root=ROOT, existing_rids=None):
    cpu = CPU(b'')
    manager, frame_node, action, cache_node, roots, tls, thread = (OUTPUT+offset for offset in
        (0x100000, 0x110000, 0x120000, 0x130000, 0x140000, 0x150000, 0x151000))
    existing_rids = tuple(RID+0x100+i for i in range(existing)) if existing_rids is None else tuple(existing_rids)
    if len(existing_rids) != existing:
        raise ValueError('existing fixture identity count mismatch')
    raw = info_bytes(entity(RID, template=801, parent=root, position=(1100., 1850., 3200.)))
    raw[0x60:0x62] = bytes((mask & 1, (mask >> 1) & 1))
    for index in range(count):
        item = bytearray(raw)
        struct.pack_into('<Q', item, 0, RID+index)
        struct.pack_into('<f', item, 0x2C, 1100.+100.*index)
        cpu.write(action+index*0xA8, RID+index, 8)
        put_bytes(cpu, action+index*0xA8+8, item)
    for offset in (8, 0x30, 0x58):
        header = manager+offset
        for delta, value, size in ((0, header, 8), (8, header, 8), (0x10, 0, 8), (0x18, 0, 1), (0x20, 0, 4)):
            cpu.write(header+delta, value, size)
    cpu.write(manager+0x18, frame_node, 8)
    cpu.write(frame_node+0x20, root, 8)
    put_bytes(cpu, frame_node+0x28, struct.pack('<i3f4f', 2, 1000., 2000., 3000., 0., 0., 0., 1.))
    cpu.write(cache_node+0x28, root, 8)
    cpu.write(manager, 0x56B8AA0, 8)
    controller, vector = OUTPUT+0x170000, OUTPUT+0x180000
    for offset in (0x30, 0x58):
        header = controller+offset
        for delta, value, size in ((0, header, 8), (8, header, 8), (0x10, 0, 8), (0x18, 0, 1), (0x20, 0, 4)):
            cpu.write(header+delta, value, size)
    cpu.write(vector, action, 8)
    cpu.write(vector+8, action+0xA8*count, 8)
    dirty_buffer = OUTPUT+0x1C0000
    for offset, value in ((0x80, dirty_buffer), (0x88, dirty_buffer), (0x90, dirty_buffer+24*16)):
        cpu.write(manager+offset, value, 8)
    cpu.write(tls, thread, 8)
    cpu.write(thread+0x3C, 1, 4)
    original_bytes = cpu.bytes
    def read_bytes(address, size):
        if address in (0x78D33D0, 0x6EE2400) and size == 4:
            return struct.pack('<i', 0)
        return original_bytes(address, size)
    cpu.bytes = read_bytes
    allocations, frees, queries = [], [], []
    allocator, allocator_vtable = OUTPUT+0x190000, OUTPUT+0x191000
    cpu.write(allocator, allocator_vtable, 8)
    def zero_constructor():
        address, count, byte = cpu.get('rdi'), cpu.get('rcx'), cpu.get('al')
        put_bytes(cpu, address, bytes([byte])*count)
        cpu.put('rdi', address+count)
        cpu.put('rcx', 0)
    def allocate():
        size, alignment = cpu.get('edx'), cpu.get('r8d')
        if (size, alignment) not in ((0x28, 4), (0x50, 8), (0xE0, 8), (0x38, 8)):
            raise ValueError(('unexpected set node allocation', cpu.get('edx'), cpu.get('r8d')))
        address = OUTPUT+0x160000+len(allocations)*0x100
        allocations.append(dict(address=address, size=size, alignment=alignment))
        put_bytes(cpu, address, bytes.fromhex('a5')*size)
        cpu.put('rax', address)
    def find_root():
        requested = cpu.read(cpu.get('r8'), 8)
        if requested not in range(RID, RID+count) and requested not in existing_rids:
            raise ValueError('root cache did not receive action RID')
        destination = cpu.get('rdx')
        cpu.write(destination, cache_node, 8)
        cpu.put('rax', destination)
    def logical():
        if cpu.get('edx') != 801:
            raise ValueError('unexpected logical template')
        queries.append(dict(kind='GetLogicalTid', template=801, result=801))
        cpu.put('eax', 801)
    def real():
        if cpu.get('edx') != 801 or cpu.get('r8d') not in (1, 2):
            raise ValueError('unexpected real template query')
        direction = cpu.get('r8d')
        value = (801, 808)[direction-1]
        queries.append(dict(kind='GetRealTid', template=801, direction=direction, result=value))
        cpu.put('eax', value)
    def related(kind, values):
        if cpu.get('r8d') != 801:
            raise ValueError('unexpected related-template query')
        list_fixture(cpu, cpu.get('rdx'), values)
        cpu.put('rax', cpu.get('rdx'))
        queries.append(dict(kind=kind, template=801, result=list(values)))
    def finish_loop():
        raise LoopComplete()
    scene_queries = []
    def enumerate_scene():
        if cpu.get('rdx') != root or cpu.get('r9d') != 2:
            raise ValueError('unexpected scene enumeration')
        destination = cpu.get('rcx')
        start = OUTPUT+0x1A0000
        records = []
        for index in range(existing):
            row = info_bytes(entity(existing_rids[index], template=801, parent=root,
                position=(1100.+100.*(count+index), 1850., 3200.)))
            row[0x60:0x62] = bytes((1, 1))
            records.append(bytes(row)+bytes(4))
        content = b''.join(records)
        put_bytes(cpu, start, content)
        put_bytes(cpu, destination, struct.pack('<3Q', start, start+len(content), start+len(content)))
        cpu.put('rax', destination)
        scene_queries.append(dict(root=root, kind=2, count=existing))
    def signed_multiply():
        a, b = cpu.get('rax'), cpu.get('rcx')
        a = a-2**64 if a & 2**63 else a
        b = b-2**64 if b & 2**63 else b
        result = (a*b) & (2**128-1)
        cpu.put('rax', result & (2**64-1))
        cpu.put('rdx', result >> 64)
    lua_calls = []
    def merged_type():
        tid, mask = cpu.get('edx'), cpu.get('r8d')
        lua_calls.append(dict(template=tid, mask=mask))
        if tid in VARIANTS and mask in SHAPES:
            group, degrees = SHAPES[mask]
            cpu.write(cpu.get('r9'), VARIANTS[tid][group], 4)
            cpu.write(cpu.read(cpu.get('rsp')+0x20, 8), degrees, 4)
            cpu.put('eax', 1)
        else:
            cpu.put('eax', 0)
    def output_capacity():
        put_bytes(cpu, cpu.get('rbp')-0x51, struct.pack('<3Q', OUTPUT+0x1D0000, OUTPUT+0x1D0000, OUTPUT+0x1D0000+16*0xA8))
    modeled = {
        0x2E21C04: lambda: cpu.put('rax', tls),
        0x2E21C1B: lambda: cpu.put('rax', roots),
        0x2E21D48: find_root,
        0x2E225C7: lambda: cpu.put('rax', roots),
        0x2E225EC: logical,
        0x2E22617: real,
        0x2E2271A: lambda: cpu.put('rax', roots),
        0x2E22726: lambda: related('GetBlockedTid', (815,)),
        0x2E2272C: lambda: cpu.put('rax', roots),
        0x2E22738: lambda: related('GetBlockingTid', ()),
        0x846433: allocate,
        0x83BCB5: lambda: frees.append(cpu.get('rdx')),
        0x7E67FA: zero_constructor,
        0x833967: zero_constructor,
        0x2E5069C: lambda: cpu.put('rcx', allocator),
        0x2E506AF: allocate,
        0x2E26476: lambda: cpu.put('rax', roots),
        0x2E2647D: lambda: cpu.put('eax', 1),
        0x2E239EC: lambda: cpu.put('rax', roots),
        0x2E239F4: lambda: cpu.put('eax', 0),
        0x2E2565B: lambda: cpu.put('rax', roots),
        0x2E25663: logical,
        0x2E23AE1: lambda: cpu.put('rax', roots),
        0x2E23AF0: lambda: cpu.put('eax', 2),
        0x2E23B5D: lambda: cpu.put('rax', roots),
        0x2E23B80: lambda: None,
        0x2E53CC5: lambda: cpu.put('rcx', allocator),
        0x2E53CDA: allocate,
        0x2E22A0A: enumerate_scene,
        0x2E26531: lambda: cpu.put('rax', 0x2AAAAAAAAAAAAAAB),
        0x2E2653B: signed_multiply,
        0x2E2654F: lambda: cpu.put('rax', roots),
        0x2E26568: lambda: None,
        0x2E26580: lambda: cpu.put('rax', tls),
        0x2E265C0: lambda: None,
        0x2E265F4: lambda: cpu.put('rax', roots),
        0x2E26603: lambda: cpu.put('eax', 2),
        0x2E26620: lambda: cpu.put('rax', roots),
        0x2E26627: lambda: cpu.put('eax', 1),
        0x2E2673B: lambda: cpu.put('rax', roots),
        0x2E26743: lambda: cpu.put('eax', 1),
        0x2E25F26: lambda: cpu.put('rax', roots),
        0x2E25F3C: lambda: list_fixture(cpu, cpu.get('rdx'), BLOCKED.get(cpu.get('r8d'), ())),
        0x2E260E1: lambda: None,
        0x2E2048B: merged_type,
        0x2E26678: output_capacity,
        0x2E22AC4: lambda: cpu.put('rax', roots),
        0x2E22ACD: lambda: cpu.put('eax', 0),
        0x2E22B50: lambda: cpu.put('rax', roots),
        0x2E22B59: logical,
        0x2E22CB1: lambda: cpu.put('rax', roots),
        0x2E22CC1: lambda: cpu.put('eax', 2),
        0x2E22A8C: lambda: cpu.put('rcx', allocator),
        0x2E22A9C: lambda: frees.append(cpu.get('rdx')),
        0x2E22E97: lambda: cpu.put('rax', tls),
        0x2E22ED4: lambda: None,
        0x2E22F5C: lambda: cpu.put('rcx', allocator),
        0x2E22F6C: lambda: frees.append(cpu.get('rdx')),
    }
    modeled[{'prepare': 0x2E2650A, 'scene': 0x2E26523, 'output': 0x2E26826}[phase]] = finish_loop
    original_rows = world.ROWS
    world.ROWS = [*mathematics.ROWS, *ROWS]
    try:
        arithmetic, _ = world.fixture(cpu, (1., 0., 1., 1.))
    finally:
        world.ROWS = original_rows
    def truncate(row):
        value = cpu.value(row.operands[1], row) & 0xFFFFFFFF
        cpu.store(row.operands[0], row, int(struct.unpack('<f', value.to_bytes(4, 'little'))[0]))
    def minimum(row):
        values = [struct.unpack('<f', (cpu.value(op, row) & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
                  for op in row.operands]
        upper = cpu.value(row.operands[0], row) & ~0xFFFFFFFF
        cpu.store(row.operands[0], row, upper | int.from_bytes(struct.pack('<f', min(values)), 'little'))
    for row in [*mathematics.ROWS, *ROWS]:
        if row.mnemonic == 'cvttss2si':
            arithmetic[row.address] = lambda row=row: truncate(row)
        elif row.mnemonic == 'minss':
            arithmetic[row.address] = lambda row=row: minimum(row)
    math_calls = []
    def math_call(name, site):
        value = struct.unpack('<f', (cpu.get('xmm0') & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        returned = mathematics.APIS[name](value)
        cpu.put('xmm0', int.from_bytes(struct.pack('<f', returned), 'little'))
        math_calls.append(dict(name=name, site=hex(site), input=value, result=returned))
    for binding in mathematics.BINDING['import_correspondence']:
        site = int(binding['current_call_site'], 16)
        name, = binding['inferred_export_names']
        arithmetic[site] = lambda name=name, site=site: math_call(name, site)
    arithmetic.update(modeled)
    modeled = arithmetic
    cpu.reg.update(rcx=manager, rdx=action, r8=controller+0x30)
    if dispatch:
        frame = cpu.get('rsp')+0xB9
        cpu.reg.update(r13=vector, r14=manager, r12=controller, rbp=frame)
        cpu.write(frame+0x67, controller, 8)
        cpu.write(frame+0x6F, vector, 8)
        cpu.write(controller, 0x56B8B70, 8)
        cpu.write(controller+0x10, 0x56B8C38, 8)
        cpu.write(controller+0x18, controller, 8)
    used_sites = set()
    def recorded(site, callback):
        def invoke():
            used_sites.add(hex(site))
            callback()
        return invoke
    modeled = {site: recorded(site, callback) for site, callback in modeled.items()}
    loop_finished = False
    try:
        interpreted(cpu, 0x2E26457 if dispatch else 0x2E22550, modeled)
    except LoopComplete:
        loop_finished = True
    except Exception:
        print(json.dumps(dict(last_instructions=cpu.tail[-12:], calls=cpu.calls[-12:],
                              allocations=allocations, queries=queries), ensure_ascii=False))
        raise
    root_nodes = [row['address'] for row in allocations if row['size'] == 0x50]
    prepared_types = []
    if root_nodes:
        if len(root_nodes) != 1 or cpu.read(root_nodes[0]+0x20, 8) != root:
            raise ValueError('unexpected prepared root map')
        def walk(node):
            if node:
                walk(cpu.read(node+8, 8))
                prepared_types.append(cpu.read(node+0x20, 4))
                walk(cpu.read(node, 8))
        walk(cpu.read(root_nodes[0]+0x38, 8))
    if prepared_types != ([801, 808, 815] if mask == 3 else []):
        raise ValueError(('unexpected prepared template set', prepared_types))
    generated = []
    if dispatch and phase == 'output':
        begin, end = (cpu.read(frame-0x51+offset, 8) for offset in (0, 8))
        for address in range(begin, end, 0xA8):
            generated.append(dict(rid=cpu.read(address, 8), template=cpu.read(address+0x54, 4),
                quaternion=struct.unpack('<4f', cpu.bytes(address+0x58, 16)), kind=cpu.read(address+0x78, 4)))
    result = dict(mask=mask, dispatch=dispatch, count=count, existing=existing, phase=phase, root=root, loop_finished=loop_finished, steps=cpu.steps,
                calls=cpu.calls, modeled_sites=sorted(used_sites), prepared_types=prepared_types, scene_queries=scene_queries,
                pool_keys=tree_rows(cpu, controller+0x30),
                dirty_keys=[struct.unpack('<Q4i', cpu.bytes(address, 24))
                            for address in range(dirty_buffer, cpu.read(manager+0x88, 8), 24)],
                input_merges=[dict(rid=cpu.read(action+i*0xA8, 8), template=cpu.read(action+i*0xA8+0x54, 4),
                    quaternion=struct.unpack('<4f', cpu.bytes(action+i*0xA8+0x58, 16)),
                    changed=bool(cpu.read(action+i*0xA8+0xA0, 1))) for i in range(count)],
                generated_actions=generated, lua_calls=lua_calls, allocations=allocations, frees=frees, queries=queries, math_calls=math_calls)
    active = mask == 3 and dispatch
    wanted_keys = [(root, 801, 2, 2+2*i, -3) for i in range(count+(existing if phase != 'prepare' else 0))] if active else []
    if result['pool_keys'] != wanted_keys or result['dirty_keys'] != (wanted_keys[:count] if active else []):
        raise ValueError(('pool/dirty output differs from contiguous fixture', result['pool_keys'], result['dirty_keys']))
    if dispatch != loop_finished:
        raise ValueError('dispatcher did not reach declared boundary')
    if mask != 3 and (queries or scene_queries or allocations or math_calls):
        raise ValueError('rejected action flags caused native preparation effects')
    expected_generated, expected_lua = [], []
    total = count+existing
    for index, row in enumerate(result['input_merges']):
        wanted = 0
        if active and phase == 'output':
            neighbors = {(j-index, 0): 0 for j in range(total) if j != index}
            neighbors_mask = intersection_reference(0, neighbors)
            if neighbors_mask:
                expected_lua.append(dict(template=801, mask=neighbors_mask))
            if neighbors_mask in SHAPES:
                group, degrees = SHAPES[neighbors_mask]
                wanted = VARIANTS[801][group]
                angle = degrees*pi/360
                if any(abs(a-b) > .000003 for a, b in zip(row['quaternion'], (0., 0., sin(angle), cos(angle)))):
                    raise ValueError('new action relative quaternion mismatch')
        if row['template'] != wanted:
            raise ValueError(('new action merged template mismatch', index, row['template'], wanted))
        if row['changed'] != bool(wanted):
            raise ValueError(('new action change flag mismatch', index, row['changed'], wanted))
    if active and phase == 'output' and existing:
        index = count
        neighbors = {(j-index, 0): 0 for j in range(total) if j != index}
        neighbors_mask = intersection_reference(0, neighbors)
        if neighbors_mask:
            expected_lua.append(dict(template=801, mask=neighbors_mask))
        if neighbors_mask in SHAPES:
            group, degrees = SHAPES[neighbors_mask]
            expected_generated.append((existing_rids[0], VARIANTS[801][group], degrees))
    if len(generated) != len(expected_generated):
        raise ValueError(('existing action count mismatch', generated, expected_generated))
    for actual, (rid, tid, degrees) in zip(generated, expected_generated):
        angle = degrees*pi/360
        if (actual['rid'], actual['template'], actual['kind']) != (rid, tid, 4) or any(
                abs(a-b) > .000003 for a, b in zip(actual['quaternion'], (0., 0., sin(angle), cos(angle)))):
            raise ValueError(('existing action output mismatch', actual, rid, tid, degrees))
    if lua_calls != expected_lua:
        raise ValueError(('native Lua mask queries differ', lua_calls, expected_lua))
    return result


if __name__ == '__main__':
    cases = [probe(mask) for mask in range(4)]
    cases += [probe(mask, dispatch=True, phase='output') for mask in range(4)]
    cases += [probe(dispatch=True, count=count, existing=existing, phase='output')
              for count in (1, 2, 3) for existing in (0, 1, 2)]
    sources = [Path(__file__), Path(native.__file__),
        HERE/'villa_builder_add_gate_contract_20261202.json', HERE/'villa_water_grid_contract_20261128.json',
        HERE/'villa_math_binding_contract_20261202.json', Path(mathematics.__file__), Path(world.__file__),
        HERE/'emulate_empty_actor.py', HERE/'inspect_villa_intersection_output_20261202.py',
        HERE/'inspect_villa_blocking_set_20261202.py', HERE/'inspect_villa_merge_pool_20261202.py',
        HERE/'inspect_villa_attachment_frame_20261202.py', HERE/'inspect_villa_entity_create_transform_20261130.py']
    report = dict(schema='villa-add-prepare-contract-v1', as_of='2026-12-03', goal_status='active',
        target=dict(path=str(native.EXE_PATH), sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        historical_map=dict(path=str(native.DUMP_PATH), sha256=sha256(native.DUMP).hexdigest()),
        sources=[dict(path=str(path.resolve()), sha256=sha256(path.read_bytes()).hexdigest()) for path in sources],
        native_functions=FUNCTIONS, dispatcher=function_evidence(0x2E26110), lua_source=LUA_SOURCE,
        case_count=len(cases), cases=cases,
        observations=[
            '原Add虚表+0x20、+0x10、+8及+0x18在同一解释状态下连续执行；801准备集合实际为801/808/815。',
            '原红黑树插入/集合并集/去重/遍历和临时集合析构均执行，原普通池从空树分配节点，不限于预置节点命中。',
            '原脏键24字节vector在已有容量内真实追加，随后原八邻域传播、墙体掩码及融合调用继续执行。',
            '新增实体融合直接改写原0xA8动作的+0x54模板/+0x58相对姿态/+0xA0标志；既有场景实体追加kind4动作。',
            '1至3个新801墙与0至2个既有801墙的连续场景，逐项检查原始新动作、追加动作、池键、脏键和Lua掩码。'],
        explicit_boundaries=[
            '从Add thunk或dispatcher 0x2e26457开始，在0x2e26826之前停止；未执行完整dispatcher构造/最终拼接/析构。',
            '线程GS:[0x58]、已初始化epoch=0/线程epoch=1及singleton地址是显式模型，未执行CRT首次初始化。',
            '根缓存命中、预置附着帧和QA场景枚举为fixture；没有实时物理查询。',
            'Lua逻辑/实际模板、阻挡类型及连接件结果按已校验原Lua表建模，没有运行Lua VM。',
            '游戏分配器/释放和日志为fixture；两处rep stosb及SSE/乘法扩展仅在本producer明确站点实现。',
            '脏键/追加动作vector预留容量，未覆盖其扩容；仅普通801墙及同一根、平面2、单位姿态。',
            '数学调用本地CRT，DX12导入对应仍采用既有显式跨版本绑定；历史text与当前PE代码不能混称实时执行。',
            '不证明原鼠标输入、真实网络发送、Flash/GPU显示或全部别业功能已完成。'],
        scope=dict(production_changed=False, game_started=False, official_services_contacted=False, production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf-8'))
    check = json.loads(REPORT.read_bytes())
    if check != json.loads(json.dumps(report)):
        raise ValueError('Add contract readback mismatch')
    print(json.dumps(dict(path=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
        cases=len(cases), max_steps=max(row['steps'] for row in cases)), ensure_ascii=False))
