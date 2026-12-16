"""渡厄快活林首领一的破定和轻功读条。"""
import copy
from dataclasses import replace

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_unit_powers
from native_dungeon_xingliujian_assassin import XingAssassin, stage_assassin, validate_assassin
from native_dungeon_xingliujian_final import FAN, FAN_NODES, RUPTURE, XingFinale
from native_dungeon_xingliujian_meteor import XingMeteor, validate_saved as validate_meteor
from native_dungeon_xingliujian_shadow import (KEY, RAIN_COUNT, THRESHOLDS, XingShadows, discard, stage_boundary,
                                               validate_saved as validate_shadow)
from native_dungeon_xingliujian_trace import XingTraces, validate_traces
from skill_protocol import build_cast_visual_probe


BOSSES = {202590: 20262023, 202591: 20262002}
BREAK, JUMP = 20262052, 20262053
BREAK_PROMPT, JUMP_PROMPT = 20262075, 20262076
PROTECTION, WEAK = 59053, 59069
LESSONS = ((95, BREAK), (90, JUMP))
REPEAT_AT = 79
WEAK_MS = 5000
INITIAL = dict(lessons=0, weak_until=0)


def validate_saved(context):
    state = context[KEY]
    extras = {'shadow', 'meteor', 'rain', 'assassin', 'assassin_retry', 'traces'}
    if (context['map_id'] not in BOSSES or type(state) is not dict or set(state) - extras != set(INITIAL)
            or type(state['lessons']) is not int or not 0 <= state['lessons'] <= len(LESSONS)
            or type(state['weak_until']) is not int or state['weak_until'] < 0):
        raise ValueError('星流剑破定与轻功存档不符')
    if 'shadow' in state:
        validate_shadow(state['shadow'], context)
    if 'traces' in state:
        validate_traces(state['traces'])
    if 'meteor' in state:
        validate_meteor(state['meteor'])
    if 'rain' in state:
        shadow = state.get('shadow')
        if (type(state['rain']) is not int or not 0 <= state['rain'] <= RAIN_COUNT or shadow is None
                or shadow['tier'] < len(THRESHOLDS) - 1 or state['rain'] < RAIN_COUNT
                and (shadow['tier'] != len(THRESHOLDS) - 1 or shadow['round'] is not None)):
            raise ValueError('星如雨轮次与追踪鹰阶段不符')
    validate_assassin(state)


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is XingLiuJian else None


