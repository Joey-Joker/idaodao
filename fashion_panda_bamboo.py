"""易魄临时动作在竹悠悠召出的夺笋熊猫上执行。"""
import copy
import math

from cooldown_protocol import CooldownRow, build_cooldown_instance
from fashion_panda_resources import ROOT as PANDA_ROOT
from fashion_wear_skills import YIPO_BAMBOO as ACTION, YIPO_ROOT
from native_skill_cooldowns import binding, build_skill_cooldown
from skill_behavior_protocol import with_behavior
from skill_protocol import build_cast_visual_probe, decode_cast_request
from world_mob_combat import request_target


NPC = 20186060
MARK = 400953
ACTION_LOCK = 400957
# 原DEFAULT 20200847..20200849的施放者BuffBehavior 1002持续时间。
ANIMATION_LOCK_MS = {20200847: 16770, 20200848: 13030, 20200849: 13030}


def cast(manager, packet, scope, flow):
    from fashion_temporary_skills import grants
    from literal_skill_books import before_cast, material, native_battle
    from native_entry_skills import args
    from native_fashion_summons import add_owned_buff, prepare_cast_state

    request = decode_cast_request(packet)
    target = request_target(request)
    direction = request['caster_direction']
    kind = request['target_type']
    if (not math.isfinite(direction) or kind not in (1, 3, 5)
            or kind in (1, 5) and int(request['target_raw'], 16) != target):
        raise ValueError('夺笋目标或施放方向无效')
    now = manager.clock()
    group = manager.groups.get(PANDA_ROOT)
    if group is None or group['scope'] != scope or now >= group['until']:
        raise ValueError('本次竹悠悠场景已结束')
    panda = group['bamboo_panda']
    if target != panda['actor']:
        raise ValueError('请选择本次竹悠悠场景中的夺笋熊猫')

    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    owner, source_store, sender = panda['owner']
    if (entry is not owner or store is not source_store or manager.terrain.sender is not sender
            or not store.state.powers[0][0] or store.state.travel['pending'] is not None):
        raise ValueError('当前角色无法夺笋')
    before = entry.fresh_state(scope)
    if YIPO_ROOT not in grants(entry, before).get(ACTION, ()):
        raise ValueError('请先开启易魄')
    if max(manager.cooldowns.get((entry.actor, ACTION), 0), manager.cooldowns.get((entry.actor, 0), 0)) > now:
        raise ValueError('夺笋尚在冷却')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    row = dict(material()['rows'][ACTION], literal_book_source=True)
    if (sample is None or sample['position'][3] != panda['layer']
            or math.dist(sample['physical_position'], panda['position']) > row['selection']['distanceMax']):
        raise ValueError('请靠近夺笋熊猫')

    context = dict(scope=scope, target=target, literal_book_root=PANDA_ROOT,
                   powers=store.state.powers, battle=native_battle(sample))
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=PANDA_ROOT, target=target)
    # 将当前召唤组的真实出生状态提供给原EventTarget条件。
    previous_target_buffs = state['buffs'].get(str(target))
    state['buffs'][str(target)] = {str(MARK): dict(id=MARK, layers=1, until=group['until'], source=target)}
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    behaviors = []
    for frame in row['functions']['PreCastFunc']['frames']:
        if worker.condition(frame['conditions'], state, context):
            for op in frame['operations']:
                if op['operation_name'] == 'BlockEvent':
                    raise ValueError('当前熊猫无法夺笋')
                if op['operation_name'] == 'ChangeSkillBehavior':
                    behaviors.append(int(args(op)[0]))
    behavior, = behaviors
    worker.operations(row, 'PreCastFunc', state, context, packets)
    worker.operations(row, 'LogicFunc', state, context, packets)
    if previous_target_buffs is None:
        del state['buffs'][str(target)]
    else:
        state['buffs'][str(target)] = previous_target_buffs
    serial = add_owned_buff(entry, state, worker.serial, packets, ACTION, 1002,
                            ANIMATION_LOCK_MS[behavior], anchor=PANDA_ROOT)
    owned = state['buffs'][str(entry.actor)]
    locks = tuple((entry, bid, owned[str(bid)]['serial']) for bid in (ACTION_LOCK, 1002))
    state['version'] += 1
    visual = with_behavior(build_cast_visual_probe(ACTION, entry.actor, flow, routine=0x101,
                                                  caster_direction=direction, target=target), behavior)
    cd_ms = int(row['cdLength'])
    gcd, = binding(ACTION)['groups']
    gcd_ms = int(gcd['duration_ms'])
    cooldown = build_skill_cooldown(binding(ACTION), remaining_ms=cd_ms, total_ms=cd_ms)
    global_cooldown = build_cooldown_instance([CooldownRow(0, gcd['id'], gcd_ms, gcd_ms)])
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, serial
    group['owned_buffs'] = locks
    manager.cooldowns[(entry.actor, ACTION)] = now + cd_ms / 1000
    until = now + gcd_ms / 1000
    manager.cooldowns[(entry.actor, 0)] = until
    manager.performance_gcd = (entry.actor, until, gcd_ms)
    return [visual, *packets, cooldown, global_cooldown]
