"""重叠墙门场景重建→原脏键传播→原墙体外观调用窗口，保留资源fixture边界。"""
from hashlib import sha256
import json
from math import cos, pi, sin
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_placement as placement
from static.mall.emulate_empty_actor import OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import native, function_evidence, current_vtable_evidence
from static.mall.inspect_villa_intersection_output_20261202 import interpreted, list_fixture
from static.mall.inspect_villa_merge_pool_20261202 import DIRECTIONS, intersection_reference
from static.mall import inspect_villa_scene_merge_rebuild_20261202 as scene
from static.mall import inspect_villa_blocking_coverage_20261202 as coverage
from static.mall import inspect_villa_native_math_paths_20261202 as mathematics

class EndOutputWindow(Exception):
    pass


def provider_for(cpu, context):
    provider = OUTPUT+0x1E0000
    cpu.write(provider, 0x56B8B70, 8)
    for destination, source in ((provider+0x30, context['ordinary']), (provider+0x58, context['blockers'])):
        for offset, size in ((0, 8), (8, 8), (0x10, 8), (0x18, 1), (0x20, 4)):
            cpu.write(destination+offset, cpu.read(source+offset, size), size)
    return provider


def mark_dirty(cpu, context, keys):
    provider = provider_for(cpu, context)
    functor, key_buffer, step_buffer = (OUTPUT+at for at in (0x1E0100, 0x1E0200, 0x1E0300))
    stack = cpu.get('rsp')-8
    cpu.write(step_buffer, 2, 4)
    before = {key: cpu.read(node+0x60, 1) for key, node in context['nodes'].items()}
    sites = set()
    for key in keys:
        cpu.put('rsp', stack)
        cpu.write(stack, 0, 8)
        put_bytes(cpu, key_buffer, struct.pack('<Q4i', *key))
        cpu.write(functor, 0x56B7FF0, 8)
        put_bytes(cpu, functor+8, struct.pack('<3Q', key_buffer, step_buffer, provider))
        cpu.write(functor+0x38, functor, 8)
        cpu.put('rcx', functor)
        sites.update(interpreted(cpu, 0x2E201F0, {}))
    expected = set()
    for root, tid, plane, x, y in keys:
        for dx, dy in DIRECTIONS.values():
            expected.add((root, tid, plane, x+dx*2, y+dy*2))
    after = {key: cpu.read(node+0x60, 1) for key, node in context['nodes'].items()}
    if any(after[key] != (before[key] | (2 if key in expected else 0)) for key in before):
        raise ValueError(('原脏键八邻域标记错误', before, after, expected))
    return dict(input_keys=keys, marked_keys=[key for key in after if after[key] & 2],
        flags_before={str(k): v for k, v in before.items()}, flags_after={str(k): v for k, v in after.items()},
        modeled_sites=sorted(sites), interpreted_instructions=cpu.steps)


