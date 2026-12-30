"""邀侠至的三个原选择入口、侠客模板与出生状态。"""
from functools import lru_cache
import copy
import hashlib
import json
import math

FLOWERS = 20201718
PANEL = 20201924
NAME = '邀侠至'
POLICY = 'original knight templates and separate summon/Buff durations'
BIRTH = 402397
BIRTH_MS = 299700
SUMMON_MS = 300000

# NPC原记录在tablebin_decomp.bin的1606026234、1606027423、1606028613。
VARIANTS = {
    20201911: (20186168, '6b33fd67043e792c9f1d321f4729c58b07067c0c50b1c617621791baff3b7509'),
    20201912: (20186169, '80a863841d493bf4087ad3f337d40e86965b3722378898f217ef995c5b99bb26'),
    20201913: (20186170, 'ef52a7f8ec94dc39aa1ab78889dcc41fa4355a94816f339d5d12a337d7088629'),
}
CALLS = frozenset(VARIANTS)
FLOWERS_SHA256 = 'b4c270a212f0390958458e9074f04eafa744b1c0f3d7f350c13a0fd7df4ad3b7'


@lru_cache(maxsize=len(VARIANTS))
def material(spell):
    from literal_skill_books import material as books

    npc, expected = VARIANTS[spell]
    row = books()['rows'][spell]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('Original knight summon changed: ' + str(spell))
    template = dict(name='江湖侠客', level=90, hp=(1000, 1000), camp=14, nature=3,
                    buffs=(BIRTH,), buff_lifetimes={BIRTH: BIRTH_MS}, owner_sources=(BIRTH,))
    return dict(root=row, name=NAME, parents=(npc,), children=(), templates={npc: template},
                lease_ms=SUMMON_MS, remove_birth_on_leave=True, policy=POLICY)


@lru_cache(maxsize=1)
def flowers_row():
    from literal_skill_books import material as books

    row = books()['rows'][FLOWERS]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != FLOWERS_SHA256:
        raise ValueError('Original World and Flowers skill changed')
    return dict(row, literal_book_source=True)


def expire_buffs(group, now):
    from native_buff_protocol import build_buff_remove

    actor, = group['actors']
    buffs = group['knight']['buffs']
    out = []
    for key, row in tuple(buffs.items()):
        if now >= row['until']:
            del buffs[key]
            out.append(build_buff_remove(actor, row['id'], row['serial']))
    return out


def flowers(manager, packet, scope, flow):
    from cooldown_protocol import CooldownRow, build_cooldown_instance
    from fashion_youyu_effects import _check_cast
    from literal_skill_books import before_cast, native_battle
    from native_common_skills import equipment_snapshot
    from native_fashion_summons import prepare_cast_state
    from native_skill_cooldowns import binding, build_skill_cooldown
    from skill_behavior_protocol import with_behavior
    from skill_protocol import build_cast_visual_probe, decode_cast_request
    from world_mob_combat import request_target

    request = decode_cast_request(packet)
    target = request_target(request)
    explicit = int(request['target_raw'], 16) if request['target_type'] in (1, 5) else 0
    if not math.isfinite(request['caster_direction']) or request['target_type'] in (2, 4, 7) or explicit not in (0, target):
        raise ValueError('世界与花的目标或朝向无效')
    now = manager.clock()
    for gender, summon in enumerate(VARIANTS):
        group = manager.groups.get(summon)
        if group is not None and group['scope'] == scope and group['actors'] == (target,) and now < group['until']:
            break
    else:
        raise ValueError('请选择当前角色召出的江湖侠客')
    controller = manager.c
    entry, store = controller.active[0].entry_skills, controller.active[2].store
    actor = scope[0]
    if entry.scope == scope and (FLOWERS, flow) in entry.seen:
        return []
    if (FLOWERS not in entry.profile.get('_literal_book_skills', ()) or store.state.powers[0][0] <= 0
            or store.state.travel['pending'] is not None):
        raise ValueError('当前角色无法使用世界与花')
    if any(now < manager.cooldowns.get((actor, skill), 0) for skill in (0, FLOWERS)):
        raise ValueError('世界与花尚在冷却')
    sample = manager.terrain.player_sample(scope[2], actor, scope[1])
    if sample is None or sample['position'][3] != group['knight']['layer']:
        raise ValueError('无法确认与江湖侠客的当前场景')
    row = flowers_row()
    context = dict(scope=scope, literal_book_root=FLOWERS, target=target, target_is_player=False,
                   original_owned_double_interact=True, battle=native_battle(sample), powers=store.state.powers,
                   equipment=equipment_snapshot(store.state, now=store.wall_clock()),
                   owned_duet_target=dict(gender=gender, career=1, heads=((), 0, 0)))
    before = entry.fresh_state(scope)
    before['buffs'][str(target)] = copy.deepcopy(group['knight']['buffs'])
    behavior = _check_cast(entry, row, before, context)
    before_cast(entry, row, before, context)
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, target=target)
    state['buffs'][str(target)] = before['buffs'][str(target)]
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    worker.operations(row, 'LogicFunc', state, context, packets)
    npc_buffs = state['buffs'].pop(str(target))
    state['version'] += 1
    display = with_behavior(build_cast_visual_probe(FLOWERS, actor, flow, routine=0x101,
                                                    caster_direction=request['caster_direction'], target=target), behavior)
    cooldown = binding(FLOWERS)
    gcd, = cooldown['groups']
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    group['knight']['buffs'] = npc_buffs
    now = manager.clock()
    manager.cooldowns[(actor, FLOWERS)] = now + cooldown['native_cd_ms'] / 1000
    ms = int(gcd['duration_ms'])
    until = now + ms / 1000
    manager.cooldowns[(actor, gcd['id'])] = until
    manager.performance_gcd = (actor, until, ms)
    return [display, *packets, build_skill_cooldown(cooldown),
            build_cooldown_instance([CooldownRow(0, gcd['id'], ms, ms)])]
