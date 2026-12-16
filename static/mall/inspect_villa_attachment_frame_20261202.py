"""执行原附着根选择和坐标帧分支；运行态查询及取整返回明确作为fixture。"""
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted
import housing_villa_placement as placement


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def put_bytes(cpu, address, raw):
    for index, value in enumerate(raw):
        cpu.write(address+index, value, 1)


def entity(rid, *, template=3021, parent=0, inherit=False, position=(100., 200., 300.),
           rotation=(0., 0., 0., 1.)):
    return dict(rid=rid, template=template, parent=parent, inherit=inherit,
                position=list(map(f32, position)), rotation=list(map(f32, rotation)))


def info_bytes(info):
    raw = bytearray(0x6C)
    struct.pack_into('<Qi', raw, 0, info['rid'], info['template'])
    struct.pack_into('<Q', raw, 0x20, info['parent'])
    struct.pack_into('<3f', raw, 0x2C, *info['position'])
    struct.pack_into('<4f', raw, 0x3C, *info['rotation'])
    raw[0x63] = int(info['inherit'])
    return raw


def floor_config_source():
    from compression import zstd
    from static.mall.decode_common_reward_ptt_20261112 import path_hash

    archive = Path(__file__).resolve().parents[4]/'SFC/TableBin.sfc'
    member = 'Data/ClientTable/PlaceObjectConfig.xml'
    with archive.open('rb') as stream:
        header = stream.read(24)
        index_bytes = stream.read(struct.unpack_from('<I', header, 8)[0]*12)
        index = dict(struct.iter_unpack('<QI', index_bytes))
        stream.seek(index[path_hash(member)])
        packed = stream.read(struct.unpack('<I', stream.read(4))[0])
        raw = zstd.decompress(packed)
    floor_types = tuple(map(int, re.findall(rb'<floorTids v="([0-9]+)"', raw)))
    if floor_types != (501, 509, 510):
        raise ValueError(('原地皮归一化配置变化', floor_types))
    return dict(archive=str(archive), member=member, member_offset=index[path_hash(member)],
                archive_index_sha256=sha256(index_bytes).hexdigest(),
                compressed_sha256=sha256(packed).hexdigest(), decoded_sha256=sha256(raw).hexdigest(),
                decoded_source=raw.decode('utf-8'), floor_types=floor_types)


