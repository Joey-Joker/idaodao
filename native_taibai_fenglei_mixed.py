"""风雷破军混合范围由真实主击提交凭据授予追加伤害。"""
from dataclasses import dataclass
import copy

from native_taibai_mechanics import FENGLEI, LOCAL_RULES
from native_career_mechanic_state import profile_fingerprint

NPC_PULSES = 'fenglei_pojun_npcs'


@dataclass(frozen=True)
class NpcSource:
    commit: object
    token: str
    source: object
    facts: dict

    @property
    def phase(self):
        return self.commit.phase.issued

    @property
    def generation(self):
        return self.commit.phase.generation


@dataclass(frozen=True)
class NpcPulse:
    body: object
    parent: object
    center: tuple
    targets: tuple


def requested(actions):
    return any(a == dict(kind='area_damage_request', source='same_authorized_fenglei_leaf',
                        quote_each_owned_target=True, radius_cm=LOCAL_RULES['counter_radius_cm'],
                        local_radius=True, source_root=FENGLEI) for a in actions)


def prepare_npc(commit):
    """主NPC事务报价时锁定邻近玩家，提交成功后的安装入口才发布。"""
    from native_career_target_registry import bind, selected
    from native_player_combat_fenglei_area import collect

    phase = commit.phase
    if phase.issued['root'] != FENGLEI or not requested(phase.builder.actions):
        return {}
    player = getattr(phase.owner.c, 'player_combat', None)
    if player is None or player.entry is not phase.controller or player.host is not phase.owner:
        return {}
    primary = phase.drinking_hits[-1].damage_plan
    if primary['damage'] <= 0:
        return {}
    target = selected(bind(phase.owner, phase.controller, phase.facts), primary['target'])
    visual = next(raw for raw, issued in phase.controller.issued.items() if issued is phase.issued)
    token = f'npc:{id(phase.controller)}:{phase.generation}:{phase.issued["flow"]}:{phase.issued["ordinal"]}'
    source = NpcSource(commit, token, player.tx.binding, copy.deepcopy(phase.facts))
    with player.manager.registry.lock:
        return collect(player, source, source, target.physical, visual)


def install_npc(commit):
    if not commit.fenglei_players:
        return
    player = commit.phase.owner.c.player_combat
    for pending in commit.fenglei_players.values():
        validate_npc(player, pending.parent)
    player.fenglei_areas.update(commit.fenglei_players)


def validate_npc(player, source):
    from native_career_phase_bridge import Commit, _SEAL

    commit = source.commit
    phase = commit.phase
    cast = phase.owner.casts.get((FENGLEI, phase.issued['flow']))
    if (type(commit) is not Commit or commit.seal is not _SEAL
            or phase.controller is not player.entry or phase.owner is not player.host
            or commit.action.token not in player.entry._career_action_installed
            or source.source != player.tx.binding or phase.scope != player.entry.scope
            or phase.generation != player.entry.generation
            or phase.profile_sha256 != profile_fingerprint(player.entry.profile)
            or source.facts != phase.facts or phase.actual_leaf != FENGLEI
            or not requested(phase.builder.actions) or phase.drinking_hits[-1].damage_plan['damage'] <= 0
            or cast is None or not cast['charged'] or cast['entry_generation'] != phase.generation):
        raise ValueError('风雷混合范围缺少原NPC主击已安装凭据')


def prepare_player(player, body, request, ack, result):
    from native_career_target_registry import bind, within

    if not ack.accepted or ack.value['plan']['damage'] <= 0 or not requested(result.batch.actions):
        return None
    player.tx.validate_ack(request, ack)
    center = tuple(ack.value['target_facts']['target_position'])
    registry = bind(player.host, player.entry, body.facts)
    targets = tuple((t.actor, t.generation) for t in within(registry, center, LOCAL_RULES['counter_radius_cm'])
                    if body.cast['generation_map'].get(t.actor) == t.generation)
    return NpcPulse(body, request, center, targets) if targets else None


