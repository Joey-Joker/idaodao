"""完整原Add入口、动态容器、动作拼接与析构；外部世界仍显式建模。"""
from hashlib import sha256
from math import cos, pi, sin
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK
from static.mall.inspect_villa_attachment_frame_20261202 import entity, info_bytes, put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence
from static.mall.inspect_villa_intersection_output_20261202 import interpreted, list_fixture, original_tables
from static.mall import inspect_villa_native_math_paths_20261202 as mathematics
from static.mall import inspect_villa_world_merge_rotation_20261202 as world
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_blocking_set_20261202 import tree_rows
from static.mall.inspect_villa_merge_pool_20261202 import intersection_reference


HERE = Path(__file__).resolve().parent
REPORT = HERE / 'villa_add_complete_contract_20261203.json'
ROOT = 0x7300000000000001
RID = 0x7E00000000000001
FUNCTIONS = [function_evidence(address) for address in (0x2E22560, 0x2E23970, 0x2E25610,
    0x2E252F0, 0xA71A80, 0xA7C2A0, 0x2E4D1B0, 0x2E230B0, 0x2E23120, 0x14AF070,
    0x2106DC0, 0x2E256F0, 0x2E25B00, 0x2E25A00, 0x2E20410, 0x2E25F00, 0x2E22990,
    0x2E26110, 0x2E223C0, 0x2E220C0, 0x2E50300, 0x2E541F0, 0x2E50F70,
    0x2E21C80, 0x2E21CE0, 0x2E4CAF0, 0x6E9950, 0x2E4FCD0)]
