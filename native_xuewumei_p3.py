"""薛无眉四式与挑战限时；所有提案由唯一XueWumei owner封存。"""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import copy
import json
import math

from native_dungeon_damage import DamageRejected
from skill_protocol import build_cast_visual_probe

STEPS = (235997, 235998, 235999, 236000, 236001, 236002)
ZERO_STEPS = (235998, 235999, 236000, 236001)


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/juezhi_xuewumei_p3.json').read_bytes())


def new_state(at):
    return dict(mode='waiting', cycle=1, step=0, entered_at=at, next_at=at + 10.,
        cast=None, local_form=None, last_form_at=None, reverse_at=None,
        challenge_started_at=None, deadline=None, goal_reached=False, goal_at=None, failed=False)


def validate_saved(value):
    if value is None:
        return
    if set(value) != set(new_state(0.)):
        raise ValueError('薛无眉P3存档字段不符')
    if value['mode'] not in ('waiting', 'sequence', 'reverse_wait', 'reverse', 'closed'):
        raise ValueError('薛无眉P3模式不符')
    if type(value['cycle']) is not int or value['cycle'] < 1 or type(value['step']) is not int or not 0 <= value['step'] <= 6:
        raise ValueError('薛无眉P3轮次或子技能顺序不符')
    for key in ('entered_at', 'next_at', 'last_form_at', 'reverse_at', 'challenge_started_at', 'deadline', 'goal_at'):
        at = value[key]
        if at is not None and (type(at) not in (int, float) or not math.isfinite(at) or at < 0):
            raise ValueError('薛无眉P3时刻不符 ' + key)
    if type(value['goal_reached']) is not bool or type(value['failed']) is not bool:
        raise ValueError('薛无眉P3结果标志不符')
    if ((value['deadline'] is None) != (value['challenge_started_at'] is None)
            or value['deadline'] is not None and value['deadline'] != value['challenge_started_at'] + 60.):
        raise ValueError('薛无眉P3挑战截止不符')
    if value['goal_reached'] != (value['goal_at'] is not None):
        raise ValueError('薛无眉P3目标记录不符')
    if value['goal_at'] is not None and (value['deadline'] is None or value['goal_at'] >= value['deadline']):
        raise ValueError('薛无眉P3目标须在截止前完成')
    if value['local_form'] not in (None, 'outer', 'inner'):
        raise ValueError('薛无眉P3补充四式不符')
    cast = value['cast']
    if cast is not None:
        if (set(cast) != {'skill', 'at', 'due', 'origin', 'direction'}
                or value['step'] == 6 or cast['skill'] != STEPS[value['step']]
                or cast['due'] != cast['at'] + resources()['skills'][str(cast['skill'])]['fields']['m_fCastLength'] / 1000
                or len(cast['origin']) != 4 or not all(math.isfinite(v) for v in cast['origin'])
                or not math.isfinite(cast['direction'])):
            raise ValueError('薛无眉P3原读条顺序或几何不符')
    if value['mode'] == 'closed' and any(value[key] is not None for key in ('next_at', 'cast', 'local_form', 'reverse_at')):
        raise ValueError('薛无眉P3结束后仍有调度')


