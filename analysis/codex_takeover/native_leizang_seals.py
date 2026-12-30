"""雾隐雷藏P2三系六式。40秒周期来自资料，区域与减伤为LOCAL。"""
from collections import deque
from dataclasses import dataclass
import copy
import hashlib
import json
import math
import random

from native_career_action_read import now as action_now
from native_dungeon_hazard import HazardHit

CYCLE_MS = 40000
WARNING_MS = 5000
P2_BOUNDS = {11617: (40, 80), 11618: (65, 90)}
FORMS = {
    'fog_inner': ('fog', '雾·内圈（LOCAL）', '距场心900以外安全'),
    'fog_outer': ('fog', '雾·外圈（LOCAL）', '距场心900以内安全'),
    'shadow_horizontal': ('shadow', '影·横带（LOCAL）', '离场心横带，|相对y|大于400安全'),
    'shadow_vertical': ('shadow', '影·纵带（LOCAL）', '离场心纵带，|相对x|大于400安全'),
    'thunder_repel': ('thunder', '雷·驱', '贴墙，距场心1800至2400安全（LOCAL区域）'),
    'thunder_gather': ('thunder', '雷·聚', '聚中场，距场心600以内安全（LOCAL区域）'),
}
SCHOOLS = {'fog': '雾', 'shadow': '影', 'thunder': '雷'}


def dangerous(form, position, center):
    dx, dy = position[0] - center[0], position[1] - center[1]
    distance = math.hypot(dx, dy)
    if position[3] != center[3] or distance > 2400:
        return True
    return {
        'fog_inner': distance <= 900,
        'fog_outer': distance > 900,
        'shadow_horizontal': abs(dy) <= 400,
        'shadow_vertical': abs(dx) <= 400,
        'thunder_repel': distance < 1800,
        'thunder_gather': distance > 600,
    }[form]


def damage_for(form, position, center, maximum, selection):
    if not dangerous(form, position, center):
        return 0
    damage = (maximum * 30 + 99) // 100
    return (damage * 20 + 99) // 100 if selection == FORMS[form][0] else damage


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def store_signature(value):
    return hashlib.sha256(repr(value).encode()).hexdigest()


def in_phase(mid, hp):
    low, high = P2_BOUNDS[mid]
    return hp[1] * low < hp[0] * 100 <= hp[1] * high


def initial(now):
    at = round(now * 1000)
    return dict(start_ms=at, next_ms=at + CYCLE_MS, round=0, form=None,
                warning_ms=0, impact_ms=0, selection=None, batch=None)


def finished(state):
    result = copy.deepcopy(state)
    result.update(form=None, warning_ms=0, impact_ms=0, selection=None, batch=None)
    return result


def validate_saved(state):
    required = {'start_ms', 'next_ms', 'round', 'form', 'warning_ms', 'impact_ms', 'selection', 'batch'}
    if type(state) is not dict or set(state) != required:
        raise ValueError('三系结印存档字段不符')
    for key in ('start_ms', 'next_ms', 'round', 'warning_ms', 'impact_ms'):
        if type(state[key]) is not int or not 0 <= state[key] < 2**64:
            raise ValueError('三系结印时间或轮次不符')
    if state['selection'] is not None and state['selection'] not in SCHOOLS:
        raise ValueError('三系结印变身不符')
    if state['form'] is None:
        if state['warning_ms'] or state['impact_ms'] or state['selection'] or state['batch']:
            raise ValueError('未预警的三系结印携带结算')
    elif (state['form'] not in FORMS or not state['round']
          or state['impact_ms'] != state['warning_ms'] + WARNING_MS
          or state['next_ms'] != state['warning_ms'] + CYCLE_MS):
        raise ValueError('三系结印预警与结算期限不符')
    batch = state['batch']
    if batch is not None:
        if set(batch) != {'round', 'form', 'at_ms', 'targets', 'index', 'seal'}:
            raise ValueError('三系结印批次字段不符')
        sealed = {key: value for key, value in batch.items() if key not in ('index', 'seal')}
        if (batch['round'] != state['round'] or batch['form'] != state['form']
                or fingerprint(sealed) != batch['seal']
                or type(batch['index']) is not int or not 0 <= batch['index'] <= len(batch['targets'])):
            raise ValueError('三系结印原封存批次不符')
        leases = set()
        for row in batch['targets']:
            if (set(row) != {'lease', 'actor', 'scene', 'position', 'maximum', 'selection', 'damage'}
                    or type(row['lease']) is not str or row['lease'] in leases
                    or type(row['actor']) is not int or type(row['scene']) is not str
                    or len(row['scene']) != 32 or any(c not in '0123456789abcdef' for c in row['scene'])
                    or type(row['maximum']) is not int or row['maximum'] <= 0
                    or type(row['damage']) is not int or row['damage'] < 0
                    or type(row['position']) is not list or len(row['position']) != 4
                    or row['selection'] is not None and row['selection'] not in SCHOOLS):
                raise ValueError('三系结印原目标不符')
            leases.add(row['lease'])


