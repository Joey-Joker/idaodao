"""花间酌：原受方 Store 成功后，仅原攻击者连接接收两秒幻定。

守势沿用已付款 Entry 的 LOCAL 0.8 秒窗口；幻定采用原文两秒逻辑控制，
不猜测客户端 Buff、伤害或动画。排队等待计入两秒期限。
"""
from dataclasses import dataclass
from types import SimpleNamespace
import copy

from native_career_mechanic_state import profile_fingerprint
from native_player_combat_relation import Rejected
from native_raid_team import TeamRejected

ROOT = 20012001
SECONDS = 2.
POLICY = 'LOCAL 花间酌：原已付款守势单次免伤；原攻击者幻定2秒逻辑控制，客户端动画未验证'


def _counter(actions):
    return [a for a in actions if a.get('feature') == 'huajian.counter']


def split_actions(calc, actions, facts):
    requested = _counter(actions)
    if not requested:
        return actions
    guard = calc._base_state['career_semantics']['9']['statuses']['huajian']
    action, = requested
    if (calc.entry.profile['id'] != 9 or ROOT not in calc.entry.profile['skills']
        or not facts['hit'] or facts['incoming_damage'] <= 0 or facts['pierces_immunity']
        or facts.get('huajian_guard_owned_active') is not True
        or guard['source'] != ROOT or facts['now'] >= guard['until']
        or action['kind'] not in ('control', 'control_resisted')
        or action['source_root'] != ROOT or action['source_actor'] != calc.entry.actor
        or action['target'] != calc.attacker.actor or action['control'] != 'huanding'
        or action['seconds'] != SECONDS or action.get('owner_must_revalidate') is not True):
        raise ValueError('花间酌真人幻定须对应本次有效命中、原已付款守势及原攻击者')
    return [a for a in actions if a is not action]


@dataclass(frozen=True)
class Pulse:
    source: object
    target: object
    source_key: tuple
    target_key: tuple
    source_entry: int
    target_entry: int
    profile: str
    duel: str | None
    battlefield: tuple | None
    event: str
    flow: int
    until: float


def installed(owner, entry, relation, transition, *, committed_store):
    requested = _counter(transition.batch.actions)
    if not requested:
        return
    action, = requested
    from native_career_incoming import Transition, _SEAL, _fingerprint
    from native_taibai_player_poxue_effects import suppresses_control_output

    receipt = entry._career_incoming_receipts[transition.receipt]
    if (type(transition) is not Transition or transition.seal is not _SEAL
        or transition.payload_sha256 != _fingerprint(transition)
        or transition.controller.owner is not owner or transition.controller.entry is not entry
        or transition.controller.player_source.relation is not relation
        or relation.target.actor != entry.actor or transition.event_id != relation.request_token
        or owner.store.state is not committed_store or not receipt['installed']
        or receipt['token'] is not transition.token
        or transition.effects.token not in entry._career_action_installed
        or receipt.get('yihua_huajian_installed')):
        raise ValueError('花间酌幻定必须在原受方唯一 Store 与职业效果安装后发布')
    receipt['yihua_huajian_installed'] = True
    now = entry.clock()
    if action['kind'] == 'control_resisted' or suppresses_control_output(entry.state, entry.actor, transition.scope, now):
        return
    player = owner.c.player_combat
    event = 'yihua-huajian:' + transition.event_id
    queue = player.manager.yihua_huajian.setdefault(relation.source.token, {})
    queue[event] = Pulse(relation.target, relation.source,
        relation.target_snapshot.view_key, relation.source_snapshot.view_key,
        id(entry), relation.source_snapshot.entry_id, profile_fingerprint(entry.profile),
        relation.duel, relation.battlefield, event, relation.flow, now + SECONDS)


def poll(player):
    queue = player.manager.yihua_huajian.get(player.lease.token)
    if not queue or player.blocked or player.c.fashion_youyu.blocked:
        return ()
    from native_player_combat_control import (_array_ward, _immune_lease, _install_layers,
        _stage_spec, superarmor)
    from native_taibai_player_poxue_effects import suppresses_control_output
    from native_raid_actor_protocol import build_stop

    entry, host = player.entry, player.host
    relations = player.manager.relations
    now = entry.clock()
    packets = []
    for event, pulse in tuple(queue.items()):
        if (now >= pulse.until or id(entry) != pulse.target_entry or pulse.duel is not None
            and (relations.members.get(pulse.source.token) != pulse.duel
                 or relations.members.get(pulse.target.token) != pulse.duel)):
            queue.pop(event)
            continue
        try:
            # 原来袭方向的战场授权仍须有效；控制只交给同一个原攻击者。
            if pulse.battlefield is not None and relations._battlefield(pulse.target, pulse.source) != pulse.battlefield:
                queue.pop(event)
                continue
            source, target = relations._pair(pulse.source, pulse.target, battlefield=pulse.battlefield is not None)
            snapshot = relations._snapshot(pulse.source)
        except (Rejected, TeamRejected):
            queue.pop(event)
            continue
        if ((source.key(pulse.source), target.key(pulse.target)) != (pulse.source_key, pulse.target_key)
            or snapshot.entry_id != pulse.source_entry or profile_fingerprint(snapshot.profile) != pulse.profile
            or suppresses_control_output(snapshot.state, pulse.source.actor, snapshot.context['scope'], now)):
            queue.pop(event)
            continue
        sample = host._sample()
        if sample is None:
            continue
        queue.pop(event)
        scope = tuple(target.scope)
        wire = tuple(sample['position'])
        position = (*sample['physical_position'], wire[3])
        base = entry.fresh_state(scope)
        if (host.store.state.powers[0][0] <= 0 or _immune_lease(entry, base, scope, now)
            or superarmor(entry, base, scope, now) or _array_ward(host, entry, scope, position, now)):
            continue
        state = copy.deepcopy(base)
        clone = copy.copy(entry)
        reaction = SimpleNamespace(root=ROOT, source=pulse.source, flow=pulse.flow,
            target_snapshot=SimpleNamespace(entry_id=id(entry)))
        _stage_spec(clone, state, packets, reaction, scope, now, event,
            ('huanding', 'huanding', None, (pulse.until - now) * 1000, ':huajian-control'))
        state['status']['player_control_layers']['huanding']['offline_rule'] = POLICY
        entry.scope = scope
        _install_layers(entry, host, scope, base, state, clone.serial, ('huanding',), now, wire)
        entry.cancel('player_yihua_huajian_huanding')
        packets.append(build_stop(entry.actor, tuple(round(v) for v in wire[:3]) + (wire[3],), 0.))
    if not queue:
        player.manager.yihua_huajian.pop(player.lease.token, None)
    if packets:
        player.c.fashion_youyu.publish_current()
    return tuple(packets)


def close(player):
    for token, queue in tuple(player.manager.yihua_huajian.items()):
        for event, pulse in tuple(queue.items()):
            if player.lease in (pulse.source, pulse.target):
                queue.pop(event)
        if not queue:
            player.manager.yihua_huajian.pop(token)
