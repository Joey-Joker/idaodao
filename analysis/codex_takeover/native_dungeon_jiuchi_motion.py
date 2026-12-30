"""久蚩风缚/冰冻阻断与离线技能路径预算；不预测或保存实际到达。

技能路径以原3D长度作为一次归一预算，水圈内消耗两倍预算。此规则
不是原生速度/时长还原；普通4/C的水圈半速由角色速度投影负责。
"""
import copy
import math
import struct


POLICY = 'offline-jiuchi-owned-path-normalized-budget-v1'


def controller(owner):
    from native_dungeon_jiuchi import Jiuchi
    m = getattr(owner, 'document_mechanics', None)
    return m if type(m) is Jiuchi and m.active() else None


def constrain_native(owner, packet, result):
    """原阶段鉴权后阻断尚未发送的45/55；不改已付费事务或推断路径。"""
    m = controller(owner)
    if result is None or m is None or not m.bind and m.ice is None:
        return result
    return dict(result, packet=packet, issued_motion=False, document_motion_blocked=True,
                reason='Jiuchi control prevents native displacement')


def constrain(owner, physical_path, wire_path):
    m = controller(owner)
    if m is None:
        return tuple(physical_path), tuple(wire_path)
    if len(physical_path) != len(wire_path) or not physical_path:
        raise ValueError('久蚩移动需要成对的非空物理/线上路径')
    for physical, wire in zip(physical_path, wire_path):
        if len(physical) != 4 or len(wire) != 4:
            raise ValueError('久蚩移动点需要XYZ和层')
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in (*physical[:3], *wire[:3])):
            raise ValueError('久蚩路径坐标无效')
        if type(physical[3]) is not int or not 0 <= physical[3] <= 255 or physical[3] != wire[3] or type(wire[3]) is not int:
            raise ValueError('久蚩物理/线上路径层无效或不一致')
        if any(abs(physical[i] - wire[i]) >= 1 for i in (0, 1)):
            raise ValueError('久蚩物理/线上路径XY不一致')
        if physical[3] != physical_path[0][3]:
            raise ValueError('久蚩位移不可跨层')
    physical_path = tuple(tuple(p) for p in physical_path)
    wire_path = tuple(tuple(p) for p in wire_path)
    lengths = tuple(math.dist(a[:3], b[:3]) for a, b in zip(physical_path, physical_path[1:]))
    if any(length == 0 and wire_path[i] != wire_path[i + 1] for i, length in enumerate(lengths)):
        raise ValueError('久蚩零长物理段不能改变线上坐标')
    if len(physical_path) == 1:
        return physical_path, wire_path
    water = m.world is not None and m.world['kind'] == 'water' and not m.world_clear
    if not m.bind and m.ice is None and not water:
        return physical_path, wire_path
    clipped = m.movement_limit(physical_path, elapsed=1., speed=math.fsum(lengths))
    wires = [wire_path[0]]
    segment = 0
    begin_distance = 0.
    end_distance = lengths[0]
    traveled = 0.
    for before, point in zip(clipped, clipped[1:]):
        traveled += math.dist(before[:3], point[:3])
        # movement_limit可在同一原段内插入多个水圈边界点，按沿程定位原段。
        while segment < len(lengths) - 1 and traveled >= end_distance:
            begin_distance = end_distance
            segment += 1
            end_distance += lengths[segment]
        fraction = 0. if lengths[segment] == 0 else min(1., max(0., (traveled - begin_distance) / lengths[segment]))
        a, b = wire_path[segment:segment + 2]
        wires.append(tuple(a[i] + (b[i] - a[i]) * fraction for i in range(3)) + (a[3],))
    return clipped, tuple(wires)


def movement_request(owner, mid, inner):
    m = controller(owner)
    if mid not in (4, 12) or m is None:
        return None
    probe = copy.copy(owner.c.movement)
    probe.observe(mid, inner)
    if not m.bind and m.ice is None or mid == 4 and struct.unpack_from('>i', inner, 28)[0] == 0:
        return None
    from native_entry_motion import sample
    from native_raid_actor_protocol import build_stop
    actual = sample(owner, m.scope())
    # 后续路径点是未来目标；阻断时只发当前真实sample的STOP，不改MovementState。
    return [build_stop(owner.mall.actor, tuple(round(v) for v in actual['position']), 0.)]
