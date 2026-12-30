"""神武门第三首领资料机制，保留现有苗斩鬼模板及原普通攻击。

资料未给出的周期、范围、伤害和普通图P4阈值均为LOCAL。
个人实例保留被缠待援，共享场次经Portal解缠，原F协议待验。
"""
import copy
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import uuid

from native_career_action_read import now as action_now
from native_dungeon_hazard import HazardHit


BOSSES = {11305: 20908102, 11321: 20909245, 11496: 20909102}
NAMES = {'bind': '缠影', 'knife': '天王飞刀', 'slash': '脑残劈'}
BIND_LABEL = '缠影待援'


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).resolve().parent / 'static/dungeons/shenwumen_miaotianwang.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    if data['schema'] != 'offline-shenwumen-miaotianwang-v1':
        raise ValueError('苗天王资料版本不符')
    return data


def p4_threshold(mid, maximum):
    phase = resources()['phase']
    return phase['challenge_hp'] if mid == 11496 else maximum * phase['normal_local_percent'] // 100


def contains(warning, position, rules):
    center = warning['origin'] if warning['kind'] == 'slash' else warning['center']
    if position[3] != center[3] or abs(position[2] - center[2]) > rules['height']:
        return False
    dx, dy = position[0] - center[0], position[1] - center[1]
    if math.hypot(dx, dy) > rules[warning['kind']]['radius']:
        return False
    if warning['kind'] != 'slash':
        return True
    delta = math.atan2(dy, dx) - warning['direction']
    angle = abs(math.atan2(math.sin(delta), math.cos(delta)))
    return angle <= math.radians(rules['slash']['angle']) / 2


def validate_saved(value, context, actor):
    fields = {'token', 'actor', 'serial', 'bound', 'warning', 'knife_left',
              'next_bind_ms', 'next_knife_ms', 'next_slash_ms'}
    if (type(value) is not dict or not fields <= set(value) or set(value) - fields - {'bound_receipt'} or context['map_id'] not in BOSSES
            or context['phase'] != 'active' or value['actor'] != actor):
        raise ValueError('苗天王存档字段或作用域不符')
    if type(value['token']) is not str or re.fullmatch('[0-9a-f]{32}', value['token']) is None:
        raise ValueError('苗天王场次令牌不符')
    for key in ('actor', 'serial', 'knife_left', 'next_bind_ms', 'next_knife_ms', 'next_slash_ms'):
        if type(value[key]) is not int or not 0 <= value[key] < 2**63:
            raise ValueError('苗天王存档数值不符 ' + key)
    if type(value['bound']) is not bool or not 0 <= value['knife_left'] <= resources()['rules']['knife']['shots']:
        raise ValueError('苗天王束缚或连续投掷次数不符')
    if 'bound_receipt' in value and (not value['bound'] or type(value['bound_receipt']) is not str
            or not 1 <= len(value['bound_receipt']) <= 200):
        raise ValueError('缠影束缚来源不符')
    warning = value['warning']
    if warning is None:
        return
    if (type(warning) is not dict or set(warning) - {'shared_target'} != {'kind', 'due_ms', 'origin', 'center', 'direction'}
            or warning['kind'] not in NAMES or type(warning['due_ms']) is not int
            or not 0 < warning['due_ms'] < 2**63
            or type(warning['direction']) not in (int, float) or not math.isfinite(warning['direction'])):
        raise ValueError('苗天王预警存档不符')
    if 'shared_target' in warning:
        target = warning['shared_target']
        if (type(target) is not dict or set(target) != {'lease', 'scene', 'generation'}
                or type(target['lease']) is not str or not target['lease']
                or type(target['scene']) is not str or not target['scene']
                or type(target['generation']) is not int or target['generation'] < 1):
            raise ValueError('苗天王共享预警目标不符')
    for key in ('origin', 'center'):
        point = warning[key]
        if (type(point) is not list or len(point) != 4
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in point)
                or type(point[3]) is not int or not 0 <= point[3] <= 255):
            raise ValueError('苗天王预警地形坐标不符')


