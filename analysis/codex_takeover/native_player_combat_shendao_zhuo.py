"""啄君眸已付款主击、破军邻敌以及玩家失明与碎甲。"""
import copy
import math
from native_shendao_mechanics import ZHUO as ROOT, PASSIVE, LOCAL_RULES

SHAPE = 'shendao_zhuo_selected_player_area'
RADIUS = 500


def area_enabled(profile):
    from native_career_mechanic_state import selected_knack
    return profile['id'] == 8 and selected_knack(profile, 19112300)


def aim(grant):
    from native_player_combat_weiming import reader
    from native_entry_skills import exceeds_selection_height
    from native_player_combat_relation import Rejected
    origin = grant.source_snapshot.context['position']
    center = grant.target_snapshot.context['position']
    entry = reader(grant.source_snapshot.profile, grant.source.actor, grant.service.registry.clock)
    selection = entry.stage_row(ROOT, ROOT)['selection']
    if (origin[3] != center[3] or not selection['distanceMin'] <= math.dist(origin[:3], center[:3]) <= selection['distanceMax']
            or exceeds_selection_height(selection, origin, center)):
        raise Rejected('啄君眸选中玩家超出原施放距离、高差或物理层')
    return tuple(center), selection['distanceMax']


def contains(geometry, position):
    return position[3] == geometry['center'][3] and math.dist(position[:3], geometry['center'][:3]) <= geometry['radius']


def select_targets(owner, entry, packet, context, data):
    phase, row, registry, cast, origin = data
    if (phase['root'] != ROOT or entry.profile.get('_description_semantics_enabled') is not True
            or not area_enabled(entry.profile)):
        return None
    from native_career_description_selection import _result
    from native_career_target_registry import within, selected
    from native_entry_skills import exceeds_selection_height
    player_anchor = 'zhuo_anchor' in cast['request']
    service = getattr(owner.c, 'player_combat', None)
    wave = service.zhenwu_area if service is not None else None
    primary = None
    if not player_anchor:
        primary = selected(registry, cast['entry_scope']['boss'])
        if not registry.private and cast['generation_map'].get(primary.actor) != primary.generation:
            raise ValueError('啄君眸所选NPC已更换生命代次')
        center = primary.physical
        selection = row['selection']
        reach = selection['distanceMax']
        if (center[3] != origin[3] or not selection['distanceMin'] <= math.dist(origin[:3], center[:3]) <= reach
                or exceeds_selection_height(selection, origin, center)):
            raise ValueError('啄君眸所选NPC超出原施放距离、高差或物理层')
        anchor = (primary.actor, primary.generation)
    elif wave is not None and wave.phase is phase:
        geometry = wave.batch.selection.source_geometry
        center, reach, anchor = geometry['center'], geometry['reach'], geometry['anchor']
    else:
        with service.manager.registry.lock:
            service.c.fashion_youyu.publish_current()
            grant = service.manager.relations.authorize(service.lease, cast['request']['zhuo_anchor'][0], root=ROOT, flow=phase['flow'])
            try:
                center, reach = aim(grant)
                anchor = (grant.target.actor, grant.target_snapshot.entry_id, grant.target.token)
            finally:
                service.manager.relations.grants.pop(grant.token)
    if player_anchor and anchor != cast['request']['zhuo_anchor']:
        raise ValueError('啄君眸所选玩家连接已改变')
    radius = RADIUS
    targets = tuple(target for target in within(registry, center, radius)
                    if target.actor != anchor[0]
                    and (registry.private or cast['generation_map'].get(target.actor) == target.generation))
    if primary is not None:
        targets = (primary, *targets)
    return _result(owner, entry, packet, context, data, targets, center,
                   dict(shape=SHAPE, anchor=anchor, reach=reach, radius=radius),
                   policy='啄君眸破军选中目标及本地5米邻区，主目标保留原鹰19180003，邻敌沿已学鹰击数值')


def area_row(entry, geometry, target):
    from native_career_support_damage_source import project
    row = entry.stage_row(ROOT, ROOT)
    if target == geometry['anchor'][0]:
        return project(entry, ROOT, row)
    from native_career_additional_owner import _coefficient_row
    row = copy.deepcopy(row)
    row['words'][24:29] = _coefficient_row(entry, ROOT, 19170201)['words'][24:29]
    row['selection']['distanceMax'] = geometry['reach'] + geometry['radius']
    return row


def blind_seconds(distance):
    return 3 if distance <= 1000 else max(1, 3 - (distance - 1000) / 100 * LOCAL_RULES['blind_far_reduction_per_meter'])


