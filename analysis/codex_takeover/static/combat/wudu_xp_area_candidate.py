"""Candidate only: original Wudu XP leaves against public enemy center points.

No live access or Store writes. Dimensions/enums come from retained FullSkill
rows; center-point collision, forward offset and the conservative height/scalar
intersection are explicit offline reconstruction, not official server math.
SMT_ROUND is not changed into SMT_SECTOR by a nonzero unused angle field.
Caller authenticates the exact issued phase before calling quote_phase.
"""
import copy, math, time
from dataclasses import replace
from native_entry_skills import resources, damaging
from native_dungeon_damage import quote_player_attack, _raw_node
from native_dungeon_packets import append_damage_feedback, build_unit_powers, build_unit_dead
from world_mob_combat import _context, _mob, apply_quote, WorldCombatRejected, MAX_VISIBLE
from world_mob_targeting import decode_geometry

ROOT = 17120001
LEAVES = tuple(range(17120101, 17120901, 100))
POLICY = 'offline-wudu-xp-original-round-centerpoint-height-v1'

def handles(e, root):
    return bool(root == ROOT and e.profile['id'] == 5 and e.handles(ROOT))

def geometry(row):
    sid = row['id']
    if sid not in LEAVES:
        raise ValueError('wudu_xp_not_original_leaf')
    original = resources()['rows'][sid]
    g = decode_geometry(original['raw_hex'])
    current = decode_geometry(row['raw_hex'])
    expected = dict(cooperatorType=0, refPoint=0, method=2, connectivity=1,
        modelType=2, direction=2, directionParam=0., range=800.,
        distanceOffset=300. if sid == 17120801 else 0., directionOffset=0.,
        width=0., angle=180. if sid == 17120801 else 0., defendRange=0.,
        height=300, identity=0, distanceMin=0, distanceMax=0)
    if g != expected or current != g:
        raise ValueError('wudu_xp_original_geometry_changed')
    return g

def select_targets(w, e, cast, row, context):
    if not handles(e, ROOT):
        raise ValueError('wudu_xp_unowned_root')
    g = geometry(row)
    p = context['position']; direction = cast['request']['caster_direction']
    if (len(p) != 4 or any(type(v) not in (int, float) or not math.isfinite(v) for v in p[:3])
        or type(p[3]) is not int or not 0 <= p[3] <= 255
        or type(direction) not in (int, float) or not math.isfinite(direction)):
        raise ValueError('wudu_xp_invalid_physical_origin_or_camera')
    if len(w.state['mobs']) > MAX_VISIBLE:
        raise ValueError('wudu_xp_mob_capacity')
    locks = cast.get('generation_map')
    if not isinstance(locks, dict):
        raise ValueError('wudu_xp_missing_generation_lock')
    # Authored distanceOffset follows original CAMERA direction; angle does
    # not turn ROUND into SECTOR. Keep original values in returned metadata.
    cx = p[0] + math.cos(direction) * g['distanceOffset']
    cy = p[1] + math.sin(direction) * g['distanceOffset']
    targets = []; excluded = []
    if damaging(row):
        for actor, mob in w.state['mobs'].items():
            if actor != mob.get('actor'):
                raise ValueError('wudu_xp_mob_key_mismatch')
            generation = locks.get(actor)
            if actor not in w.visible or generation is None:
                excluded.append((actor, 'not_visible_or_not_locked')); continue
            try:
                npc = _mob(mob, _context(w.state), generation=generation, service_actor_ids=w.c.npcs.by_actor)
            except WorldCombatRejected as error:
                excluded.append((actor, str(error))); continue
            q = npc.position; dz = q[2] - p[2]
            # Existing damage calculator imposes physical 3D reach as well.
            if (q[3] != p[3] or abs(dz) > g['height']
                or (q[0]-cx)**2 + (q[1]-cy)**2 > g['range']**2
                or sum((q[i]-p[i])**2 for i in range(3)) > g['range']**2):
                excluded.append((actor, 'outside_original_round_height_scalar_intersection')); continue
            targets.append(actor)
    targets.sort()
    if len(targets) > 255:
        raise ValueError('wudu_xp_native_target_vector_capacity')
    return dict(policy=POLICY, geometry=g, center=(cx,cy,p[2]), targets=targets,
        excluded=excluded, official_collision_formula=False)

def quote_phase(w, e, cast, row, context, receipt, packet):
    """Detached per-phase whole-batch quote and encoding; caller installs once.

    Returns (newstate, quotes, feedback). A whiff records a phase receipt.
    Duplicate receipt rejects. Never deducts resources or mutates controller.
    """
    if receipt in w.state['receipts']:
        raise ValueError('wudu_xp_duplicate_phase')
    selection = select_targets(w,e,cast,row,context)
    sample = w._sample()
    if sample is None:
        raise ValueError('fresh_native_position_unavailable')
    caster = w._caster(sample)
    if tuple(caster.position) != tuple(context['position']):
        raise ValueError('wudu_xp_stale_phase_origin')
    data = copy.deepcopy(caster.skill_catalog)
    data['nodes'][str(row['id'])] = _raw_node(row)
    caster = replace(caster, learned_skills=tuple(set(caster.learned_skills)|{row['id']}), skill_catalog=data)
    state = copy.deepcopy(w.state); quotes=[]; damages=[]; tail=[]
    for actor in selection['targets']:
        mob = w.state['mobs'][actor]
        npc = _mob(mob,_context(w.state),generation=cast['generation_map'][actor],service_actor_ids=w.c.npcs.by_actor)
        plan = quote_player_attack(row['id'],caster,npc,policy='offline-dungeon-combat-v1',rng=w.rng,aggregate_combo=False)
        quote = dict(context=_context(w.state),receipt=receipt+':'+str(actor),cast_serial=cast['serial'],
            request_flow=cast['request']['request_flow'],target=actor,template_id=mob['template_id'],
            generation=mob['generation'],expected_position=tuple(mob['physical_position']),damage_plan=plan,
            death_token=f"{w.scene}:{actor}:{mob['generation']}" if plan['killed'] else None)
        state,_ = apply_quote(state,quote);quotes.append(quote)
        if plan['damage']:
            damages.append((actor,plan['damage'],plan['new_hp'][0],int(any(h['critical'] for h in plan['hits']))))
        tail.append(build_unit_powers(actor,hp=plan['new_hp'],dingli=plan['new_dingli']))
        if plan['killed']:
            tail.append(build_unit_dead(actor,timestamp=int(time.time())))
    changed = append_damage_feedback(packet,damages,caster=e.actor,skill_id=row['id'],
        request_flow=cast['request']['request_flow']) if damages else packet
    state['receipts'] = [*state['receipts'],receipt][-512:]
    return state,quotes,[changed,*tail]