def fixture(infos, *, fallback=(), cached=None):
    cpu = CPU(b'')
    manager, table, buckets, sentinel = (OUTPUT+offset for offset in (0x10000, 0x11000, 0x12000, 0x13000))
    identity, roots = OUTPUT+0x14000, OUTPUT+0x17000
    put_bytes(cpu, identity, struct.pack('<4f', 0., 0., 0., 1.))
    cpu.write(manager+0x28, table, 8)
    cpu.write(table+0x38, buckets, 8)
    cpu.write(table+0x40, 3, 4)
    cpu.write(buckets+3*8, sentinel, 8)
    for index, info in enumerate(infos.values()):
        if info['rid'] in fallback:
            continue
        node = OUTPUT+0x80000+index*0x100
        slot = buckets+(info['rid'] % 3)*8
        cpu.write(node, info['rid'], 8)
        put_bytes(cpu, node+0x10, info_bytes(info))
        cpu.write(node+0xB0, cpu.read(slot, 8), 8)
        cpu.write(slot, node, 8)
    events, modeled = [], {}
    cache_slots = {}
    for index, (rid, root) in enumerate((cached or {}).items()):
        node = OUTPUT+0x90000+index*0x100
        cache_slots[rid] = node
        cpu.write(node+0x28, root, 8)
    targets = (0x2E21D20, 0x2E21F20, 0x2E220C0, 0x2E33C30, 0x12800D0)
    instructions = []
    for address in targets:
        for row in function_evidence(address)['instructions']:
            instructions.extend(native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))
    def empty_handle():
        put_bytes(cpu, cpu.get('rcx'), bytes(16))
        cpu.put('rax', cpu.get('rcx'))
    def scene_lookup():
        rid = cpu.get('rdx')
        events.append(dict(kind='scene-lookup-fixture', rid=rid))
        if rid in infos:
            put_bytes(cpu, cpu.get('r8'), info_bytes(infos[rid]))
        cpu.put('eax', int(rid in infos))
    def cache_lookup():
        rid = cpu.read(cpu.get('r8'), 8)
        node = cache_slots.get(rid, roots)
        cpu.write(cpu.get('rdx'), node, 8)
        cpu.put('rax', cpu.get('rdx'))
        events.append(dict(kind='root-cache-lookup-fixture', rid=rid, hit=node != roots))
    def cache_insert():
        rid = cpu.read(cpu.get('rdx'), 8)
        node = OUTPUT+0x90000+len(cache_slots)*0x100
        cache_slots[rid] = node
        cpu.put('rax', node+0x28)
        events.append(dict(kind='root-cache-insert-fixture', rid=rid))
    def floor_membership():
        tid = cpu.read(cpu.get('rdx'), 4)
        cpu.put('eax', int(tid in (501, 509, 510)))
        events.append(dict(kind='original-floor-config-membership-fixture', template=tid))
    def unsigned_division(row):
        value = (cpu.get('rdx') << 64) | cpu.get('rax')
        quotient, remainder = divmod(value, cpu.value(row.operands[0], row))
        cpu.put('rax', quotient)
        cpu.put('rdx', remainder)
    def scalar(row):
        left, right = (cpu.value(op, row) for op in row.operands)
        if row.mnemonic == 'xorps':
            cpu.store(row.operands[0], row, left ^ right)
            return
        a = struct.unpack('<f', (left & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        b = struct.unpack('<f', (right & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        value = {'addss': lambda: a+b, 'subss': lambda: a-b,
                 'mulss': lambda: a*b, 'divss': lambda: a/b}[row.mnemonic]()
        bits = int.from_bytes(struct.pack('<f', value), 'little')
        cpu.store(row.operands[0], row, (left & ~0xFFFFFFFF) | bits)
    for row in instructions:
        if row.mnemonic == 'call':
            callbacks = {'0x1ab6a10': lambda: cpu.put('rax', manager),
                         '0xfa5750': lambda: cpu.put('rax', identity),
                         '0x2275af0': empty_handle, '0x36d5290': scene_lookup,
                         '0x6b9530': lambda: cpu.put('rax', OUTPUT+0x16000),
                         '0x708fe0': lambda: events.append(dict(kind='missing-root-log'))}
            if row.op_str in callbacks:
                modeled[row.address] = callbacks[row.op_str]
        elif row.mnemonic == 'div':
            modeled[row.address] = lambda row=row: unsigned_division(row)
        elif row.mnemonic in ('addss', 'subss', 'mulss', 'divss', 'xorps'):
            modeled[row.address] = lambda row=row: scalar(row)
        elif row.mnemonic == 'cvttss2si':
            def convert(row=row):
                value = cpu.value(row.operands[1], row) & 0xFFFFFFFF
                value = struct.unpack('<f', value.to_bytes(4, 'little'))[0]
                cpu.store(row.operands[0], row, int(value))
            modeled[row.address] = convert
    modeled.update({0x2E21D48: cache_lookup, 0x2E21EFB: cache_insert,
                    0x2E2200F: lambda: cpu.put('rcx', OUTPUT+0x16000),
                    0x2E2201E: floor_membership})
    return cpu, roots, modeled, events, cache_slots


def root_probe(*, parent_template, parent_parent, inherit, parent_missing=False,
               grand_template=3021, grand_parent=0, fallback=False, cached=False):
    rid, parent, grand, great = (0x7E00000000000001+index*3 for index in range(4))
    infos = {parent: entity(parent, template=parent_template, parent=grand if parent_parent else 0),
             grand: entity(grand, template=grand_template, parent=great if grand_parent else 0),
             great: entity(great)}
    if parent_missing:
        del infos[parent]
    row = entity(rid, parent=parent, inherit=inherit)
    cached_value = great+100
    cpu, roots, modeled, events, slots = fixture(infos,
        fallback=tuple(infos) if fallback else (), cached={rid: cached_value} if cached else None)
    pointer = OUTPUT+0x30000
    put_bytes(cpu, pointer, info_bytes(row))
    cpu.reg.update(rcx=roots, rdx=pointer)
    sites = interpreted(cpu, 0x2E21D20, modeled)
    if cached:
        expected = cached_value
    elif inherit and parent_missing:
        expected = 0
    else:
        selected = (grand if parent_parent else 0) if inherit else parent
        candidate = infos.get(selected)
        expected = (candidate['parent'] if candidate and candidate['template'] in (501, 509, 510)
                    and candidate['parent'] else selected)
    if cpu.get('rax') != expected:
        raise ValueError(('原附着根选择不符', row, infos, cpu.get('rax'), expected, events))
    if rid in slots and cpu.read(slots[rid]+0x28, 8) != expected:
        raise ValueError('原附着根缓存写入错误')
    return dict(input=row, infos=list(infos.values()), fallback_lookup_fixture=fallback,
                preexisting_cached_fixture=cached, selected_root=expected, events=events,
                modeled_sites=sites, interpreted_instructions=cpu.steps)


def frame_probe(requested, ray_kind, fallback, root_rotation, object_rotation):
    root = 0x7F00000000000001
    missing = root+6
    requested = {'known': root, 'missing': missing, 'zero': 0}[requested]
    info = entity(root, template=509, position=(86400., 316800., 50117.375), rotation=root_rotation)
    infos = {root: info, root+3: entity(root+3, position=(1., 2., 3.))}
    cpu, _, modeled, events, _ = fixture(infos, fallback=tuple(infos) if fallback else ())
    obj, output = OUTPUT+0x30000, OUTPUT+0x40000
    row = entity(root+90, parent=requested, position=(86410.5, 316805., 50120.), rotation=object_rotation)
    put_bytes(cpu, obj, info_bytes(row))
    initial = bytes.fromhex('a5'*32)
    put_bytes(cpu, output, initial)
    trace = []
    ray_rid = requested if ray_kind == 'same' else root+30
    ray_position, ray_rotation, plane = (17., -25., 800.), (.5, -.5, .5, .5), 2
    def physics():
        values = struct.unpack('<6f', cpu.bytes(cpu.get('rdx'), 24))
        trace.append(dict(origin=values[:3], direction=values[3:],
                          query_flag=cpu.get('r8d'),
                          length_fixture_input=struct.unpack('<f', cpu.bytes(cpu.get('rsp')+0x20, 4))[0]))
        if ray_kind != 'miss':
            target = cpu.get('r9')
            cpu.write(target, ray_rid, 8)
            cpu.write(target+0x10, plane, 4)
            put_bytes(cpu, target+0x14, struct.pack('<3f4f', *ray_position, *ray_rotation))
        cpu.put('eax', int(ray_kind != 'miss'))
    modeled[0x2E221A3] = physics
    cpu.reg.update(rcx=obj, rdx=requested, r8=output)
    sites = interpreted(cpu, 0x2E220C0, modeled)
    direct = ray_kind == 'same'
    expected_success = direct or requested in infos
    wanted = initial
    if expected_success:
        position = ray_position if direct else infos[requested]['position']
        rotation = ray_rotation if direct else infos[requested]['rotation']
        wanted = struct.pack('<i3f4f', plane if ray_kind != 'miss' else 0, *position, *rotation)
    expected_origin = (*row['position'][:2], f32(row['position'][2]+.5))
    expected_direction = placement._rotate(row['rotation'], (0., 0., -1.))
    if (bool(cpu.get('al')) != expected_success or cpu.bytes(output, 32) != wanted
            or len(trace) != 1 or tuple(trace[0]['origin']) != expected_origin
            or any(abs(a-b) > 0.000002 for a, b in zip(trace[0]['direction'], expected_direction))):
        raise ValueError(('原附着帧/射线参数不符', requested, ray_kind, fallback, trace, cpu.bytes(output, 32).hex(), wanted.hex()))
    return dict(requested_root=requested, ray_kind=ray_kind, fallback_lookup_fixture=fallback,
                root_info=info, object_info=row, physics_call=trace[0], success=expected_success,
                output_hex=wanted.hex(), events=events, modeled_sites=sites,
                interpreted_instructions=cpu.steps)


def projection_probe(rotation, origin, offset, returned):
    cpu, _, modeled, events, _ = fixture({})
    frame, point, output = OUTPUT+0x30000, OUTPUT+0x40000, OUTPUT+0x50000
    rotation = tuple(map(f32, rotation))
    origin = tuple(map(f32, origin))
    point_values = tuple(f32(a+b) for a, b in zip(origin, offset))
    put_bytes(cpu, frame, struct.pack('<i3f4f', 1, *origin, *rotation))
    put_bytes(cpu, point, struct.pack('<3f', *point_values))
    arguments = []
    def imported_return():
        value = struct.unpack('<f', (cpu.get('xmm0') & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        index = len(arguments)
        arguments.append(value)
        cpu.put('xmm0', int.from_bytes(struct.pack('<f', returned[index]), 'little'))
    modeled[0x2E33CB7] = imported_return
    modeled[0x2E33D08] = imported_return
    cpu.reg.update(rcx=output, rdx=point, r8=frame)
    sites = interpreted(cpu, 0x2E33C30, modeled)
    displacement = tuple(f32(a-b) for a, b in zip(point_values, origin))
    expected_arguments = []
    for axis in ((1., 0., 0.), (0., 1., 0.)):
        basis = placement._rotate(rotation, axis)
        expected_arguments.append(sum(a*b for a, b in zip(displacement, basis))/50.)
    actual = struct.unpack('<2i', cpu.bytes(output, 8))
    expected = tuple(int(f32(value)) for value in returned)
    if (len(arguments) != 2 or actual != expected or cpu.get('rax') != output
            or any(abs(a-b) > 0.000005 for a, b in zip(arguments, expected_arguments))):
        raise ValueError(('原投影到取整边界不符', rotation, displacement, arguments, expected_arguments, actual, expected))
    return dict(root_origin=origin, root_rotation=rotation, world_point=point_values,
                arguments_to_unknown_import=arguments, expected_axis_projections=expected_arguments,
                unknown_import_return_fixture=returned, output_grid=actual, modeled_sites=sites,
                interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    config = floor_config_source()
    probes = [root_probe(parent_template=tid, parent_parent=pp, inherit=inherit,
                        parent_missing=missing, fallback=fallback, cached=cached,
                        grand_template=gt, grand_parent=gp)
              for tid in (501, 509, 510, 3021) for pp in (False, True) for inherit in (False, True)
              for missing in (False, True) for fallback in (False, True) for cached in (False, True)
              for gt, gp in ((3021, False), (501, True))]
    half = sqrt(.5)
    rotations = ((0., 0., 0., 1.), (0., 0., 1., 0.), (1., 0., 0., 0.),
                 (.5, .5, .5, .5), (-.5, -.5, -.5, .5), (0., 0., half, half))
    frames = [frame_probe(requested, ray, fallback, rotation, object_rotation)
              for requested in ('known', 'missing', 'zero') for ray in ('same', 'other', 'miss')
              for fallback in (False, True) for rotation in rotations
              for object_rotation in ((0., 0., 0., 1.), (.5, .5, .5, .5))]
    projections = [projection_probe(rotation, origin, offset, returned)
                   for rotation in rotations for origin in ((0., 0., 0.), (86400., 316800., 50117.375))
                   for offset in ((150., 100., 250.), (-25., -75., -125.), (.5, -.5, 0.))
                   for returned in ((0., 0.), (-7., 9.), (3.75, -3.75))]
    output = Path(__file__).with_name('villa_attachment_frame_contract_20261202.json')
    report = dict(schema='villa-attachment-frame-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        original_floor_config=config, root_probes=probes, frame_probes=frames, projection_probes=projections,
        functions=[function_evidence(address) for address in
            (0x2E21D20, 0x2E21F20, 0x2E220C0, 0x2E33C30, 0x12800D0)],
        observations=['原附着根选择在0x63标志分支可先读取父对象的parent，再对选择出的对象执行地皮归一化。',
            '原地皮归一化仅对配置501/509/510且其parent非零时选择该parent；普通对象保留自身RID。',
            '已有根缓存优先返回；缺少父对象且0x63分支启用时直接返回0，其余未知RID可原样返回给后续坐标帧校验。',
            '附着帧射线从物件世界Z+0.5开始，方向为物件旋转后的-Z；命中RID等于指定根时直接采用物理输出帧。',
            '射线未命中或根不同时，从原实体表/场景查询指定根的完整姿态；指定根缺失明确失败并保持输出不变。',
            '回查根姿态时仍保留射线的AttachPlaneType，完全未命中且fixture不写输出时平面为初始化0；不擅自改为FLOOR1。',
            '世界投影完整执行原12800d0旋转基向量、差向量点积和除50后才进入未知取整导入；输出读取导入返回后作截断型float-to-int转换。'],
        limitations=['注册表/共享句柄构造/场景查询/根缓存容器和floorTids成员查询为显式fixture。',
            '原哈希桶和冲突链遍历、实体信息拷贝、父级选择和输出分支完整解释；不执行游戏。',
            '原0x63标志仅按偏移记录，不据本探针猜业务名称；真实物理射线仍为fixture。',
            '世界投影的未知导入返回是显式fixture；不根据这些探针识别round/floor/trunc或决定半格取整规则。',
            'fixture只覆盖有限float32值，标量SSE/整数除法/转换按原站点显式建模，不扩展通用CPU或修改原二进制。'],
        production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('附着根探针producer读回不符')
    print(json.dumps(dict(report=str(output), root_probes=len(probes), frame_probes=len(frames),
        projection_probes=len(projections),
        max_steps=max(row['interpreted_instructions'] for row in probes+frames+projections)), ensure_ascii=False))
