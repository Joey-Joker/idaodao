"""开场相思暗缚与单人锁链锚点。"""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_barrier_geometry import region
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_units import position as npc_position
from native_dungeon_zhangjing_trail import ground_point, location
from npc_protocol import build_npc_leave


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/yihua_zhangjing_chain.json').read_bytes())


def initial():
    return dict(casts=0, ready_ms=0, event=None)


def cancel_event(state):
    if 'chain' in state:
        state['chain']['event'] = None


def validate_saved(chain, phase):
    if chain is None:
        return
    if (type(chain) is not dict or set(chain) != {'casts', 'ready_ms', 'event'}
            or type(chain['casts']) is not int or chain['casts'] < 0
            or type(chain['ready_ms']) is not int or chain['ready_ms'] < 0):
        raise ValueError('相思暗缚轮次或时刻不符')
    event = chain['event']
    if event is None:
        return
    if (phase != 'mounted' or chain['casts'] < 1 or type(event) is not dict
            or event.get('phase') not in ('warning', 'ground', 'linked')
            or type(event.get('at_ms')) is not int or event['at_ms'] < 0):
        raise ValueError('相思暗缚活动阶段不符')
    status = event['phase']
    fields = {'phase', 'at_ms'}
    if status == 'warning':
        p = event.get('origin')
        if (set(event) != fields | {'origin'} or type(p) is not list or len(p) != 4
                or type(p[3]) is not int or not 0 <= p[3] <= 255
                or any(type(n) not in (int, float) or not math.isfinite(n) for n in p[:3])):
            raise ValueError('相思暗缚圆形判定原点不符')
    elif status == 'ground':
        p = event.get('impact')
        if (set(event) != fields | {'impact', 'wire_z'} or type(p) is not list or len(p) != 3
                or any(type(n) is not int for n in p) or not 0 <= p[2] <= 255
                or type(event['wire_z']) is not int or not 0 <= event['wire_z'] < 2**24):
            raise ValueError('相思暗缚命中落点不符')
    elif (set(event) != fields | {'anchor', 'next_tick_ms'} or not ground_point(event['anchor'])
            or type(event['next_tick_ms']) is not int or event['next_tick_ms'] < event['at_ms']):
        raise ValueError('相思暗缚锁链落点或结算时间不符')


