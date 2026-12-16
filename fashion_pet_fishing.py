"""协助钓鱼的原宠物门禁与状态开关。"""
import copy
import math

from cooldown_protocol import CooldownRow, build_cooldown_instance
from native_buff_protocol import build_buff_remove
from native_skill_cooldowns import binding, build_skill_cooldown
from pet_lifetime import elapsed, pet_resource
from skill_protocol import build_cast_visual_probe, decode_cast_request


ROOT = 20182918
ASSIST = 400732
SPECIES = frozenset((30108027, 30108028, 30108029))
NAME = '协助钓鱼'


def active_types(identity):
    # 原18ED7B0遍历宠物背包，按类型匹配并检查寿命进度小于1。
    if identity is None:
        return frozenset()
    now = int(identity.clock())
    return frozenset(pet['type_id'] for pet in identity.pets.state['owned'].values()
                     if pet['type_id'] in SPECIES
                     and elapsed(pet, now) < int(pet_resource(pet['type_id'])['original']['iLifeTime']))


def assisting(entry, scope):
    if entry is None or entry.scope != scope or entry.state is None:
        return False
    row = entry.state['buffs'].get(str(entry.actor), {}).get(str(ASSIST))
    return row is not None and row.get('literal_book_source') == ROOT and row['until'] > entry.clock()


def cast(manager, packet, scope, flow):
    from literal_skill_books import before_cast, material
    from native_fashion_summons import prepare_cast_state

    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    if ROOT not in c.profile.get('_literal_book_skills', ()):
        raise ValueError('尚未学习协助钓鱼')
    if not store.state.powers[0][0] or store.state.travel['pending'] is not None:
        raise ValueError('当前角色无法开启协助钓鱼')
    now = manager.clock()
    if max(manager.cooldowns.get((entry.actor, ROOT), 0), manager.cooldowns.get((entry.actor, 0), 0)) > now:
        raise ValueError('协助钓鱼尚在冷却')
    request = decode_cast_request(packet)
    direction = request['caster_direction']
    if not math.isfinite(direction) or request['target_type'] in (2, 4, 7):
        raise ValueError('协助钓鱼的施放参数无效')

    row = dict(material()['rows'][ROOT], literal_book_source=True)
    before = entry.fresh_state(scope)
    context = dict(scope=scope, target=entry.actor, literal_book_root=ROOT,
                   active_fishing_pet_types=active_types(c.identity), powers=store.state.powers)
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    state, serial, packets = prepare_cast_state(entry, row, scope, None, store, logic=True, target=entry.actor)
    state['version'] += 1

    cooldown_binding = binding(ROOT)
    cooldown = build_skill_cooldown(cooldown_binding)
    gcd, = cooldown_binding['groups']
    gcd_ms = int(gcd['duration_ms'])
    global_cooldown = build_cooldown_instance([CooldownRow(0, gcd['id'], gcd_ms, gcd_ms)])
    visual = build_cast_visual_probe(ROOT, entry.actor, flow, routine=0x101, caster_direction=direction)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, serial
    manager.cooldowns[(entry.actor, ROOT)] = now + cooldown_binding['native_cd_ms'] / 1000
    until = now + gcd_ms / 1000
    manager.cooldowns[(entry.actor, 0)] = until
    manager.performance_gcd = (entry.actor, until, gcd_ms)
    return [visual, *packets, cooldown, global_cooldown]


def dismiss(entry, scope, serial):
    if entry.state is None or entry.scope != scope:
        return []
    active = entry.state['buffs'].get(str(entry.actor), {})
    row = active.get(str(ASSIST))
    if row is None or row['serial'] != serial or row.get('literal_book_source') != ROOT:
        return []
    del active[str(ASSIST)]
    entry.state['version'] += 1
    return [build_buff_remove(entry.actor, ASSIST, serial)]
