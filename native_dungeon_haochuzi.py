"""郝厨子投食与饥饿。原模板/资料阶段，LOCAL食物、周期和攻击倍率。"""
from collections import deque
import copy
from dataclasses import replace
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import uuid

from native_career_action_read import now as action_now


BOSSES = {11305: 20908104, 11321: 20909247, 11496: 20909104}
FOODS = ('rice', 'meat', 'vegetable')


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).resolve().parent / 'static/dungeons/haochuzi.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    if data['schema'] != 'offline-haochuzi-v1' or tuple(row['id'] for row in data['foods']) != FOODS:
        raise ValueError('郝厨子资料版本或食物集合不符')
    return data


def validate_saved(value, context):
    required = {'token', 'round', 'serial', 'requested', 'carried', 'hunger',
                'due_wall_ms', 'enraged', 'receipts'}
    if type(value) is not dict or set(value) != required or context['map_id'] not in BOSSES:
        raise ValueError('郝厨子存档字段或地图不符')
    if type(value['token']) is not str or re.fullmatch('[0-9a-f]{32}', value['token']) is None:
        raise ValueError('郝厨子存档场次不符')
    for key in ('round', 'serial', 'hunger', 'due_wall_ms'):
        if type(value[key]) is not int or not 0 <= value[key] < 2**63:
            raise ValueError('郝厨子存档时间或计数不符')
    if (value['hunger'] > resources()['rules']['max_hunger'] or not value['due_wall_ms']
            or value['serial'] < value['round'] or type(value['enraged']) is not bool):
        raise ValueError('郝厨子存档轮次或饥饿不符')
    for key in ('requested', 'carried'):
        if value[key] is not None and value[key] not in FOODS:
            raise ValueError('郝厨子存档食物不符')
    if value['requested'] is None and value['carried'] is not None:
        raise ValueError('郝厨子非索食期携带食物')
    if value['requested'] is not None and not value['round']:
        raise ValueError('郝厨子索食轮次缺失')
    receipts = value['receipts']
    if (type(receipts) is not list or len(receipts) > 256
            or any(type(cid) is not str or re.fullmatch('[0-9a-f]{32}', cid) is None for cid in receipts)
            or len(set(receipts)) != len(receipts)):
        raise ValueError('郝厨子投食回执不符')


