"""风雷破军玩家饮血回执触发的范围追加，沿用NPC路径的本地范围与系数。"""
from dataclasses import asdict, dataclass
import copy
import math

from native_dungeon_damage import damage_row
from native_taibai_mechanics import FENGLEI, LOCAL_RULES, attack_passives
from native_player_combat_relation import Rejected
from native_player_combat_transfer import Prepared, TransferRejected
from native_raid_team import TeamRejected

KEY = 'fenglei-area:'
MARK = 'fenglei_pojun_area'
POLICY = 'LOCAL Fenglei Pojun target-centered 500cm sphere; same original numeric leaf, one additional hit per living authorized player, no recursive rewards'


@dataclass(frozen=True)
class Pending:
    parent: object
    body: object
    target: object
    duel: object
    battlefield: object
    center: tuple
    visual: bytes


def contains(center, position):
    return (center[3] == position[3]
            and math.dist(center[:3], position[:3]) <= LOCAL_RULES['counter_radius_cm'])


def prepare(service, body, request, ack, result):
    if not ack.accepted or not any(a['kind'] == 'area_damage_request' for a in result.batch.actions):
        return {}
    service.tx.validate_ack(request, ack)
    # 与现有NPC追加路径一致，护盾全吸收不生成追加伤害。
    if ack.value['plan']['damage'] <= 0:
        return {}
    center = tuple(ack.value['target_facts']['target_position'])
    return collect(service, request, body, center, service.raw[request.key])


def collect(service, parent, body, center, visual):
    pending = {}
    for peer, duel, battlefield in service.manager.relations.combat_opponents(service.lease):
        snapshot = service.manager.casts.snapshots.get(peer.token)
        if (snapshot is None or snapshot.context['powers'][0][0] <= 0
                or not contains(center, snapshot.context['position'])):
            continue
        binding = service.manager.transfers.bindings[peer.token]
        key = f'{KEY}{parent.token}:{peer.actor}'
        pending[key] = Pending(parent, body, binding, duel, battlefield, center, visual)
    return pending


def node(profile, actor, clock, position, center):
    from native_dungeon_damage import _raw_node
    from native_player_combat_weiming import reader
    entry = reader(profile, actor, clock)
    value = _raw_node(entry.stage_row(FENGLEI, FENGLEI))
    reach = math.ceil(math.dist(position[:3], center[:3]) + LOCAL_RULES['counter_radius_cm'])
    value.update(has_logic=False, functions={}, declared_subskills=[],
                 selection=dict(distanceMin=0, distanceMax=reach, range=reach), source=POLICY)
    return value


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    if facts != request.payload['source']['facts']:
        raise ValueError('风雷破军范围事实与原受方保留请求不同')
    validate_identity(relation, request)
    return facts


def validate_identity(relation, request):
    facts = request.payload['source']['facts']
    snapshot = relation.source_snapshot
    data = facts[MARK]
    if (relation.root != FENGLEI or snapshot.profile['id'] != 1
            or 16107300 not in snapshot.profile.get('_knack_deco_groups', ())
            or request.payload['source_snapshot'] != snapshot.signature
            or facts['root'] != FENGLEI or facts['phase'] != FENGLEI
            or facts['flow'] != relation.flow or facts['generation'] != snapshot.generation
            or facts['scope'] != tuple(snapshot.context['scope'])
            or facts['target'] != relation.target.actor or facts['last_phase'] is not False
            or data['policy'] != POLICY
            or request.key != f'{KEY}{data["parent"]}:{relation.target.actor}'):
        raise ValueError('风雷破军范围须绑定原饮血命中回执和当前玩家授权')


def expected_node(relation):
    request = relation.service._reservation(relation).request
    facts = request_facts(relation, request.payload['source']['facts'])
    return node(relation.source_snapshot.profile, relation.source.actor, relation.service.registry.clock,
                facts['position'], facts[MARK]['center'])


def modifiers(profile, facts):
    from native_career_damage_modifiers import bind
    return bind(attack_passives(profile, facts['powers']),
                actor=facts['scope'][0], target=facts['target'], root=FENGLEI, skill=FENGLEI,
                scope=facts['scope'], flow=facts['flow'], generation=facts['generation'], phase='default:1')


def payload(service, key, pending, relation):
    from native_dungeon_damage import player_from_profile
    from native_player_combat_phase import rebase_target, taibai_hit_caster
    snapshot = relation.source_snapshot
    context = snapshot.context
    facts = dict(pending.body.facts, target=relation.target.actor,
                 position=tuple(context['position']), powers=copy.deepcopy(context['powers']),
                 now=snapshot.observed_at, generation=snapshot.generation, event_id=key, last_phase=False,
                 effect_owners={}, derived_event=True, target_is_player=True, target_is_boss=False, target_is_elite=False,
                 **{MARK: dict(parent=pending.parent.token, center=pending.center, policy=POLICY)})
    facts = rebase_target(facts, relation.target_snapshot)
    facts.pop('target_state')
    caster = player_from_profile(snapshot.profile, service.entry.actor, hp=context['powers'][0],
                                 dingli=context['powers'][3], position=context['position'])
    caster = service.entry.modify_combatant(caster, context=facts)
    hit = node(snapshot.profile, service.entry.actor, service.entry.clock, facts['position'], pending.center)
    caster = taibai_hit_caster(caster, hit)
    return dict(relation=relation.token, source_snapshot=snapshot.signature,
                source=dict(caster=asdict(caster), career=asdict(modifiers(snapshot.profile, facts)),
                            event=None, facts=facts),
                rng=service.host.rng.getstate(), key=key)


