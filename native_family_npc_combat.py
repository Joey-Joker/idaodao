"""帮派首领对当前角色的受击、护盾、防御与倒地结算。"""
import copy
import math
from dataclasses import replace

import native_career_action_owner as career_actions
import native_career_incoming as career_incoming
from native_career_public_combat import NS as combat_status, renewed
import native_career_self_conditions as self_conditions
from native_all_dungeon_attacks import damage_catalog
from native_bianfu_local_bridge import prepare_incoming, validate as validate_shield, committed as commit_shield
from native_combat_effect_pipeline import committed, quote, validate
from native_career_motion_bridge import capture_incoming, committed_incoming, discard_incoming
from native_career_counter_motion import AwaitCounterGround, discard as discard_counter, incoming_ready as counter_incoming_ready
from native_dungeon_damage import DamageRejected, POLICY, _reach, npc_from_content, player_from_profile, quote_npc_attack
from native_zhenwu_visual_resources import npc_shangshan_skill_out, npc_shangshan_cast_until, monster_bind_cast_until
from native_dungeon_packets import build_npc_attack, build_unit_dead, build_unit_powers
from native_purchase_store import PurchaseError, transaction_lock
from native_story_quick_buffs import story_stealth_active
from native_system_chat import build_system_chat
from skill_protocol import build_cast_visual_probe
from world_experience_state import capture, require_captured


REVIVE_SECONDS = 5
# Captured public attacks whose specialized catalogs omit the original category words.
# Their complete original rows block the cast under 1001, 1005 and 1006.
PUBLIC_CONTROLLED_SKILLS = frozenset((
    99210, 99215, 99344, 99510, 99516, 99540, 99570,
    99574, 99582, 99584, 99590, 99591, 99593, 99600, 99604, 99812, 99813,
    903050, 903135, 903136,
))


def blocks_public_windup(entry, mob, now):
    # League guard/shade and Feitian have no cast exceptions in their captured rotations.
    return (now < npc_shangshan_cast_until(mob) or now < monster_bind_cast_until(mob, entry, now)
            or entry is not None and entry.controlled(mob['actor'], include_npc_suppression=False))


def owns_attack(world, attacker, event_id, flow):
    actor, point = attacker.actor, attacker.before['point_id']
    if world.family_drunk is not None and point == world.family_drunk.key:
        event, encounter = 'family_drunk', world.family_drunk.token
        serial = world.c.family_drunk.counter_flow + 1
    elif world.haihe_scope is not None and point in world.haihe_targets:
        event, encounter = 'family_haihe', world.haihe_scope
        serial = world.haihe_attack_flow + 1
    elif world.feitian_scope is not None and point in world.feitian_targets:
        event, encounter = 'family_feitian', world.feitian_scope[0]
        serial = world.feitian_attack_flow + 1
    elif world.xiaoye_scope is not None and world.xiaoye_combat and point in world.points:
        event, encounter = 'family_xiaoye', world.xiaoye_scope
        serial = world.xiaoye_attack_flow + 1
    elif world.manor_guard_combat is not None and world.manor_guards_active and attacker.before['enemy']:
        event, encounter = 'family_manor', world.manor_instance
        serial = world.manor_guard_combat.flow + 1
    elif world.league_archers is not None and world.league_combat:
        from family_league_archers import GUARDS
        if not attacker.before['enemy']:
            return False
        encounter = world.league_instance
        if point in GUARDS:
            event, serial = 'family_league', world.league_archers.flow + 1
        elif point in world.league_shade_points:
            event, serial = 'family_league_shade', world.league_shade_attacks.flow + 1
        else:
            return False
    else:
        return False
    return (serial & 65535) == flow and event_id == f'{event}:{world.scene}:{encounter}:{actor}:{serial}'