class Haochuzi:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.mid = runtime.context['map_id']
        if (self.boss['row']['boss_id'], self.boss['row']['template_id']) != (2, BOSSES[self.mid]):
            raise ValueError('郝厨子原模板不符')
        self.rules = resources()['rules']
        self.scope = (runtime.instance, runtime.scene, runtime.mall.actor)
        self.token = self.saved['token'] if self.saved is not None else uuid.uuid4().hex
        # 持久期限使用墙钟，当前场次随动作时间推进。重连按新时钟对恢复原期限。
        self.wall_origin = runtime.store.wall_clock() - action_now(runtime)
        self.commands = deque()
        self.pending = None

    @property
    def saved(self):
        return self.r.context.get('haochuzi')

    def now_ms(self):
        return round((self.wall_origin + action_now(self.r)) * 1000)

    def active(self):
        return (self.r.document_mechanics is self and self.r.boss is self.boss
                and self.r.context is not None and self.r.context['phase'] == 'active'
                and (self.r.instance, self.r.scene, self.r.mall.actor) == self.scope
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def enraged(self, hp=None):
        hp = self.boss['hp'] if hp is None else hp
        return 0 < hp[0] * 100 <= hp[1] * resources()['phase']['enrage_hp_percent']

    def stage_boundary(self, proposed, *, resetting=False):
        context = proposed.travel.get('instance')
        if not context or context['id'] != self.scope[0] or 'haochuzi' not in context:
            return
        hp = context['hp'].get(str(self.boss['actor']), self.boss['hp'])
        if resetting or hp[0] <= 0 or context['phase'] != 'active':
            context.pop('haochuzi')
            return
        context['haochuzi']['enraged'] = self.enraged(hp)
        if proposed.powers[0][0] <= 0:
            context['haochuzi']['carried'] = None

    def multiplier(self):
        hunger = 0 if self.saved is None else self.saved['hunger']
        factor = (100 + hunger * self.rules['hunger_attack_percent']) / 100
        return factor * (self.rules['enrage_attack_percent'] / 100 if self.enraged() else 1)

    def project(self, combatant):
        note = '郝厨子LOCAL饥饿/狂暴攻击倍率'
        if (not self.active() or combatant.actor_id != self.boss['actor'] or not combatant.alive
                or note in combatant.adapter_notes):
            return combatant
        factor = self.multiplier()
        if factor == 1:
            return combatant
        scale = lambda value: min(2**31 - 1, value * factor)
        stats = replace(combatant.stats,
                        external_attack=tuple(scale(v) for v in combatant.stats.external_attack),
                        internal_attack=tuple(scale(v) for v in combatant.stats.internal_attack),
                        typed_attack={key: scale(v) for key, v in combatant.stats.typed_attack.items()},
                        extra_attack=tuple(scale(v) for v in combatant.stats.extra_attack))
        return replace(combatant, stats=stats,
                       adapter_notes=combatant.adapter_notes + (note,))

    def holding(self):
        return False

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def open_stage(self, job, position):
        return None, []

    def table(self, food):
        row = next(row for row in resources()['foods'] if row['id'] == food)
        center = self.boss['spawn_physical']
        return (center[0] + row['offset'][0], center[1] + row['offset'][1], center[2], center[3])

    def near(self, target, radius, *, position=None):
        if position is None:
            sample = self.r._sample()
            if sample is None:
                return False
            position = sample[0]
        return (position[3] == target[3] and abs(position[2] - target[2]) <= self.rules['vertical_tolerance']
                and math.dist(position[:2], target[:2]) <= radius)

    def available(self):
        return (self.active() and self.saved is not None and self.saved['requested'] is not None
                and self.now_ms() < self.saved['due_wall_ms'] and not self.commands and self.pending is None)

    def snapshot(self):
        state = self.saved
        available = self.available()
        carried = None if state is None else state['carried']
        operations = []
        tables = []
        names = {row['id']: row['label'] for row in resources()['foods']}
        for food in FOODS:
            point = self.table(food)
            tables.append(dict(food=food, position=list(point), origin='LOCAL'))
            operations.append(dict(id='haochuzi:take:' + food,
                                   label=f'取{names[food]}（LOCAL {round(point[0])},{round(point[1])}）',
                                   enabled=available and carried is None
                                   and self.near(point, self.rules['pickup_radius'])))
        operations.append(dict(id='haochuzi:feed', label='投喂携带的食物',
                               enabled=available and carried is not None
                               and self.near(self.boss['physical'], self.rules['feed_radius'])))
        requested = None if state is None else state['requested']
        text = '等待索食。' if requested is None else f'郝厨子想吃{names[requested]}。'
        text += ' 携带' + ('无' if carried is None else names[carried])
        text += f'，饥饿{0 if state is None else state["hunger"]}层，攻击倍率{self.multiplier():g}。'
        if state is not None:
            text += f' 本轮剩余{max(0, state["due_wall_ms"] - self.now_ms()) / 1000:.1f}秒。'
        if self.enraged():
            text += ' 20%狂暴已生效。'
        text += ' 食物、桌位、周期和倍率为LOCAL，靠近坐标后通过本页取食/投喂。'
        return dict(kind='haochuzi', title='郝厨子·投食与饥饿', token=self.token,
                    round=0 if state is None else state['round'], text=text,
                    operations=operations, tables=tables, targets=[], entities=[],
                    original_f_verified=False, original_visual_verified=False)

    def interact(self, command):
        if any(row['command_id'] == command['command_id'] for row in self.commands):
            return
        self.commands.append(copy.deepcopy(command))

    def portal_result(self, command, status, text):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=text)
            while len(portal.seen) > 256:
                portal.seen.pop(next(iter(portal.seen)))

    def cleanup(self):
        self.pending = None
        while self.commands:
            self.portal_result(self.commands.popleft(), 'rejected', '已离开郝厨子当前场次')
        return []

    def prepare(self, after, event, command=None):
        after['serial'] += 1
        receipt = f'hcz:{self.token}:{after["serial"]}'
        if command is not None:
            after['receipts'] = (after['receipts'] + [command['command_id']])[-256:]
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance']['haochuzi'] = after
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [receipt])[-256:]
        self.pending = dict(before=self.r.store.state, saved=copy.deepcopy(self.saved),
                            after=copy.deepcopy(after), draft=draft, receipt=receipt,
                            event=event, command=command)

    def finish(self):
        proposal = self.pending
        if not self.active() or self.saved != proposal['saved']:
            command = proposal['command']
            self.pending = None
            if command is not None:
                self.portal_result(self.commands.popleft(), 'rejected', '原投食状态已变化')
            return []
        if self.r.store.state is not proposal['before']:
            # 其他系统可在重试前提交自己的Store。只移植已封存的本机制差量。
            draft = copy.deepcopy(self.r.store.state)
            draft.travel['instance']['haochuzi'] = copy.deepcopy(proposal['after'])
            draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [proposal['receipt']])[-256:]
            proposal.update(before=self.r.store.state, draft=draft)
        self.r._commit(proposal['draft'])
        self.pending = None
        if proposal['command'] is not None:
            self.portal_result(self.commands.popleft(), 'executed', '投食操作已提交。')
        self.r.emit('haochuzi_committed', instance=self.r.instance, token=self.token,
                    serial=self.saved['serial'], round=self.saved['round'],
                    event_kind=proposal['event'], hunger=self.saved['hunger'],
                    command_id=None if proposal['command'] is None else proposal['command']['command_id'],
                    receipt=proposal['receipt'])
        return self.r._notice(self.snapshot()['text'])

    def command_state(self, command, *, state=None, position=None):
        state = self.saved if state is None else state
        if (not self.active() or state is None or command['mechanic_token'] != self.token
                or command['mechanic_round'] != state['round'] or state['requested'] is None
                or self.now_ms() >= state['due_wall_ms']):
            raise ValueError('投食轮次或期限已变化')
        result = copy.deepcopy(state)
        operation = command['operation']
        if operation.startswith('haochuzi:take:'):
            food = operation.removeprefix('haochuzi:take:')
            if (food not in FOODS or state['carried'] is not None
                    or not self.near(self.table(food), self.rules['pickup_radius'], position=position)):
                raise ValueError('取食需要空手并靠近对应桌位')
            result['carried'] = food
            return result, 'take'
        if (operation != 'haochuzi:feed' or state['carried'] is None
                or not self.near(self.boss['physical'], self.rules['feed_radius'], position=position)):
            raise ValueError('投食需要携带食物并靠近郝厨子')
        result['carried'] = None
        if state['carried'] == state['requested']:
            result['hunger'] = max(0, state['hunger'] - self.rules['correct_relief'])
            result['requested'] = None
            result['due_wall_ms'] = self.now_ms() + self.rules['rest_ms']
            return result, 'correct'
        result['hunger'] = min(self.rules['max_hunger'], state['hunger'] + self.rules['wrong_hunger'])
        return result, 'wrong'

    def poll(self):
        if not self.active():
            return self.cleanup()
        if self.pending is not None:
            return self.finish()
        if self.commands:
            command = self.commands[0]
            if self.saved is not None and command['command_id'] in self.saved['receipts']:
                self.portal_result(self.commands.popleft(), 'executed', '此投食请求已提交。')
                return []
            try:
                after, event = self.command_state(command)
            except ValueError as error:
                self.portal_result(self.commands.popleft(), 'rejected', str(error))
                return []
            self.prepare(after, event, command)
            return self.finish()
        if not self.boss['aggro']:
            return []
        now = self.now_ms()
        if self.saved is None:
            state = dict(token=self.token, round=0, serial=0, requested=None, carried=None,
                         hunger=0, due_wall_ms=now + self.rules['first_request_ms'],
                         enraged=self.enraged(), receipts=[])
            self.prepare(state, 'start')
            return self.finish()
        if now < self.saved['due_wall_ms']:
            return []
        state = copy.deepcopy(self.saved)
        event = 'request'
        if state['requested'] is not None:
            state['hunger'] = min(self.rules['max_hunger'], state['hunger'] + self.rules['missed_hunger'])
            event = 'missed'
        state['requested'] = FOODS[state['round'] % len(FOODS)]
        state['round'] += 1
        state['carried'] = None
        # 一次公共poll结算一个到期轮次，迟执行保持原截止而不平移时间轴。
        state['due_wall_ms'] += self.rules['request_ms']
        self.prepare(state, event)
        return self.finish()
