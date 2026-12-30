"""原附着帧缓存的根选择、物理回查和真实树比较；分配容器明确为fixture。"""
from hashlib import sha256
from itertools import permutations
import json
from math import sqrt
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import OUTPUT
from static.mall.inspect_villa_attachment_frame_20261202 import entity, info_bytes, fixture, put_bytes
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted


FUNCTIONS = [function_evidence(address) for address in (0x2E223C0, 0x2E252F0, 0xA71A80, 0xA7C2A0)]


def probe(order, ray_kind, use_floor, inherit, fallback, missing_root):
    roots = (0x7300000000000001, 0xF300000000000004, 0x7300000000000007)
    half = sqrt(.5)
    rotations = ((0., 0., 0., 1.), (half, 0., 0., half), (.5, -.5, .5, .5))
    infos, objects = {}, []
    for index, root in enumerate(roots):
        if not missing_root:
            infos[root] = entity(root, position=(100.+index, 200.-index, 300.+index), rotation=rotations[index])
        floor_rid, helper = 0x7100000000000001+index, 0x7200000000000001+index
        infos[floor_rid] = entity(floor_rid, template=(501, 509, 510)[index], parent=root)
        selected = floor_rid if use_floor else root
        infos[helper] = entity(helper, parent=selected)
        for copy in range(2):
            objects.append(entity(0x7E00000000000001+index*2+copy, template=801,
                parent=helper if inherit else selected, inherit=inherit,
                position=(17.+copy, 23.+index, 29.-copy), rotation=rotations[(index+copy)%3]))
    cpu, root_cache, modeled, root_events, _ = fixture(infos, fallback=tuple(infos) if fallback else ())
    manager, input_info, result_iterator = OUTPUT+0x30000, OUTPUT+0x40000, OUTPUT+0x50000
    tree = manager+8
    nodes, frames, allocations, physics_events, operations = {}, {}, [], [], []
    stack = cpu.get('rsp')
    context = {}
    cpu.write(tree, tree, 8)
    cpu.write(tree+8, tree, 8)
    def allocate_frame_node():
        key_pointer = cpu.read(cpu.get('rsp')+0x20, 8)
        rid = cpu.read(key_pointer, 8)
        if rid in nodes:
            raise ValueError('已有附着帧仍重新分配')
        node = OUTPUT+0x60000+len(nodes)*0x100
        nodes[rid] = node
        cpu.write(node+0x20, rid, 8)
        def build(keys, parent):
            if not keys:
                return 0
            pivot = len(keys)//2
            current = nodes[keys[pivot]]
            cpu.write(current, build(keys[pivot+1:], current), 8)
            cpu.write(current+8, build(keys[:pivot], current), 8)
            cpu.write(current+0x10, parent, 8)
            return current
        ordered = sorted(nodes)
        cpu.write(tree, nodes[ordered[-1]], 8)
        cpu.write(tree+8, nodes[ordered[0]], 8)
        cpu.write(tree+0x10, build(ordered, tree), 8)
        destination = cpu.get('rdx')
        cpu.write(destination, node, 8)
        cpu.put('rax', destination)
        allocations.append(rid)
    def physics():
        root, index, copy, kind = (context[key] for key in ('root', 'index', 'copy', 'ray'))
        parameters = struct.unpack('<6f', cpu.bytes(cpu.get('rdx'), 24))
        plane = 2+copy
        pose = (700.+index+copy*100, 800.-index, 900.+copy, *rotations[(index+copy+1)%3])
        physics_events.append(dict(root=root, copy=copy, kind=kind, origin=parameters[:3],
            direction=parameters[3:], fixture_plane=plane, fixture_pose=pose))
        if kind != 'miss':
            target = cpu.get('r9')
            cpu.write(target, root if kind == 'same' else root+100, 8)
            cpu.write(target+0x10, plane, 4)
            put_bytes(cpu, target+0x14, struct.pack('<7f', *pose))
        cpu.put('eax', int(kind != 'miss'))
    modeled.update({0x2E223DB: lambda: cpu.put('rax', root_cache),
                    0x2E22452: lambda: cpu.put('rax', OUTPUT+0x14000),
                    0x2E224E1: allocate_frame_node, 0x2E221A3: physics,
                    0x2E22515: lambda: cpu.put('rax', result_iterator), 0x2E2252F: lambda: None})
    for copy in range(2):
        for index in order:
            root = roots[index]
            row = objects[index*2+copy]
            # 失败不应形成负缓存：第二轮明确提供可命中的物理帧重试。
            kind = 'same' if copy and root not in frames else ray_kind
            context.update(root=root, index=index, copy=copy, ray=kind)
            put_bytes(cpu, input_info, info_bytes(row))
            cpu.put('rsp', stack)
            cpu.write(stack, 0, 8)
            cpu.reg.update(rcx=manager, rdx=input_info)
            events_before = len(physics_events)
            steps_before = cpu.steps
            sites = interpreted(cpu, 0x2E223C0, modeled)
            cached = root in frames
            expected_success = cached or kind == 'same' or not missing_root
            if bool(cpu.get('al')) != expected_success or len(physics_events)-events_before != int(not cached):
                raise ValueError(('原附着帧缓存返回/物理次数不符', root, copy, cached, kind, operations))
            if expected_success and not cached:
                event = physics_events[-1]
                if kind == 'same':
                    pose = event['fixture_pose']
                else:
                    pose = (*infos[root]['position'], *infos[root]['rotation'])
                frames[root] = struct.pack('<i7f', 0 if kind == 'miss' else event['fixture_plane'], *pose)
            if set(nodes) != set(frames):
                raise ValueError('失败的帧查询进入了缓存')
            for rid, raw in frames.items():
                if cpu.bytes(nodes[rid]+0x28, 32) != raw:
                    raise ValueError(('原缓存帧被错误覆盖', root, rid, copy))
            operations.append(dict(root=root, object_rid=row['rid'], copy=copy, ray_kind=kind,
                previously_cached=cached, success=expected_success, physics_calls=len(physics_events)-events_before,
                allocation_count=len(allocations), modeled_sites=sites, interpreted_instructions=cpu.steps-steps_before))
    lookups = []
    for root in (*roots, 0, 0xFFFFFFFFFFFFFFFF):
        before = {rid: cpu.bytes(address+0x28, 32) for rid, address in nodes.items()}
        cpu.put('rsp', stack)
        cpu.write(stack, 0, 8)
        cpu.reg.update(rcx=tree, rdx=root)
        sites = interpreted(cpu, 0x2E252F0, modeled)
        expected = nodes[root]+0x28 if root in nodes else 0
        if cpu.get('rax') != expected or any(cpu.bytes(nodes[rid]+0x28, 32) != raw for rid, raw in before.items()):
            raise ValueError(('原附着帧树查询错误', root, cpu.get('rax'), expected))
        lookups.append(dict(root=root, found=bool(expected), modeled_sites=sites))
    calls = {row[1] for row in cpu.calls}
    if not {'0xa71a80', '0xa7c2a0'} <= calls:
        raise ValueError('未执行原unsigned根键比较')
    return dict(order=order, ray_kind=ray_kind, parent_is_floor=use_floor, flag_0x63=inherit,
        scene_fallback_fixture=fallback, roots_absent_from_entity_table=missing_root, operations=operations,
        frame_hex={hex(rid): raw.hex() for rid, raw in frames.items()}, allocations=allocations,
        physics_events=physics_events, root_lookup_events=root_events, cached_root_queries=lookups,
        interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    probes = [probe(order, ray, floor, inherit, fallback, missing) for order in permutations(range(3))
              for ray in ('same', 'miss', 'mismatch') for floor in (False, True)
              for inherit in (False, True) for fallback in (False, True) for missing in (False, True)]
    source = Path(__file__).with_name('villa_attachment_frame_contract_20261202.json')
    output = Path(__file__).with_name('villa_frame_cache_contract_20261202.json')
    report = dict(schema='villa-frame-cache-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        previous_contract=dict(path=str(source), sha256=sha256(source.read_bytes()).hexdigest()),
        functions=FUNCTIONS, probes=probes,
        observations=['原2e223c0以归一化后的根RID查附着帧树；同根第一次成功的帧保持不变，后续同根对象不再作物理查询。',
            '缓存包含第一次成功帧的完整plane/XYZ/quaternion，不能假定每件家具都单独更新同根附着帧。',
            '物理不命中且指定根不存在时不产生负缓存；之后同根命中可以成功重试。',
            '三个不同根及最高位为1的根精确隔离，原a71a80/a7c2a0使用无符号64位比较，完整树查询执行原指令。',
            '父级地皮501/509/510及+0x63路径经原根选择/归一化串到帧缓存；命中和回查语义保留既有物理帧规则。'],
        limitations=['注册表/共享句柄/根选择缓存/配置成员查询/物理射线为已声明fixture；根选择、实体表遍历、帧获取和帧树查找解释原指令。',
            '2e50300的分配和树平衡为显式容器fixture，只证明调用键和原读写/比较，不声称执行原分配器。',
            '尚未证明此缓存的真实批次生命周期、失效触发或跨根坐标重映射；不把第一次命中帧解释为跨会话永久帧。',
            '未启动游戏或修改生产代码/正式角色档。'], production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('附着帧缓存producer读回不符')
    print(json.dumps(dict(report=str(output), probes=len(probes),
        operations=sum(len(row['operations']) for row in probes), max_steps=max(row['interpreted_instructions'] for row in probes)), ensure_ascii=False))