def poll(service):
    if not service.fenglei_areas or service.tx.blocked:
        return
    key, pending = next(iter(service.fenglei_areas.items()))
    entry = service.entry
    if (entry.clock() >= pending.body.phase['expires'] or entry.generation != pending.body.generation
            or tuple(entry.scope) != tuple(pending.body.facts['scope']) or service.tx.binding != pending.parent.source):
        service.fenglei_areas.pop(key)
        return
    relations = service.manager.relations
    with relations.registry.lock:
        if not service.c.fashion_youyu.publish_current():
            return
        grant = None
        try:
            service.manager.transfers._live(pending.target)
            grant = relations.authorize(service.lease, pending.target.actor, root=FENGLEI,
                                        flow=pending.body.facts['flow'], requires_selection=False)
            if (service.manager.transfers.bindings[grant.target.token] != pending.target
                    or (grant.duel, grant.battlefield) != (pending.duel, pending.battlefield)
                    or not contains(pending.center, grant.target_snapshot.context['position'])):
                raise Rejected('风雷破军原范围目标或交战关系已改变')
            service.tx.submit(key, grant.target, payload(service, key, pending, grant),
                              deadline=pending.body.phase['expires'])
        except (Rejected, TransferRejected, TeamRejected) as error:
            if grant is not None:
                relations.grants.pop(grant.token, None)
            # 其他已付款事务完成后，仍可在原阶段有效期内重试。
            if str(error) in ('目标正在结算自己的已付款主击', '先处理本owner已收到的玩家命中'):
                return
            service.fenglei_areas.pop(key)
            service.host.emit('player_fenglei_area_excluded', target=pending.target.actor, reason=str(error))


def validate_request(service, relation, request):
    validate_identity(relation, request)
    if service.lease is relation.source:
        pending = service.fenglei_areas[request.key]
        from native_taibai_fenglei_mixed import NpcSource, validate_npc
        if type(pending.parent) is NpcSource:
            validate_npc(service, pending.parent)
            if request.source != pending.parent.source or request.target != pending.target or request.payload != payload(service, request.key, pending, relation):
                raise ValueError('风雷NPC饮血玩家追加数据已改变')
            return
        parent = service.manager.transfers.jobs[pending.parent.token]
        service.manager.transfers._check(parent)
        if (parent.status != 'settled' or not parent.target_committed or not parent.ack.accepted
                or not parent.ack.value['hit'] or parent.ack.value['plan']['damage'] <= 0
                or request.source != pending.parent.source or request.target != pending.target
                or request.payload != payload(service, request.key, pending, relation)):
            raise ValueError('风雷破军追加缺少已提交饮血来源或数据已改变')


def settle(service, request, ack):
    service.tx.validate_ack(request, ack)
    entry = service.entry
    world = service.host
    packets = []
    state = copy.deepcopy(entry.state)
    if ack.accepted:
        from native_dungeon_packets import append_damage_feedback, build_unit_powers, build_unit_dead
        from native_player_combat_driver import feedback
        from native_career_public_combat import impact
        plan = ack.value['plan']
        receipt = ack.value['quotation']
        if (receipt['request'] != request.token or receipt['key'] != request.key
                or receipt['relation'] != request.payload['relation'] or plan['caster'] != entry.actor
                or plan['target'] != request.target.actor or plan['skill_id'] != FENGLEI):
            raise ValueError('风雷破军追加回执与本次受方不符')
        raw = feedback(service.fenglei_areas[request.key].visual)
        if plan['damage']:
            raw = append_damage_feedback(raw, [damage_row(plan['target'], plan)])
            impact(state, dict(ack.value['target_facts'], now=plan['quoted_at']), plan)
        packets = [raw, build_unit_powers(plan['target'], hp=plan['new_hp'], dingli=plan['new_dingli'])]
        if plan['killed']:
            packets.append(build_unit_dead(plan['target'], timestamp=int(world.store.wall_clock())))

    def validate():
        service.tx.validate_ack(request, ack)

    def install():
        if ack.accepted:
            entry.state = state
            world.rng.setstate(ack.value['after_rng'])
            if ack.value['plan']['duel_defeat']:
                service.manager.relations.finish(service.lease, 'LOCAL_duel_defeat')
        service.fenglei_areas.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)
        service.c.fashion_youyu.publish_current()

    return Prepared(None, validate, install, {}, tuple(packets), {})
