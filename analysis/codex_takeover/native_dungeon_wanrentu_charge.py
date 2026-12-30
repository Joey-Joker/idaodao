"""万人屠的实测地形冲锋和首个碰撞。"""
import math

from native_dungeon_packets import _npc_ground_path, build_npc_stop, build_npc_walk_speed
from native_dungeon_units import position as unit_position


SPEED = 1800
MAX_LENGTH = 8000
PLAYER_RADIUS, PLAYER_HEIGHT = 100, 5000
BARREL_RADIUS, BARREL_HEIGHT = 200, 300


def contact(path, lengths, point, radius, height, start, end):
    """求已扫过区间内首次同时满足水平圆和选高的距离。"""
    offset = 0.
    for a, b, length in zip(path, path[1:], lengths):
        if a[3] == point[3] and length and start <= offset + length and end >= offset:
            x, y = b[0] - a[0], b[1] - a[1]
            square = x * x + y * y
            if square:
                center = ((point[0] - a[0]) * x + (point[1] - a[1]) * y) / square
                lateral = (a[0] + center * x - point[0]) ** 2 + (a[1] + center * y - point[1]) ** 2
                if lateral <= radius * radius:
                    half = math.sqrt((radius * radius - lateral) / square)
                    low = max(0., (start - offset) / length, center - half)
                    high = min(1., (end - offset) / length, center + half)
                    dz = b[2] - a[2]
                    if dz:
                        z = point[2] - a[2]
                        floor, ceiling = sorted(((z - height) / dz, (z + height) / dz))
                        low, high = max(low, floor), min(high, ceiling)
                    elif abs(a[2] - point[2]) > height:
                        offset += length
                        continue
                    if low <= high:
                        return offset + low * length
        offset += length
    return None


class BarrelCharge:
    def __init__(self, owner):
        self.owner, self.r = owner, owner.r
        self.boss = owner.boss
        self.direction = None
        self.query = None
        self.points = None
        self.step = None
        self.outcome = None
        self.checked = 0.

    def aim(self, target):
        x, y, _, layer = self.boss['physical']
        dx, dy = target[0] - x, target[1] - y
        distance = math.hypot(dx, dy)
        self.direction = math.atan2(dy, dx) if distance else self.boss['owned_facing_radians']
        length = max(BARREL_RADIUS, min(MAX_LENGTH, distance + PLAYER_RADIUS))
        ux, uy = math.cos(self.direction), math.sin(self.direction)
        self.points = [dict(key=f'wrt-rush:{i}', x=round(x + ux * length * i / 4),
                            y=round(y + uy * length * i / 4), layer=layer)
                       for i in range(1, 5)]

    def ground(self, now):
        r = self.r
        if self.query is None:
            until = now + 3
            ticket = r.terrain.request(r.scene, self.owner.actor, self.owner.map_id, self.points,
                                       self.boss['wire'][2])
            if ticket is not None:
                self.query = ticket, until
            return None
        ticket, until = self.query
        reply = r.terrain.take(ticket)
        if reply is None:
            if now >= until:
                r.terrain.cancel_height(ticket)
                self.query = None
            return None
        self.query = None
        points = {p['key']: p for p in reply['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}
        if len(points) != len(self.points):
            return None
        return [points[p['key']] for p in self.points]

    def launch(self, ground, now):
        boss = self.boss
        path, wires = [boss['physical']], [boss['wire']]
        for p in ground:
            path.append((p['x'], p['y'], p['physical_z'], p['layer']))
            wires.append((p['x'], p['y'], p['wire_z'], p['layer']))
        lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
        self.step = dict(begin=now, end_at=now + sum(lengths) / SPEED, path=path, wires=wires, lengths=lengths)
        boss.update(step=self.step, owned_facing_radians=self.direction, owned_facing_verified=True,
                    owned_facing_origin='万人屠点名冲锋的地形确认路径')
        return [build_npc_walk_speed(boss['actor'], SPEED),
                _npc_ground_path(boss['actor'], wires, self.direction, speed=SPEED)]

    def poll(self, target, now):
        if self.outcome is not None:
            return [], self.outcome
        if self.step is None:
            if self.points is None:
                if target[3] != self.boss['physical'][3]:
                    return [], (False, None)
                self.aim(target)
            ground = self.ground(now)
            if ground is None:
                return [], None
            return self.launch(ground, now), self.outcome
        step = self.step
        end = sum(step['lengths'])
        scanned = min(end, (min(now, step['end_at']) - step['begin']) * SPEED)
        if now >= step['end_at']:
            scanned = end
        impact = contact(step['path'], step['lengths'], target, PLAYER_RADIUS, PLAYER_HEIGHT,
                         self.checked, scanned)
        powder_hits = []
        for barrel in self.owner.barrels.values():
            if barrel.kind == 2:
                struck = contact(step['path'], step['lengths'], barrel.position, BARREL_RADIUS, BARREL_HEIGHT,
                                 self.checked, scanned)
                if struck is not None:
                    powder_hits.append((struck, barrel.slot, barrel))
        powder = min(powder_hits, default=None)
        if powder is not None and (impact is None or powder[0] <= impact):
            self.freeze(step['begin'] + powder[0] / SPEED)
            self.outcome = False, powder[2]
        elif impact is not None:
            self.freeze(step['begin'] + impact / SPEED)
            self.outcome = True, None
        elif scanned == end:
            self.freeze(step['end_at'])
            self.outcome = False, None
        self.checked = scanned
        return [], self.outcome

    def freeze(self, at):
        boss = self.boss
        boss['physical'], boss['wire'] = unit_position(boss, at)
        boss['step'] = None

    def clear(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        if self.step is None:
            return []
        self.freeze(self.r.clock())
        boss = self.boss
        base_speed = int(boss['row']['original_definition']['attributes']['nBattleSpeed'])
        self.step = None
        return [build_npc_stop(boss['actor'], boss['wire'], self.direction),
                build_npc_walk_speed(boss['actor'], base_speed)]