@dataclass(frozen=True)
class MiaoHit(HazardHit):
    before: str = ''
    kind: str = ''

    @property
    def receipt(self):
        m = self.controller
        return f'miaotianwang:{m.r.instance}:{m.token}:{self.serial + 1}'

    def validate(self):
        m = self.controller
        if (m.pending is not self or not m.active()
                or json.dumps(m.saved, sort_keys=True) != self.before
                or self.serial != m.saved['serial'] or self.kind != m.saved['warning']['kind']
                or self.actors != (m.r.mall.actor,) or self.source_actor != m.boss['actor']):
            raise ValueError('苗天王封存来袭来源已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['notes'] = ['苗天王资料行为使用LOCAL范围/伤害，沿原职业防御链结算。',
                         '当前第三首领原普攻仅作反馈载体，未宣称为原缠影/飞刀/大劈技能。']
        return plan

    def stage(self, draft, control):
        self.validate()
        m = self.controller
        state = m.resolved_state()
        if self.kind == 'bind' and control is not None and draft.powers[0][0] > 0:
            state.update(bound=True, bound_receipt=self.receipt)
        draft.travel['instance']['miaotianwang'] = state

    def committed(self):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('苗天王来袭缺少同Store完成凭据')
        if m.active() and (m.saved is None or m.saved['serial'] != self.serial + 1):
            raise ValueError('苗天王来袭序号未提交')
        m.pending = None
        m.r.emit('miaotianwang_impact', instance=m.r.instance, hit_kind=self.kind,
                 receipt=self.receipt, hit=True, serial=self.serial + 1)