ROWS = [instruction for evidence in FUNCTIONS for row in evidence['instructions']
        for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
LUA_SOURCE, VARIANTS, SHAPES, BLOCKED = original_tables()


def probe(mask=3, *, count=1, existing=0, root=ROOT, existing_rids=None, spare=0):
    dispatch, phase = True, 'output'
    cpu = CPU(b'')
    manager, action, cache_node, roots, tls, thread = (OUTPUT+offset for offset in
        (0x100000, 0x120000, 0x130000, 0x140000, 0x150000, 0x151000))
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
    cpu.write(cache_node+0x28, root, 8)
    controller, vector = OUTPUT+0x170000, OUTPUT+0x180000
    for offset in (0x30, 0x58):
        header = controller+offset
        for delta, value, size in ((0, header, 8), (8, header, 8), (0x10, 0, 8), (0x18, 0, 1), (0x20, 0, 4)):
            cpu.write(header+delta, value, size)
    cpu.write(vector, action, 8)
    cpu.write(vector+8, action+0xA8*count, 8)
    cpu.write(vector+0x10, action+0xA8*(count+spare), 8)
    for offset, value, size in ((0, roots, 8), (8, roots, 8), (0x10, 0, 8), (0x18, 0, 1), (0x20, 0, 4)):
        cpu.write(roots+offset, value, size)
    cpu.write(tls, thread, 8)
    cpu.write(thread+0x3C, 1, 4)
    original_bytes = cpu.bytes
    def read_bytes(address, size):
        if address == 0x67ED1B0 and size == 8:
            return struct.pack('<Q', allocator)
        if address in (0x78D33D0, 0x6EE2400) and size == 4:
            return struct.pack('<i', 0)
        return original_bytes(address, size)
    cpu.bytes = read_bytes
    allocations, frees, queries, external_frees = [], [], [], []
    allocator, allocator_vtable = OUTPUT+0x190000, OUTPUT+0x191000
    cpu.write(allocator, allocator_vtable, 8)
    allocate_tag, free_tag = OUTPUT+0x192000, OUTPUT+0x192010
    cpu.write(allocator_vtable+8, allocate_tag, 8)
    cpu.write(allocator_vtable+0x18, free_tag, 8)
    heap = OUTPUT+0x20000
    def zero_constructor():
        address, count, byte = cpu.get('rdi'), cpu.get('rcx'), cpu.get('al')
        put_bytes(cpu, address, bytes([byte])*count)
        cpu.put('rdi', address+count)
        cpu.put('rcx', 0)
    def allocate():
        nonlocal heap
        size, alignment = cpu.get('rdx'), cpu.get('r8')
        if not 0 < size <= 0x10000 or alignment not in (4, 8):
            raise ValueError(('unexpected allocator request', size, alignment))
        if not allocations:
            if (size, alignment) != (0x98, 4):
                raise ValueError('first native allocation is not Add builder')
            address = manager
        else:
            address = (heap+alignment-1)//alignment*alignment
            heap = address+size+16
            if heap >= OUTPUT+0x90000:
                raise ValueError('analysis allocator arena exhausted')
        allocations.append(dict(address=address, size=size, alignment=alignment))
        put_bytes(cpu, address, bytes.fromhex('a5')*size)
        cpu.put('rax', address)
    def release(address):
        if not address:
            return
        owned = [row for row in allocations if row['address'] == address]
        if owned:
            if address in frees:
                raise ValueError(('double free', hex(address)))
            frees.append(address)
        elif address == action or address == OUTPUT+0x1A0000 or OUTPUT+0xA1000 <= address < OUTPUT+0xA2000:
            external_frees.append(address)
        else:
            raise ValueError(('free of unregistered boundary buffer', hex(address)))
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
    physics_calls = []
    def physics():
        values = struct.unpack('<6f', cpu.bytes(cpu.get('rdx'), 24))
        physics_calls.append(dict(origin=values[:3], direction=values[3:], flag=cpu.get('r8d')))
        target = cpu.get('r9')
        cpu.write(target, root, 8)
        cpu.write(target+0x10, 2, 4)
        put_bytes(cpu, target+0x14, struct.pack('<3f4f', 1000., 2000., 3000., 0., 0., 0., 1.))
        cpu.put('eax', 1)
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
    def signed_multiply(register='rcx'):
        a, b = cpu.get('rax'), cpu.get(register)
        a = a-2**64 if a & 2**63 else a
        b = b-2**64 if b & 2**63 else b
        product = a*b
        result = product & (2**128-1)
        cpu.put('rax', result & (2**64-1))
        cpu.put('rdx', result >> 64)
        cpu.f.update(c=not -2**63 <= product < 2**63, o=not -2**63 <= product < 2**63)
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
        0x83BCB5: lambda: release(cpu.get('rdx')),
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
        0x2E22AC4: lambda: cpu.put('rax', roots),
        0x2E22ACD: lambda: cpu.put('eax', 0),
        0x2E22B50: lambda: cpu.put('rax', roots),
        0x2E22B59: logical,
        0x2E22CB1: lambda: cpu.put('rax', roots),
        0x2E22CC1: lambda: cpu.put('eax', 2),
        0x2E22A8C: lambda: cpu.put('rcx', allocator),
        0x2E22A9C: lambda: release(cpu.get('rdx')),
        0x2E22E97: lambda: cpu.put('rax', tls),
        0x2E22ED4: lambda: None,
        0x2E22F5C: lambda: cpu.put('rcx', allocator),
        0x2E22F6C: lambda: release(cpu.get('rdx')),
        0x2E221A3: physics,
        0x2E22173: lambda: cpu.put('rax', OUTPUT+0xF0000),
        0x2E22180: lambda: cpu.put('rax', roots),
        0x2E22452: lambda: cpu.put('rax', OUTPUT+0xF0000),
        0x2E54272: lambda: cpu.put('rax', OUTPUT+0xF0000),
        0x2E2620B: lambda: cpu.put('rax', roots),
        0x2E26221: lambda: None,
        0x2E22515: lambda: cpu.put('rax', roots),
        0x2E2252F: lambda: None,
        0x2E21D01: lambda: release(cpu.get('rcx')),
    }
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
    cpu.reg.update(rcx=controller, rdx=vector)
    cpu.write(controller, 0x56B8B70, 8)
    cpu.write(controller+0x10, 0x56B8C38, 8)
    cpu.write(controller+0x18, controller, 8)
    for site in (0x846433, 0x83BCB5, 0x2E5069C, 0x2E506AF, 0x2E53CC5,
                 0x2E53CDA, 0x2E22A8C, 0x2E22A9C, 0x2E22F5C, 0x2E22F6C):
        modeled.pop(site)
    used_sites = set()
    def recorded(site, callback):
        def invoke():
            used_sites.add(hex(site))
            callback()
        return invoke
    modeled = {site: recorded(site, callback) for site, callback in modeled.items()}
    snapshot = {}
    entry_counts = {hex(at): 0 for at in (0x2E26110, 0x2E223C0, 0x2E220C0,
        0x2E50F70, 0x2E26884, 0x2E268BB, 0x2E21CE0, 0x2E4CAF0, 0x2E269C6)}
    original_decoder = interpreter.instruction
    def complete_instruction(address):
        row = original_decoder(address)
        if hex(address) in entry_counts:
            entry_counts[hex(address)] += 1
        callback = None
        if address == 0x2E26826:
            snapshot.update(memory=dict(cpu.mem), frame=cpu.get('rbp'))
        if address in modeled or address == 0x2E2043F:
            return row
        if row.mnemonic in ('call', 'jmp'):
            target = cpu.value(row.operands[0], row)
            if target == allocate_tag:
                callback = allocate
            elif target == free_tag:
                callback = lambda: release(cpu.get('rdx'))
            elif target == 0xFA5750:
                callback = lambda: cpu.put('rax', OUTPUT+0xF0000)
        elif row.mnemonic == 'movabs':
            callback = lambda: cpu.store(row.operands[0], row, row.operands[1].imm)
        elif row.mnemonic == 'imul' and len(row.operands) == 1:
            callback = lambda: signed_multiply(row.reg_name(row.operands[0].reg))
        if callback is None:
            return row
        used_sites.add(hex(address))
        callback()
        return SimpleNamespace(address=address, size=row.size, mnemonic='ret' if row.mnemonic == 'jmp' else 'nop', operands=[], op_str='')
    interpreter.instruction = complete_instruction
    try:
        interpreted(cpu, 0x2E26110, modeled)
    except Exception:
        print(json.dumps(dict(last_instructions=cpu.tail[-12:], calls=cpu.calls[-12:],
                              allocations=allocations, queries=queries), ensure_ascii=False))
        raise
    finally:
        interpreter.instruction = original_decoder
    def actions(begin, end):
        return [dict(rid=cpu.read(at, 8), info_rid=cpu.read(at+8, 8), template=cpu.read(at+0x54, 4),
            quaternion=struct.unpack('<4f', cpu.bytes(at+0x58, 16)), kind=cpu.read(at+0x78, 4),
            logical_template=cpu.read(at+0x10, 4), parent=cpu.read(at+0x28, 8),
            position=struct.unpack('<3f', cpu.bytes(at+0x34, 12)),
            rotation=struct.unpack('<4f', cpu.bytes(at+0x44, 16)),
            mask=cpu.read(at+0x68, 1) | (cpu.read(at+0x69, 1) << 1),
            changed=bool(cpu.read(at+0xA0, 1)), bytes=cpu.bytes(at, 0xA8).hex())
            for at in range(begin, end, 0xA8)]
    final_begin, final_end = (cpu.read(vector+offset, 8) for offset in (0, 8))
    final = dict(actions=actions(final_begin, final_end), vector_begin=final_begin,
        vector_capacity=cpu.read(vector+0x10, 8),
        returned=cpu.tail[-1][0] == '0x2e269c6', stack=cpu.get('rsp'),
        ordinary_pool=tree_rows(cpu, controller+0x30), blocker_pool=tree_rows(cpu, controller+0x58),
        roots_empty=cpu.read(roots+0x10, 8) == 0,
        outstanding=[row for row in allocations if row['address'] not in frees])
    if not final['returned'] or final['stack'] != STACK+0x80008 or not snapshot:
        raise ValueError('full Add did not reach snapshot and original epilogue')
    dispatcher_steps = cpu.steps
    cpu.put('rcx', vector)
    cpu.put('rsp', STACK+0x80000)
    cpu.write(STACK+0x80000, 0, 8)
    interpreter.instruction = complete_instruction
    try:
        interpreted(cpu, 0x2E4CAF0, modeled)
    finally:
        interpreter.instruction = original_decoder
    final['caller_cleanup_steps'] = cpu.steps-dispatcher_steps
    final['caller_cleanup_outstanding'] = [row for row in allocations if row['address'] not in frees]
    if final['caller_cleanup_outstanding']:
        raise ValueError('caller vector destructor left modeled allocations outstanding')
    frame = snapshot['frame']
    cpu.mem = snapshot['memory']
    dirty_buffer = cpu.read(manager+0x80, 8)
    frame_root = cpu.read(manager+0x18, 8)
    constructed_frame = (cpu.bytes(frame_root+0x28, 32).hex() if frame_root else None)
    expected_frame = struct.pack('<i3f4f', 2, 1000., 2000., 3000., 0., 0., 0., 1.).hex() if mask == 3 else None
    expected_physics = [dict(origin=(1100., 1850., 3200.5), direction=(0., 0., -1.), flag=1)] if mask == 3 else []
    if constructed_frame != expected_frame or physics_calls != expected_physics:
        raise ValueError(('native frame construction differs from physics boundary', constructed_frame, physics_calls))
    loop_finished = True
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
    result = dict(mask=mask, dispatch=dispatch, count=count, existing=existing, phase=phase, root=root, loop_finished=loop_finished, steps=cpu.steps, dispatcher_steps=dispatcher_steps,
                calls=cpu.calls, modeled_sites=sorted(used_sites), prepared_types=prepared_types, scene_queries=scene_queries,
                pool_keys=tree_rows(cpu, controller+0x30),
                dirty_keys=[struct.unpack('<Q4i', cpu.bytes(address, 24))
                            for address in range(dirty_buffer, cpu.read(manager+0x88, 8), 24)],
                input_merges=[dict(rid=cpu.read(action+i*0xA8, 8), template=cpu.read(action+i*0xA8+0x54, 4),
                    quaternion=struct.unpack('<4f', cpu.bytes(action+i*0xA8+0x58, 16)),
                    changed=bool(cpu.read(action+i*0xA8+0xA0, 1))) for i in range(count)],
                generated_actions=generated, lua_calls=lua_calls, allocations=allocations, frees=frees, queries=queries, math_calls=math_calls,
                final=final, physics_calls=physics_calls, constructed_frame=constructed_frame, external_frees=external_frees, spare=spare, entry_counts=entry_counts)
    active = mask == 3 and dispatch
    wanted_keys = [(root, 801, 2, 2+2*i, -3) for i in range(count+(existing if phase != 'prepare' else 0))] if active else []
    if result['pool_keys'] != wanted_keys or result['dirty_keys'] != (wanted_keys[:count] if active else []):
        raise ValueError(('pool/dirty output differs from contiguous fixture', result['pool_keys'], result['dirty_keys']))
    if dispatch != loop_finished:
        raise ValueError('dispatcher did not reach declared boundary')
    if mask != 3 and (queries or scene_queries or math_calls):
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
    wanted_final = [(row['rid'], 0, row['template'], row['quaternion'], row['changed'])
                    for row in result['input_merges']]
    wanted_final += [(row['rid'], row['kind'], row['template'], row['quaternion'], True) for row in generated]
    actual_final = [(row['rid'], row['kind'], row['template'], row['quaternion'], row['changed'])
                    for row in final['actions']]
    if actual_final != wanted_final:
        raise ValueError(('final appended actions differ from pre-tail outputs', actual_final, wanted_final))
    for index, row in enumerate(final['actions']):
        if (row['rid'] != row['info_rid'] or row['logical_template'] != 801 or row['parent'] != root or
                row['position'] != (1100.+100.*index, 1850., 3200.) or
                row['rotation'] != (0., 0., 0., 1.) or row['mask'] != (mask if index < count else 3)):
            raise ValueError(('semantic furniture fields changed during append', index, row))
    outstanding = final['outstanding']
    if final['ordinary_pool'] or final['blocker_pool'] or not final['roots_empty'] or (
            len(outstanding) != int(final_begin != action) or
            (outstanding and outstanding[0]['address'] != final_begin)):
        raise ValueError(('native cleanup mismatch', final))
    return result