def damage_nodes():
    nodes = {}
    for skill in (235996, *STEPS):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        nodes[str(skill)] = dict(id=skill, fields={key: f[key] for key in (
            'm_eLifeDamageType', 'm_nLifeDamageValue', 'm_fLifeDamageFactor',
            'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'],
                distanceMax=max(f['m_nNeedsDistanceMax'], f['m_fSelectRange']),
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory' + str(i)] for i in range(1, 5)],
            source='original direct row; LOCAL form events declared separately', original_row_sha256=row['sha256'])
    return nodes


def inside_original(skill, origin, point, direction):
    from native_all_dungeon_attacks import inside_npc_shape
    f = resources()['skills'][str(skill)]['fields']
    geometry = dict(modelType=f['m_eSelectModelType'], height=f['m_nSelectHeight'],
        width=f['m_fSelectWide'], range=f['m_fSelectRange'], angle=f['m_fSelectAngle'],
        distanceOffset=f['m_fSelectDistanceOffset'], directionOffset=f['m_fSelectDirectionOffset'])
    return point[3] == origin[3] and inside_npc_shape(geometry, origin, point, direction)


class XueP3:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r

    @property
    def saved(self):
        return self.m.saved['p3']

    def expired(self, at=None):
        value = self.saved
        at = self.r.clock() if at is None else at
        return (self.m.saved['phase'] == 'p3' and value is not None and value['deadline'] is not None
                and not value['goal_reached'] and not value['failed'] and at >= value['deadline'])

    def validate_store(self, draft):
        if not self.expired():
            return
        old = self.r.context
        current = draft.travel['instance']
        actor = str(self.m.boss['actor'])
        if current['hp'][actor][0] < old['hp'][actor][0] or current['dead'] != old['dead']:
            raise DamageRejected('xuewumei_challenge_deadline')

    def prepare_stage(self, draft):
        state = draft.travel['instance']['xuewumei']
        if state['phase'] == 'p3_pending':
            state.update(phase='p3', p3=new_state(self.r.clock()))
        value = state['p3']
        if value is None:
            return
        hp, maximum = draft.travel['instance']['hp'][str(self.m.boss['actor'])]
        if state['phase'] == 'p3' and self.r.context['map_id'] == 11621:
            at = self.r.clock()
            if value['challenge_started_at'] is None and hp * 100 <= maximum * 60:
                value.update(challenge_started_at=at, deadline=at + 60.)
            if (not value['goal_reached'] and value['deadline'] is not None
                    and at < value['deadline'] and hp * 100 < maximum * 49):
                value.update(goal_reached=True, goal_at=at)
        if hp <= 0 or draft.powers[0][0] <= 0 or state['phase'] == 'closed':
            state['phase'] = 'closed'
            self.close_draft(draft)

    def close_draft(self, draft):
        state = draft.travel['instance']['xuewumei']
        value = state['p3']
        if value is not None:
            value.update(mode='closed', next_at=None, cast=None, local_form=None, reverse_at=None)
        self.m.retire_nodes(draft, [row['actor'] for row in state['circles']])
        state.update(cast=None, callbacks=[], circles=[], control=None)

    def project(self, combatant):
        if combatant.actor_id == self.m.boss['actor']:
            return replace(combatant, hp_floor=0)
        return combatant

    def poll_deadline(self):
        pending = self.m.pending
        if pending is not None and pending['kind'] == 'p3_failure':
            return self.m.retry()
        if not self.expired():
            return []
        if pending is not None:
            if self.r.store.state is not pending['before']:
                raise ValueError('薛无眉截止不能撤销已提交Store的安装尾段')
            self.m.pending = None
        self.m.read = self.m.read_signature = None
        self.r.c.active[0].entry_skills.cancel('xuewumei_deadline')
        packets = self.r._clear_casts()
        from native_dungeon_failure import prepare, commit
        at = self.r.clock()
        receipt = f'xuewumei:{self.m.token}:{self.m.saved["round"]}:p3-failure'

        def stage(draft):
            state = draft.travel['instance']['xuewumei']
            state['p3']['failed'] = True
            state['phase'] = 'closed'
            state['serial'] += 1
            self.close_draft(draft)
            self.m.prepare_stage(draft)

        proposal = prepare(self.r, self.m, receipt, '决战超时，60秒内未将气血压至49%以下', stage=stage)

        def finish():
            packets = commit(proposal, at=at)
            packets.extend(self.m.cleanup())
            return packets

        return packets + self.m.seal(proposal['draft'], finish, kind='p3_failure')

    def begin_cast(self):
        at = self.r.clock()
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        origin = self.m.boss['physical']
        skill = STEPS[self.saved['step']]
        direction = math.atan2(point[1] - origin[1], point[0] - origin[0])
        due = at + resources()['skills'][str(skill)]['fields']['m_fCastLength'] / 1000

        def change(draft):
            value = draft.travel['instance']['xuewumei']['p3']
            value.update(mode='sequence', cast=dict(skill=skill, at=at, due=due,
                origin=list(origin), direction=direction), next_at=None)

        def install():
            self.r.emit('xuewumei_p3_windup', skill=skill, at=at, due=due, cycle=self.saved['cycle'])
            return [build_cast_visual_probe(skill, self.m.boss['actor'], self.r.flow,
                                           routine=0x21, caster_direction=direction)]

        return self.m.marker('p3_windup', change, install)

    def issue(self, kind, skill, point, origin, direction, connected, *, damage=0, ordinary=0, at):
        return self.m.issue_hit(channel='p3', kind=kind, skill_id=skill, position=point,
            origin=origin, direction=direction, connected=connected,
            key=f'{self.saved["cycle"]}:{self.saved["step"]}', damage=damage,
            ordinary_skill=ordinary, at=at, source=self.m.boss)

    def impact(self):
        sample = self.r._sample()
        if sample is None:
            return []
        point, at = sample[0], self.r.clock()
        cast = self.saved['cast']
        skill, origin, direction = cast['skill'], cast['origin'], cast['direction']
        if skill == 235997:
            connected = (math.dist(point[:2], origin[:2]) >= resources()['local']['close_safe_radius_cm']
                         and inside_original(skill, origin, point, direction))
            return self.issue('p3_cone', skill, point, origin, direction, connected,
                              ordinary=skill if connected else 0, at=at)
        if skill == 236002:
            inside = inside_original(skill, origin, point, direction)
            damage = 0 if inside else math.ceil(self.r.store.state.powers[0][1] * resources()['local']['fullscreen_ratio'])
            return self.issue('p3_fullscreen', skill if inside else 235996, point, origin, direction,
                point[3] == origin[3], damage=damage, ordinary=skill if inside else 0, at=at)
        return self.issue('p3_original_zero', skill, point, origin, direction, point[3] == origin[3], at=at)

    def local_impact(self):
        sample = self.r._sample()
        if sample is None:
            return []
        point, at = sample[0], self.r.clock()
        cast = self.saved['cast']
        origin, direction = cast['origin'], cast['direction']
        form, local = self.saved['local_form'], resources()['local']
        distance = math.dist(point[:2], origin[:2])
        connected = point[3] == origin[3] and distance <= local['outer_safe_distance_cm']
        if form == 'inner':
            from native_entry_runtime import _snapshot
            facts = _snapshot(self.r, dict(spell=0, flow=0, target=0, observe_only=True))
            height = facts.get('native_height')
            jumping = (facts.get('original_native_is_air') is True and height is not None
                       and height >= local['jump_height_cm'])
            connected = connected and not jumping
        damage = math.ceil(self.r.store.state.powers[0][1] * local['form_ratio'])
        return self.issue('p3_' + form, 235996, point, origin, direction, connected, damage=damage, at=at)

    def prepare_hit(self, draft, hit, plan):
        value = draft.travel['instance']['xuewumei']['p3']
        cast = value['cast']
        if hit.kind not in ('p3_cone', 'p3_original_zero', 'p3_outer', 'p3_inner', 'p3_fullscreen'):
            raise ValueError('未知薛无眉P3事件')
        if cast is None or hit.key != f'{value["cycle"]}:{value["step"]}':
            raise ValueError('薛无眉P3事件不属于原子技能')
        if hit.kind == 'p3_original_zero' and hit.skill_id in (235999, 236001):
            value['local_form'] = 'outer' if hit.skill_id == 235999 else 'inner'
            return
        value.update(step=value['step'] + 1, cast=None, local_form=None, next_at=hit.at)
        if hit.kind == 'p3_fullscreen':
            value.update(mode='reverse_wait', last_form_at=hit.at, reverse_at=hit.at + 10., next_at=None)

    def poll(self):
        if self.expired():
            return self.poll_deadline()
        value = self.saved
        if value['mode'] == 'closed':
            return []
        at = self.r.clock()
        if value['mode'] == 'reverse':
            packets = self.m.poll_reverse()
            state = self.m.saved
            if self.m.pending is not None or state['cast'] is not None or state['callbacks'] or state['circles']:
                return packets

            def next_cycle(draft):
                p3 = draft.travel['instance']['xuewumei']['p3']
                p3.update(mode='waiting', cycle=p3['cycle'] + 1, step=0,
                          next_at=at + 10., reverse_at=None)

            return packets + self.m.marker('p3_cycle', next_cycle)
        if value['mode'] == 'reverse_wait':
            if at < value['reverse_at']:
                return []
            return self.m.begin_reverse(lambda draft: draft.travel['instance']['xuewumei']['p3'].update(mode='reverse'))
        if value['local_form'] is not None:
            return self.local_impact()
        if value['cast'] is not None:
            return self.impact() if at >= value['cast']['due'] else []
        return self.begin_cast() if at >= value['next_at'] else []

    def snapshot(self):
        value = self.saved
        text = '蝶舞四式，贴身、远离、跳起、减伤。'
        if value['deadline'] is not None and not value['goal_reached']:
            text += f' 决战剩余{max(0., value["deadline"] - self.r.clock()):.1f}秒，需降至49%以下。'
        elif value['goal_reached']:
            text += ' 决战目标已达成，继续击败薛无眉。'
        return dict(title='薛无眉 · 蝶舞', text=text, token=self.m.token, round=self.m.saved['round'],
            operations=[], targets=[], p3=copy.deepcopy(value), local_rules=True,
            original_f_verified=False, unfinished=resources()['unfinished'])

    def cleanup(self):
        # 本层全部调度已在唯一owner的Store/read中，运行清理由父层负责。
        return []
