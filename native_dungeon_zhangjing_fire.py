"""张菁流火的三道扩散火环和结算后的虚弱窗口。"""
from functools import lru_cache
import json
import math
from pathlib import Path

from native_air_fact import project as air_facts
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_barrier_geometry import region
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_units import position as npc_position
from native_dungeon_zhangjing_trail import HorseTrail, validate_saved as validate_trail


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).parent / 'static/dungeons/yihua_zhangjing_fire.json'
    return json.loads(path.read_bytes())


def damage_nodes():
    return {str(row['damage']['id']): row['damage'] for row in resources()['maps'].values()}


def validate_saved(event, phase):
    if event is None:
        return
    if type(event) is not dict or event.get('phase') not in ('ring', 'weak', 'done'):
        raise ValueError('张菁流火阶段不符')
    status = event['phase']
    if status == 'done':
        if set(event) != {'phase'}:
            raise ValueError('张菁流火结束后仍有活动字段')
        return
    if (phase != 'after_opening' or type(event.get('at_ms')) is not int or event['at_ms'] < 0
            or (status == 'weak' and set(event) != {'phase', 'at_ms'})):
        raise ValueError('张菁流火场次或时刻不符')
    if status == 'ring':
        fields = {'phase', 'at_ms', 'wave', 'origin', 'last_layer', 'hit'}
        if (not fields <= set(event) <= fields | {'trail'}
                or type(event['wave']) is not int or not 1 <= event['wave'] <= resources()['waves']
                or type(event['hit']) is not bool or type(event['last_layer']) is not int
                or not 0 <= event['last_layer'] <= resources()['ring']['max_layers']):
            raise ValueError('张菁流火波次不符')
        point = event['origin']
        if (type(point) is not list or len(point) != 4 or type(point[3]) is not int
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in point[:3])):
            raise ValueError('张菁流火起点不符')
        if 'trail' in event:
            validate_trail(event['trail'], event['wave'], resources()['trail'])


