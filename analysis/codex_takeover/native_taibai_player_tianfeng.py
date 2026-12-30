"""天峰五云剑真人五次输入沿原手动连招结算。"""
from native_taibai_mechanics import TIANFENG, FEIYAN, LOCAL_RULES
from native_player_combat_skills import LEAVES

TARGET_TAG_BLOCKED = '目标燕回朝阳标记阻止天峰续式'


def request_facts(relation, source_facts):
    request = relation.service._reservation(relation).request
    snapshot = relation.source_snapshot
    if (source_facts is None or request.payload['source']['facts'] != source_facts
            or request.payload['source_snapshot'] != snapshot.signature):
        raise ValueError('天峰真人效果必须来自已付款且签名的原请求')
    segment = source_facts['input_segment']
    if (relation.root != TIANFENG or snapshot.profile['id'] != 1
            or TIANFENG not in snapshot.profile['skills']
            or type(segment) is not int or not 1 <= segment <= 5
            or source_facts['root'] != TIANFENG
            or source_facts['phase'] != LEAVES[TIANFENG][segment - 1]
            or source_facts['ordinal'] != segment
            or source_facts['last_phase'] is not (segment == 5)
            or source_facts['flow'] != relation.flow
            or source_facts['generation'] != snapshot.generation
            or source_facts['scope'] != tuple(snapshot.context['scope'])
            or source_facts['target'] != relation.target.actor
            or source_facts['manual_combo_key'] != f"{TIANFENG}:manual:{source_facts['combo_id']}"
            or request.key != f'player:{TIANFENG}:{relation.flow}:{snapshot.generation}:1'):
        raise ValueError('天峰真人输入段次、连招和原数值叶不符')
    return source_facts


def expected_node(relation, skill):
    from native_career_phase_sources import catalog
    from native_player_combat_weiming import reader
    request = relation.service._reservation(relation).request
    facts = request_facts(relation, request.payload['source']['facts'])
    if facts['phase'] != skill:
        raise ValueError('天峰真人伤害与已付款原子段不符')
    entry = reader(relation.source_snapshot.profile, relation.source.actor,
                   relation.service.registry.clock)
    row = entry.stage_row(TIANFENG, skill)
    try:
        entry.check(row, relation.target_snapshot.state, dict(target=relation.target.actor))
    except ValueError as error:
        if str(error) != 'original_NeedsStatusFunc_blocked':
            raise
        from native_player_combat_transfer import TransferRejected
        raise TransferRejected(TARGET_TAG_BLOCKED) from error
    return catalog(entry, row)[0]['nodes'][str(skill)]


def allowed(action, *, cast, facts):
    if cast:
        return action in (
            dict(kind='delegate_sequence', skill=TIANFENG,
                 original_children=list(LEAVES[TIANFENG]), source_root=TIANFENG),
            dict(kind='end_counter_window', cause_skill=TIANFENG, source_root=TIANFENG),
        )
    ordinal = facts['ordinal']
    return action in (
        dict(kind='control_request', target=facts['target'],
             control='airborne' if ordinal == 5 else 'suppression',
             seconds=LOCAL_RULES['generic_control_seconds'],
             immunity_and_boss_check_required=True, source_root=TIANFENG),
        dict(kind='cooldown', skill=FEIYAN, delta_ms=-2500 if ordinal == 5 else -1000,
             source_root=TIANFENG, trigger_root=TIANFENG),
    )



def finish_released(source):
    from dataclasses import replace
    import copy
    from native_career_manual_groups import completion
    from native_career_mechanic_dispatch import Builder
    from native_player_combat_phase import (
        SourceResult, _SEAL, _allowed, _result_signature, validate_source,
    )
    validate_source(source, stage='settle')
    facts = source.facts
    if facts['root'] != TIANFENG:
        raise ValueError('天峰未命中结算需要已付款原阶段')
    builder = Builder(source.entry.profile, source.before_state, facts)
    builder.add('before_damage')
    finished = completion(source.entry, source.phase, builder.state, facts, None)
    builder.add('hit', hit=False, damage=0, killed=False, actual_hit_count=0, **finished)
    batch = builder.finish()
    _allowed(batch, root=TIANFENG, facts=facts)
    result = SourceResult(_SEAL, source, batch, copy.deepcopy(builder.state),
                          batch.power_changes(), False, facts, '')
    return replace(result, signature=_result_signature(result))

def release_without_target(service, packet, phase, cast):
    from native_career_manual_groups import _module, phase_facts, completion
    from native_career_mechanic_dispatch import Builder
    from native_career_effects import prepare, validate, install
    from native_player_combat_phase import _allowed
    from native_entry_world import snapshot
    from native_dungeon_packets import build_unit_powers
    entry = service.entry
    owner = service.host
    if phase['root'] != TIANFENG or entry.authorize(packet) is not phase or phase.get('done'):
        raise ValueError('天峰释放结算需要当前尚未完成的原阶段')
    source = _module()._rows(entry)[TIANFENG]
    context = snapshot(owner, dict(observe_only=True))
    facts = dict(source.cast.mechanic_context, **context)
    facts.update(root=TIANFENG, flow=phase['flow'], generation=phase['generation'],
                 phase=phase['skill'], physical_ordinal=phase['ordinal'], accepted=True,
                 target=cast['entry_scope']['boss'], target_is_player=True,
                 target_count=0, target_player_count=0, player_target_count=0,
                 event_id=f"player-release:{TIANFENG}:{phase['flow']}:{phase['generation']}:{phase['ordinal']}",
                 now=entry.clock())
    facts = phase_facts(owner, entry, phase, entry.stage_row(TIANFENG, phase['skill']), facts)
    builder = Builder(entry.profile, entry.state, facts)
    builder.add('before_damage')
    finished = completion(entry, phase, builder.state, facts, None)
    builder.add('hit', hit=False, damage=0, killed=False, actual_hit_count=0, **finished)
    batch = builder.finish()
    _allowed(batch, root=TIANFENG, facts=facts)
    effects = prepare(entry, [a for a in batch.actions if a['kind'] == 'cooldown'],
                      builder.state, facts, cooldowns=owner.cooldowns)
    changes = batch.power_changes()
    packets = [packet, *effects.packets]
    if changes:
        packets.append(build_unit_powers(entry.actor, powers=changes))
    batch.validate(entry.profile, entry.state, facts)
    validate(effects, cooldowns=owner.cooldowns)
    install(effects, cooldowns=owner.cooldowns)
    service.c.active[1].bag.effect_handler.powers.update(changes)
    phase['tianfeng_release_source'] = source
    phase['done'] = True
    cast['hit'] = True
    service.c.fashion_youyu.publish_current()
    return packets
