"""一骑绝尘的原疾驰条件、冲刺动作与冷却。"""
import copy
import math

from cooldown_protocol import CooldownRow, build_cooldown_instance
from native_skill_cooldowns import binding, build_skill_cooldown
from skill_cast_routines import DEFAULT, START
from skill_protocol import build_cast_visual_probe, decode_cast_request


ROOT = 2500302
NAME = '一骑绝尘'


def cast(manager, packet, scope, flow):
    from literal_skill_books import before_cast, material
    from native_fashion_summons import prepare_cast_state

    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    if ROOT not in c.profile.get('_literal_book_skills', ()):
        raise ValueError('尚未学习一骑绝尘')
    if not store.state.powers[0][0] or store.state.travel['pending'] is not None:
        raise ValueError('当前角色无法使用一骑绝尘')
    now = manager.clock()
    actor = entry.actor
    cooldown = binding(ROOT)
    groups = [(group['id'], int(group['duration_ms'])) for group in cooldown['groups']]
    cooldown_keys = (cooldown['cd_id'], *(gid for gid, _ in groups))
    if any(manager.cooldowns.get((actor, key), 0) > now for key in cooldown_keys):
        raise ValueError('一骑绝尘尚在冷却')

    request = decode_cast_request(packet)
    # SkillLogicalJH 533770: CategoryArray 25/297 is outside the captured fixed slots.
    row = dict(material()['rows'][ROOT], literal_book_source=True, additional_categories=[25, 297])
    before = entry.fresh_state(scope)
    context = dict(scope=scope, literal_book_root=ROOT, powers=store.state.powers)
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    state, serial, packets = prepare_cast_state(entry, row, scope, None, store)
    state['version'] += 1

    # 原 SM_AREA_ORIENT 使用施放朝向，DEFAULT 行为2500104自带五段曲线位移。
    visual = build_cast_visual_probe(ROOT, actor, flow, routine=START | DEFAULT,
                                     caster_direction=request['caster_direction'])
    skill_cooldown = build_skill_cooldown(cooldown)
    global_cooldown = build_cooldown_instance([CooldownRow(0, gid, ms, ms) for gid, ms in groups])
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, serial
    manager.cooldowns[(actor, cooldown['cd_id'])] = now + cooldown['native_cd_ms'] / 1000
    for gid, ms in groups:
        until = now + ms / 1000
        manager.cooldowns[(actor, gid)] = until
        if gid == 0:
            manager.performance_gcd = actor, until, ms
    return [visual, *packets, skill_cooldown, global_cooldown]


def sync_gallop_cooldown(manager, actor):
    for group in binding(ROOT)['groups']:
        gid = group['id']
        if gid == 0:
            continue
        remaining = math.ceil((manager.cooldowns.get((actor, gid), 0) - manager.clock()) * 1000)
        if remaining > 0:
            total = int(group['duration_ms'])
            return [build_cooldown_instance([CooldownRow(0, gid, min(remaining, total), total)])]
    return []