class Chain:
    def __init__(self, mechanic, arena):
        self.m, self.r = mechanic, mechanic.r
        self.arena = arena
        self.rule = resources()
        self.skill = self.rule['maps'][str(self.r.context['map_id'])]['skill']
        self.visuals = CastVisuals()
        self.query = None
        self.anchor = None
        self.installed_ms = self.cooldown_ms = self.damage_ms = 0
        self.cast_end_ms = None

    @property
    def saved(self):
        return self.m.saved.get('chain', initial())

    @property
    def event(self):
        return self.saved['event']

    def cancel_query(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query)
            self.query = None

    def clear(self, *, send_leave=True):
        self.cancel_query()
        packets = self.visuals.clear()
        if self.anchor is not None:
            node = self.anchor
            self.anchor = None
            if self.r.dungeon_units.pop(node['actor']) is not node:
                raise ValueError('相思暗缚锁链退场身份不符')
            node['visible'] = False
            buff = self.rule['line_buff']
            packets.append(build_buff_remove(self.r.mall.actor, buff, buff))
            if send_leave:
                packets.append(build_npc_leave(node['actor']))
        return packets

    def refresh(self):
        event = self.event
        if event is None:
            return self.clear()
        if event['phase'] != 'linked' or self.anchor is not None:
            return []
        from native_dungeon_zhangjing import auxiliary_node, spawn_packets
        token = f'{self.r.instance}:{self.m.token}:{self.m.saved["round"]}:相思暗缚:{self.saved["casts"]}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(token.encode()).digest()[:6], 'big')
        if actor in self.r.dungeon_units:
            raise ValueError('相思暗缚锁链身份已被占用')
        physical, wire = location(event['anchor'])
        npc = self.rule['anchor']
        maximum = int(npc['attributes']['nMAX_HP'])
        spec = dict(actor=actor, key='chain_anchor', kind='chain_anchor', template=npc['id'],
                    position=physical, wire=wire)
        self.anchor = auxiliary_node(spec, npc['attributes'], (maximum, maximum), self.r.clock())
        self.anchor['visible'] = True
        self.r.dungeon_units[actor] = self.anchor
        mine = self.rule['anchor_buff']
        link = self.rule['line_buff']
        return [*spawn_packets(self.anchor), build_buff_add(actor, mine, actor, mine, 0, run_forever=True),
                build_buff_add(self.r.mall.actor, link, actor, link, 0, run_forever=True)]

    def replace_event(self, kind, event, feedback=None):
        def change(draft):
            draft.travel['instance']['zhangjing']['chain']['event'] = event
        return self.m.marker(kind, change, feedback)

    def start(self, at):
        now = self.m.at_ms(at)
        origin, _ = npc_position(self.m.boss, at)
        def change(draft):
            state = draft.travel['instance']['zhangjing'].setdefault('chain', initial())
            state.update(casts=state['casts'] + 1, ready_ms=now + self.rule['cooldown_ms'],
                         event=dict(phase='warning', at_ms=now, origin=list(origin)))
        def install():
            self.installed_ms = self.m.at_ms()
            self.cooldown_ms = self.installed_ms + self.rule['cooldown_ms']
            self.cast_end_ms = None
            return self.r._notice('相思暗缚！离开张菁周围的圆圈。')
        return self.m.marker('chain_warning', change, install)

    def same_arena(self, point, layer):
        return point[3] == layer and region(self.arena, point, 0) is not None

    def poll(self, point, wire, at):
        event = self.event
        now = self.m.at_ms(at)
        if event is None:
            state = self.m.saved
            hp, maximum = self.m.boss['hp']
            started = state['started_ms']
            if (state['phase'] == 'mounted' and started is not None
                    and hp * 100 >= maximum * self.rule['min_hp_percent']
                    and now >= max(started + self.rule['first_delay_ms'], self.saved['ready_ms'],
                                   self.cooldown_ms)):
                return self.start(at)
            return None
        if event['phase'] == 'warning':
            return self.warning(event, point, wire, now)
        if event['phase'] == 'ground':
            return self.take_ground(event, now)
        origin, _ = location(event['anchor'])
        if not self.same_arena(point, origin[3]):
            return None
        if math.dist(point[:2], origin[:2]) >= self.rule['break_cm']:
            return self.replace_event('chain_break', None, lambda: self.r._notice('相思暗缚已断开。'))
        due = max(event['next_tick_ms'], self.damage_ms)
        if now < due:
            return None
        from native_dungeon_zhangjing import ZhangHit
        source = self.anchor['actor']
        damage = max(1, self.r.store.state.powers[0][1] * self.rule['damage_percent'] // 100)
        return self.m.issue_hit(ZhangHit(self.m, self.m.saved['serial'], (source,), tuple(point), damage,
            skill_id=self.skill, source_actor=source, at=at, token=self.m.token, round=self.m.saved['round'],
            kind='chain_damage', schedule_ms=due, origin=origin, origin_wire=self.anchor['wire'],
            cycle=self.saved['casts'], environment_note='相思暗缚按本地单人连线间隔结算。'))

    def warning(self, event, point, wire, now):
        number = self.saved['casts']
        if self.cast_end_ms is None:
            if now < max(event['at_ms'], self.installed_ms) + self.rule['warning_ms']:
                return []
            self.cast_end_ms = now + self.rule['cast_ms']
            return [self.visuals.begin(self.r, number, self.skill, self.m.boss['actor'], routine=0x100)]
        if now < self.cast_end_ms:
            return []
        origin = event['origin']
        hit = (self.same_arena(point, origin[3]) and abs(point[2] - origin[2]) <= self.rule['height_cm']
               and math.dist(point[:2], origin[:2]) <= self.rule['circle_cm'])
        if not hit:
            return self.replace_event('chain_miss', None, lambda: self.visuals.end(number, 0x400))
        def install():
            self.installed_ms = self.m.at_ms()
            return self.visuals.end(number, 0x400)
        return self.replace_event('chain_impact', dict(phase='ground', at_ms=now,
            impact=[round(point[0]), round(point[1]), point[3]], wire_z=round(wire[2])), install)

    def take_ground(self, event, now):
        due = max(event['at_ms'], self.installed_ms) + self.rule['ground_ms']
        x, y, layer = event['impact']
        answer = self.r.terrain.take(self.query) if self.query is not None else None
        if answer is None and now < due:
            if self.query is None:
                point = dict(key='zhangjing-chain', x=x, y=y, layer=layer)
                self.query = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                    [point], event['wire_z'], reply_deadline=self.r.terrain.clock() + (due - now) / 1000)
            return None
        if answer is None:
            self.cancel_query()
            rows = []
        else:
            self.query = None
            rows = answer['points']
        if not rows or not rows[0]['ok'] or not 0 <= rows[0]['wire_z'] < 2**24:
            return self.replace_event('chain_ground_lost', None, lambda: self.r._notice('锁链未能落地，连线已散开。'))
        p, = rows
        anchor = [x, y, p['physical_z'], p['wire_z'], layer]
        def install():
            self.after_hit()
            return self.r._notice('相思暗缚已连线。远离锁链锚点21米即可断开。')
        return self.replace_event('chain_link', dict(phase='linked', at_ms=now, anchor=anchor,
            next_tick_ms=now + self.rule['tick_ms']), install)

    def after_hit(self):
        self.damage_ms = self.m.at_ms() + self.rule['tick_ms']

    def prepare_hit(self, state, hit):
        state['chain']['event']['next_tick_ms'] = self.m.at_ms(hit.at) + self.rule['tick_ms']

    def owns(self, node, event):
        return (event is not None and event['phase'] == 'linked' and node is not None and node is self.anchor
                and location(event['anchor']) == (node['physical'], node['wire']))

    def validate_hit(self, hit):
        event = self.event
        if (not self.owns(hit.source, event) or hit.cycle != self.saved['casts'] or hit.skill_id != self.skill
                or hit.schedule_ms != max(event['next_tick_ms'], self.damage_ms)
                or self.m.at_ms(hit.at) < hit.schedule_ms or not self.same_arena(hit.position, self.anchor['physical'][3])
                or math.dist(hit.position[:2], self.anchor['physical'][:2]) >= self.rule['break_cm']):
            raise ValueError('相思暗缚伤害来源、时刻或连线距离不符')
