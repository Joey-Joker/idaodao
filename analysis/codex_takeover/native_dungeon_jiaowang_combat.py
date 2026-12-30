"""蛟王真实伤害与定力效果的安装通知；不另写Store或生成伤害。"""
from dataclasses import replace


def installed(owner, plans):
    plans = list(plans)
    if not plans:
        return []
    from native_dungeon_jiaowang import Jiaowang
    mechanic = getattr(owner, 'document_mechanics', None)
    if type(mechanic) is not Jiaowang:
        return []
    return mechanic.installed_hits(plans)


def dingli_effect(registry, context, root, target, current, amount):
    from native_dungeon_jiaowang import Jiaowang
    owner = registry.owner
    mechanic = getattr(owner, 'document_mechanics', None)
    if type(mechanic) is not Jiaowang or target.node is not mechanic.boss:
        return None
    from native_dungeon_damage import dingli_guard
    combatant = replace(owner._npc(target.node), dingli=current[0], max_dingli=current[1], position=target.physical)
    if not combatant.visible or not combatant.enemy:
        raise ValueError('蛟王飞天期间不能对其结算独立破定效果')
    guard = dingli_guard(context['position'], combatant)
    if guard is not None:
        guard['source_actor'] = registry.controller.actor
    loss = min(current[0], amount)
    if guard is not None and guard['blocked']:
        guard['stopped_dingli'] = loss
        loss = 0
    after = (current[0] - loss, current[1])
    plan = dict(caster=registry.controller.actor, target=target.actor, skill_id=root,
        expected_hp=tuple(target.before['hp']), new_hp=tuple(target.before['hp']),
        expected_dingli=tuple(current), new_dingli=after, dingli_damage=loss,
        damage=0, killed=False, dingli_broken=current[0] > 0 and after[0] == 0,
        hits=[dict(hit=True, damage=0, dingli_damage=loss)], dingli_only_effect=True)
    if guard is not None:
        plan['rear_dingli_guard'] = guard
    return plan
