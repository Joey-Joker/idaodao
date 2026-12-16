"""笑红尘玩家主击的原突进、饮血及红尘压制。"""
from native_shendao_mechanics import XIAO as ROOT, FENGHUO, PASSIVE, LOCAL_RULES


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    snapshot = relation.source_snapshot
    if (relation.root != ROOT or snapshot.profile['id'] != 8 or ROOT not in snapshot.profile['skills']
            or facts is None or request.payload['source']['facts'] != facts
            or request.payload['source_snapshot'] != snapshot.signature
            or (facts['root'], facts['phase'], facts['ordinal'], facts['last_phase']) != (ROOT, ROOT, 1, True)
            or facts['flow'] != relation.flow or facts['generation'] != snapshot.generation
            or facts['scope'] != tuple(snapshot.context['scope']) or facts['target'] != relation.target.actor
            or request.key != f'player:{ROOT}:{relation.flow}:{snapshot.generation}:1'):
        raise ValueError('笑红尘玩家效果须绑定本次已付款且签名的主击')
    return facts


def has_hongchen(snapshot, facts):
    paid = snapshot.state['career_semantics']['8']['statuses'].get(
        f'cast:{ROOT}:{facts["flow"]}:{facts["generation"]}')
    return bool(paid and facts['now'] < paid['until'] and paid.get('hongchen'))


def expected_node(relation):
    from native_player_combat_weiming import reader
    from native_career_phase_sources import catalog
    snapshot = relation.source_snapshot
    facts = request_facts(relation, relation.service._reservation(relation).request.payload['source']['facts'])
    entry = reader(snapshot.profile, relation.source.actor, relation.service.registry.clock)
    row = entry.stage_row(ROOT, ROOT)
    if has_hongchen(snapshot, facts):
        import copy
        row = copy.deepcopy(row)
        row['selection']['distanceMax'] += 500
    return catalog(entry, row)[0]['nodes'][str(ROOT)]


def allowed(action, facts, *, cast):
    if action == dict(kind='resource_owner_claim', pools=[9], suppress_duplicate_cost_extra=True,
                      suppress_duplicate_description_gains=True, original_pools_snapshot_required=True, source_root=ROOT):
        return True
    if action in [dict(kind='combat_stat_modifier', external_attack_multiplier=value,
                       exact_component_only=True, passive_skill=PASSIVE,
                       suppress_duplicate_original_buff_property=True, source_root=ROOT) for value in (1.05, 1.1)]:
        return not cast
    if not cast:
        return action in (
            dict(kind='control', target=facts['target'], control='suppression',
                 seconds=LOCAL_RULES['hongchen_suppression_seconds'], radius_cm=0,
                 require_trusted_hostile=True, require_not_control_immune=True,
                 immunity_and_boss_check_required=True, source_root=ROOT),
            dict(kind='cooldown', skill=FENGHUO, reset=True, source_root=ROOT, trigger_root=ROOT))
    if action in (
            dict(kind='movement', feature='xiao.approach', mode='rush_to_target', target=facts['target'],
                 stop_distance_cm=LOCAL_RULES['xiao_approach_stop_distance_cm'], source_root=ROOT),
            dict(kind='range_add_request', skill=ROOT, centimeters=500, source_root=ROOT)):
        return True
    if (action['kind'] == 'end_sequence_control_immunity' and action['source_root'] == ROOT
            and action['cause_skill'] in (19130001, 19108001, 19191001)
            and action['reason'] == 'interrupted_by_new_accepted_skill'):
        return True
    return (action['kind'] == 'entry_branch' and action['source_root'] == ROOT
            and action['stage'] == 'cancel_canghai_charge' and action['preserve_initial_cooldown'] is True
            and action['reason'] == 'interrupted_by_new_accepted_skill')


def modifiers(profile, state, facts):
    from native_shendao_mechanics import evaluate
    from native_career_damage_modifiers import bind
    batch = evaluate('before_damage', profile, state, facts)
    values = dict(batch.modifiers)
    for action in batch.actions:
        if not allowed(action, facts, cast=False):
            raise ValueError('笑红尘玩家伤害有未接入效果 ' + repr(action))
        if action['kind'] == 'combat_stat_modifier':
            values['external_attack_multiplier'] = action['external_attack_multiplier']
    return bind(values, actor=facts['scope'][0], target=facts['target'], root=ROOT, skill=ROOT,
                scope=facts['scope'], flow=facts['flow'], generation=facts['generation'], phase='default:1')


def suppression_requested(relation, facts, plan):
    return plan['hits'][0]['hit'] and has_hongchen(relation.source_snapshot, facts)


def prepare_phase(service, raw, phase, context):
    import native_career_motion_bridge as motion
    entry, owner = service.entry, service.host
    prepared = phase.get('player_xiao_prepared')
    if prepared is not None:
        return prepared
    moving = motion.begin_or_ready(owner, entry, raw, phase, context, [])
    if isinstance(moving, motion.Pending):
        return None
    if moving is None:
        raise ValueError('笑红尘已付款原阶段缺少趋近动作')
    state = motion.merge_state(moving, entry.fresh_state(context['scope']))
    motion.validate_store_draft(moving, owner.store.state)
    motion.install(moving, committed_store=owner.store.state)
    entry.state = state
    prepared = (moving.visual, ())
    phase['player_xiao_prepared'] = prepared
    return prepared