def emit(source_cpu, context, key):
    node = context['nodes'][key]
    state, lua_calls = {}, []
    rbp, algorithm, action_data = None, OUTPUT+0x180000, OUTPUT+0x1F0000
    def prepare(cpu):
        nonlocal rbp
        state['cpu'] = cpu
        cpu.mem.update(source_cpu.mem)
        rbp = cpu.get('rsp')+0xB9  # 原26110序言：push八次，rbp=rsp-0x1f，再sub rsp,0xd8。
        provider = provider_for(cpu, context)
        cpu.write(algorithm+0x10, 0x56B8C38, 8)
        cpu.write(algorithm+0x18, provider, 8)
        cpu.write(rbp+0x67, algorithm, 8)
        put_bytes(cpu, rbp-0x71, bytes(20))
        put_bytes(cpu, rbp-0x51, struct.pack('<3Q', action_data, action_data, action_data+0xA8))
        put_bytes(cpu, action_data, bytes.fromhex('a5')*0xA8)
        cpu.reg.update(rbp=rbp, rsi=node, r14=context['manager'], r15=0)
        cpu.write(cpu.get('rsp'), 0, 8)
        def root():
            cpu.put('rax', cpu.read(cpu.get('rdx')+0x20, 8))
        def classification():
            if cpu.get('edx') != 801:
                raise ValueError('本输出探针只处理原801墙体')
            cpu.put('eax', 1)
        def merged_type():
            tid, mask = cpu.get('edx'), cpu.get('r8d')
            lua_calls.append(dict(template=tid, mask=mask))
            if tid in scene.VARIANTS and mask in scene.SHAPES:
                group, degrees = scene.SHAPES[mask]
                cpu.write(cpu.get('r9'), scene.VARIANTS[tid][group], 4)
                cpu.write(cpu.read(cpu.get('rsp')+0x20, 8), degrees, 4)
                cpu.put('eax', 1)
            else:
                cpu.put('eax', 0)
        def stop():
            raise EndOutputWindow(0x2E267CE)
        return {0x2E266A7: lambda: cpu.put('rax', context['manager']), 0x2E266B3: root,
            0x2E2673B: lambda: cpu.put('rax', context['manager']), 0x2E26743: classification,
            0x2E25F26: lambda: cpu.put('rax', context['manager']),
            0x2E25F3C: lambda: list_fixture(cpu, cpu.get('rdx'), (815,)),
            0x2E260E1: lambda: None, 0x2E2048B: merged_type, 0x2E267CE: stop}
    previous = mathematics.ROWS
    mathematics.ROWS = [*previous, *scene.ROWS]
    try:
        try:
            mathematics.run(0x2E26690, historical=False, prepare=prepare)
        except EndOutputWindow as end:
            if end.args != (0x2E267CE,):
                raise
        else:
            raise ValueError('外观原调用窗口未到指定边界')
    finally:
        mathematics.ROWS = previous
    cpu = state['cpu']
    marked = bool(source_cpu.read(node+0x60, 1) & 2)
    before_merge = source_cpu.read(node+0x70+0x4C, 4)
    orientation = source_cpu.read(node+0x58, 4)
    neighbors = {((other[3]-key[3])//2, (other[4]-key[4])//2): source_cpu.read(address+0x58, 4)
        for other, address in context['nodes'].items() if other != key and other[:3] == key[:3]
        and (other[3]-key[3]) % 2 == 0 and (other[4]-key[4]) % 2 == 0}
    mask = intersection_reference(orientation, neighbors)
    blocked = False
    if mask in (1, 4, 16, 64):
        opposite = ((mask << 4) | (mask >> 4)) & 255
        dx, dy = DIRECTIONS[opposite]
        target = key[0], 815, key[2], key[3]+dx*2, key[4]+dy*2
        blocked = target in context['blocker_keys']
    success = marked and mask in scene.SHAPES and not blocked
    expected_template = scene.VARIANTS[801][scene.SHAPES[mask][0]] if success else 0
    begin, end, capacity = struct.unpack('<3Q', cpu.bytes(rbp-0x51, 24))
    if (begin, capacity) != (action_data, action_data+0xA8) or end-begin not in (0, 0xA8):
        raise ValueError('原融合动作输出向量错误')
    wanted_count = int(marked and (success or before_merge != 0))
    if (end-begin)//0xA8 != wanted_count:
        raise ValueError(('原融合创建/清除动作数量错误', key, mask, marked, blocked, before_merge, end-begin, lua_calls))
    actual = None
    if wanted_count:
        rid, tid = cpu.read(begin, 8), cpu.read(begin+0x54, 4)
        quat = struct.unpack('<4f', cpu.bytes(begin+0x58, 16))
        if rid != cpu.read(node+0x70, 8) or tid != expected_template or cpu.read(begin+0x78, 4) != 4:
            raise ValueError(('原融合输出RID/模板/动作类型错误', key, rid, tid, expected_template))
        if success:
            degrees = scene.SHAPES[mask][1]
            half = degrees*pi/360
            world = 0., 0., sin(half), cos(half)
            base = struct.unpack('<4f', cpu.bytes(node+0x70+0x3C, 16))
            inverse = -base[0], -base[1], -base[2], base[3]
            expected_quat = placement._rotation_product(inverse, world)
            if any(abs(a-b) > .000003 for a, b in zip(quat, expected_quat)):
                raise ValueError(('原融合相对姿态错误', quat, expected_quat))
        actual = dict(rid=rid, template=tid, relative_quaternion=quat, action_kind=4)
    if marked and not blocked and lua_calls != [dict(template=801, mask=mask)]:
        raise ValueError(('原墙体掩码与Lua实参错误', mask, lua_calls))
    return dict(key=key, marked=marked, source_old_merge=before_merge, neighbor_mask=mask, endpoint_blocked=blocked,
        new_merge_succeeded=success, expected_template=expected_template, action=actual, lua_calls=lua_calls,
        interpreted_instructions=cpu.steps, executed_calls=sorted({row[1] for row in cpu.calls}))


def probe(excluded_count, *, kind='delete', remaining_root=scene.ROOT_A, old_merge=802,
          remaining_angle=0, remaining_flags=3, shift_y=0):
    doors = [scene.record(0x7E00000000000001, 815, -23, 0),
        scene.record(0xFE00000000000002, 815, -23, shift_y, root=remaining_root, angle=remaining_angle, flags=remaining_flags)]
    records = [*doors, scene.record(0x7E00000000000003, 801, 0, 0, old_merge=old_merge),
        scene.record(0x7E00000000000004, 801, 2, 0)]
    excluded = [row['rid'] for row in doors[:excluded_count]]
    cpu, context, rebuilt = scene.rebuild(records, excluded, kind=kind)
    context['blocker_keys'] = set(map(tuple, rebuilt['blocker_keys']))
    dirty_keys = []
    coverage_cases = []
    for row in doors[:excluded_count]:
        result = coverage.probe((0., 0., 0., 1.), (0., 0., 0., 1.), row['angle'], root=row['root'],
            plane=rebuilt['root_planes'][row['root']], offset=(row['x']*50., row['y']*50., 0.))
        dirty_keys.extend((key[0], 801, *key[2:]) for key in result['keys'])
        coverage_cases.append(dict(rid=row['rid'], coverage_keys=result['keys'], interpreted_instructions=result['interpreted_instructions']))
    marked = mark_dirty(cpu, context, dirty_keys)
    outputs = [emit(cpu, context, key) for key in sorted(context['nodes'])]
    return dict(excluded_count=excluded_count, kind=kind, remaining_root=remaining_root, remaining_angle=remaining_angle,
        remaining_flags=remaining_flags, remaining_y=shift_y, old_merge=old_merge, scene_rebuild=rebuilt,
        deleted_coverage=coverage_cases, dirty_propagation=marked, outputs=outputs)


if __name__ == '__main__':
    cases = [probe(count, kind=kind, old_merge=old) for kind in ('delete', 'modify')
        for count in (0, 1, 2) for old in (0, 802)]
    cases += [probe(1, kind=kind, remaining_root=root, remaining_angle=angle, remaining_flags=flags, shift_y=y)
        for kind in ('delete', 'modify') for root, angle, flags, y in ((scene.ROOT_B, 0, 3, 0),
            (scene.ROOT_A, 45, 3, 0), (scene.ROOT_A, 90, 3, 0), (scene.ROOT_A, 180, 3, 0),
            (scene.ROOT_A, 0, 2, 0), (scene.ROOT_A, 0, 3, 2))]
    output = Path(__file__).with_name('villa_scene_merge_output_contract_20261202.json')
    predecessor = Path(__file__).with_name('villa_scene_merge_rebuild_contract_20261202.json')
    report = dict(schema='villa-scene-merge-output-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        rebuild_producer=dict(path=scene.__file__, sha256=sha256(Path(scene.__file__).read_bytes()).hexdigest()),
        rebuild_report=dict(path=str(predecessor), sha256=sha256(predecessor.read_bytes()).hexdigest()),
        native_caller=function_evidence(0x2E26110), caller_window=['0x2e26690', '0x2e267ce'],
        dirty_functor_vtable=current_vtable_evidence(0x56B7FF0, 5),
        output_algorithm_vtable=current_vtable_evidence(0x56B8C38, 1), output_cases=cases,
        observations=['从已验证覆盖得到删除对象的801脏键，原2e201f0逐八邻域调用2e258e0并在真实重建普通节点上置标记2。',
            '原调用窗口实际检查脏标记、查询原根帧树，虚调用原墙体邻接/门框阻挡/Lua编号，再执行2e25b00生成type4相对姿态动作。',
            '重叠门删除一扇时剩余门仍抑制墙端融合；删除最后一扇后墙端恢复原Lua连接件。',
            '有旧融合且新融合被阻挡时，原调用窗口生成模板0清除；无旧融合且新融合失败时不生成动作。',
            '本次删除覆盖不相邻的墙节点不被标脏，不会因统一刷新而错误清除其他墙的外观。'],
        limitations=['场景枚举/资源/动作RID与归一化根仍是明确fixture；未运行Lua VM、物理系统、网络事务或游戏画面。',
            '删除覆盖到801类型的映射复用上轮已验证GetBlockingTid规则；本轮不重复执行动作登记和完整builder构造。',
            '最终调用从26690进入并在267ce停止；不声称执行整个2e26110、后续事务或所有家具算法。',
            '全局单位姿态基于静态初始化；DX12数学仍依赖跨版本53槽强对应，直接IAT未观测。'],
        production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('场景至融合输出报告读回不符')
    print(json.dumps(dict(report=str(output), cases=len(cases), outputs=sum(len(row['outputs']) for row in cases),
        max_scene_steps=max(row['dirty_propagation']['interpreted_instructions'] for row in cases),
        max_output_steps=max(out['interpreted_instructions'] for row in cases for out in row['outputs'])), ensure_ascii=False))