def strike(world, sample, actor, skill, now, flow, rng, *, event, encounter, confirm, limit=None,
           catalog_data=None, direction=None, routine=0, league_side=None, manor_side=None):
    mob = world.state['mobs'][actor]
    store, mall = world.store, world.mall
    skills = world.c.active[0]
    entry = skills.entry_skills
    if (not mob['alive'] or story_stealth_active(store)
            or entry is not None and entry.controlled(actor, include_npc_suppression=False)):
        return None
    if entry is not None:
        from native_conglong_targetability import active_entry
        scope=(mall.actor,world.map_id,world.scene,0)
        if active_entry(entry,scope,now):return None
    catalog = damage_catalog() if catalog_data is None else catalog_data
    node = catalog['nodes'][str(skill)]
    if 'fixed_categories' not in node and skill in PUBLIC_CONTROLLED_SKILLS and blocks_public_windup(entry, mob, now):
        return None
    mode, _ = npc_shangshan_skill_out(mob, node, now, entry=entry)
    if mode == 'All':
        return None
    effect = world.c.active[1].bag.effect_handler
    powers = {**effect.powers, **store.state.powers}
    scope = (mall.actor, world.map_id, world.scene, 0)
    position = (*sample['physical_position'], sample['position'][3])
    origin = mob['physical_position']
    distance = math.dist(position[:3], origin[:3])
    if limit is not None and distance > limit:
        return None
    if mode == 'OnlyEffect':
        minimum, maximum = _reach(node, ())
        if position[3] != origin[3] or not minimum <= distance <= maximum or not confirm():
            return None
        if direction is None:
            direction = math.atan2(position[1] - origin[1], position[0] - origin[0])
        ready = now + (node['cooldown']['length_ms'] or 0) / 1000
        return [build_cast_visual_probe(skill, actor, flow & 65535, routine=routine,
                                        caster_direction=direction)], ready, False
    caster = npc_from_content(mob, actor, hp=mob['hp'], dingli=mob['dingli'])
    target = player_from_profile(world.c.profile, mall.actor, powers[0], powers[3], position)
    if league_side is not None:
        target = world.league_player_combatant(target)
    context = dict(scope=scope, position=position, private=False, powers=powers,
                   native_status=sample.get('native_status', {}))
    career = None
    attack_event = f'{event}:{world.scene}:{encounter}:{actor}:{flow}'
    if entry is not None and entry.profile.get('_description_semantics_enabled') is True:
        if entry.profile['id'] == 0 and not counter_incoming_ready(world, entry, event_id=attack_event):
            return [], now, False
        career = career_incoming.bind(world, entry, context, attacker=actor, skill=skill,
                                      flow=flow & 65535, action_owner=career_actions)
        target = career.pre_quote_stats(target)
    shield = getattr(entry, 'bianfu_controller', None)
    if shield is not None and not shield.can_cancel(scope):
        shield = None
    god = world.c.shenbing_combat
    if god is not None and not god.can_defend(scope):
        god = None
    arguments = career.quote_arguments() if career is not None else {}
    try:
        hit = quote_npc_attack(skill, caster, target, policy=POLICY, catalog_data=catalog,
                               incoming=True, rng=rng, now=now, **arguments)
    except DamageRejected as error:
        if error.code == 'target_out_of_range':
            return None
        raise
    if not confirm():
        return None
    if career is not None:
        career.attach_npc_quote(hit)
    try:
        defence = quote(scope, attack_event, hit['incoming_damage'], powers, (career, shield, god))
    except AwaitCounterGround:
        return [], now, False
    support = prepare_incoming(world, entry, defence, context) if shield else ()
    transition = None
    if career is not None:
        transition = defence.stages[0].transition
        if support:
            transition = career.compose_auxiliary(transition, support)
            defence = replace(defence, stages=(replace(defence.stages[0], transition=transition), *defence.stages[1:]))
    final_plan = career_incoming.protect_incoming_dingli(hit, transition)
    changes = defence.power_changes()
    final_dp = tuple(final_plan['new_dingli'])
    if 3 in changes:
        current, maximum = changes[3]
        loss = final_plan['expected_dingli'][0] - final_dp[0]
        final_dp = (max(0, min(maximum, current - loss)), maximum)
    changes[3] = final_dp
    for item in support:
        validate_shield(item, item.before_powers)
    if direction is None:
        direction = math.atan2(position[1] - caster.position[1], position[0] - caster.position[0])
    amount = min(powers[0][0], defence.feedback_damage)
    if amount:
        packets = list(build_npc_attack(skill, caster.actor_id, flow & 65535, routine=routine, direction=direction,
                                       target=mall.actor, damage=amount, current_hp=defence.hp_after[0],
                                       maximum_hp=defence.hp_after[1], critical=int(any(row['critical'] for row in hit['hits']))))
        packets.append(build_unit_powers(mall.actor, powers={i: pair for i, pair in changes.items() if i != 0}))
    else:
        packets = [build_cast_visual_probe(skill, caster.actor_id, flow & 65535, routine=routine,
                                           caster_direction=direction),
                   build_unit_powers(mall.actor, powers=changes)]
    proposed = god.replace_state(store.state, defence) if god else copy.deepcopy(store.state)
    proposed.powers.update((index, pair) for index, pair in changes.items() if index in proposed.powers)
    if league_side is not None:
        import family_league as league
        league.record_hit(proposed.social, actor, league_side, powers[0][0]-defence.hp_after[0], defence.killed)
        if defence.killed:
            proposed.social['league_revive_at'] = math.ceil(store.wall_clock()) + league.REVIVE_SECONDS
    elif defence.killed and manor_side is not None:
        from family_manor_battle import record_defeat
        record_defeat(proposed.social, manor_side, int(store.wall_clock()), None)
        proposed.social['manor_revive_at'] = math.ceil(store.wall_clock()) + REVIVE_SECONDS
    elif defence.killed:
        revive_at = math.ceil(store.wall_clock()) + REVIVE_SECONDS
        if event == 'family_drunk':
            proposed.social['drunk_challenge']['revive_at'] = revive_at
        else:
            proposed.social[f"{event.removeprefix('family_')}_revive_at"] = revive_at
    break_patch = counter_world = receiver_combat = None
    if career is not None:
        if amount and not defence.killed:
            receiver_combat = renewed(career._base_state['status'].get(combat_status), scope, now,
                                      source_actor=actor, source_skill=skill, flow=flow,
                                      source_generation=career.attacker.generation)
        if transition.effects.quotes:
            # 活动共享伤害与承伤使用同一次存档，保留原活动的登记校验。
            counter_world = copy.deepcopy(transition.effects.after_world_state)
            capture(world, proposed, counter_world)
        proposed = career.merge_store_proposal(transition, proposed)
        final_plan = dict(final_plan, damage=defence.feedback_damage, new_hp=defence.hp_after,
                          new_dingli=final_dp, killed=defence.killed)
        break_patch = self_conditions.prepare_incoming(world, entry, defence, hit, final_plan, proposed,
                                                       final_dingli=final_dp)
    ready = now + hit['cooldown_ms'] / 1000
    validate(defence, scope, powers)
    changed = career is not None or proposed != store.state
    motion = capture_incoming(world, entry, family=(career, defence.event_id)) if career is not None and not defence.killed else None
    if changed:
        try:
            with transaction_lock(store):
                store.assert_current_save()
                store._commit(proposed)
        except (OSError, PurchaseError) as error:
            discard_incoming(motion)
            world.emit(f'{event}_counter_save_failed', actor=mall.actor, reason=str(error))
            return [], now if career is not None else ready, False
    if career is not None and entry.profile['id'] == 0:
        discard_counter(world, entry)
    committed(defence)
    for item in support:
        commit_shield(item, item.before_powers)
        packets.extend(item.packets)
    defence_packets=defence.packets
    if career is not None:
        if counter_world is not None:
            require_captured(world, counter_world)
        result = career.install_after_store(transition)
        defence_packets=tuple(packet for stage in defence.stages for packet in
            (result['packets']if stage.controller is career else stage.transition.packets))
        if receiver_combat is not None:
            entry.state['status'][combat_status] = receiver_combat
        if result['quotes']:
            source = result['quotes'][0]['damage_plan']['source_career_root']
            packets.extend(world._install_hit(world.state, result['quotes'], (source, 0),
                                             dict(entry_controller=id(entry)), dict(skill_id=source)))
    if changed:
        mall._restore()
    effect.powers.update(changes)
    self_conditions.installed(break_patch, committed_store=store.state)
    committed_incoming(motion, defence, hit)
    discard_incoming(motion)
    packets.extend(defence_packets)
    if event == 'family_league_shade' and not defence.killed and any(row['hit'] for row in hit['hits']):
        packets.extend(world.league_shade_attacks.on_hit(actor, skill, now))
    if defence.killed:
        world.casts.clear()
        world.landings.clear()
        skills.pending.clear()
        packets.extend(skills.clear_wudu_state())
        if entry is not None:
            packets.extend(entry.clear())
        packets.append(build_unit_dead(mall.actor, timestamp=int(store.wall_clock())))
        if league_side is not None:
            from intro_protocol import build_generic_event
            packets.extend(world.league_shade_attacks.clear_debuff())
            packets.append(build_generic_event(1, league.EVENT, league.REVIVE_NOTICE))
        elif manor_side is not None:
            from family_manor_battle import EVENT, PERSONAL_EXHAUSTED_NOTICE, personal_morale
            if not personal_morale(store.state.social['manor_combat'][str(manor_side.instance)]):
                from intro_protocol import build_generic_event
                packets.append(build_generic_event(1, EVENT, PERSONAL_EXHAUSTED_NOTICE))
        else:
            message = '切磋落败，5秒后原地复起。' if event == 'family_drunk' else '战斗倒地，5秒后原地复起。'
            packets.append(build_system_chat(message, server_time=int(store.wall_clock())))
    world.emit(f'{event}_counterattack', actor=mall.actor, npc=caster.actor_id, spell=skill,
              damage=amount, hp=defence.hp_after, defeated=defence.killed)
    return packets, ready, defence.killed