class XingLiuJian:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.protection_shown = False
        self.weak_shown = False
        self.shadow = XingShadows(self)
        self.traces = XingTraces(self)
        self.finale = XingFinale(self)
        self.meteor = XingMeteor(self)
        self.assassin = XingAssassin(self)

    @property
    def saved(self):
        return self.r.context.get(KEY, INITIAL)

    def wall_ms(self):
        return int(self.r.store.wall_clock() * 1000)

    def active(self):
        return self.r.active() and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def weak(self):
        return self.active() and self.wall_ms() < self.saved['weak_until']

    def break_open(self):
        job = self.boss.get('battle_sequence')
        return (job is not None and job['root'] == BREAK and job['open']
                and self.r.clock() < self.boss['next_attack'])

    def lesson(self):
        count = self.saved['lessons']
        hp, maximum = self.boss['hp']
        if count < len(LESSONS) and hp * 100 > maximum * 70:
            percent, skill = LESSONS[count]
            if hp * 100 <= maximum * percent:
                return skill
        return None

    def attack_choices(self, choices):
        if self.finale.active():
            return self.finale.choices(choices)
        lesson = self.lesson()
        if lesson is not None:
            return [option for option in self.r.attack_provider.choices(self.r.context['map_id'], 1)
                    if option['skill_id'] == lesson]
        hp, maximum = self.boss['hp']
        if maximum * 70 < hp * 100 <= maximum * REPEAT_AT:
            teaching_forms = [option for option in self.r.attack_provider.choices(self.r.context['map_id'], 1)
                              if option['skill_id'] in (BREAK, JUMP)]
            return choices + teaching_forms
        return choices

    def stage_open(self, job):
        if job['root'] == FAN:
            self.finale.select_fan(job)
        if self.lesson() != job['root']:
            return []
        draft = copy.deepcopy(self.r.store.state)
        state = draft.travel['instance'].setdefault(KEY, INITIAL.copy())
        state['lessons'] += 1
        packets = self.r._commit(draft)
        job['xing_guide'] = True
        return packets

    def open_stage(self, job, position):
        skill = job['root']
        if skill == RUPTURE:
            return None, self.finale.open_cast()
        packets = []
        actor = self.boss['actor']
        if skill == BREAK:
            maximum = self.boss['dingli'][1]
            self.boss['dingli'] = (maximum, maximum)
            packets.append(build_unit_powers(actor, dingli=self.boss['dingli']))
            if self.protection_shown:
                self.protection_shown = False
                packets.append(build_buff_remove(actor, PROTECTION, PROTECTION))
        if job.get('xing_guide'):
            prompt = BREAK_PROMPT if skill == BREAK else JUMP_PROMPT
            text = '打空定力，中断星芒斩·烬。' if skill == BREAK else '起跳躲避星芒斩·决。'
            self.r.flow = (self.r.flow + 1) & 65535
            packets.extend([build_cast_visual_probe(prompt, actor, self.r.flow, routine=0x101),
                            *self.r._notice(text)])
        return None, packets

    def inside(self, job, position):
        if job is not None and job['root'] == FAN:
            return self.finale.inside_fan(job, position)
        return None

    def quote(self, skill, caster, defender, **kwargs):
        from native_dungeon_damage import quote_npc_attack

        return quote_npc_attack(skill, replace(caster, learned_skills=(skill,)), defender,
                                catalog_data=dict(nodes=FAN_NODES), aggregate_combo=False, **kwargs)

    def block(self, job, position, plan):
        return None

    def project(self, combatant):
        clone = self.shadow.break_target
        if clone is not None and combatant.actor_id == clone['actor']:
            return replace(combatant, hp_floor=combatant.hp, dingli_locked=self.wall_ms() >= self.shadow.live['due'])
        if combatant.actor_id != self.boss['actor'] or not self.active():
            return combatant
        if self.shadow.live is not None:
            return replace(combatant, hp_floor=combatant.hp, dingli_locked=True, visible=False)
        if self.finale.charging():
            return replace(combatant, hp_floor=combatant.hp, dingli_locked=True)
        stats = combatant.stats
        if self.weak():
            stats = replace(stats, evasion_rate=max(0, stats.evasion_rate - 999),
                            tenacity=max(0, stats.tenacity - 999))
        floor = self.assassin.floor if self.finale.active() else self.shadow.floor
        return replace(combatant, hp_floor=floor(self.boss['hp']), dingli_locked=not self.break_open(), stats=stats)

    def stage_boundary(self, draft):
        context = draft.travel['instance']
        if context is None or context['id'] != self.r.instance:
            return
        if draft.powers[0][0] <= 0:
            if 'assassin_retry' not in context.get(KEY, {}):
                discard(context)
        else:
            hp = context['hp'][str(self.boss['actor'])]
            stage_boundary(context, hp)
            stage_assassin(context, hp, self.wall_ms())

    def stage_player_hit(self, draft, node, plan):
        if node is not self.boss:
            self.shadow.stage_clone(draft, node, plan)
        elif not plan['killed'] and plan['dingli_broken'] and self.break_open():
            draft.travel['instance'].setdefault(KEY, INITIAL.copy())['weak_until'] = self.wall_ms() + WEAK_MS

    def hit_committed(self):
        if self.assassin.offered and self.assassin.live is None:
            return self.assassin.clear()
        if self.assassin.live is not None and not self.assassin.offered:
            return self.assassin.poll(self.wall_ms())
        if self.shadow.live is not None:
            return self.shadow.sync()
        if self.weak():
            return self.poll()
        return []

    def poll(self, *, position_ready=True):
        if not self.active():
            return []
        boss = self.boss
        actor = boss['actor']
        now = self.wall_ms()
        tracking = self.shadow.live is not None
        needs_position = self.traces.live or tracking or self.meteor.warning is not None or self.meteor.ready(now)
        sample = self.r._sample() if position_ready and needs_position else None
        point = None if sample is None else sample[0]
        packets = self.traces.poll(point)
        if self.assassin.live is not None:
            return packets + self.shadow.clear() + self.assassin.poll(now)
        weak = now < self.saved['weak_until']
        if weak != self.weak_shown:
            self.weak_shown = weak
            if weak:
                job = boss.get('battle_sequence')
                if job is not None and job['root'] == BREAK:
                    boss['skill_ready'][BREAK] = self.r.clock() + job['cooldown_ms'] / 1000
                packets.extend(self.r._interrupt_boss_stage(boss, self.r.clock()))
                if boss['dingli'][0]:
                    boss['dingli'] = (0, boss['dingli'][1])
                    packets.append(build_unit_powers(actor, dingli=boss['dingli']))
                packets.append(build_buff_add(actor, WEAK, actor, WEAK, self.saved['weak_until'] - now))
                packets.extend(self.r._notice('星流剑定力已破，进入虚弱。'))
            else:
                packets.append(build_buff_remove(actor, WEAK, WEAK))
        protected = boss['aggro'] and not weak and self.shadow.live is None and not self.break_open()
        if protected != self.protection_shown:
            self.protection_shown = protected
            if protected:
                maximum = boss['dingli'][1]
                if boss['dingli'][0] != maximum:
                    boss['dingli'] = (maximum, maximum)
                    packets.append(build_unit_powers(actor, dingli=boss['dingli']))
                packets.append(build_buff_add(actor, PROTECTION, actor, PROTECTION, 0, run_forever=True))
            else:
                packets.append(build_buff_remove(actor, PROTECTION, PROTECTION))
        packets.extend(self.shadow.poll(now, point))
        packets.extend(self.finale.poll())
        if tracking:
            return packets + self.meteor.clear()
        return packets + self.meteor.poll(now, sample)

    def cleanup(self):
        actor = self.boss['actor']
        packets = self.shadow.clear() + self.meteor.clear() + self.r._interrupt_boss_stage(self.boss, self.r.clock())
        packets.extend(self.finale.cleanup())
        packets.extend(self.traces.clear())
        packets.extend(self.assassin.clear())
        if self.protection_shown:
            packets.append(build_buff_remove(actor, PROTECTION, PROTECTION))
            self.protection_shown = False
        if self.weak_shown:
            packets.append(build_buff_remove(actor, WEAK, WEAK))
            self.weak_shown = False
        return packets

    def snapshot(self):
        return dict(kind=KEY, title='星流剑', lessons=self.saved['lessons'],
                    breaking=self.break_open(), weak_ms=max(0, self.saved['weak_until'] - self.wall_ms()))
