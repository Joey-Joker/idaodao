"""魏无牙遭遇中大宫主仿制体的四档毒素破裂。"""
from functools import lru_cache
import json
import math
from pathlib import Path

from native_buff_protocol import build_buff_add, build_buff_remove


CLONE = 'clone:0'


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/yihua_weiwuya_rupture.json').read_bytes())


def validate_saved(state):
    phase = state.get('rupture')
    clone = state['nodes'].get(CLONE)
    if phase is None:
        if clone is not None:
            raise ValueError('毒素破裂仿制体缺少阶段记录')
        return
    if (type(phase) is not dict or set(phase) != {'stage', 'at_ms', 'band', 'ready_ms'}
            or phase['stage'] not in ('waiting', 'fighting', 'circle', 'finished', 'dead')
            or type(phase['band']) is not int or not 0 <= phase['band'] < len(resources()['bands'])
            or any(type(phase[key]) is not int or phase[key] < 0 for key in ('at_ms', 'ready_ms'))
            or (clone is not None) != (phase['stage'] in ('fighting', 'circle', 'finished'))):
        raise ValueError('毒素破裂阶段与仿制体身份不符')


class PoisonRupture:
    def __init__(self, mechanic):
        self.m = mechanic
        self.rule = resources()
        self.spawn_installed_ms = self.band_installed_ms = self.hit_installed_ms = 0
        self.shown_buff = None

    @property
    def saved(self):
        return self.m.saved.get('rupture')

    def spawn(self):
        m = self.m
        p = self.rule['maps'][str(m.r.context['map_id'])]['position']
        points = [dict(key=CLONE, x=p[0], y=p[1], layer=m.boss['physical'][3])]
        ground = m.ground('clone', points, round(m.boss['wire'][2]))
        if ground is None:
            return []

        def change(ctx, state):
            m.stage_node(ctx, state, CLONE, ground[CLONE])
            state['rupture']['stage'] = 'fighting'

        return m.marker('wei_clone_arrives', change)

    def band(self):
        return self.rule['bands'][self.saved['band']]

    def band_end(self):
        return max(self.saved['at_ms'], self.band_installed_ms) + self.band()['duration_ms']

    def advance(self, index, at):
        m = self.m
        finished = index == len(self.rule['bands'])

        def change(ctx, state):
            phase = state['rupture']
            if finished:
                phase['stage'] = 'finished'
            else:
                phase.update(stage='circle', band=index, at_ms=m.ms(at), ready_ms=m.ms(at))

        def install():
            self.band_installed_ms = m.ms()
            if index == 0:
                return m.r._notice('大宫主仿制体开始引爆鼠毒，远离向外扩张的毒区。')
            return []

        return m.marker('wei_rupture_ended' if finished else 'wei_rupture_band', change, install)

    def eligible(self, node, point, at):
        now = self.m.ms(at)
        if (self.saved['stage'] != 'circle' or now >= self.band_end()
                or now < max(self.saved['ready_ms'], self.hit_installed_ms + self.rule['interval_ms'])):
            return False
        x, y, z, layer = node['physical']
        band = self.band()
        return (point[3] == layer and abs(point[2] - z) <= band['height_cm']
                and math.hypot(point[0] - x, point[1] - y) <= band['radius_cm'])

    def poll(self, point, at):
        m, phase = self.m, self.saved
        now = m.ms(at)
        if phase is None:
            hp, maximum = m.boss['hp']
            if not m.boss['aggro'] or hp * 100 <= maximum * self.rule['start_hp_low']:
                return []

            def change(ctx, state):
                state['rupture'] = dict(stage='waiting', at_ms=now, band=0, ready_ms=0)

            def install():
                self.spawn_installed_ms = m.ms()
                return []

            return m.marker('wei_clone_queued', change, install)
        if phase['stage'] == 'waiting':
            since = max(phase['at_ms'], self.spawn_installed_ms)
            return self.spawn() if now >= since + self.rule['spawn_ms'] else []
        if phase['stage'] == 'dead':
            return []
        spec = m.saved['nodes'][CLONE]
        actor = spec['actor']
        hp, maximum = m.r.context['hp'][str(actor)]
        if hp == 0:
            from native_dungeon_weiwuya import retire

            def change(ctx, state):
                retire(ctx, state, (CLONE,))
                state['rupture']['stage'] = 'dead'

            return m.marker('wei_clone_defeated', change)
        if phase['stage'] == 'fighting':
            if maximum * self.rule['start_hp_low'] < hp * 100 <= maximum * self.rule['start_hp_high']:
                return self.advance(0, at)
        if phase['stage'] == 'circle':
            if now >= self.band_end():
                return self.advance(phase['band'] + 1, at)
            node = m.nodes[actor]
            if self.eligible(node, point, at):
                return m.hit('rupture', node, point, at)
        return []

    def clear_buff(self):
        if self.shown_buff is None:
            return []
        actor, buff, _ = self.shown_buff
        self.shown_buff = None
        return [build_buff_remove(actor, buff, buff)]

    def buff_packets(self):
        phase = self.saved
        now = self.m.ms()
        if phase is None or phase['stage'] != 'circle' or now >= self.band_end():
            return self.clear_buff()
        actor = self.m.saved['nodes'][CLONE]['actor']
        if actor not in self.m.nodes:
            return self.clear_buff()
        buff, end = self.band()['buff'], self.band_end()
        value = (actor, buff, end)
        if self.shown_buff == value:
            return []
        packets = self.clear_buff()
        self.shown_buff = value
        return packets + [build_buff_add(actor, buff, actor, buff, end - now)]

    def snapshot(self):
        phase = self.saved
        if phase is None or phase['stage'] != 'circle':
            return None
        band = self.band()
        return dict(band=phase['band'] + 1, radius_cm=band['radius_cm'],
                    remaining_ms=max(0, self.band_end() - self.m.ms()))
