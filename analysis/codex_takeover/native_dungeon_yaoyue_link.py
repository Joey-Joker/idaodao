"""大宫主的分身牵线、玉灵爆发打断与虚弱。"""
import copy
import hashlib
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position as npc_position
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


READ_SKILLS = {202581: 20260491, 202582: 20260412}
WEAK_SKILL = 20260425
CLONE_FX, LINK_FX, WEAK = 57203, 57204, 57222
READ_MS, LINK_GAP_MS, WEAK_MS = 2000, 8000, 8000
# 两图第三战的四个原单体分身布点与玉灵爆发允许的57226组。
SITES = ((20260206, 26, 82400, 72804, 57226), (20260207, 94, 81856, 73275, 57227),
         (20260208, 95, 82406, 73823, 57228), (20260209, 96, 82944, 73273, 57229))


def phase_hp(hp, maximum):
    return 0 < 100 * hp < 80 * maximum


def validate_saved(state):
    if (type(state) is not dict or set(state) != {'phase', 'serial', 'due', 'ground'}
            or state['phase'] not in ('waiting', 'casting', 'linked', 'weak')
            or type(state['serial']) is not int or state['serial'] < 1
            or type(state['due']) is not int or state['due'] < 0
            or (state['due'] == 0) != (state['phase'] == 'linked')):
        raise ValueError('大宫主牵线存档不符')
    ground = state['ground']
    if state['phase'] in ('casting', 'linked'):
        if (type(ground) is not list or len(ground) != 3 or type(ground[0]) is not int or not 0 <= ground[0] < 2**24
                or type(ground[1]) not in (int, float) or not math.isfinite(ground[1])
                or type(ground[2]) is not int or not 0 <= ground[2] <= 255):
            raise ValueError('大宫主分身地形存档不符')
    elif ground is not None:
        raise ValueError('未牵线时不应保留分身地形')


