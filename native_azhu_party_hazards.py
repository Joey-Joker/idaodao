"""共享扇/花的逐人几何与个人易伤草稿，沿用原阿筑连续碰撞函数。

Contact 是计算结果。调用方仍须由原环境来源、本人 EventRead 和 Incoming
封存HP/职业结果，再把本模块生成的个人草稿并入同一个 Store。
"""
from dataclasses import dataclass
import copy
import math

from native_dungeon_azhu import Event, fan_position, first_circle, first_cylinder, resources
from native_azhu_party_yanwu import Participant, Path


@dataclass(frozen=True)
class Contact:
    participant: Participant
    path: Path
    hazard_id: str
    kind: str
    at_ms: float
    at_ns: int
    position: tuple
    base_damage: int

    @property
    def receipt(self):
        return f'{self.hazard_id}:to:{self.participant.actor}'


def initial_member(generation, actor, at_ms):
    return dict(generation=generation, actor=actor, elapsed=at_ms,
                fan_hits={}, stacks=0, stacks_until=0)


def _fan_contact(fan, lanterns, path, left_ms, right_ms):
    start = max(left_ms, fan['born'])
    end = min(right_ms, fan['until'])
    if start > end or start >= fan['until']:
        return None
    # 从原出生点计算灯柱首次命中，迟处理成员仍看到原先已经发生的遮挡。
    origin, finish = fan_position(fan, fan['born']), fan_position(fan, fan['until'])
    pillar_fractions = [fraction for point in lanterns
                        if (fraction := first_circle(origin, finish, point, 160 + fan['radius'])) is not None]
    stopped_at = (fan['born'] + (fan['until'] - fan['born']) * min(pillar_fractions)
                  if pillar_fractions else fan['until'])
    end = min(end, stopped_at)
    if start > end:
        return None
    cuts = sorted({start, end, *(path.elapsed(sample.received_ns) for sample in path.batch.samples
                                if start < path.elapsed(sample.received_ns) < end)})
    segments = tuple(zip(cuts, cuts[1:])) or ((start, end),)
    for left, right in segments:
        a, b = path.position_at(left), path.position_at(right)
        f0, f1 = fan_position(fan, left), fan_position(fan, right)
        if a[3] != b[3] or a[3] != f0[3]:
            continue
        fraction = first_cylinder(tuple(f0[i] - a[i] for i in range(3)),
                                  tuple(f1[i] - b[i] for i in range(3)),
                                  40 + fan['radius'], 180)
        if fraction is None:
            continue
        at = left + (right - left) * fraction
        # 原碰撞合同规定同刻灯柱先于玩家；寿命右端不再命中。
        if at >= stopped_at or at >= fan['until']:
            continue
        position = tuple(path.position_at(at))
        rule = resources()['proposal']['fans']
        damage = rule['base_damage'] * (rule['summer_multiplier'] if fan['kind'] == 'summer' else 1)
        return Contact(path.participant, path, fan['id'], 'fan', at,
                       path.nanoseconds(at), position, damage)
    return None


def contacts(map_id, fans, flowers, lanterns, paths, member_states, *, left_ms, right_ms):
    """一个生命周期不变区间内所有成员的真实Batch，右端花tick包含。"""
    if not left_ms < right_ms:
        raise ValueError('多人阿筑接触区间须正向推进')
    if len({path.participant.actor for path in paths}) != len(paths):
        raise ValueError('同一区间不能重复提供同一角色的位置生命')
    result = []
    rule = resources()['proposal']['yanwu']
    for path in paths:
        participant = path.participant
        if path.batch.scope[2] != map_id:
            raise ValueError('多人阿筑位置来自其他地图')
        # 缺真正右端须由原Batch抛HistoryPaused，不能按末位置补造路径。
        path.position_at(left_ms)
        path.position_at(right_ms)
        state = member_states[participant.actor]
        if state['actor'] != participant.actor or state['elapsed'] != left_ms:
            raise ValueError('个人花扇草稿游标未接续原事件区间')
        for fan in fans:
            if not fan['id'].startswith(state['generation'] + ':'):
                raise ValueError('飞扇不属于本遭遇代次')
            if fan['id'] in state['fan_hits']:
                continue
            contact = _fan_contact(fan, lanterns, path, left_ms, right_ms)
            if contact is not None:
                result.append(contact)
        for flower in flowers:
            if not flower['id'].startswith(state['generation'] + ':'):
                raise ValueError('花璇不属于本遭遇代次')
            period = rule['flower_tick_ms']
            # 独立成员从自身已提交cursor重放，不能使用团长当前next_tick跳历史。
            index = max(1, math.floor((left_ms - flower['landed']) / period) + 1)
            at = flower['landed'] + index * period
            while at <= right_ms and at < flower['until']:
                point = path.position_at(at)
                center = flower['center']
                if (point[3] == center[3] and abs(point[2] - center[2]) <= 180
                        and math.dist(point[:2], center[:2]) <= rule['flower_radius_cm']):
                    identity = f"{flower['id']}:tick:{index}"
                    result.append(Contact(participant, path, identity, 'flower', at,
                        path.nanoseconds(at), tuple(point), rule['flower_tick_damage']))
                index += 1
                at = flower['landed'] + index * period
    # 同刻扇先于花沿原Timeline顺序，同类实体按稳定ID、角色ID结算。
    return tuple(sorted(result, key=lambda hit: (
        hit.at_ns, hit.kind != 'fan', hit.hazard_id, hit.participant.actor)))


def resolve(before, contacts, *, until_ms, fan_expiry):
    """在副本逐击yield原Event，接收原职业计算的(fully_avoided, alive)。"""
    drafts = copy.deepcopy(before)
    seen = set()
    dead = set()
    previous_ns = -1
    for contact in contacts:
        actor = contact.participant.actor
        state = drafts[actor]
        if (contact.at_ns < previous_ns or contact.at_ms < state['elapsed']
                or contact.at_ms > until_ms or contact.receipt in seen
                or state['actor'] != actor):
            raise ValueError('多人花扇事件顺序、角色或重复回执不符')
        previous_ns = contact.at_ns
        seen.add(contact.receipt)
        if actor in dead:
            continue
        if contact.at_ms >= state['stacks_until']:
            state.update(stacks=0, stacks_until=0)
        damage = contact.base_damage * (1 + state['stacks']) if contact.kind == 'fan' else contact.base_damage
        event = Event(contact.kind, contact.receipt, contact.at_ms, contact.position, damage)
        avoided, alive = yield contact, event
        if type(avoided) is not bool or type(alive) is not bool:
            raise ValueError('花扇结果须来自原职业完整规避及最终HP存活判定')
        if contact.kind == 'fan':
            if contact.hazard_id in state['fan_hits']:
                raise ValueError('同一玩家重复消费原飞扇')
            state['fan_hits'][contact.hazard_id] = fan_expiry[contact.hazard_id]
            if not avoided:
                state['stacks'] += 1
                state['stacks_until'] = contact.at_ms + resources()['proposal']['vulnerability']['duration_ms']
        if not alive:
            state.update(stacks=0, stacks_until=0)
            dead.add(actor)
        state['elapsed'] = contact.at_ms
    for state in drafts.values():
        if until_ms < state['elapsed']:
            raise ValueError('个人花扇提交游标不能倒退')
        state['elapsed'] = until_ms
        state['fan_hits'] = {key: expiry for key, expiry in state['fan_hits'].items() if expiry > until_ms}
        if until_ms >= state['stacks_until']:
            state.update(stacks=0, stacks_until=0)
    return drafts
