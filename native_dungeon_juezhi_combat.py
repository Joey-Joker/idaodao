"""绝智三傀儡共用原职业攻击提案与本人 Store。"""
from dataclasses import dataclass
import copy
import hashlib
import json

import dungeon_journal

_SEAL = object()


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode()).hexdigest()


def _state(m):
    return dict(token=m.token, serial=m.serial, state=copy.deepcopy(m.state))


@dataclass(frozen=True)
class Transition:
    seal: object
    mechanic: object
    store_before: object
    scope: tuple
    before: dict
    targets: tuple
    payload: dict
    sha256: str

    def __deepcopy__(self, memo):
        return self


class Combat:
    def __init__(self, mechanic, draft):
        self.m = mechanic
        self.store_before = mechanic.r.store.state
        self.scope = mechanic.bound_scope
        self.before = _state(mechanic)
        self.state = copy.deepcopy(mechanic.state)
        self.actors = tuple(mechanic.targets())
        self.targets = tuple((a, node, tuple(node['hp']), tuple(node['dingli']))
                             for a, node in mechanic.targets().items())
        self.hp = {str(a): list(draft.travel['instance']['hp'][str(a)]) for a in self.actors}
        self.dp = {str(a): list(node['dingli']) for a, node in mechanic.targets().items()}
        self.impacts = []
        self.healed = set()
        self.control_kind = None
        self.created = {}
        self.start_window = False
        self.sealed = False

    def __deepcopy__(self, memo):
        result = copy.copy(self)
        for name in ('before', 'state', 'hp', 'dp', 'impacts', 'healed', 'created'):
            setattr(result, name, copy.deepcopy(getattr(self, name), memo))
        return result

    def fingerprint(self):
        return _hash(dict(before=self.before, state=self.state, hp=self.hp, dp=self.dp,
                          impacts=self.impacts, control=self.control_kind, created=self.created))

    def validate_base(self):
        m = self.m
        if (self.sealed or m.r.store.state is not self.store_before or _state(m) != self.before
                or m.r.document_mechanics is not m or m.scope() != self.scope):
            raise ValueError('绝智傀儡攻击提案所属场次或 Store 已变化')

    def staged_hp(self, actor):
        return tuple(self.hp[str(actor)])

    def staged_dingli(self, actor):
        return tuple(self.dp[str(actor)])

    def project(self, npc):
        return self.m.project(npc, state=self.state)

    def advance(self, draft, receipt, plans, rng):
        self.validate_base()
        if any(row['receipt'] == receipt for row in self.impacts):
            raise ValueError('绝智傀儡攻击批次重复')
        context = draft.travel['instance']
        for plan in plans:
            key = str(plan['target'])
            if (tuple(plan['expected_hp']) != tuple(self.hp[key])
                    or tuple(plan['expected_dingli']) != tuple(self.dp[key])
                    or list(plan['new_hp']) != context['hp'][key]):
                raise ValueError('绝智傀儡报价与逐次 HP/定力不一致')
            self.hp[key] = list(plan['new_hp'])
            self.dp[key] = list(plan['new_dingli'])
        owner_hp = self.hp[str(self.m.boss['actor'])]
        for bid, threshold in ((2, 80), (4, 60)):
            if owner_hp[0] * 100 <= owner_hp[1] * threshold and bid not in self.state['joined']:
                self.state['joined'].append(bid)
        for actor, node in self.m.targets().items():
            bid = node['row']['boss_id']
            if self.hp[str(actor)][0] == 0 and bid not in self.state['down']:
                self.state['down'].append(bid)
                if bid == 4:
                    self.start_window = True
        if set(self.state['down']) == {1, 2, 4} and not self.state['closed']:
            from native_dungeon_runtime import actor_id
            for bid in (1, 2, 4):
                actor = actor_id(self.m.r.instance, bid)
                if actor in context['dead']:
                    raise ValueError('绝智傀儡奖励身份已结清')
                context['dead'].append(actor)
                loot = self.m.r.reward_provider(context['map_id'], bid, rng)
                dungeon_journal.death(draft, self.m.r.instance, context['map_id'], bid,
                                      loot, final=False, started_at=context['created'])
            self.state.update(closed=True, deadline=None, next_heal=None)
        self.impacts.append(dict(receipt=receipt, plans=copy.deepcopy(plans)))

    def control(self, draft, kind, *, nodes=None, now=None):
        self.validate_base()
        context = draft.travel['instance']
        self.control_kind = kind
        if kind == 'spawn':
            self.created = copy.deepcopy(nodes)
            for actor, node in self.created.items():
                self.hp[str(actor)] = list(node['hp'])
                self.dp[str(actor)] = list(node['dingli'])
                context['hp'][str(actor)] = list(node['hp'])
        elif kind == 'heal':
            if 4 not in self.state['joined'] or 4 in self.state['down']:
                raise ValueError('越九九当前不能治疗')
            ticks = int((now - self.state['next_heal']) // 1) + 1
            if ticks <= 0:
                raise ValueError('越九九治疗未到期')
            for actor, node in self.m.targets().items():
                key = str(actor)
                if node['row']['boss_id'] not in self.state['down']:
                    self.hp[key][0] = min(self.hp[key][1], self.hp[key][0] + 12000 * ticks)
                    context['hp'][key] = list(self.hp[key])
            self.state['next_heal'] += ticks
        elif kind == 'timeout':
            if self.state['deadline'] is None or now < self.state['deadline']:
                raise ValueError('绝智傀儡易伤尚未到期')
            for key, hp in self.hp.items():
                self.hp[key] = [hp[1], hp[1]]
                self.dp[key] = [self.dp[key][1]] * 2
                context['hp'][key] = list(self.hp[key])
            self.state.update(down=[], deadline=None, next_heal=now + 1,
                              round=self.state['round'] + 1)
        else:
            raise ValueError('未知绝智傀儡控制事务')

    def seal(self, draft):
        self.validate_base()
        if not self.impacts and self.control_kind is None:
            return None
        context = draft.travel['instance']
        if any(context['hp'].get(key) != hp for key, hp in self.hp.items()):
            raise ValueError('绝智傀儡最终 HP 与提案不一致')
        marker = f'juezhi:{self.m.token}:{self.m.serial}'
        if marker in context['casts']:
            raise ValueError('绝智傀儡重复封存')
        context['casts'] = (context['casts'] + [marker])[-256:]
        payload = dict(marker=marker, state=copy.deepcopy(self.state), hp=copy.deepcopy(self.hp),
                       dp=copy.deepcopy(self.dp), impacts=copy.deepcopy(self.impacts),
                       created=copy.deepcopy(self.created), control=self.control_kind,
                       start_window=self.start_window, retired=[])
        self.sealed = True
        return Transition(_SEAL, self.m, self.store_before, self.scope, self.before,
                          self.targets, payload,
                          _hash(dict(scope=self.scope, before=self.before, payload=payload)))


def begin(owner, draft):
    from native_dungeon_juezhi import JuezhiPuppets
    m = owner.document_mechanics
    return Combat(m, draft) if type(m) is JuezhiPuppets and m.active() else None


def validate(t, draft, *, after_store=False):
    if t is None:
        return
    if (type(t) is not Transition or t.seal is not _SEAL
            or _hash(dict(scope=t.scope, before=t.before, payload=t.payload)) != t.sha256):
        raise ValueError('绝智傀儡封存提案变化')
    m = t.mechanic
    if m.r.document_mechanics is not m or m.scope() != t.scope or _state(m) != t.before:
        raise ValueError('绝智傀儡事务已换代或已安装')
    if not after_store:
        if m.r.store.state is not t.store_before:
            raise ValueError('绝智傀儡原 Store 变化')
        for actor, node, hp, dp in t.targets:
            if m.targets().get(actor) is not node or tuple(node['hp']) != hp or tuple(node['dingli']) != dp:
                raise ValueError('绝智傀儡原目标变化')
    context = draft.travel['instance']
    if (any(context['hp'].get(key) != hp for key, hp in t.payload['hp'].items())
            or t.payload['marker'] not in context['casts']):
        raise ValueError('绝智傀儡最终 Store 与封存提案不符')


def installed(t):
    if t is None:
        return []
    m = t.mechanic
    validate(t, m.r.store.state, after_store=True)
    m.state = copy.deepcopy(t.payload['state'])
    m.serial += 1
    now = m.r.clock()
    if t.payload['start_window'] and not m.state['closed']:
        m.state.update(deadline=now + 300, next_heal=None)
    packets = []
    for actor, packed in t.payload['created'].items():
        node = copy.deepcopy(packed)
        m.nodes[actor] = node
        m.r.dungeon_units[actor] = node
        packets.extend(m.spawn_packets(node))
        if node['row']['boss_id'] == 4:
            m.state['next_heal'] = now + 1
    m.combo.after_combat(t, now)
    m.target_transition = t
    m.history.append(dict(kind=t.payload['control'] or 'attack', serial=m.serial,
                          at=now, state=copy.deepcopy(m.state)))
    return packets


def finish_targets(t):
    if t is None:
        return []
    import time
    from native_dungeon_packets import build_unit_powers, build_unit_dead
    from npc_protocol import build_npc_leave
    m = t.mechanic
    if m.finished_serial >= t.before['serial']:
        return []
    if m.target_transition is not t:
        raise ValueError('绝智傀儡目标收尾事务不符')
    packets = []
    for actor, node in m.targets().items():
        node['hp'] = tuple(m.r.context['hp'][str(actor)])
        node['dingli'] = tuple(t.payload['dp'][str(actor)])
        packets.append(build_unit_powers(actor, hp=node['hp'], dingli=node['dingli']))
    if t.payload['control'] == 'timeout':
        for node in m.targets().values():
            packets.append(build_npc_leave(node['actor']))
            packets.extend(m.spawn_packets(node))
    if m.state['closed']:
        m.r.next_stage = m.r.clock() + 3
        packets.extend(build_unit_dead(actor, timestamp=int(time.time())) for actor in m.targets())
        for actor in tuple(m.nodes):
            m.r.dungeon_units.pop(actor)
            packets.append(build_npc_leave(actor))
        m.nodes.clear()
    m.finished_serial = t.before['serial']
    m.target_transition = None
    return packets


def finish_incoming(owner, transition, draft):
    return transition


def final_quoted_hp(action, actor):
    return tuple(action.after_store_state.travel['instance']['hp'][str(actor)])
