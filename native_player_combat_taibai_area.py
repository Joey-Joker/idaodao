"""太白范围技能的原选区和玩家受击校验。"""
from native_taibai_current_source import (
    AREA_POLICY, YULUO_LEAVES, area_geometry, shifted_area_row,
)
from native_taibai_mechanics import CANGLONG, YULUO, HUIFENG, FEIYAN, XP, YUNTAI, evaluate


def enabled(profile):
    return (profile['id']==1 and profile.get('_description_semantics_enabled') is True
            and YULUO in profile['skills'])


def huifeng_enabled(profile):
    return (profile['id']==1 and profile.get('_description_semantics_enabled') is True
            and HUIFENG in profile['skills'])


def _reader(relation):
    from native_player_combat_weiming import reader
    return reader(relation.source_snapshot.profile, relation.source.actor, relation.service.registry.clock)


def expected_node(relation, skill):
    from native_career_phase_sources import catalog
    entry = _reader(relation)
    row=entry.stage_row(relation.root,skill)
    if relation.root in (YULUO,HUIFENG,XP,YUNTAI):row=shifted_area_row(row)
    return catalog(entry,row)[0]['nodes'][str(skill)]


def validate_facts(relation, facts, *, applying=False):
    geometry = facts['area_geometry']
    stage = facts['ordinal']
    player_count = facts['target_player_count']
    if (not enabled(relation.source_snapshot.profile) or stage not in (1, 2)
        or facts['phase'] != YULUO_LEAVES[stage-1] or facts['physical_ordinal'] != 1
        or facts['position'] != facts['area_origin'] or geometry['center'] != facts['area_origin']
        or type(player_count) is not int or not 1 <= player_count <= 256
        or (not applying and player_count != 1) or (applying and stage != 2)
        or facts['player_target_count'] != player_count
        or facts['target_count'] < player_count or geometry['policy'] != AREA_POLICY):
        raise ValueError('雨落玩家命中须绑定本次已学武功、原输入及前方范围')
    entry = _reader(relation)
    row = shifted_area_row(entry.stage_row(YULUO, facts['phase']))
    expected = area_geometry(entry, YULUO, row, geometry['direction_radians'])
    if any(geometry[k] != value for k, value in expected.items()):
        raise ValueError('雨落玩家范围与本诀要的原阶段不同')


def validate_huifeng_facts(relation, facts):
    geometry = facts['area_geometry']
    if (not huifeng_enabled(relation.source_snapshot.profile) or facts['phase'] != HUIFENG
        or facts['ordinal'] != 1 or facts['physical_ordinal'] != 1 or facts['position'] != facts['area_origin']
        or geometry['center'] != facts['area_origin'] or geometry['policy'] != AREA_POLICY
        or facts['target_player_count'] != 1 or facts['player_target_count'] != 1
        or facts['target_is_player'] is not True):
        raise ValueError('回风须绑定本次前方圆形范围与当前受方')
    entry = _reader(relation)
    row = shifted_area_row(entry.stage_row(HUIFENG, HUIFENG))
    expected = area_geometry(entry, HUIFENG, row, geometry['direction_radians'])
    if any(geometry[key] != value for key, value in expected.items()):
        raise ValueError('回风玩家范围与原选区不符')


def validate_canglong_facts(relation, facts):
    geometry=facts['area_geometry']
    profile=relation.source_snapshot.profile
    if (profile['id']!=1 or profile.get('_description_semantics_enabled') is not True
        or CANGLONG not in profile['skills'] or facts['phase']!=CANGLONG
        or facts['ordinal']!=1 or facts['physical_ordinal']!=1
        or facts['position']!=facts['area_origin'] or geometry['center']!=facts['area_origin']
        or facts['target_is_player'] is not True or facts['target_player_count']!=1
        or facts['player_target_count']!=1 or facts['last_phase'] is not True
        or geometry['policy']!=AREA_POLICY):
        raise ValueError('苍龙玩家命中须绑定已付款原阶段与施放起点矩形')
    entry=_reader(relation)
    expected=area_geometry(entry,CANGLONG,entry.stage_row(CANGLONG,CANGLONG),
                           geometry['direction_radians'])
    if any(geometry[key]!=value for key,value in expected.items()):
        raise ValueError('苍龙玩家范围与本诀要的原阶段不同')


def modifiers(profile, state, facts):
    from native_career_damage_modifiers import bind
    result = evaluate('before_damage', profile, state, facts)
    values = dict(result.modifiers)
    for action in result.actions:
        if (action['kind'] == 'combat_stat_modifier' and action.get('exact_component_only') is True
            and action.get('passive_skill') in profile['skills']):
            values['external_attack_multiplier'] = action['external_attack_multiplier']
    return bind(values, actor=facts['scope'][0], target=facts['target'], root=facts['root'], skill=facts['phase'],
                scope=facts['scope'], flow=facts['flow'], generation=facts['generation'], phase='default:'+str(facts['physical_ordinal']) if facts['root'] in (FEIYAN,XP) else 'default:1')


def group_effect(service, wave, connected):
    from native_career_effects import prepare, validate
    entry = service.entry
    if wave.phase['root']==HUIFENG and 16108200 in entry.profile['_knack_deco_groups']:
        if connected or not wave.batch.actual_hit_count:
            return None
        from native_taibai_mechanics import huifeng_npc_group
        facts=huifeng_npc_group(wave.batch.phase.facts,wave.batch.quotes,wave.batch.selection.receipt,entry.clock())
    else:
        if len(connected) < 2:
            return None
        transfers = service.manager.transfers
        damage = 0
        for token in connected:
            job = transfers.jobs[token]
            transfers._check(job)
            if not job.target_committed or not job.ack.accepted or not job.ack.value['hit']:
                raise ValueError('太白破军须使用本段实际提交的命中回执')
            damage += job.ack.value['plan']['damage']
        facts = dict(job.request.payload['source']['facts'], hit=True, damage=damage, now=entry.clock(),
                     target_player_count=len(connected), player_target_count=len(connected))
    hit = evaluate('hit', entry.profile, entry.state, facts)
    if facts['root']==HUIFENG:
        actions=[a for a in hit.actions if a['kind']=='cooldown' and a['skill']==FEIYAN]
    else:
        actions=[a for a in hit.actions if a['kind']=='superarmor_request']
    effects=prepare(entry,actions,hit.install(entry.state),facts,cooldowns=service.host.cooldowns)
    validate(effects,cooldowns=service.host.cooldowns)
    return effects

def update_receiver_state(source, context, state, at):
    if not context['hit']:
        return ()
    relation = source.relation
    request = relation.service._reservation(relation).request
    facts = dict(request.payload['source']['facts'], hit=True, damage=context['damage'])
    snapshot = relation.source_snapshot
    hit = evaluate('hit', snapshot.profile, snapshot.state, facts)
    action = next(action for action in hit.actions
                  if action['kind'] == 'target_stat_modifier' and action.get('feature') == 'longzhu.hit_rate')
    actor = relation.target.actor
    leases = state.setdefault('status', {}).setdefault('career_effect_leases', {})
    leases[f'{actor}:{YULUO}:longzhu.hit_rate'] = dict(
        target=actor, until=at+action['seconds'], source=YULUO, scope=context['scope'],
        generation=None, modifiers={'hit_rate_add': action['hit_rate_add']}, kind='stats',
        policy='Description: Rain player hit rate reduction from the original committed hit')
    return (dict(kind='taibai_debuff_start',ledger='career_effect_leases',
        tag=f'{actor}:{YULUO}:longzhu.hit_rate',seconds=action['seconds'],source_root=YULUO),)