class MiaoTianwang:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.mid = runtime.context['map_id']
        if (self.boss['row']['boss_id'], self.boss['row']['template_id']) != (3, BOSSES[self.mid]):
            raise ValueError('苗天王资料机制需要现有原第三首领')
        self.scope = (runtime.instance, runtime.scene, runtime.mall.actor)
        self.rules = resources()['rules']
        self.token = self.saved['token'] if self.saved is not None else uuid.uuid4().hex
        self.wall_origin = runtime.store.wall_clock() - action_now(runtime)
        self.pending = None

    @property
    def saved(self):
        return self.r.context.get('miaotianwang')

    def now_ms(self):
        return round((self.wall_origin + action_now(self.r)) * 1000)

    def active(self):
        r = self.r
        return (r.document_mechanics is self and r.boss is self.boss and r.context is not None
                and r.context['phase'] == 'active' and self.scope == (r.instance, r.scene, r.mall.actor)
                and self.boss['hp'][0] > 0 and r.store.state.powers[0][0] > 0)

    def bound(self):
        return self.active() and self.saved is not None and self.saved['bound']

    def in_p4(self):
        return 0 < self.boss['hp'][0] <= p4_threshold(self.mid, self.boss['hp'][1])

    def stage_boundary(self, draft, *, resetting=False):
        context = draft.travel.get('instance')
        if context is None or context['id'] != self.scope[0] or 'miaotianwang' not in context:
            return
        hp = context['hp'].get(str(self.boss['actor']), self.boss['hp'])
        if resetting or context['phase'] != 'active' or hp[0] <= 0 or draft.powers[0][0] <= 0:
            context.pop('miaotianwang')

    def holding(self):
        return False

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def open_stage(self, job, position):
        return None, []

    def cleanup(self):
        self.pending = None
        return []

    def snapshot(self):
        from native_miaotianwang_shared import current
        team = current(self.r)
        if team is not None:return team.snapshot(self.r.shared_npc)
        warning = None if self.saved is None else copy.deepcopy(self.saved['warning'])
        state = '缠影命中，等待同实例队友救援。' if self.bound() else '持续走位避开落点；大劈预警后绕至背面。'
        if warning is not None:
            state += f' {NAMES[warning["kind"]]}剩余{max(0, warning["due_ms"] - self.now_ms()) / 1000:.1f}秒。'
        state += ' 周期、几何和伤害为LOCAL；原F、多人救援与原红圈视觉尚未接入。'
        return dict(kind='miaotianwang', title='苗天王·资料机制', token=self.token,
                    round=0 if self.saved is None else self.saved['serial'], text=state,
                    warning=warning, bound=self.bound(), p4=self.in_p4(),
                    threshold=p4_threshold(self.mid, self.boss['hp'][1]),
                    operations=[], targets=[], entities=[],
                    original_f_verified=False, original_visual_verified=False,
                    multiplayer_verified=False)

    def prepare(self, after, event):
        after['serial'] += 1
        receipt = f'miaotianwang:{self.r.instance}:{self.token}:{after["serial"]}'
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance']['miaotianwang'] = after
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [receipt])[-256:]
        self.pending = dict(before=self.r.store.state, saved=copy.deepcopy(self.saved),
                            after=copy.deepcopy(after), draft=draft, receipt=receipt, event=event)

    def finish(self):
        proposal = self.pending
        if not self.active() or self.saved != proposal['saved']:
            self.pending = None
            return []
        if self.r.store.state is not proposal['before']:
            draft = copy.deepcopy(self.r.store.state)
            draft.travel['instance']['miaotianwang'] = copy.deepcopy(proposal['after'])
            draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [proposal['receipt']])[-256:]
            proposal.update(before=self.r.store.state, draft=draft)
        self.r._commit(proposal['draft'])
        self.pending = None
        self.r.emit('miaotianwang_committed', instance=self.r.instance, event_kind=proposal['event'],
                    serial=self.saved['serial'], receipt=proposal['receipt'],
                    warning=copy.deepcopy(self.saved['warning']))
        return self.r._notice(self.snapshot()['text'])

    def resolved_state(self):
        state = copy.deepcopy(self.saved)
        warning = state['warning']
        kind = warning['kind']
        conf = self.rules[kind]
        state['serial'] += 1
        state['warning'] = None
        if kind == 'knife':
            state['knife_left'] -= 1
        if kind == 'knife' and state['knife_left']:
            state['next_knife_ms'] = warning['due_ms'] + conf['gap_ms']
        else:
            state['next_' + kind + '_ms'] = warning['due_ms'] + conf['repeat_ms']
        return state

    def poll(self):
        if not self.active():
            return self.cleanup()
        if type(self.pending) is MiaoHit:
            return self.r._attack(self.pending.position, environment=self.pending)
        if self.pending is not None:
            return self.finish()
        if not self.boss['aggro']:
            return []
        now = self.now_ms()
        if self.saved is None:
            state = dict(token=self.token, actor=self.r.mall.actor, serial=0, bound=False,
                         warning=None, knife_left=0,
                         next_bind_ms=now + self.rules['bind']['first_ms'],
                         next_knife_ms=now + self.rules['knife']['first_ms'], next_slash_ms=0)
            self.prepare(state, 'start')
            return self.finish()
        from native_miaotianwang_shared import current
        team = current(self.r)
        warning = self.saved['warning']
        if team is not None and warning is not None and warning['kind'] == 'slash':
            return [] if now < warning['due_ms'] else team.begin_slash(warning)
        target = team.sample(warning) if team is not None else None
        sample = self.r._sample() if team is None else (target['position'], None) if target else None
        if sample is None:
            if team is not None and warning is not None and now >= warning['due_ms']:
                state = self.resolved_state();state['serial'] -= 1
                self.prepare(state, warning['kind'] + '_retired')
                return self.finish()
            return []
        point = sample[0]
        if warning is not None:
            if now < warning['due_ms']:
                return []
            if contains(warning, point, self.rules):
                if team is not None:return team.begin(target, warning)
                kind = warning['kind']
                self.pending = MiaoHit(self, self.saved['serial'], (self.r.mall.actor,), tuple(point),
                                       self.rules[kind]['damage'],
                                       skill_id=resources()['encounters'][str(self.mid)]['feedback_skill'],
                                       source_actor=self.boss['actor'],
                                       before=json.dumps(self.saved, sort_keys=True), kind=kind)
                return self.r._attack(point, environment=self.pending)
            state = self.resolved_state()
            state['serial'] -= 1
            self.prepare(state, warning['kind'] + '_miss')
            return self.finish()
        due = []
        if self.in_p4():
            due.append((self.saved['next_slash_ms'], 'slash'))
        if not (self.bound() if team is None else target['bound']):
            due.append((self.saved['next_bind_ms'], 'bind'))
        due.append((self.saved['next_knife_ms'], 'knife'))
        deadline, kind = min(due)
        if now < deadline:
            return []
        state = copy.deepcopy(self.saved)
        if kind == 'knife' and not state['knife_left']:
            state['knife_left'] = self.rules['knife']['shots']
        origin = self.boss['physical']
        state['warning'] = dict(kind=kind, due_ms=now + self.rules[kind]['windup_ms'],
                               origin=list(origin), center=list(point),
                               direction=math.atan2(point[1] - origin[1], point[0] - origin[0]))
        if team is not None:
            state['warning']['shared_target'] = {key: target[key] for key in ('lease', 'scene', 'generation')}
        self.prepare(state, kind + '_warning')
        return self.finish()
