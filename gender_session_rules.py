"""照性会话资格；调用方按 RaidTeam.registry.lock → social.lock 顺序持锁。"""

import os
from native_career_public_combat import value as public_combat
from native_dungeon_units import rows as dungeon_units
from native_raid_team import RaidTeam, TeamRejected
from native_role_face import GENDER_CHANGE_GENDERS, gender_target_available
from native_solo_team import SoloTeam


SUPPORTED_CAREERS = frozenset((1, 2, 3, 5, 10))


def unavailable_reason(coordinator, terrain):
    """返回当前实际会话不能照性的原因，资格齐全时返回 None。"""
    c = coordinator
    role = c.role
    if role is None:
        return '请先选择角色。'
    live_mode = os.environ.get('TD_FAST_MOVEMENT') == '1'
    if live_mode:
        if not c.active:
            return '当前角色尚未进入游戏，暂不能变更体型。'
        return None
    if role['career'] not in SUPPORTED_CAREERS or not gender_target_available(role):
        return '当前门派尚不支持体型变更。'
    if not c.scene_ready or c.npcs is None or c.travel is None or not c.active:
        return '当前场景尚未就绪，暂不能变更体型。'
    dual = c.active[2].store.state.dual_career
    if dual and dual['main'] != role['career']:
        return '请先在薛无泪处切回主门派，再使用照性丹。'
    if (c.base_profile is None or c.profile is None
            or c.base_profile['id'] != role['career'] or c.profile['id'] != role['career']):
        return '当前角色与主激活门派不一致，请重新登录。'
    # 这些 owner 只在实际 attach 时创建；缺少同场景换绑契约时不撤销或伪造释放。
    if c.shadow is not None or any(getattr(c, name, None) is not None for name in (
            'puppet_bridge', 'puppet_owner', '_career_puppet_owner',
            'career_image_owner', 'sister_owner', '_career_changsheng_shadow_owner')):
        return '当前职业实体尚不支持同场景体型换绑，请重新登录后重试。'
    team = c.team
    if type(team) is RaidTeam:
        try:
            team_id, _ = team.own_membership()
        except TeamRejected:
            return '队伍自身成员状态已变更，请重新登录。'
    elif type(team) is SoloTeam:
        if team.actor != role['actor_id'] or team.nonce != c.session_nonce:
            return '队伍自身成员状态已变更，请重新登录。'
        team_id = team.team_id
    else:
        return '当前队伍状态尚未就绪，暂不能变更体型。'
    if team_id:
        return '请先退出队伍后再变更体型。'
    if c.social is None:
        return '当前帮派身份尚未就绪，暂不能变更体型。'
    actor = role['actor_id']
    family = c.social.family_for(actor)
    if family is not None and any(member['id'] == actor and member['duty'] == 13
                                  for member in family['members']):
        return '请先卸任帮派佳人后再变更体型。'
    map_id = c.travel.location['map_id']
    if c.npcs.map_id != map_id:
        return '当前场景与行程不一致，暂不能变更体型。'
    skills = c.active[0]
    entry = skills.entry_skills
    if (skills.pending or (entry is not None and entry.pending is not None)
            or (skills.gaibang_xp is not None and skills.gaibang_xp.active is not None)):
        return '当前技能任务尚未结束，暂不能变更体型。'
    fashion = c.fashion_summons
    child = fashion.child_delivery
    if (fashion.groups or fashion.jinlan_fallbacks or child.pending
            or any(value is not None for value in (
                fashion.pending, fashion.mahjong_seat, fashion.mahjong_watch,
                fashion.dance_offer, fashion.guest_performance, fashion.feather_guest,
                fashion.star_member, fashion.swing_exit, fashion.sheyue_flight,
                fashion.sheyue_guest_launch, fashion.bamboo_motion, fashion.child_companion,
                child.target, child.sent, child.registered))):
        return '当前时装动作、召唤或子女实体尚未闲置，暂不能变更体型。'
    if c.starlight_summons.groups or c.starlight_summons.pending is not None:
        return '当前流星初许任务或实体尚未闲置，暂不能变更体型。'
    if c.fashion_spatial.pending is not None:
        return '当前时装位置任务尚未结束，暂不能变更体型。'
    owner = c.fashion_youyu
    if owner is not None:
        tx = owner.tx
        groups = tx.manager.groups
        token = tx.lease.token
        if (not owner.can_dispatch or any(value is not None for value in (
                owner.root, owner.current, owner.delayed_child, owner.child_placement,
                owner.shuangfei_recovery, owner.held_cast, owner.held_retry_target,
                owner.target_placement, owner._deferred_hand, owner._deferred_cancel_peer,
                owner.follow_state, owner._cleanup, tx.active))
                or (owner.publication is not None and owner.publication.active)
                or tx.manager.reserved.get(token) is not None
                or groups.current(tx.lease) is not None
                or any(token in row.remaining for row in groups.retirements.values())):
            return '当前有鱼任务、实体或退场回执尚未结束，暂不能变更体型。'
    scope = (actor, map_id, c.npcs.scene, c.instance_id)
    if entry is not None and public_combat(entry, scope, entry.clock()) is True:
        return '当前处于战斗状态，暂不能变更体型。'
    for owner in (c.dungeon, c.yulingong_dungeon):
        if owner is not None and owner.active() and any(
                unit.get('aggro') is True for _, unit in dungeon_units(owner)):
            return '当前处于战斗状态，暂不能变更体型。'
    world = c.world_mobs
    if world is not None and world.active() and any(
            mob.get('aggro') is True for mob in world.state['mobs'].values()):
        return '当前处于战斗状态，暂不能变更体型。'
    player = c.player_combat
    if player is not None and not player.closed:
        relations = player.manager.relations
        if relations.combat_opponents(player.lease) or relations.combat_opponents(player.lease, incoming=True):
            return '当前处于战斗状态，暂不能变更体型。'
        if player.blocked:
            return '当前战斗事务尚未结束，暂不能变更体型。'
    sample = terrain.player_sample(c.npcs.scene, actor, map_id) if terrain is not None else None
    if sample is None:
        return '尚未取得当前角色的新鲜原生状态，暂不能变更体型。'
    status = sample.get('native_status') or {}
    battle = status.get('battle')
    if battle is None or battle['known'] is not True:
        return '尚未确认当前角色的原生战斗状态，暂不能变更体型。'
    if battle['value'] is not False:
        return '当前处于战斗状态，暂不能变更体型。'
    disguise = status.get('disguise')
    if disguise is None or disguise['known'] is not True:
        return '尚未确认当前角色的原生易容状态，暂不能变更体型。'
    if disguise['value'] is not False:
        return '当前处于易容状态，暂不能变更体型。'
    return None
