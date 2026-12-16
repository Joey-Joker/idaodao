"""天龙原Dash字段的LOCAL四点地形位移，复用组合本人Store预约。"""
import math
import time

from native_dungeon_packets import _npc_ground_path, build_npc_walk_speed, build_npc_stop
from native_dungeon_units import position as npc_position


class TianlongDash:
    def __init__(self, combo):
        self.combo = combo
        self.r = combo.r
        self.job = None

    def begin(self, hit):
        if self.job is not None:
            raise ValueError('天龙旧位移尚未清理')
        from native_dungeon_juezhi_combo import rules
        rule = rules()['dash']
        node = hit.source
        origin, wire = npc_position(node, hit.at)
        distance = rule['distance_cm']
        end = (round(origin[0] + math.cos(hit.direction) * distance),
               round(origin[1] + math.sin(hit.direction) * distance), origin[2], origin[3])
        self.job = dict(node=node, actor=node['actor'], origin=tuple(origin), wire=tuple(wire),
            end=end, direction=hit.direction, cast_at=hit.at,
            windup_until=hit.at + rules()['stages']['tianlong_cast']['duration_seconds'],
            ground=None, retry_at=0., path=(), wires=(), step=None, arrived=False,
            seconds=rule['duration_seconds'], ground_proof=None,
            restore_speed=node.get('walk_speed', min(900, int(node['row']['original_definition']['attributes']['nBattleSpeed']))))

    def stop_motion(self, job):
        node = job['node']
        physical, wire = npc_position(node, self.r.clock())
        node.update(physical=physical, wire=wire, step=None, walk_speed=job['restore_speed'])
        return [build_npc_stop(node['actor'], wire, job['direction']),
                build_npc_walk_speed(node['actor'], job['restore_speed'])]

    def cleanup(self):
        job = self.job
        if job is None:
            return []
        if job['ground'] is not None:
            self.r.terrain.cancel_height(job['ground']['ticket'])
        packets = []
        node = job['node']
        if job['step'] is not None and node['step'] is job['step']:
            packets.extend(self.stop_motion(job))
        self.job = None
        return packets

    def prepare_ground(self, now):
        job = self.job
        if job['path']:
            return True
        pending = job['ground']
        if pending is None:
            if now < job['retry_at']:
                return False
            start, end = job['origin'], job['end']
            points = tuple(dict(key=f'juezhi-dash:{self.combo.m.token}:{self.combo.serial}:{i}',
                x=round(start[0] + (end[0] - start[0]) * i / 3),
                y=round(start[1] + (end[1] - start[1]) * i / 3), layer=start[3]) for i in range(4))
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                                            list(points), round(job['wire'][2]))
            if ticket is not None:
                job['ground'] = dict(ticket=ticket, points=points, io_deadline=time.monotonic() + 5.)
            return False
        result = self.r.terrain.take(pending['ticket'])
        if result is None and time.monotonic() < pending['io_deadline']:
            return False
        if result is None:
            self.r.terrain.cancel_height(pending['ticket'])
        job['ground'] = None
        job['retry_at'] = now + 1.
        if result is None or result.get('timeout') or result.get('scene', self.r.scene) != self.r.scene:
            return False
        answers = {row['key']: row for row in result['points'] if row['ok']}
        if len(answers) != len(pending['points']):
            return False
        path, wires = [], []
        for point in pending['points']:
            row = answers.get(point['key'])
            if (row is None or (row['x'], row['y'], row.get('layer', point['layer'])) !=
                    (point['x'], point['y'], point['layer'])
                    or not all(type(row[key]) in (int, float) and math.isfinite(row[key])
                               for key in ('physical_z', 'wire_z'))
                    or not 0 <= round(row['wire_z']) < 2**24):
                return False
            path.append((row['x'], row['y'], row['physical_z'], point['layer']))
            wires.append((row['x'], row['y'], round(row['wire_z']), point['layer']))
        path[0], wires[0] = job['origin'], job['wire']
        job.update(path=tuple(path), wires=tuple(wires), end=path[-1],
                   ground_proof=dict(ticket=pending['ticket'], points=pending['points'], result=result))
        return True

    def _skip(self, reason):
        at = self.r.clock()

        def install():
            packets = self.cleanup()
            self.combo.history.append(dict(kind='impact', at=at, skipped=reason, serial=self.combo.serial))
            self.combo.advance('impact', at)
            return packets

        return self.combo.marker_commit('skip_impact', install)

    def poll(self):
        job, now = self.job, self.r.clock()
        node = job['node']
        if self.combo.m.targets().get(job['actor']) is not node or node['hp'][0] <= 0:
            return self._skip('source_down')
        if job['arrived']:
            return None
        if job['step'] is not None:
            if node['step'] is not job['step']:
                return self._skip('source_path_replaced')
            node['physical'], node['wire'] = npc_position(node, now)
            if now < job['step']['end_at']:
                return []
            self.r.c.scene_cleanup.extend(self.stop_motion(job))
            job['arrived'] = True
            self.r.emit('juezhi_tianlong_arrived', actor=job['actor'], at=now,
                        position=node['physical'], path=job['path'], restored_speed=job['restore_speed'])
            return None
        if node['step'] is not None or tuple(node['physical']) != job['origin']:
            return self._skip('source_moved_during_windup')
        ready = self.prepare_ground(now)
        if now < job['windup_until']:
            return None
        if not ready:
            return []
        lengths = tuple(math.dist(a[:3], b[:3]) for a, b in zip(job['path'], job['path'][1:]))
        distance = sum(lengths)
        speed = round(distance / job['seconds'])
        # 原普通NPC路径包的速度字段为正uint16，超界地形不能截断成虚假路径。
        if not 1 <= speed <= 65535:
            return self._skip('terrain_path_speed_out_of_wire_range')
        packet = _npc_ground_path(job['actor'], job['wires'], job['direction'], speed=speed)
        speed_packet = build_npc_walk_speed(job['actor'], speed)
        requested_at = now

        def install():
            started_at = self.r.clock()
            step = dict(begin=started_at, end_at=started_at + distance / speed,
                        path=job['path'], wires=job['wires'], lengths=lengths)
            node.update(step=step, walk_speed=speed, owned_facing_radians=job['direction'],
                        owned_facing_verified=True, owned_facing_origin='LOCAL original235037 Dash ground route')
            job['step'] = step
            self.r.emit('juezhi_tianlong_move_start', actor=job['actor'], requested_at=requested_at,
                at=started_at, end_at=step['end_at'], path=job['path'], speed=speed,
                policy='LOCAL successful Store starts motion; original Dash distance/duration')
            return [speed_packet, packet]

        return self.combo.marker_commit('move_start', install)

    def contains(self, point):
        job = self.job
        if job is None or not job['arrived']:
            raise ValueError('天龙实际位移尚未到达，不得报价命中')
        if point[3] != job['origin'][3]:
            return False
        from native_dungeon_juezhi_combo import rules
        width = rules()['stages']['impact']['half_width']
        for start, end in zip(job['path'], job['path'][1:]):
            dx, dy = end[0] - start[0], end[1] - start[1]
            length2 = dx * dx + dy * dy
            if not length2:
                continue
            fraction = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length2
            if 0 <= fraction <= 1:
                closest = tuple(start[i] + (end[i] - start[i]) * fraction for i in range(3))
                if math.dist(point[:3], closest) <= width:
                    return True
        return False
