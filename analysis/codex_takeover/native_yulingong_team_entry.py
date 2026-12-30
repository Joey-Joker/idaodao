"""多人准入的分离草稿；由成员owner调用，不提交、不切图。"""
from copy import deepcopy
import math

import native_yulingong as game
from travel_state import receipt
from yulingong_catalog import challenge_node, campaign_nodes, route_level, wood_event
from yulingong_state import progress, refreshed


def prepare(c, request, *, instance_id, admission, now, shared_challenge=None):
    store = c.active[2].store
    before = store.state
    if not c.dungeon or not c.scene_ready or before.travel['pending'] is not None:
        raise ValueError('羽林宫多人准入需要战斗启用且本连接地图就绪')
    old = before.travel['instance']
    if old and (not game.instance(old) or old['phase'] != 'complete'):
        raise ValueError('请先完成或退出当前位面')
    if c.role['level'] < 120 or before.powers[0][0] <= 0:
        raise ValueError('羽林宫多人准入需要等级120且未重伤')
    if request['double_drop'] not in (0, 1) or request['training'] and request['double_drop']:
        raise ValueError('羽林宫双倍与训练组合错误')
    draft = deepcopy(before)
    local = game.prepare_cycle(draft, request['level'], now=now, can_reset=old is None)
    selected = challenge_node(request['level'], request['camp_pos'], request['node_pos'],
        progress(draft.travel)['cleared_nodes'],
        round_nodes=local['cycles'][str(request['level'])]['cleared_nodes'])
    if selected is None:
        raise ValueError('羽林宫成员尚未解锁该节点')
    node, scene = selected
    if not request['training']:
        from yulingong_cycles import require_challenge
        require_challenge(draft, request['level'], int(node['Id']),
                          boss_id=campaign_nodes(request['level'])[1])
    cost = 0 if request['training'] else int(node['Tili']) * (1 + request['double_drop'])
    state = refreshed(progress(draft.travel), now)
    if state['stamina'] < cost:
        raise ValueError('羽林宫成员体力不足')
    state['stamina'] -= cost
    draft.travel['yulingong'] = state
    challenge = dict(level=request['level'], camp_pos=request['camp_pos'],
        node_pos=request['node_pos'], node_id=int(node['Id']), training=request['training'],
        double_drop=request['double_drop'], wave=0)
    if shared_challenge is not None:
        # 同一场敌人使用队长的词缀/终局快照；各人的资格、费用及收益独立校验。
        challenge = deepcopy(shared_challenge)
    else:
        if route_level(request['level']) == 11:
            from yulingong_final import snapshot
            challenge['final'] = snapshot(local, request['level'], int(node['Id']))
        else:
            from yulingong_affixes import node_info
            affixes = node_info(draft.travel, int(node['Id']))['affixes']
            if affixes:
                challenge['affixes'] = affixes
        if wood_event(scene['plane_id']) is not None:
            challenge['wood'] = dict(phase='capture', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)
        if scene['activity_map_id'] in (43001, 43002, 43003, 43004):
            from yulingong_fire import initial
            challenge['fire'] = initial(scene['activity_map_id'], now)
    target = dict(map_id=scene['activity_map_id'], **scene['entry'])
    target['direction'] = math.radians(target['direction'])
    origin = deepcopy(old['origin'] if old else c.travel.current_location())
    draft.travel['instance'] = dict(id=instance_id, plane_id=scene['plane_id'],
        map_id=scene['activity_map_id'], origin=origin, location=deepcopy(target),
        created=now, phase='loading', session=c.session_nonce,
        hp={}, dead=[], casts=[], yulingong=challenge)
    draft.travel['location'] = deepcopy(origin)
    draft.travel['pending'] = dict(token=admission, origin=deepcopy(c.travel.current_location()),
        target=target, costs={}, teleport_id=0, skip_cd=0, scope='instance_enter',
        previous_instance=deepcopy(old))
    if cost:
        draft.travel['pending']['yulingong_stamina'] = cost
    _, draft.powers = c.prepare_yulingong_profile(draft)
    c.yulingong._observe(draft)
    return store, before, draft


def activate(draft, *, now):
    context = draft.travel['instance']
    context['phase'] = 'active'
    context['created'] = max(context['created'], now)
    challenge = context['yulingong']
    game.prepare_admission(draft)
    if 'fire' in challenge:
        from yulingong_fire import initial
        challenge['fire'] = initial(context['plane_id'], context['created'])
    game.prepare_fixed_reward(draft)
    receipt(draft.travel, draft.travel['pending']['token'], 'complete')
    draft.travel['location'] = deepcopy(context['location'])
    draft.travel['pending'] = None
