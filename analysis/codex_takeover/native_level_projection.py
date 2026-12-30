"""改级与阅历升级共用的属性预编码、血蓝对齐和在线发布。"""
import time


def prepare(coordinator, role, target_role, state, *, rescale, left_exp):
    from career_profiles import load_profiles
    from native_growth_profile import compose_profile
    from family_manor_imprints import active_selection
    from progression_state import scaled_powers
    from native_item_effects import build_power_sync
    from build_full_attr_cache_probe import build_cache_sync
    from skill_protocol import SkillEntry, build_learn_all
    from native_ratings import sync
    from deco_protocol import build_deco_sync
    from native_career_description_wire import ids_for_sync
    from jingmai_protocol import build_level_condition_refresh
    from gm_level_protocol import build_level_sync
    from gm_online_level import align_identity, xp_thresholds
    c = coordinator
    base = dict(load_profiles(target_role['level'])[target_role['career']],
                _role_gender=int.from_bytes(bytes.fromhex(target_role['model'])[:4], 'big'),
                _story_initial_map=13950 if target_role['career']==11 and target_role['map_id'] in (10001,13950) else target_role['map_id'])
    identity = c.identity
    if rescale:
        align_identity(state, target_role, now=int(identity.clock() if identity else time.time()),
                       schedule=identity.schedule if identity else None)
    selected = active_selection(state, c.active[2].store.wall_clock())
    profile = compose_profile(base, state, manor_imprints=selected)
    if rescale:
        state.powers = scaled_powers(state.powers, profile)
    powers = dict(c.active[1].bag.effect_handler.powers)
    for index in (3, 9, 10, 11, 12):
        maximum = profile['powers'][index]
        powers[index] = (min(powers.get(index, (0, 0))[0], maximum), maximum)
    powers.update(state.powers)
    from native_career_max_ranks import upgrade_entries
    entries = ([SkillEntry(**row) for row in profile['skill_entries']] if 'skill_entries' in profile
               else [SkillEntry(spell, 1, spell) for spell in profile['skills']])
    packets = [build_level_sync(role['actor_id'], target_role['level'], role['level'], left_exp=left_exp,
                               next_level_exp=xp_thresholds()[(role['career'], target_role['level'])], max_exp=0),
               build_cache_sync(profile.get('primary_cache', profile['primary']), profile['fight']),
               build_learn_all(role['actor_id'], upgrade_entries(entries)), build_power_sync(role['actor_id'], powers),
               *sync(profile), build_deco_sync(role['actor_id'], ids_for_sync(profile)),
               build_level_condition_refresh()]
    if identity:
        import identity_protocol as wire
        from vitality_protocol import build_sync
        packets.extend([build_sync(**state.identity['vitality']), wire.initial(**state.identity['core'])])
    from native_knack import initial
    packets.append(initial(role['actor_id'], state.cultivation['knack'], career=role['career'], level=target_role['level']))
    return dict(base=base, profile=profile, powers=powers, packets=packets)


def publish(coordinator, mall, role, prepared):
    c = coordinator
    mall._restore()
    role['level'] = prepared['profile']['level']
    c.base_profile, c.profile = prepared['base'], prepared['profile']
    c.active[0].update_profile(c.profile)
    c.active[1].profile = c.profile
    c.active[1].bag.effect_handler.powers.update(prepared['powers'])
    if c.gm:
        c.gm.profile = c.profile
    for saved in c.roles.roles:
        if saved['actor_id'] == role['actor_id']:
            saved['level'] = role['level']
    packets = list(prepared['packets'])
    if c.team:
        packets.extend(c.team.initial())
    return packets
