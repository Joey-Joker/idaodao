"""万人屠59%绿圈撞桶、蓝圈驱雾。"""
import copy

from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_units import position as unit_position
from native_dungeon_wanrentu_mist import FOG, SOBER_MS


THRESHOLD, PERIOD = 59, 5000
# 本图没有同名圈，借用XHC表的绿色、蓝色必经点的 HUAN_GREEN / HUAN_BLUE。
GREEN, BLUE, CLEANSE = 43404, 43406, 59591


def validate_rings(progress):
    ring = progress['rings']
    if (progress.get('reprise', {}).get('stage') != 'cycle'
            or type(ring) is not dict or set(ring) != {'color', 'due', 'used', 'ready'}
            or type(ring['color']) is not int or ring['color'] not in (GREEN, BLUE)
            or type(ring['due']) is not int or ring['due'] < PERIOD or type(ring['used']) is not bool
            or type(ring['ready']) is not bool or not ring['ready'] and (ring['used'] or ring['color'] == BLUE)):
        raise ValueError('万人屠绿蓝圈进度不符')


class WanRings:
    def __init__(self, cycle):
        self.cycle, self.m = cycle, cycle.m
        self.shown = None
        self.fog = False

    @property
    def saved(self):
        return self.m.progress.get('rings')

    def floor(self, life, maximum):
        return min(life, maximum * THRESHOLD // 100) if self.saved is None else 0

    def poll(self, point, now):
        m, cycle = self.m, self.cycle
        hp, maximum = m.boss['hp']
        ring, wall = self.saved, m.wall_ms()
        if ring is None and hp > maximum * THRESHOLD // 100:
            return []
        if ring is None or wall >= ring['due']:
            color = GREEN if ring is None or ring['color'] == BLUE else BLUE
            ready = color == BLUE or not any(b.kind != 2 for b in m.nearby(point))
            next_ring = dict(color=color, due=wall + PERIOD, used=False, ready=ready)
            if color == BLUE:
                packets = m.mist.install(point, rings=next_ring, dose=max(1, m.mist.dose), expires=wall + SOBER_MS)
            else:
                draft = copy.deepcopy(m.r.store.state)
                draft.travel['instance']['wanrentu']['rings'] = next_ring
                packets = m.reprise.commit(draft, 'green')
            return [] if packets is None else packets + self.sync(wall)
        if ring['used'] or m.mounted is not None:
            return self.sync(wall)
        if ring['color'] == GREEN:
            near = any(b.kind != 2 for b in m.nearby(point))
            if not ring['ready']:
                if not near and m.barrels:
                    draft = copy.deepcopy(m.r.store.state)
                    draft.travel['instance']['wanrentu']['rings']['ready'] = True
                    return (m.reprise.commit(draft, 'green-ready') or []) + self.sync(wall)
                return self.sync(wall)
            if not near or m.reprise.weak_until() > wall or cycle.skill is not None and now >= cycle.due:
                return self.sync(wall)
            draft = copy.deepcopy(m.r.store.state)
            if cycle.skill is not None:
                cycle.advance(draft)
            progress = draft.travel['instance']['wanrentu']
            progress['rings']['used'] = True
            progress['reprise']['until'] = wall + PERIOD
            packets = m.reprise.commit(draft, 'green-hit')
            if packets is None:
                return []
            if cycle.skill is not None:
                packets.extend(cycle.finish(0x200))
            packets.extend(m.r._notice('绿圈撞桶成功，万人屠虚弱5秒。'))
        else:
            if not inside_radius(unit_position(m.boss, now)[0], point, 200):
                return self.sync(wall)
            packets = m.mist.install(point, rings=dict(ring, used=True), dose=0, expires=0)
            if packets is None:
                return []
            packets.extend([build_buff_add(m.actor, CLEANSE, m.actor, CLEANSE, 1000),
                            *m.r._notice('蓝圈已驱散酒雾，醉意解除。')])
        return packets + self.sync(wall)

    def sync(self, wall, *, clear=False):
        m = self.m
        ring = None if clear else self.saved
        active = (ring['color'], ring['due']) if ring is not None and not ring['used'] else None
        packets = []
        if active != self.shown:
            if self.shown is not None:
                packets.append(build_buff_remove(m.actor, self.shown[0], self.shown[0]))
            if active is not None:
                color, due = active
                hint = ('绿圈！下桶后从圈外撞向空桶或酒桶，可令万人屠虚弱。' if color == GREEN
                        else '蓝圈！下桶后走到万人屠身边2米内驱散酒雾，撞桶无效。')
                packets.extend([build_buff_add(m.actor, color, m.boss['actor'], color, due - wall),
                                *m.r._notice(hint)])
            self.shown = active
        fog = not clear and bool(m.mist.dose)
        if self.fog != fog:
            actor = m.boss['actor']
            packets.append(build_buff_add(actor, FOG, actor, FOG, 0, run_forever=True) if fog
                           else build_buff_remove(actor, FOG, FOG))
            self.fog = fog
        return packets