if __name__ == '__main__':
    cases = [probe(mask) for mask in (0, 1, 2)]
    cases += [probe(count=count, existing=existing, spare=spare)
              for count in (1, 2, 3) for existing in (0, 1, 2) for spare in (0, 2)]
    sources = [Path(__file__), Path(native.__file__),
        HERE/'villa_builder_add_gate_contract_20261202.json', HERE/'villa_water_grid_contract_20261128.json',
        HERE/'villa_math_binding_contract_20261202.json', Path(mathematics.__file__), Path(world.__file__),
        HERE/'emulate_empty_actor.py', HERE/'inspect_villa_intersection_output_20261202.py',
        HERE/'inspect_villa_blocking_set_20261202.py', HERE/'inspect_villa_merge_pool_20261202.py',
        HERE/'inspect_villa_attachment_frame_20261202.py', HERE/'inspect_villa_entity_create_transform_20261130.py',
        HERE/'inspect_villa_add_prepare_20261203.py', HERE/'villa_add_prepare_contract_20261203.json']
    report = dict(schema='villa-add-complete-contract-v1', as_of='2026-12-03', goal_status='active',
        target=dict(path=str(native.EXE_PATH), sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest()),
        historical_map=dict(path=str(native.DUMP_PATH), sha256=sha256(native.DUMP).hexdigest()),
        sources=[dict(path=str(path.resolve()), sha256=sha256(path.read_bytes()).hexdigest()) for path in sources],
        native_functions=FUNCTIONS, dispatcher=function_evidence(0x2E26110), lua_source=LUA_SOURCE,
        case_count=len(cases), cases=cases,
        observations=[
            '从原2e26110入口到2e269c6返回连续解释执行；0x98 Add对象先填A5，再由原构造初始化。',
            '原2e223c0/2e220c0使用外部物理命中建立并缓存附着帧，未预置builder帧节点或脏键/临时输出容量。',
            '原集合、红黑树、普通池、脏键vector及临时动作vector真实分配/扩容；24/48/96字节脏键扩容由原代码选择。',
            '尾部在输入vector容量不足时原生扩容、否则直接复制；原新增动作及既有实体kind4均到达最终调用方vector。',
            '最终动作逐项核验RID/实体字段/融合字段；析构Add、普通池及根缓存后仅调用方vector可保留所有权。',
            '再执行原2e4caf0释放调用方vector，所有本模型分配均恰好释放一次。'],
        explicit_boundaries=[
            '完整Add在有界解释器中执行历史保存text指令；不是当前游戏进程执行。0x2e26826只观察快照，不替换该指令。',
            '线程GS:[0x58]、已初始化epoch=0/线程epoch=1及singleton地址是显式模型，未执行CRT首次初始化。',
            '附着根缓存查询、同根命中物理结果及QA场景枚举为fixture；没有实时物理、未覆盖射线失败/备用根路径。',
            'Lua逻辑/实际模板、阻挡类型及连接件结果按已校验原Lua表建模，没有运行Lua VM。',
            '游戏allocator全局67ed1b0映射到自有有界分配器，记录原请求并返回A5内存；原分配/释放调用站点明确登记。',
            '根/线程/日志和资源查询仍建模；仅本producer扩展rep stosb/SSE/movabs/单操作数有符号IMUL语义。',
            '输入vector是外部所有0xA8动作，可选择0或2个备用槽；仅普通801墙及同一根、平面2、单位姿态。',
            '数学调用本地CRT，DX12导入对应仍采用既有显式跨版本绑定；历史text与当前PE代码不能混称实时执行。',
            '不证明原鼠标输入、真实网络发送、Flash/GPU显示或全部别业功能已完成。'],
        scope=dict(production_changed=False, game_started=False, official_services_contacted=False, production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf-8'))
    check = json.loads(REPORT.read_bytes())
    if check != json.loads(json.dumps(report)):
        raise ValueError('Add contract readback mismatch')
    print(json.dumps(dict(path=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
        cases=len(cases), max_steps=max(row['steps'] for row in cases)), ensure_ascii=False))
