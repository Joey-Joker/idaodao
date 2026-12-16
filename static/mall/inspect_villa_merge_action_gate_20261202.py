"""原普通动作入合并池全路径；数学采用已声明跨版本绑定，资源查询显式fixture。"""
from hashlib import sha256
import json
from math import cos, pi, sin, sqrt
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_placement as placement
from static.mall.emulate_empty_actor import OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import entity, info_bytes, f32, put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, current_vtable_evidence, native
from static.mall.inspect_villa_merge_pool_20261202 import pool_fixture
from static.mall import inspect_villa_native_math_paths_20261202 as mathematics


FUNCTIONS = [function_evidence(address) for address in (0x2E23970, 0x2E25610, 0x2E252F0,
    0xA71A80, 0xA7C2A0, 0x2E4D1B0, 0x2E230B0, 0x2E23120, 0x14AF070, 0x2106DC0, 0x2E256F0)]
STRATEGY = current_vtable_evidence(0x56B8AA0, 5)
if (STRATEGY['complete_object_locator']['type_name'] != '.?AVAddMergeDataBuilder@PlaceObjectMergeDetail@@'
        or STRATEGY['entries'][1] != '0x2e23970'):
    raise ValueError('原Add策略绑定变化')
EXTRA_ROWS = [instruction for evidence in FUNCTIONS for row in evidence['instructions']
              for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
COPY_LEAF = []
for instruction in native.MD.disasm(native.rd(0xA68DD0, 0x60), 0xA68DD0):
    COPY_LEAF.append(dict(address=hex(instruction.address), bytes=instruction.bytes.hex(),
                          asm=(instruction.mnemonic+' '+instruction.op_str).strip()))
    if instruction.mnemonic == 'ret':
        break
if COPY_LEAF[-1]['address'] != '0xa68dfd':
    raise ValueError('原坐标对复制叶函数变化')


def probe(mask, frame_available, *, root=0x7300000000000001,
          frame_rotation=(0., 0., 0., 1.), angle=0, template=801, offset=(100., -150., 200.)):
    frame_rotation = tuple(map(f32, frame_rotation))
    origin = (1000., 2000., 3000.)
    position = tuple(f32(a+b) for a, b in zip(origin, offset))
    half = angle*pi/360
    rotation = tuple(map(f32, placement._rotation_product(frame_rotation, (0., 0., sin(half), cos(half)))))
    displacement = tuple(f32(a-b) for a, b in zip(position, origin))
    grid = [int(mathematics.APIS['roundf'](f32(sum(a*b for a, b in zip(displacement,
        placement._rotate(frame_rotation, axis)))/50.))) for axis in ((1., 0., 0.), (0., 1., 0.))]
    key = (root, 801, 2, *grid)
    records = {key: -7}
    for index in range(5):
        for difference in (-1, 1):
            other = list(key)
            other[index] += difference
            records[tuple(other)] = -9
    pool, provider, _, nodes = pool_fixture(key, 2, records)
    target = nodes[key]+0x38
    manager, cache_node, action = (OUTPUT+address for address in (0x100000, 0x110000, 0x120000))
    extra = OUTPUT+0x130000
    raw = info_bytes(entity(0x7E00000000000001, template=template, parent=root,
        position=position, rotation=rotation, inherit=bool(mask & 4)))
    raw[0x60:0x64] = bytes((mask & 1, (mask >> 1) & 1, (mask >> 3) & 1, (mask >> 2) & 1))
    struct.pack_into('<i4f', raw, 0x4C, 802, .5, -.5, .5, -.5)
    frame_bytes = struct.pack('<i3f4f', 2, *origin, *frame_rotation)
    dirty, resources = [], []
    before = pool.bytes(target, 0xA8)
    def prepare(cpu):
        cpu.mem.update(pool.mem)
        cpu.write(provider+0x10, cpu.read(provider+0x40, 8), 8)
        cpu.write(manager+0x18, cache_node if frame_available else 0, 8)
        cpu.write(cache_node+0x20, root, 8)
        put_bytes(cpu, cache_node+0x28, frame_bytes)
        cpu.write(action, 0x7E00000000000001, 8)
        put_bytes(cpu, action+8, raw)
        cpu.reg.update(rcx=manager, rdx=action, r8=provider, r9=extra)
        def logical_type():
            if cpu.get('edx') != template:
                raise ValueError('原动作key未按实际模板查逻辑类型')
            cpu.put('eax', 801)
        def special_type():
            if cpu.get('edx') != template:
                raise ValueError('原面积类型分支模板不符')
            resources.append('ordinary-type-fixture')
            cpu.put('eax', 0)
        def step():
            if cpu.get('edx') != template:
                raise ValueError('原动作步长查询模板不符')
            resources.append('wall-step-2-fixture')
            cpu.put('eax', 2)
        def mark_dirty():
            if cpu.get('rcx') != manager+0x80:
                raise ValueError('原脏键容器不符')
            dirty.append(struct.unpack('<Q4i', cpu.bytes(cpu.get('rdx'), 24)))
        result = {0x2E239C3: lambda: cpu.put('rax', extra),
            0x2E239CF: lambda: cpu.put('rax', root),
            0x2E239EC: lambda: cpu.put('rax', extra), 0x2E239F4: special_type,
            0x2E25648: lambda: cpu.put('rax', extra), 0x2E25653: lambda: cpu.put('rax', root),
            0x2E2565B: lambda: cpu.put('rax', extra), 0x2E25663: logical_type,
            0x2E23AE1: lambda: cpu.put('rax', extra), 0x2E23AF0: step,
            0x2E23B58: mark_dirty, 0x2E23B5D: lambda: cpu.put('rax', extra),
            0x2E23B80: lambda: None}
        # 原构造及基础信息拷贝继续执行，仅共享句柄与单位姿态指针为fixture。
        result[0x2106DD9] = lambda: put_bytes(cpu, cpu.get('rcx'), bytes(16))
        for site in (0x2106DF6, 0x2106E05):
            result[site] = lambda: cpu.put('rax', OUTPUT+0xF0000)
        return result
    previous_rows = mathematics.ROWS
    mathematics.ROWS = [*previous_rows, *EXTRA_ROWS]
    try:
        cpu, calls, sites = mathematics.run(0x2E23970, historical=False, prepare=prepare)
    finally:
        mathematics.ROWS = previous_rows
    flags = mask & 3 == 3
    updated = flags and frame_available
    expected_return = flags
    if bool(cpu.get('al')) != expected_return:
        raise ValueError(('原动作门槛返回不符', mask, frame_available, cpu.get('al')))
    if updated:
        actual_key = struct.unpack('<Q4i', cpu.bytes(target+8, 24))
        orientation = cpu.read(target+0x20, 4)
        if (actual_key != key or orientation not in range(4) or cpu.read(target+0x24, 4) != 2
                or cpu.read(target+0x28, 1) != 2 or cpu.read(target+0x30, 8) != action
                or cpu.bytes(target+0x38, 0x6C) != raw or dirty != [key]
                or resources != ['ordinary-type-fixture', 'wall-step-2-fixture']):
            raise ValueError(('原动作入合并池字段不符', mask, key, actual_key, orientation, dirty, resources))
        required = {'0x2e25610', '0x2e33c30', '0x2e25380', '0x2e4d1b0', '0x2e230b0', '0x2e23120'}
        if not required <= {row[1] for row in cpu.calls}:
            raise ValueError('原动作key/投影/四向/树查找/复制路径未完整执行')
    else:
        orientation = None
        if cpu.bytes(target, 0xA8) != before or dirty or resources or calls:
            raise ValueError('被标志跳过/缺帧的动作仍修改了合并池')
    if '0x2e22820' in {row[1] for row in cpu.calls}:
        raise ValueError('本门槛已改为主动检查角度，应更新原控制流结论')
    return dict(mask=mask, frame_available=frame_available, root=root, frame_rotation=frame_rotation,
        relative_degrees=angle, template=template, logical_type_fixture=801, source_position=position,
        source_quaternion=rotation, key=key, returned=expected_return, pool_updated=updated,
        orientation=orientation, dirty_keys=dirty, resource_queries=resources, imported_calls=calls,
        modeled_sites=sites, interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    half = sqrt(.5)
    masks = [probe(mask, available) for mask in range(256) for available in (False, True)]
    transforms = [probe(3, True, root=root, frame_rotation=rotation, angle=angle, template=template)
        for root in (0x7300000000000001, 0xF300000000000004)
        for rotation in ((0., 0., 0., 1.), (0., 0., half, half), (half, 0., 0., half))
        for angle in (-90, 0, 45, 90, 180, 270, 360) for template in (801, 808)]
    ties = [probe(3, True, offset=offset) for offset in ((25., -75., 0.), (-25., 75., 0.),
        (24.9999, -25.0001, 0.), (-24.9999, 25.0001, 0.))]
    previous = Path(__file__).with_name('villa_native_math_paths_contract_20261202.json')
    output = Path(__file__).with_name('villa_merge_action_gate_contract_20261202.json')
    report = dict(schema='villa-merge-action-gate-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        previous_math_contract=dict(path=str(previous), sha256=sha256(previous.read_bytes()).hexdigest()),
        functions=FUNCTIONS, current_pe_strategy_vtable=STRATEGY, coordinate_copy_leaf=COPY_LEAF, mask_probes=masks,
        transform_probes=transforms, half_grid_probes=ties,
        observations=['原AddMergeDataBuilder的2e23970仅当两个低位动作标志都为1时继续，否则返回false且不查资源/数学/合并池。',
            '标志通过但附着帧缓存缺根时返回true且不写合并池，不能把true当成已生成融合节点。',
            '普通类型原路径完整生成(root,逻辑类型,plane,X,Y)键，执行四向分类、真实多层树命中和原基础信息移动复制。',
            '入池节点标记位2并绑定原动作指针，保留原基础信息/旧融合外观，登记脏键；不在本函数重复验证角度门槛。',
            '801的45度输入在Add方法仍可入池，尽管Modify相关路径另有角度资格检查；策略间的原差别不能抹平为一个统一角度门槛。'],
        limitations=['根选择、已存在附着帧、资源特殊类型/逻辑类型/步长及脏键容器为显式fixture，普通分支主体执行原指令。',
            '仅覆盖普通类型和已存在合并树节点；面积类型2e231e0及树分配分支尚未执行。',
            '真实当前CRT数学被调用，但DX12绑定采用已声明的跨版本强对应假设，不声称直接取得当前DX12 IAT。',
            '不证明真实批次生命周期、共建跨根重映射、完整自动融合或游戏视觉验收。'],
        current_dx12_direct_iat_resolution=False, production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('动作入池producer读回不符')
    print(json.dumps(dict(report=str(output), masks=len(masks), transforms=len(transforms), ties=len(ties),
        max_steps=max(row['interpreted_instructions'] for row in masks+transforms+ties)), ensure_ascii=False))
