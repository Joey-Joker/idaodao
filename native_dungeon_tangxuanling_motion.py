"""唐玄灵木桩约束已核实的物理路径，并按同段比例保留线上高度。"""
import copy
import math
import struct


def controller(owner):
    from native_dungeon_tangxuanling import Tangxuanling
    m = getattr(owner, 'document_mechanics', None)
    return m if type(m) is Tangxuanling and m.active() else None


def constrain(owner, physical_path, wire_path):
    m = controller(owner)
    if m is None:
        return tuple(physical_path), tuple(wire_path)
    if len(physical_path) != len(wire_path) or len(physical_path) < 2:
        raise ValueError('唐玄灵移动需要成对的完整物理/线上路径')
    for physical, wire in zip(physical_path, wire_path):
        if len(physical) != 4 or len(wire) != 4 or physical[3] != wire[3] or any(abs(physical[i]-wire[i])>=1 for i in(0,1)):
            raise ValueError('唐玄灵物理/线上路径XY或层不一致')
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in (*physical[:3], *wire[:3])):
            raise ValueError('唐玄灵路径坐标无效')
    physical_path = tuple(tuple(p) for p in physical_path)
    wire_path = tuple(tuple(p) for p in wire_path)
    clipped = m.constrain_movement(physical_path)
    wires = list(wire_path[:len(clipped)])
    for i in range(1, len(clipped)):
        if clipped[i] == physical_path[i]:
            continue
        a, b = physical_path[i - 1], physical_path[i]
        axis = max(range(3), key=lambda j: abs(b[j] - a[j]))
        fraction = (clipped[i][axis] - a[axis]) / (b[axis] - a[axis])
        wa, wb = wire_path[i - 1], wire_path[i]
        wires[i] = tuple(wa[j] + (wb[j] - wa[j]) * fraction for j in range(3)) + (wa[3],)
    return clipped, tuple(wires)


def movement_request(owner, mid, inner):
    if mid not in (4, 12) or controller(owner) is None:
        return None
    movement = owner.c.movement
    probe = copy.copy(movement)
    probe.observe(mid, inner)
    if mid == 4:
        count = struct.unpack_from('>i', inner, 28)[0]
        if not count:
            return None
        reported = tuple(struct.unpack_from('>iiiB', inner, 32 + i * 13) for i in range(count))
    else:
        reported = (probe.position,)
    from native_entry_motion import sample
    scope = (owner.mall.actor, owner.context['map_id'], owner.scene, owner.instance)
    actual = sample(owner, scope)
    wire = tuple(actual['position'])
    physical = tuple(actual['physical_position']) + (wire[3],)
    factor = actual.get('z_factor')
    if factor not in (1, 2):
        ratio = physical[2] / wire[2] if wire[2] else None
        factor = next((v for v in (1, 2) if ratio is not None and abs(ratio - v) < .01), None)
        if factor is None:
            raise ValueError('唐玄灵移动缺少真实物理/线上高度比例')
    wire_path = (wire, *reported)
    physical_path = (physical, *(tuple(p[:2]) + (physical[2] + (p[2] - wire[2]) * factor, p[3]) for p in reported))
    if any(p[3] != physical[3] for p in physical_path):
        blocked = True
    else:
        checked, _ = constrain(owner, physical_path, wire_path)
        blocked = checked != physical_path
    if not blocked:
        return None
    from native_raid_actor_protocol import build_stop
    # 停在实际采样位置；被裁掉的未来端点不是到达证据，也不写MovementState。
    return [build_stop(owner.mall.actor, tuple(round(v) for v in wire), 0.)]