class FireRings:
    def __init__(self, mechanic, arena):
        self.m, self.r = mechanic, mechanic.r
        self.arena = arena
        self.data = resources()
        self.rule = self.data['ring']
        self.mode = self.data['maps'][str(self.r.context['map_id'])]
        self.visuals = CastVisuals()
        self.installed_ms = 0
        self.weak_sent = False
        self.trail = HorseTrail(self, self.data['trail'])

    @property
    def saved(self):
        return self.m.saved.get('flow_fire')

    def before_earthquake(self, state, hp, maximum):
        if state['phase'] != 'after_opening':
            return False
        fire = state.get('flow_fire')
        if fire is not None:
            return fire['phase'] != 'done'
        quake = state.get('earthquake')
        return hp * 100 <= maximum * self.data['hp_percent'] and (
            quake is None or quake['cleared'] == 0 and quake['event'] is None)

    def start_ms(self, event):
        return max(event['at_ms'], self.installed_ms)

    def weak(self, at):
        event = self.saved
        return (event is not None and event['phase'] == 'weak'
                and self.m.at_ms(at) < self.start_ms(event) + self.data['weak_ms'])

    def expire(self):
        event = self.saved
        if event is not None and event['phase'] == 'weak' and not self.weak(self.r.clock()):
            return self.transition('fire_finished', dict(phase='done'), self.remove_weak)
        return None

    def transition(self, kind, state, feedback):
        def change(draft):
            draft.travel['instance']['zhangjing']['flow_fire'] = state

        def install():
            self.installed_ms = self.m.at_ms()
            return feedback()

        return self.m.marker(kind, change, install)

    def wave(self, number, origin, last_layer):
        def feedback():
            packets = self.visuals.end(number - 1, 0x400)
            packets.append(self.visuals.begin(self.r, number, self.mode['cast_visual'],
                self.m.boss['actor'], routine=0x100))
            packets.extend(self.trail.enter())
            return packets + self.r._notice(f'流火第{number}波。把樱桃引向边缘，再起跳越过火环。')

        return self.transition('fire_wave', dict(phase='ring', at_ms=self.m.at_ms(),
            wave=number, origin=list(origin), last_layer=last_layer, hit=False,
            trail=self.trail.wave_state(self.saved)), feedback)

    def offer_weak(self):
        def feedback():
            actor = self.m.boss['actor']
            buff = self.data['weak_buff']
            self.weak_sent = True
            return [*self.visuals.end(self.data['waves'], 0x400), *self.trail.close(),
                    build_buff_add(actor, buff, actor, buff, self.data['weak_ms']),
                    *self.r._notice('流火结束，张菁虚弱15秒。')]

        return self.transition('fire_weak', dict(phase='weak', at_ms=self.m.at_ms()), feedback)

    def remove_weak(self):
        if not self.weak_sent:
            return []
        self.weak_sent = False
        buff = self.data['weak_buff']
        return [build_buff_remove(self.m.boss['actor'], buff, buff)]

    def clear(self, *, send_leave=True):
        return self.visuals.clear() + self.trail.close(send_leave=send_leave) + self.remove_weak()

    def contact(self, event, point, layer):
        origin = event['origin']
        if (point[3] != origin[3] or abs(point[2] - origin[2]) > self.rule['height_cm']
                or region(self.arena, point, 0) is None):
            return False
        delta = layer * self.rule['cm_per_layer']
        inner = self.rule['inner_cm'] + delta if layer else 0
        return inner <= math.dist(point[:2], origin[:2]) <= self.rule['outer_cm'] + delta

    def poll(self):
        if not self.before_earthquake(self.m.saved, *self.m.boss['hp']):
            return None
        event = self.saved
        if event is not None and event['phase'] == 'weak':
            return []
        actor, mid, scene, _ = self.m.bound_scope
        record = self.r.terrain.player_sample_record(scene, actor, mid)
        if record is None:
            return []
        at = self.r.clock()
        origin, wire = npc_position(self.m.boss, at)
        if event is None:
            reach = max(math.dist(origin[:2], point) for edge in self.arena['segments'] for point in edge)
            last_layer = min(self.rule['max_layers'], math.ceil(
                (reach - self.rule['inner_cm']) / self.rule['cm_per_layer']))
            return self.wave(1, list(origin), last_layer)
        start = self.start_ms(event)
        elapsed = self.m.at_ms(at) - start
        launch = start + self.data['lead_ms']
        layer = (self.m.at_ms(at) - launch) // self.rule['layer_ms']
        sample = record['sample']
        point = (*sample['physical_position'], sample['position'][3])
        if (0 <= layer <= event['last_layer'] and not event['hit']
                and self.m.at_ms(record['received_at']) >= launch and self.contact(event, point, layer)
                and air_facts(dict(scope=self.m.bound_scope), sample).get('original_native_is_air') is not True):
            from native_dungeon_zhangjing import ZhangHit
            source, skill = self.m.boss['actor'], self.mode['damage']['id']
            hit = ZhangHit(self.m, self.m.saved['serial'], (source,), point, 0,
                skill_id=skill, source_actor=source, ordinary_skill=skill, at=at,
                token=self.m.token, round=self.m.saved['round'], kind='fire_ring', schedule_ms=launch,
                origin=tuple(origin), origin_wire=tuple(wire), cycle=event['wave'])
            return self.m.issue_hit(hit)
        packets = self.trail.poll_route(event, record, at)
        if packets is not None:
            return packets
        if layer > event['last_layer']:
            if event['wave'] == self.data['waves']:
                return self.offer_weak()
            if elapsed >= self.data['cadence_ms']:
                return self.wave(event['wave'] + 1, event['origin'], event['last_layer'])
        return self.trail.poll_damage(event, record, at)

    def validate_hit(self, hit):
        event = self.saved
        if (hit.source is not self.m.boss or event is None or event['phase'] != 'ring' or event['hit']
                or hit.cycle != event['wave'] or hit.skill_id != self.mode['damage']['id']
                or hit.schedule_ms != self.start_ms(event) + self.data['lead_ms']):
            raise ValueError('张菁流火来袭场次或波次已变化')
        layer = (self.m.at_ms(hit.at) - hit.schedule_ms) // self.rule['layer_ms']
        if not 0 <= layer <= event['last_layer'] or not self.contact(event, hit.position, layer):
            raise ValueError('张菁流火接触位置已变化')
