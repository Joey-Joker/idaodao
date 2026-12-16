"""以原开炮落点选取同场敌方建筑，提交到联赛共享伤害记录。"""
import copy
from dataclasses import replace
from math import atan2, dist

from native_dungeon_damage import POLICY, damage_row
from native_dungeon_packets import append_damage_feedback, build_unit_dead, build_unit_powers
from native_purchase_store import transaction_lock
from family_league_siege import CANNON_RESONANCE
from family_league_towers import TARGETS
from npc_terrain import show_native_damage_if_missing
from skill_protocol import build_cast_visual_probe
from world_mob_combat import apply_batch_quote, quote_selected_cast


FIRE = 903101


def cast(world, flow, sample, impact, move, catalog):
    packets = world._sync_league_towers(world.clock(), world.league_defended, force=True)
    if not world.league_combat:
        return None
    caster = world._caster(sample)
    origin = caster.position
    resonance = world.league_unmatched and world.league_has_siege_aura(origin)
    direction = atan2(impact[1]-origin[1], impact[0]-origin[0])
    # The authored cylinder is centered on the confirmed ground point. Use
    # the actual caster's stats and authority for damage and attribution.
    source = replace(caster, learned_skills=(*caster.learned_skills, FIRE), position=impact)
    world.serial += 1
    quotes = []
    for actor, mob in sorted(world.state['mobs'].items()):
        target = mob['physical_position']
        if (not mob['enemy'] or not mob['alive'] or target[3] != impact[3]
                or dist(target[:2], impact[:2]) > move['selection']['range']
                or abs(target[2]-impact[2]) > move['selection']['height']):
            continue
        request = dict(spell_id=FIRE, request_flow=flow, selected_target_id=actor)
        if resonance and TARGETS[mob['point_id']].kind in ('outer', 'inner', 'base', 'guard'):
            mob = dict(mob, league_damage_bonus=(source.actor_id, CANNON_RESONANCE))
        quotes.append(quote_selected_cast(
            world.state, source, request, {actor: mob}, accepted_spell=FIRE,
            cast_serial=world.serial, target_generation=mob['generation'], receipts=world.state['receipts'],
            service_actor_ids=world.c.npcs.by_actor, policy=POLICY, rng=world.rng, catalog_data=catalog,
            now=world.clock()))
    packet = build_cast_visual_probe(FIRE, world.mall.actor, flow, routine=0x101,
                                     caster_direction=direction, targets=[quote['target'] for quote in quotes])
    if not quotes:
        return [*packets, packet]
    state, _ = apply_batch_quote(world.state, dict(context=quotes[0]['context'], receipt=quotes[0]['receipt'],
                                                 quotes=quotes))
    from family_league_towers import capture

    damages, tail = [], []
    for quote in quotes:
        plan, target = quote['damage_plan'], quote['target']
        if plan['damage']:
            damages.append(damage_row(target, plan))
        tail.append(build_unit_powers(target, hp=plan['new_hp'], dingli=plan['new_dingli']))
        if plan['killed']:
            tail.append(build_unit_dead(target, timestamp=int(world.store.wall_clock())))
    if damages:
        packet = append_damage_feedback(packet, damages, caster=world.mall.actor, skill_id=FIRE, request_flow=flow)
    store = world.store
    with transaction_lock(store):
        proposed = copy.deepcopy(store.state)
        if capture(world, proposed, state):
            store._commit(proposed)
            world.mall._restore()
    effects = world._install_hit(state, quotes, (FIRE, flow), dict(entry_controller=id(world.league_cannons)),
                                 dict(skill_id=FIRE))
    if damages:
        show_native_damage_if_missing(world.terrain, (world.mall.actor, world.map_id, world.scene, 0), packet)
    return [*packets, packet, *tail, *effects]
