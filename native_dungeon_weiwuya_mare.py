"""止戈移花宫马傀儡的锁链点名和横扫。"""
from functools import lru_cache
import json
import math
from pathlib import Path

from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import build_cast_visual_probe


MARE = 'mare:0'


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/yihua_weiwuya_mare.json').read_bytes())


def validate_saved(state):
    order = state.get('mare')
    placed = MARE in state['nodes']
    if order is None:
        if placed:
            raise ValueError('马傀儡缺少锁链阶段记录')
        return
    if type(order) is not dict or set(order) != {'stage', 'mark_ms', 'windup_ms'}:
        raise ValueError('马傀儡锁链存档字段不符')
    stage, mark, windup = order['stage'], order['mark_ms'], order['windup_ms']
    if (stage not in ('ready', 'marked', 'windup', 'spent', 'dead')
            or placed != (stage != 'dead')
            or (mark is not None) != (stage in ('marked', 'windup', 'spent'))
            or (windup is not None) != (stage in ('windup', 'spent'))
            or mark is not None and (type(mark) is not int or mark < 0)
            or windup is not None and (type(windup) is not int or windup < mark)):
        raise ValueError('马傀儡锁链阶段或时序不符')


def within(node, point, shape):
    x, y, z, layer = node['physical']
    return (point[3] == layer and abs(point[2] - z) <= shape['height_cm']
            and math.hypot(point[0] - x, point[1] - y) <= shape['radius_cm'])


class PuppetMare:
    def __init__(self, mechanic):
        self.m = mechanic
        self.rule = resources()
        self.mark_installed_ms = self.windup_installed_ms = 0
        self.shown = {}

    @property
    def saved(self):
        return self.m.saved.get('mare')

    def spawn(self):
        m = self.m
        x, y = self.rule['maps'][str(m.r.context['map_id'])]['position']
        points = [dict(key=MARE, x=x, y=y, layer=m.boss['physical'][3])]
        ground = m.ground('mare', points, round(m.boss['wire'][2]))
        if ground is None:
            return []

        def change(ctx, state):
            m.stage_node(ctx, state, MARE, ground[MARE])
            state['mare'] = dict(stage='ready', mark_ms=None, windup_ms=None)

        return m.marker('wei_mare_arrives', change)

    def visual(self, node, skill, target=0):
        r = self.m.r
        r.flow = (r.flow + 1) & 65535
        return build_cast_visual_probe(skill, node['actor'], r.flow, routine=0x101, target=target)

    def mark(self, node, at):
        m = self.m

        def change(ctx, state):
            state['mare'].update(stage='marked', mark_ms=m.ms(at), windup_ms=None)

        def install():
            self.mark_installed_ms = m.ms()
            return [self.visual(node, self.rule['mark']['skill'], m.r.mall.actor),
                    *m.r._notice('马傀儡锁链点名，离开它周围6.5米躲避横扫。')]

        return m.marker('wei_mare_mark', change, install)

    def windup(self, node, at):
        m = self.m

        def change(ctx, state):
            state['mare'].update(stage='windup', windup_ms=m.ms(at))

        def install():
            self.windup_installed_ms = m.ms()
            return [self.visual(node, self.rule['windup']['skill'], node['actor']),
                    self.visual(node, self.rule['sweep']['damage']['id'])]

        return m.marker('wei_mare_windup', change, install)

    def mark_start(self):
        return max(self.saved['mark_ms'], self.mark_installed_ms)

    def sweep_at(self):
        return max(self.saved['windup_ms'], self.windup_installed_ms) + self.rule['windup']['duration_ms']

    def eligible(self, node, point, at):
        return (self.saved['stage'] == 'windup' and self.m.ms(at) >= self.sweep_at()
                and within(node, point, self.rule['sweep']))

    def poll(self, point, at):
        m, order = self.m, self.saved
        if order is None:
            return self.spawn() if m.boss['aggro'] else []
        stage = order['stage']
        if stage == 'dead':
            return []
        actor = m.saved['nodes'][MARE]['actor']
        if m.r.context['hp'][str(actor)][0] == 0:
            from native_dungeon_weiwuya import retire

            def change(ctx, state):
                retire(ctx, state, (MARE,))
                state['mare'].update(stage='dead', mark_ms=None, windup_ms=None)

            return m.marker('wei_mare_defeated', change)
        node = m.nodes[actor]
        now = m.ms(at)
        if stage in ('ready', 'spent'):
            if stage == 'spent' and now < self.mark_start() + self.rule['mark']['cooldown_ms']:
                return []
            return self.mark(node, at) if within(node, point, self.rule['mark']) else []
        if stage == 'marked':
            due = self.mark_start() + self.rule['windup']['delay_ms']
            return self.windup(node, at) if now >= due else []
        if now < self.sweep_at():
            return []
        if self.eligible(node, point, at):
            return m.hit('mare_sweep', node, point, at)
        return m.marker('wei_mare_evaded', lambda ctx, state: state['mare'].update(stage='spent'))

    def project_buffs(self, desired, now):
        packets = []
        for (actor, buff), previous in self.shown.items():
            if desired.get((actor, buff)) != previous:
                packets.append(build_buff_remove(actor, buff, buff))
        for (actor, buff), (source, end) in desired.items():
            if self.shown.get((actor, buff)) != (source, end):
                packets.append(build_buff_add(actor, buff, source, buff, end - now))
        self.shown = desired
        return packets

    def clear_buffs(self):
        return self.project_buffs({}, self.m.ms())

    def buff_packets(self):
        m, order = self.m, self.saved
        now = m.ms()
        desired = {}
        if order is not None and order['mark_ms'] is not None:
            actor = m.saved['nodes'][MARE]['actor']
            if actor in m.nodes:
                end = self.mark_start() + self.rule['mark']['duration_ms']
                if now < end:
                    desired[(m.r.mall.actor, self.rule['mark']['buff'])] = (actor, end)
                if order['stage'] == 'windup' and now < self.sweep_at():
                    desired[(actor, self.rule['windup']['buff'])] = (actor, self.sweep_at())
        return self.project_buffs(desired, now)

    def snapshot(self):
        order = self.saved
        if order is None or order['mark_ms'] is None:
            return None
        now = self.m.ms()
        marked = max(0, self.mark_start() + self.rule['mark']['duration_ms'] - now)
        windup = max(0, self.sweep_at() - now) if order['stage'] == 'windup' else None
        if marked or windup is not None:
            return dict(marked_ms=marked, sweep_ms=windup, radius_cm=self.rule['sweep']['radius_cm'])
        return None