@dataclass(frozen=True)
class SealHit(HazardHit):
    at: float = 0.
    form: str = ''
    selection: object = None
    before: str = ''
    shared_source: object = None

    @property
    def source(self):
        if self.shared_source is not None:
            return self.shared_source.attack['npc']
        return self.controller.boss

    @property
    def receipt(self):
        if self.shared_source is not None:
            return self.shared_source.attack['event']
        return f'lz-seal:{self.controller.r.instance}:{self.controller.token}:{self.serial}'

    def validate(self):
        return self.controller.validate_hit(self)

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['notes'] = ['三系六式来自资料；区域、30%HP与匹配减免80%为LOCAL。']
        return plan

    def stage(self, draft, control):
        self.validate()
        if self.receipt in self.controller.r.context['casts']:
            raise ValueError('三系结印来袭重复提交')
        self.controller.stage_hit(self, draft, control)
        context = draft.travel['instance']
        if self.receipt not in context['casts']:
            context['casts'] = (context['casts'] + [self.receipt])[-256:]

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('三系结印缺少同Store完成回执')
        self.controller.hit_committed(self)


class Seals:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.proposal = None
        self.pending = None
        self.commands = deque()
        self.shared_command = None

    @property
    def boss(self):
        member = self.r.shared_npc
        return self.m.boss if member is None or member.is_owner else member.encounter.npc

    @property
    def token(self):
        return self.m.token

    def validate_hit(self, hit):
        if hit.shared_source is not None:
            from native_leizang_seals_shared import validate_hit
            return validate_hit(hit)
        if (self.m.seals is not self or self.pending is not hit or not self.active() or self.saved is None
                or fingerprint(self.saved) != hit.before or self.saved['round'] != hit.serial
                or self.saved['form'] != hit.form or self.saved['selection'] != hit.selection
                or hit.actors != (self.r.mall.actor,) or hit.source_actor != self.boss['actor']
                or hit.skill_id != self.m.spec['feedback_skill'] or hit.ordinary_skill):
            raise ValueError('三系结印原来袭来源已变化')

    def stage_hit(self, hit, draft, control):
        if hit.shared_source is not None:
            from native_leizang_seals_shared import stage_hit
            stage_hit(hit, draft)
        else:
            draft.travel['instance']['leizang']['seals'] = finished(self.saved)

    def hit_committed(self, hit):
        self.pending = None
        self.r.emit('leizang_seal_hit', receipt=hit.receipt, round=hit.serial,
                    form=hit.form, selection=hit.selection, damage=hit.damage, logical_at=hit.at)

    def cancel(self):
        self.pending = None
        self.proposal = None
        if self.r.shared_npc is None:
            while self.commands:
                self.portal_result(self.commands.popleft(), 'rejected', '已离开本轮结印')

    @property
    def saved(self):
        return (self.r.context.get('leizang') or {}).get('seals')

    def authority(self):
        member = self.r.shared_npc
        if member is None:
            return self
        team = member.encounter.leizang
        return None if team is None else team.owner.runtime.document_mechanics.seals

    def active(self):
        member = self.r.shared_npc
        if member is None:
            return self.m.active() and in_phase(self.m.mid, self.boss['hp'])
        return (not self.m.closed and not self.m.failed and not member.closed and not member.encounter.closed
                and member.ready and member.encounter.leizang is not None
                and member.encounter.npc_identity == id(member.encounter.leizang.owner.runtime.boss)
                and self.r.document_mechanics is self.m and self.r.active()
                and (self.r.mall.actor, self.m.mid, self.r.scene, self.r.instance) == self.m.scope
                and in_phase(self.m.mid, self.boss['hp']))

    def stage_boundary(self, draft):
        context = draft.travel.get('instance')
        if not context or context['id'] != self.r.instance:
            return
        member = self.r.shared_npc
        hp = context['hp'].get(str(self.boss['actor']), self.boss['hp'])
        local = context.get('leizang')
        if context['phase'] != 'active' or not in_phase(self.m.mid, hp):
            if local is not None:
                local.pop('seals', None)
            return
        if local is None:
            if member is None:
                local = self.m._initial_state(action_now(self.r))
            else:
                from native_leizang_shared import local_state
                team = member.encounter.leizang
                token = self.m.token if team is None else team.token
                local = local_state(self.r, token, action_now(self.r))
            local.update(targets=[], next_hit_ms=0, phase_done=True)
            context['leizang'] = local
        if 'seals' not in local and (member is None or member.is_owner):
            local['seals'] = initial(action_now(self.r))
        if draft.powers[0][0] <= 0 and 'seals' in local:
            local['seals']['selection'] = None

    def prepare_save(self, state, event):
        draft = copy.deepcopy(self.r.store.state)
        local = draft.travel['instance'].get('leizang')
        if local is None:
            from native_leizang_shared import local_state
            local = local_state(self.r, self.authority().m.token, action_now(self.r))
            local.update(targets=[], next_hit_ms=0, phase_done=True)
            draft.travel['instance']['leizang'] = local
        local['seals'] = copy.deepcopy(state)
        self.m.stage_boundary(draft)
        return dict(before=self.r.store.state, draft=draft, signature=store_signature(draft), event=event)

    def commit_save(self, proposal):
        if (self.r.store.state is not proposal['before']
                or store_signature(proposal['draft']) != proposal['signature']):
            raise ValueError('三系结印提交原Store或草稿已变化')
        self.r._commit(proposal['draft'])

    def _finish_solo_proposal(self):
        proposal = self.proposal
        self.commit_save(proposal)
        self.proposal = None
        if proposal['event'] == 'warning':
            return self.r._notice(self.snapshot()['text'])
        return []

    def warning(self, state, now):
        state = copy.deepcopy(state)
        number = state['round'] + 1
        # 独立LOCAL选择，失败重试保留整份草稿，不消耗职业战斗RNG。
        form = random.Random(f'{self.m.token}:seal:{number}').choice(tuple(FORMS))
        at = round(now * 1000)
        state.update(round=number, form=form, warning_ms=at, impact_ms=at + WARNING_MS,
                     next_ms=at + CYCLE_MS, selection=None, batch=None)
        return state

    def enqueue(self, command):
        member = self.r.shared_npc
        if member is not None:
            from native_leizang_seals_shared import enqueue
            return enqueue(member, command)
        self.commands.append(dict(command=copy.deepcopy(command), proposal=None))

    def form_state(self, command, state):
        authority = self.authority()
        if (not self.active() or self.r.store.state.powers[0][0] <= 0 or state is None
                or not state['form'] or command['mechanic_token'] != authority.m.token
                or command['mechanic_round'] != state['round']
                or round(action_now(self.r) * 1000) >= state['impact_ms']):
            raise ValueError('三系结印变身已不属于当前预警')
        school = command['operation'].removeprefix('seal_form:')
        if command['operation'] != 'seal_form:' + school or school not in SCHOOLS:
            raise ValueError('无效三系结印变身')
        current = self.saved
        if current and current['round'] == state['round'] and current['selection'] is not None:
            raise ValueError('本轮已经选择变身')
        result = copy.deepcopy(state)
        if self is not authority:
            result['batch'] = None
        result['selection'] = school
        return result

    def portal_result(self, request, status, message):
        portal = self.r.c.portal
        cid = request['command']['command_id']
        with portal.lock:
            portal.seen[cid] = status
            portal.last_result = dict(command_id=cid, status=status, message=message)

    def poll(self):
        if self.proposal is not None:
            packets = self._finish_solo_proposal()
            if packets:
                return packets
        if not self.active():
            self.cancel()
            return []
        if self.commands:
            request = self.commands[0]
            if request['proposal'] is None:
                try:
                    state = self.form_state(request['command'], self.saved)
                except ValueError as error:
                    self.portal_result(request, 'rejected', str(error))
                    self.commands.popleft()
                    return []
                request['proposal'] = self.prepare_save(state, request['command']['command_id'])
            self.commit_save(request['proposal'])
            self.portal_result(request, 'executed', '本轮变身已提交')
            self.commands.popleft()
            return []
        if not self.boss['aggro']:
            return []
        now = action_now(self.r)
        if self.saved is None:
            self.proposal = self.prepare_save(initial(now), 'start')
            return self._finish_solo_proposal()
        state = self.saved
        if state['form'] is None:
            if round(now * 1000) < state['next_ms']:
                return []
            self.proposal = self.prepare_save(self.warning(state, now), 'warning')
            return self._finish_solo_proposal()
        if round(now * 1000) < state['impact_ms']:
            return []
        sample = self.r._sample()
        if sample is None or sample[0][3] != self.boss['physical'][3]:
            return []
        if self.pending is None:
            position = tuple(sample[0])
            self.pending = SealHit(self, state['round'], (self.r.mall.actor,), position,
                damage_for(state['form'], position, self.boss['spawn_physical'],
                           self.r.store.state.powers[0][1], state['selection']),
                skill_id=self.m.spec['feedback_skill'], source_actor=self.boss['actor'],
                at=now, form=state['form'], selection=state['selection'], before=fingerprint(state))
        return self.r._attack(self.pending.position, environment=self.pending)

    def snapshot(self):
        authority = self.authority()
        state = None if authority is None else authority.saved
        local = self.saved
        selected = local['selection'] if local and state and local['round'] == state['round'] else None
        now = round(action_now(self.r) * 1000)
        warning = bool(self.active() and state and state['form'] and now < state['impact_ms'])
        operations = [dict(id='seal_form:' + school, label='本轮变身·' + label,
                           enabled=warning and selected is None and self.r.store.state.powers[0][0] > 0)
                      for school, label in SCHOOLS.items()]
        center = tuple(self.boss['spawn_physical'])
        text = 'P2每40秒结印，本地Portal可在预警中选择一次变身。'
        if state and state['form']:
            school, label, response = FORMS[state['form']]
            text = f'{label}，{response}。结算剩余{max(0, state["impact_ms"]-now)/1000:.1f}秒。'
            text += f' 选择{SCHOOLS[school]}变身可减免80%结印基础伤害（LOCAL）。'
        sample = self.r._sample()
        text += f' 场心({center[0]:.0f},{center[1]:.0f})，场地半径2400（LOCAL）。'
        if sample is not None:
            text += f' 当前相对位置({sample[0][0]-center[0]:.0f},{sample[0][1]-center[1]:.0f})。'
        if selected:
            text += ' 已选变身·' + SCHOOLS[selected] + '。'
        return dict(kind='leizang', title='雾隐雷藏·三系六式', token=self.m.token if authority is None else authority.m.token,
                    round=0 if state is None else state['round'], targets=[], text=text,
                    operations=operations, entities=[], multiplayer_ready=self.r.shared_npc is not None,
                    original_f_verified=False)