class YaoyueLink:
    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        self.read_skill = READ_SKILLS[self.r.context['map_id']]
        self.height = None
        self.clone = None
        self.visual = None
        self.weak_shown = False

    @property
    def saved(self):
        return self.m.saved.get('link')

    def in_phase(self):
        return self.m.active() and self.m.phase() > 0

    def holding(self):
        if not self.in_phase():
            return False
        s = self.saved
        return s is not None and s['phase'] in ('casting', 'weak') and self.m.wall_ms() < s['due']

    def stage_boundary(self, context, hp):
        saved = context['yaoyue']
        if not hp[0]:
            saved.pop('link', None)
        elif 'link' not in saved and phase_hp(*hp):
            saved['link'] = dict(phase='waiting', serial=1, due=self.m.wall_ms() + LINK_GAP_MS, ground=None)

    def commit(self, state):
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance']['yaoyue']['link'] = state
        return self.r._commit(draft)

    def stop_boss(self):
        now = self.r.clock()
        boss = self.m.boss
        self.r._cancel_walk_query()
        packets = self.r._interrupt_boss_stage(boss, now)
        if boss['step'] is not None:
            boss['physical'], boss['wire'] = npc_position(boss, now)
            boss['step'] = None
            packets.append(build_npc_stop(boss['actor'], boss['wire'], boss['owned_facing_radians']))
        return packets

    def finish_cast(self, routine):
        if self.visual is None:
            return []
        flow, direction = self.visual
        self.visual = None
        return [build_cast_visual_probe(self.read_skill, self.m.boss['actor'], flow,
                                        routine=routine, caster_direction=direction)]

    def retire_clone(self):
        if self.clone is None:
            return []
        actor = self.clone['actor']
        self.clone = None
        return [build_buff_remove(self.m.boss['actor'], LINK_FX, LINK_FX), build_npc_leave(actor)]

    def clear(self):
        if self.height is not None:
            self.r.terrain.cancel_height(self.height)
            self.height = None
        packets = self.finish_cast(0x200) + self.retire_clone()
        if self.weak_shown:
            self.weak_shown = False
            packets.append(build_buff_remove(self.m.boss['actor'], WEAK, WEAK))
        return packets

    def show(self, state, point, now):
        phase = state['phase']
        boss = self.m.boss
        actor = boss['actor']
        if phase == 'weak':
            packets = self.finish_cast(0x200) + self.retire_clone()
            if not self.weak_shown:
                packets += self.stop_boss()
                self.r.flow = (self.r.flow + 1) & 65535
                packets += [build_cast_visual_probe(WEAK_SKILL, actor, self.r.flow, routine=0x101),
                            build_buff_add(actor, WEAK, actor, WEAK, state['due'] - now)]
                self.weak_shown = True
            return packets
        if phase == 'waiting':
            return self.clear()

        packets = []
        if self.clone is None:
            template, placement, x, y, mark = SITES[(state['serial'] - 1) % len(SITES)]
            wire_z, z, layer = state['ground']
            key = f'yaoyue-link:{self.r.instance}:{self.m.saved["attempt"]}:{state["serial"]}'
            clone = (2 << 48) | int.from_bytes(hashlib.sha256(key.encode()).digest()[:6], 'big')
            self.clone = dict(actor=clone, template=template, physical=(x, y, z, layer))
            packets += [build_npc_spawn(NpcSpawn(clone, template, x, y, wire_z, layer=layer,
                                                name='移花接玉', level=155, instance_id=placement, camp=9, nature=2)),
                        build_buff_add(clone, mark, clone, mark, 0, run_forever=True),
                        build_buff_add(clone, CLONE_FX, clone, CLONE_FX, 0, run_forever=True),
                        build_buff_add(actor, LINK_FX, clone, LINK_FX, 0, run_forever=True)]
        if phase == 'casting' and self.visual is None:
            packets += self.stop_boss()
            facing = math.atan2(point[1] - boss['physical'][1], point[0] - boss['physical'][0])
            self.r.flow = (self.r.flow + 1) & 65535
            self.visual = self.r.flow, facing
            packets.append(build_cast_visual_probe(self.read_skill, actor, self.r.flow,
                                                  routine=0x21, caster_direction=facing, target=self.clone['actor']))
            packets.extend(self.r._notice('大宫主与分身牵线，瞄准分身使用玉灵爆发。'))
        if phase == 'linked':
            packets.extend(self.finish_cast(0x400))
        return packets

    def poll(self, point):
        if not self.in_phase():
            return self.clear()
        if point is None:
            return []
        now = self.m.wall_ms()
        state = self.saved
        if state is None:
            return self.commit(dict(phase='waiting', serial=1, due=now + LINK_GAP_MS, ground=None))
        phase = state['phase']
        packets = []
        if phase == 'waiting':
            if now < state['due']:
                return []
            if self.height is None:
                _, placement, x, y, _ = SITES[(state['serial'] - 1) % len(SITES)]
                wire = self.m.boss['spawn_wire']
                self.height = self.r.terrain.request(self.r.scene, self.m.actor, self.r.context['map_id'],
                    [dict(key=str(placement), x=x, y=y, layer=wire[3])], wire[2])
                return []
            answer = self.r.terrain.take(self.height)
            if answer is None:
                return []
            self.height = None
            sample = next((p for p in answer['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24), None)
            if sample is None:
                return []
            state = dict(state, phase='casting', due=now + READ_MS,
                         ground=[sample['wire_z'], sample['physical_z'], sample['layer']])
            packets += self.commit(state)
            self.r.emit('yaoyue_link_started', serial=state['serial'], skill=self.read_skill)
        elif phase == 'casting' and now >= state['due']:
            state = dict(state, phase='linked', due=0)
            packets += self.commit(state)
        elif phase == 'weak' and now >= state['due']:
            state = dict(phase='waiting', serial=state['serial'] + 1, due=now, ground=None)
            packets += self.commit(state)
        return packets + self.show(state, point, now)

    def prepare_break(self, draft, target, point, now, maximum_range):
        clone = self.clone
        if not self.in_phase() or clone is None or target != clone['actor']:
            return None
        physical = clone['physical']
        if point[3] != physical[3] or math.dist(point[:3], physical[:3]) > maximum_range:
            return None
        saved = draft.travel['instance']['yaoyue']['link']
        routine = 0x400 if saved['phase'] == 'casting' and now >= saved['due'] else 0x200
        saved.update(phase='weak', due=now + WEAK_MS, ground=None)
        return routine

    def finish_break(self, routine, point, now):
        return self.finish_cast(routine) + self.show(self.saved, point, now)