def install_player(player, pulse):
    if pulse is None:
        return
    player.fenglei_npcs[pulse.parent.token] = pulse
    player.entry.state['status'].setdefault(NPC_PULSES, []).append(pulse.parent.token)


def poll_npcs(player):
    if not player.fenglei_npcs or player.tx.blocked:
        return []
    from native_career_tick_owner import poll

    keys = player.entry.state['status'].get(NPC_PULSES, ())
    for key in tuple(player.fenglei_npcs):
        if key not in keys:
            player.fenglei_npcs.pop(key)
    return poll(player.entry) if player.fenglei_npcs else []


def current(player, pulse):
    from native_player_combat_phase import _sha

    entry = player.entry
    return (entry.clock() < pulse.body.phase['expires'] and entry.generation == pulse.body.generation
            and entry.scope == pulse.body.scope and player.tx.binding == pulse.parent.source
            and _sha(entry.profile) == pulse.body.profile)


def validate_player(player, pulse):
    from native_player_combat_phase import _signature

    job = player.manager.transfers.jobs[pulse.parent.token]
    player.manager.transfers._check(job)
    if (not current(player, pulse) or pulse.body.signature != _signature(pulse.body)
            or job.request != pulse.parent or job.status != 'settled' or not job.target_committed
            or not job.ack.accepted or not job.ack.value['hit'] or job.ack.value['plan']['damage'] <= 0):
        raise ValueError('风雷混合NPC追加需要已提交玩家饮血凭据')


def prepare_tick(entry, state, facts, registry):
    from native_career_target_registry import within

    keys = state.get('status', {}).get(NPC_PULSES, ())
    if not keys:
        return state, []
    player = registry.owner.c.player_combat
    after = copy.deepcopy(state)
    after['status'].pop(NPC_PULSES)
    actions = []
    for key in keys:
        pulse = player.fenglei_npcs[key]
        if not current(player, pulse):
            continue
        validate_player(player, pulse)
        for target in within(registry, pulse.center, LOCAL_RULES['counter_radius_cm']):
            if (target.actor, target.generation) in pulse.targets:
                actions.append(dict(kind='followup_damage', source_root=FENGLEI, target=target.actor,
                                    target_generation=target.generation, fenglei_player_parent=key,
                                    multiplier=1., trigger_recursive=False, extra_resources_charged=False))
    return after, actions


def coefficient(entry, action, context, root):
    key = action.get('fenglei_player_parent')
    if key is None:
        return None
    from native_career_target_registry import bind, selected
    from native_dungeon_damage import catalog_from_profile
    from native_player_combat_fenglei_area import contains, node

    player = entry._career_cast_owner.c.player_combat
    pulse = player.fenglei_npcs[key]
    validate_player(player, pulse)
    target = selected(bind(player.host, entry, context), action['target'])
    expected = dict(kind='followup_damage', source_root=FENGLEI, target=target.actor,
                    target_generation=target.generation, fenglei_player_parent=key,
                    multiplier=1., trigger_recursive=False, extra_resources_charged=False)
    if (root != FENGLEI or action != expected or (target.actor, target.generation) not in pulse.targets
            or not contains(pulse.center, target.physical)
            or key not in entry.state['status'].get(NPC_PULSES, ())):
        raise ValueError('风雷玩家饮血NPC追加目标或代次与原范围不符')
    catalog = catalog_from_profile(entry.profile)
    catalog['nodes'][str(FENGLEI)] = node(entry.profile, entry.actor, entry.clock, context['position'], pulse.center)
    return FENGLEI, None, FENGLEI, False, catalog


def installed_tick(prepared):
    before = (prepared.action.before_state or {}).get('status', {}).get(NPC_PULSES, ())
    after = prepared.controller.state['status'].get(NPC_PULSES, ())
    keys = set(before) - set(after)
    if not keys:
        return
    player = prepared.owner.c.player_combat
    for key in keys:
        player.fenglei_npcs.pop(key)