def request_facts(relation, facts):
    if relation.zhenwu_area is not None:
        from native_player_combat_zhenwu_area import request_facts as area_facts
        return area_facts(relation, facts)
    request = relation.service._reservation(relation).request
    snapshot = relation.source_snapshot
    if (relation.root != ROOT or snapshot.profile['id'] != 8 or ROOT not in snapshot.profile['skills']
            or facts is None or request.payload['source']['facts'] != facts
            or request.payload['source_snapshot'] != snapshot.signature
            or (facts['root'], facts['phase'], facts['ordinal'], facts['last_phase']) != (ROOT, ROOT, 1, True)
            or facts['flow'] != relation.flow or facts['generation'] != snapshot.generation
            or facts['scope'] != tuple(snapshot.context['scope']) or facts['target'] != relation.target.actor
            or request.key != f'player:{ROOT}:{relation.flow}:{snapshot.generation}:1'):
        raise ValueError('啄君眸玩家效果须绑定本次已付款且签名的主击')
    return facts


def expected_node(relation):
    from native_player_combat_weiming import reader
    from native_career_support_damage_source import project
    from native_career_phase_sources import catalog
    request = relation.service._reservation(relation).request
    request_facts(relation, request.payload['source']['facts'])
    entry = reader(relation.source_snapshot.profile, relation.source.actor, relation.service.registry.clock)
    facts = request.payload['source']['facts']
    row = (area_row(entry, facts['area_geometry'], relation.target.actor) if relation.zhenwu_area is not None
           else project(entry, ROOT, entry.stage_row(ROOT, ROOT)))
    return catalog(entry, row)[0]['nodes'][str(ROOT)]


def allowed(action, facts, *, cast):
    if action == dict(kind='resource_owner_claim', pools=[9], suppress_duplicate_cost_extra=True,
                      suppress_duplicate_description_gains=True, original_pools_snapshot_required=True, source_root=ROOT):
        return True
    if (action['kind'] == 'combat_stat_modifier' and action.get('passive_skill') == PASSIVE
            and action.get('exact_component_only') is True
            and action.get('suppress_duplicate_original_buff_property') is True
            and action.get('external_attack_multiplier') in (1.05, 1.1) and action['source_root'] == ROOT):
        return True
    if action == dict(kind='control', target=facts['target'], control='blind', seconds=blind_seconds(facts['attack_distance']),
                      radius_cm=0, require_trusted_hostile=True, require_not_control_immune=True,
                      immunity_and_boss_check_required=True, source_root=ROOT):
        return True
    if action == dict(kind='stat_lease', target=facts['target'], tag='zhuo_armor_break',
                      modifiers={'external_defense_multiplier': .9}, seconds=LOCAL_RULES['armor_break_seconds'],
                      replace_same_source=True, fresh_owned_party_members_required=False, party_radius_cm=0, source_root=ROOT):
        return True
    if not cast:
        return False
    if (action['kind'] == 'end_sequence_control_immunity' and action['source_root'] == ROOT
            and action['cause_skill'] in (19130001, 19108001, 19191001)
            and action['reason'] == 'interrupted_by_new_accepted_skill'):
        return True
    if (action['kind'] == 'entry_branch' and action['source_root'] == ROOT
            and action['stage'] == 'cancel_canghai_charge' and action['preserve_initial_cooldown'] is True
            and action['reason'] == 'interrupted_by_new_accepted_skill'):
        return True
    if action == dict(kind='clear_control', target=facts['scope'][0], kinds=['suppression'], source_root=ROOT):
        return True
    return action == dict(kind='cooldown_policy', skill=ROOT, length_ms=13000, source='selected_group_long_tip', source_root=ROOT)


def modifiers(profile, state, facts):
    from native_shendao_mechanics import evaluate
    from native_career_damage_modifiers import bind
    batch = evaluate('before_damage', profile, state, facts)
    values = dict(batch.modifiers)
    for action in batch.actions:
        if not allowed(action, facts, cast=False):
            raise ValueError('啄君眸玩家伤害有未接入效果 ' + repr(action))
        if action['kind'] == 'combat_stat_modifier':
            values['external_attack_multiplier'] = action['external_attack_multiplier']
    return bind(values, actor=facts['scope'][0], target=facts['target'], root=ROOT, skill=ROOT,
                scope=facts['scope'], flow=facts['flow'], generation=facts['generation'], phase='default:1')


def tag(actor):
    return f'{actor}:{ROOT}:zhuo_armor_break'


def update_receiver_state(source, context, state, at):
    from native_career_mechanic_state import selected_knack
    relation = source.relation
    request = relation.service._reservation(relation).request
    request_facts(relation, request.payload['source']['facts'])
    if selected_knack(relation.source_snapshot.profile, 19112200):
        return
    facts = request.payload['source']['facts']
    if relation.zhenwu_area is not None and relation.target.actor != facts['area_geometry']['anchor'][0]:
        return
    if not context['hit']:
        return
    actor = relation.target.actor
    leases = state.setdefault('status', {}).setdefault('career_effect_leases', {})
    leases[tag(actor)] = dict(target=actor, until=at + LOCAL_RULES['armor_break_seconds'], source=ROOT,
                             scope=context['scope'], generation=None, modifiers={'external_defense_multiplier': .9},
                             kind='stats', policy='啄君眸玩家外防降低10%，本地持续15秒')
