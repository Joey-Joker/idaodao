"""地崩山摧血量门槛、原技能序列及单人解控腾空判定。"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json

from native_air_fact import project as air_facts
from native_dungeon_barrier import WALLS
from native_dungeon_barrier_geometry import arenas, region
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_units import position as npc_position
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).parent / 'static/dungeons/yihua_zhangjing_earthquake.json'
    return json.loads(path.read_bytes())


def damage_nodes():
    return {str(call['skill']): call['damage'] for call in resources()['calls'] if 'damage' in call}


def initial_state():
    return dict(cleared=0, event=None)


def validate_saved(saved, phase, map_id):
    thresholds = resources()['thresholds'][str(map_id)]
    if (type(saved) is not dict or set(saved) != {'cleared', 'event'}
            or type(saved['cleared']) is not int or not 0 <= saved['cleared'] <= len(thresholds)):
        raise ValueError('地崩山摧门槛进度不符')
    event = saved['event']
    if event is None:
        return
    if (type(event) is not dict or set(event) != {'step', 'started_ms', 'released_ms'}
            or phase != 'after_opening' or saved['cleared'] == len(thresholds)
            or type(event['step']) is not int or not 0 <= event['step'] < len(resources()['calls']) - 1):
        raise ValueError('地崩山摧阶段不符')
    start, released = event['started_ms'], event['released_ms']
    if (event['step'] == 0 and (start is not None or released is not None)
            or event['step'] > 0 and (type(start) is not int or start < 0)
            or released is not None and (type(released) is not int or released < start)):
        raise ValueError('地崩山摧起手或解控时间不符')


@dataclass(frozen=True)
class EarthquakeBind:
    owner: object
    hit: object

    def feedback(self, packets):
        return packets


class Earthquake:
    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        mid = self.r.context['map_id']
        self.thresholds = resources()['thresholds'][str(mid)]
        *self.stages, self.auxiliary = resources()['calls']
        self.arena = arenas()[str(mid)][str(WALLS[mid][1][1])]
        self.visuals = CastVisuals()
        self.installed_at = self.released_at = 0.
        self.escape_queued = False

    @property
    def saved(self):
        # 旧场次的存档还没有记录末段阶段。
        return self.m.saved.get('earthquake', initial_state())

    def floor(self, npc):
        cleared = self.saved['cleared']
        if cleared == len(self.thresholds):
            return 0
        return min(npc.hp, npc.max_hp * self.thresholds[cleared] // 100)

    def prepare_stage(self, state, hp, maximum):
        if state['phase'] != 'after_opening':
            return
        saved = state.setdefault('earthquake', initial_state())
        cleared = saved['cleared']
        if (saved['event'] is None and cleared < len(self.thresholds)
                and hp <= maximum * self.thresholds[cleared] // 100):
            saved['event'] = dict(step=0, started_ms=None, released_ms=None)

    def due_ms(self, event):
        stage = self.stages[event['step']]
        start = max(event['started_ms'], self.m.at_ms(self.installed_at))
        return start + stage['delay_ms'] + stage['cast_ms']

    def poll(self):
        saved = self.saved
        event = saved['event']
        if event is None:
            return None
        actor, mid, scene, _ = self.m.bound_scope
        record = self.r.terrain.player_sample_record(scene, actor, mid)
        if record is None:
            return []
        sample = record['sample']
        at = self.r.clock()
        position = (*sample['physical_position'], sample['position'][3])
        origin, wire = npc_position(self.m.boss, at)
        if position[3] != origin[3] or region(self.arena, position, 0) is None:
            return []
        step = event['step']
        due_ms = self.due_ms(event) if step else self.m.at_ms(at)
        if self.m.at_ms(at) < due_ms:
            return []
        released = event['released_ms']
        airborne = (released is not None and record['received_at'] > max(released / 1000, self.released_at)
            and air_facts(dict(scope=self.m.bound_scope), sample).get('original_native_is_air') is True)
        from native_dungeon_zhangjing import ZhangHit
        skill = self.stages[step]['skill']
        source = self.m.boss['actor']
        hit = ZhangHit(self.m, self.m.saved['serial'], (source,), position, 0,
            skill_id=skill, source_actor=source, ordinary_skill=skill if step and not airborne else 0,
            at=at, token=self.m.token, round=self.m.saved['round'], kind='quake' if step else 'quake_bind',
            key=str(self.thresholds[saved['cleared']]), connected=not airborne, schedule_ms=due_ms,
            origin=tuple(origin), origin_wire=tuple(wire), cycle=step)
        return self.m.issue_hit(hit)

    def validate_hit(self, hit):
        saved = self.saved
        event = saved['event']
        if (hit.source is not self.m.boss or event is None or event['step'] != hit.cycle
                or hit.key != str(self.thresholds[saved['cleared']])
                or hit.skill_id != self.stages[hit.cycle]['skill']
                or hit.schedule_ms != (self.due_ms(event) if hit.cycle else self.m.at_ms(hit.at))):
            raise ValueError('地崩山摧来袭场次或段序已变化')

    def prepare_control(self, hit, plan, incoming):
        if hit.kind != 'quake_bind' or not hit.connected or not plan['hits'][0]['hit'] or plan['killed']:
            return None
        from native_dungeon_control import incoming_control_prevented
        entry = self.r.c.active[0].entry_skills
        if incoming_control_prevented(self.r, entry, incoming, hit.at):
            return None
        return EarthquakeBind(self, hit)

    def install_control(self, proposal):
        if proposal.owner is not self or proposal.hit.receipt not in self.r.context['casts']:
            raise ValueError('地崩山摧束缚缺少入库的起手回执')
        self.r.c.active[0].entry_skills.cancel('zhangjing_earthquake_bind')
        return []

    def prepare_hit(self, state, hit, control):
        saved = state['earthquake']
        event = saved['event']
        if hit.kind == 'quake_bind':
            event['started_ms'] = self.m.at_ms(hit.at)
            if control is None:
                event['released_ms'] = event['started_ms']
        if hit.cycle == len(self.stages) - 1:
            saved.update(cleared=saved['cleared'] + 1, event=None)
        else:
            event['step'] += 1

    def after_hit(self, hit):
        if hit.kind == 'quake_bind':
            self.installed_at = self.r.clock()
            self.released_at = self.installed_at
            start = self.visuals.begin(self.r, hit.key, resources()['root_skill'], hit.source_actor, routine=0x100)
            hint = '地崩山摧！先解控，再起跳躲避连续红圈。' if self.bound() else '地崩山摧！起跳躲避连续红圈。'
            return [start, *self.r._notice(hint)]
        packets = []
        if not hit.connected:
            packets.append(build_cast_visual_probe(hit.skill_id, hit.source_actor, self.r.flow, routine=0x101))
        if self.stages[hit.cycle]['delay_ms'] + self.stages[hit.cycle]['cast_ms'] == self.auxiliary['delay_ms']:
            packets.append(build_cast_visual_probe(self.auxiliary['skill'], hit.source_actor, self.r.flow, routine=0x101))
        if hit.cycle == len(self.stages) - 1:
            packets.extend(self.visuals.end(hit.key, 0x400))
        return packets

    def bound(self):
        event = self.saved['event']
        return event is not None and event['started_ms'] is not None and event['released_ms'] is None

    def escape_skill(self, skill):
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        return skill in ESCAPES or input_owned(self.r.c.active[0].entry_skills, skill)

    def accepted(self, key, cast):
        if (self.escape_queued or not self.bound() or not cast['charged'] or not cast['accepted']
                or not self.escape_skill(key[0])):
            return
        event = self.saved['event']
        if ((cast['instance'], cast['scene']) != (self.r.instance, self.r.scene)
                or cast['created'] < max(event['started_ms'] / 1000, self.installed_at)):
            return
        self.escape_queued = True

    def release(self):
        at = self.m.at_ms()
        def change(draft):
            draft.travel['instance']['zhangjing']['earthquake']['event']['released_ms'] = at
        def install():
            self.escape_queued = False
            self.released_at = self.r.clock()
            return self.r._notice('地崩山摧束缚已解除，起跳躲避连续红圈。')
        return self.m.marker('quake_escape', change, install)

    def clear(self):
        self.escape_queued = False
        return self.visuals.clear()
