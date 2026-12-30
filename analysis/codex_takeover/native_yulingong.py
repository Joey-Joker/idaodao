"""东陵羽林宫原始资源与明确标注的本地离线玩法。"""
import copy
import hashlib
import math
import random
import time
import uuid

from native_system_chat import build_system_chat
import yulingong_protocol as wire
from yulingong_state import ensure, progress, refreshed
from native_dungeon_runtime import actor_id
from yulingong_catalog import (COMMANDER_ACHIEVEMENT_NODES, campaign_nodes, challenge_node,
                               is_outpost, master_node_ids, node_at, resources, route_level,
                               scene as scene_for, wood_event)

WOOD_CAPTURE_SKILLS = frozenset((341015, 341017, 341019))
WOOD_FACE_BATTLE = 341009
WOOD_CAPTURE_TEMPLATES = (2692001, 2692002)
WOOD_BATTLE_SECONDS = 300
WOOD_REWARD_WINDOW = 600
# Original 269210x BornEvent and 269200x BornEventFunc buff IDs and lifetimes.
WOOD_REWARD_BIRTH_BUFFS = ((764036, 0), (761310, 1000), (1016, 1000),
                           (2307, 0), (764026, 0), (982472, 0))
WOOD_NPC_BIRTH_BUFFS = {
    2692001: ((2122, 0), (2511, 0), (764005, 0), (764001, 0), (764009, 0),
              (764014, 0), (764022, 0), (766221, 0), (1029, 1000), (2307, 0)),
    2692002: ((2122, 0), (2511, 0), (764005, 0), (764002, 0), (764010, 0),
              (764014, 0), (764023, 0), (766221, 0), (1029, 1000), (2307, 0),
              (769358, 0)),
    2692003: ((764005, 0), (764003, 0), (764011, 0), (764014, 0), (764025, 0),
              (766223, 0), (1029, 1000)),
}


def wood_remaining(owner):
    return WOOD_BATTLE_SECONDS - (owner.clock() - owner.reference_run_started)


def validate_wood_commit(owner, proposed):
    """过期提案只能提交从当前状态生成的完整超时失败。"""
    from native_dungeon_damage import DamageRejected

    context = owner.context
    if context['yulingong']['wood']['phase'] == 'failed':
        if proposed.travel['instance'] != context:
            raise DamageRejected('yulingong_wood_expired')
    elif context['phase'] != 'complete' and wood_remaining(owner) <= 0:
        failed = copy.deepcopy(owner.store.state)
        failed.travel['instance']['phase'] = 'complete'
        failed.travel['instance']['yulingong']['wood']['phase'] = 'failed'
        prepare_failure(failed, now=int(owner.store.wall_clock()))
        if proposed != failed:
            raise DamageRejected('yulingong_wood_expired')


def wood_reward_buffs(actor):
    from native_buff_protocol import build_buff_add

    return [build_buff_add(actor, buff, actor, 0x594c4700 + index, duration,
                           run_forever=duration == 0)
            for index, (buff, duration) in enumerate(WOOD_REWARD_BIRTH_BUFFS)]


def npc_spawn_buffs(actor, row):
    from native_buff_protocol import build_buff_add

    authored = WOOD_NPC_BIRTH_BUFFS.get(row['template_id'], ())
    modifiers = tuple((buff, 0) for buff in row['node_buffs'])
    return [build_buff_add(actor, buff, actor, 0x594c4720 + index, duration,
                           run_forever=duration == 0)
            for index, (buff, duration) in enumerate((*authored, *modifiers))]


def wood_cast(owner, request, packet, cast):
    """Resolve source-defined wood-event skills after the client accepts the cast."""
    from native_dungeon_units import position, request_target
    from native_dungeon_packets import build_unit_dead, build_unit_powers
    from native_skill_target_point import decode as decode_point
    from skill_support import build_cast_failure

    spell, flow = request['spell_id'], request['request_flow']
    if spell != WOOD_FACE_BATTLE and spell not in WOOD_CAPTURE_SKILLS:
        return None
    context = owner.context
    wood = context['yulingong']['wood']
    receipt = f'{context["id"]}:{spell}:{flow}'
    if receipt in context['casts']:
        return []
    fail = [build_cast_failure(spell, flow)]
    direction = request['caster_direction']
    if wood['phase'] != 'capture' or owner.store.state.powers[0][0] <= 0 or not math.isfinite(direction):
        return fail

    now = owner.clock()
    proposed = copy.deepcopy(owner.store.state)
    ctx = proposed.travel['instance']
    new_wood = ctx['yulingong']['wood']
    target = None
    if spell == WOOD_FACE_BATTLE:
        new_wood['phase'] = 'boss'
        ctx['yulingong']['wave'] = 1
    else:
        if not wood['rings']:
            return fail
        sample = owner._sample()
        if sample is None:
            return fail
        player = sample[0]
        # 341016/341018 select around an offset of 300/900; 341020
        # selects in a 600 radius within the 5000 placement range.
        if spell == 341019:
            if request['target_type'] == 2:
                try:
                    point = decode_point(request)
                except ValueError:
                    return fail
                aim = (point['x'], point['y'])
                if point['terrain_layer'] != player[3] or math.dist(player[:2], aim) > 5000:
                    return fail
            else:
                node = owner.dungeon_units.get(request_target(request))
                if node is None:
                    return fail
                aim = position(node, now)[0][:2]
                if math.dist(player[:2], aim) > 5000:
                    return fail
            radius = 600
        else:
            offset = 300 if spell == 341015 else 900
            aim = (player[0] + offset * math.cos(direction), player[1] + offset * math.sin(direction))
            radius = 100
        candidates = []
        for node in owner.dungeon_units.values():
            if not node['visible'] or node['hp'][0] <= 0 or node['row']['template_id'] not in WOOD_CAPTURE_TEMPLATES:
                continue
            physical, _ = position(node, now)
            if physical[3] == player[3] and (distance := math.dist(physical[:2], aim)) <= radius:
                candidates.append((distance, node['actor'], node))
        if candidates:
            target = min(candidates)[2]
            prepare_death(proposed, owner.rows, target['actor'], root=spell,
                          now=int(owner.store.wall_clock()))
            ctx['hp'][str(target['actor'])] = [0, target['hp'][1]]
        else:
            new_wood['rings'] -= 1

    ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
    packets = [packet]
    packets.extend(owner._commit(proposed))
    cast['hit'] = True
    if spell == WOOD_FACE_BATTLE:
        packets.extend(owner._poll_yulingong())
        return packets
    if target:
        target['hp'] = (0, target['hp'][1])
        packets.extend((build_unit_powers(target['actor'], hp=target['hp']),
                        build_unit_dead(target['actor'], timestamp=int(time.time()))))
        owner._living_primary()
        owner.emit('yulingong_tree_captured', instance=context['id'], actor=target['actor'],
                   template=target['row']['template_id'], skill=spell,
                   score=new_wood['score'], rings=new_wood['rings'])
    packets.extend(owner._wood_event_sync())
    if not new_wood['rings']:
        packets.extend(owner._wood_event_packets('rings_empty'))
    return packets

def instance(context):
    if not context or 'yulingong' not in context:
        return False
    scene = scene_for(context['yulingong']['level'], context['plane_id'])
    return bool(scene and (context['map_id'], context['plane_id'], context['yulingong']['node_id'])
                == (scene['activity_map_id'], scene['plane_id'], scene['node_id']))


def wood_reward_until(context):
    wood = context.get('yulingong', {}).get('wood') if context else None
    # 旧存档没有击败时间；不在重登时重新授予600秒。
    return int(wood.get('reward_until', 0)) if wood and wood.get('phase') == 'complete' else 0


def wood_reward_open(context, now):
    return (context['phase'] == 'complete' and not context['yulingong']['training']
            and context['yulingong'].get('wood', {}).get('phase') == 'complete'
            and int(now) < wood_reward_until(context))


def wood_reward_claimed(context, travel):
    import dungeon_journal
    key = dungeon_journal.reward_key(f'yulingong:{context["id"]}:{context["yulingong"]["node_id"]}')
    journal = travel.get('dungeons')
    return bool(journal and (key in journal['pending'] or key in journal['delivered']))


def forge_snapshot(travel):
    from yulingong_smelter import forge_level
    state = progress(travel)
    return wire.forge_data(forge_level(state['forge_total_score']), state['forge_total_score'],
                           forge=state.get('local', {}).get('forge'))


def wood_battle_rows(context):
    challenge = context['yulingong']
    scene = scene_for(challenge['level'], context['plane_id'])
    node = resources()['node_catalog'][str(challenge['node_id'])]
    node_buffs = tuple(int(value) for value in node.get('NpcBuffList', '').split(';') if value)
    event = wood_event(context['plane_id'])
    if not instance(context) or event is None or scene.get('event_id') != event['logic_id']:
        raise ValueError('震木事件实例与节点资源不匹配')
    rows = []
    for slot, point in event['points'].items():
        template = point['template_id']
        if template not in (2692001, 2692002, 2692003):
            continue
        attrs = dict(event['npcs'][str(template)]['attributes'])
        attrs.setdefault('nMAX_DINGLI', '0')
        attrs.setdefault('dwGang', '9')
        attrs.setdefault('dwAttitude', '0')
        attrs.setdefault('nAlertRange', '1000')
        rows.append(dict(boss_id=int(slot), template_id=template, name=attrs['szName'],
            level=int(attrs['nLevel']), max_hp=int(attrs['nMAX_HP']),
            wave=1 if template == 2692003 else 0,
            position=dict(x=point['x'], y=point['y'], layer=0), skills=[],
            node_buffs=node_buffs,
            original_definition=dict(attributes=attrs), basic_attack_skill=62105))
    from yulingong_affixes import apply_npc_row
    from yulingong_combat import apply_npc_row as local_battle_row
    if 'final' in challenge:
        from yulingong_final import apply_npc_row as final_battle_row
        return [final_battle_row(local_battle_row(row), challenge['final']) for row in rows]
    return [apply_npc_row(local_battle_row(row), challenge.get('affixes', [])) for row in rows]


def wood_reward_row(context):
    wood = context['yulingong']['wood']
    if wood['phase'] != 'complete' or wood['reward_tier'] is None:
        return None
    event = wood_event(context['plane_id'])
    slot = {'low': '21', 'medium': '22', 'high': '23'}[wood['reward_tier']]
    point = event['points'][slot]
    template = point['template_id']
    attrs = dict(event['npcs'][str(template)]['attributes'])
    attrs.setdefault('nMAX_DINGLI', '0')
    attrs.setdefault('dwGang', '9')
    attrs.setdefault('dwAttitude', '0')
    attrs.setdefault('nAlertRange', '0')
    return dict(boss_id=75, template_id=template, name=attrs['szName'],
        level=int(attrs['nLevel']), max_hp=int(attrs['nMAX_HP']), wave=1,
        position=dict(x=point['x'], y=point['y'], layer=0), skills=[],
        original_definition=dict(attributes=attrs), basic_attack_skill=62105)


def battle_rows(context):
    challenge = context['yulingong']
    if wood_event(context['plane_id']) is not None:
        return wood_battle_rows(context)
    scene = scene_for(challenge['level'], context['plane_id'])
    if not instance(context):
        raise ValueError('东陵羽林宫实例与节点资源不匹配')
    node = resources()['node_catalog'][str(challenge['node_id'])]
    node_buffs = tuple(int(value) for value in node.get('NpcBuffList', '').split(';') if value)
    rows = []
    for group in scene['groups']:
        wave = group['wave']
        rng = random.Random(int.from_bytes(hashlib.sha256(
            f"{context['id']}:{group['id']}".encode()).digest()[:8], 'big'))
        members = [member for member in group['templates'] if member['rate'] > 0]
        total_weight = sum(member['rate'] for member in members)
        for index in range(group['total']):
            choice = rng.randrange(total_weight)
            member = next(member for member in members
                          if (choice := choice - member['rate']) < 0)
            template = str(member['template_id'])
            attrs = dict(scene['npcs'][template]['attributes'])
            # NPC XML only supplies the fields present in its authored property row.
            # These combat defaults match the shared dungeon NPC constructor.
            attrs.setdefault('nMAX_DINGLI', '0')
            attrs.setdefault('dwGang', '9')
            attrs.setdefault('dwAttitude', '0')
            attrs.setdefault('nAlertRange', '1000')
            region = group['region']
            if region['shape'] == 'circle':
                radius = math.sqrt(rng.random()) * region['radius']
                angle = rng.random() * math.tau
                dx, dy = radius * math.cos(angle), radius * math.sin(angle)
            else:
                dx = (rng.random() * 2 - 1) * region['radius']
                dy = (rng.random() * 2 - 1) * region['width']
            slot = len(rows) + 1
            rows.append(dict(boss_id=slot, template_id=int(template), name=attrs['szName'],
                level=int(attrs['nLevel']), max_hp=int(attrs['nMAX_HP']), wave=wave,
                position=dict(x=round(region['x'] + dx), y=round(region['y'] + dy),
                              layer=region['layer']), skills=[], original_definition=dict(attributes=attrs),
                node_buffs=node_buffs,
                basic_attack_skill=62105))
    from yulingong_affixes import apply_npc_row
    from yulingong_combat import apply_npc_row as local_battle_row
    if 'final' in challenge:
        from yulingong_final import apply_npc_row as final_battle_row
        return [final_battle_row(local_battle_row(row), challenge['final']) for row in rows]
    return [apply_npc_row(local_battle_row(row), challenge.get('affixes', [])) for row in rows]


def rows_for_wave(rows, context):
    return [row for row in rows if row['wave'] == context['yulingong']['wave']]


def advance_wave(context, rows):
    wave = context['yulingong']['wave']
    scene = scene_for(context['yulingong']['level'], context['plane_id'])
    if wave >= 1 + max(group['wave'] for group in scene['groups']):
        return False
    wave_rows = [row for row in rows if row['wave'] == wave]
    return bool(wave_rows) and all(actor_id(context['id'], row['boss_id']) in context['dead']
                                   for row in wave_rows)


def prepare_fixed_reward(proposed):
    challenge = proposed.travel['instance']['yulingong']
    if challenge['training'] or challenge.get('fixed_reward_claimed', False):
        return
    node = resources()['node_catalog'][str(challenge['node_id'])]
    reward = resources()['common_rewards'][node['RewardId']]
    for money_type, amount in zip(reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray']):
        amount *= 1 + challenge['double_drop']
        if money_type != 27:
            raise ValueError(f'东陵羽林宫固定奖励货币类型未支持: {money_type}')
        currency = f'native_money_{money_type}'
        balance = proposed.wallets.get(currency, 0)
        if amount <= 0 or balance + amount > 2**63 - 1:
            raise ValueError('东陵羽林宫固定奖励超出存档范围')
        proposed.wallets[currency] = balance + amount
    challenge['fixed_reward_claimed'] = True


def prepare_cycle(proposed, route_id, *, now, can_reset=False):
    from yulingong_state import ensure_campaign
    from yulingong_cycles import ensure_cycle

    if route_level(route_id) is None:
        raise ValueError('羽林宫路线不存在')
    local = ensure_campaign(proposed.travel)
    nodes, _, _ = campaign_nodes(route_id)
    ensure_cycle(proposed, route_id, now=now, node_ids=nodes, can_reset=can_reset)
    return local


def prepare_admission(proposed):
    from yulingong_affixes import admitted
    from yulingong_state import ensure_local

    challenge = proposed.travel['instance']['yulingong']
    if not challenge['training']:
        ensure_local(proposed.travel)
        if is_outpost(challenge['node_id']):
            from achievement_events import record, restore_historical_counts
            from yulingong_history import outpost_achievement_counts

            previous = outpost_achievement_counts(proposed.travel)[42001101]
            restore_historical_counts(proposed, 212, {42001101: previous})
            record(proposed, 212, (42001101,))
        admitted(proposed, challenge['node_id'], False)


def prepare_result(proposed, *, won, now):
    from yulingong_cycles import record_result
    from yulingong_growth import award_victory

    challenge = proposed.travel['instance']['yulingong']
    route_id = challenge['level']
    local = prepare_cycle(proposed, route_id, now=now)
    _, boss_id, leaders = campaign_nodes(route_id)
    result = record_result(proposed, won=won, boss_id=boss_id, leader_ids=leaders)
    if result['changed'] and won:
        award_victory(proposed, boss=challenge['node_id'] == boss_id,
                      training=challenge['training'])
        final_score = None
        if 'final' in challenge:
            from yulingong_final import record_victory
            final_score = record_victory(local, challenge['final'],
                                        training=challenge['training'])['score']
        from yulingong_history import record_victory as record_history
        record_history(proposed, now=now, final_score=final_score)


def prepare_failure(proposed, *, now=None):
    context = proposed.travel['instance']
    if not instance(context) or 'cycle_result' in context['yulingong']:
        return
    if context['phase'] != 'complete':
        raise ValueError('本地羽林宫失败结算需要已结束的实例')
    prepare_result(proposed, won=False, now=int(time.time() if now is None else now))


def victory_achievement_events(travel):
    context = travel.get('instance')
    if not instance(context) or context['phase'] != 'complete':
        return ()
    challenge = context['yulingong']
    if challenge['training']:
        return ()
    node_id = challenge['node_id']
    result = challenge.get('cycle_result')
    if result is None:
        from dungeon_journal import reward_key

        # 早期胜利存档没有周期结算标记，奖励回执仍绑定同一场次和节点。
        rewards = travel.get('dungeons')
        key = reward_key(f'yulingong:{context["id"]}:{node_id}')
        if not rewards or (key not in rewards['pending'] and key not in rewards['delivered']):
            return ()
    elif result != 'win':
        return ()
    for event, commander_node in COMMANDER_ACHIEVEMENT_NODES.items():
        if node_id == commander_node:
            return (event,)
    if 'wood' in challenge or not is_outpost(node_id):
        return ()
    count = len(challenge.get('affixes', ()))
    if count == 0:
        return (42001102,)
    gold = next(row for row in resources()['node_qualities'].values()
                if row['QualityType'] == 'E_MAP_QUALITY_GOLD')
    if count > 4 and str(count) in gold['AffixNum'].split(';'):
        return (42001102, 42001103, 42001109)
    return (42001102, 42001103)


def prepare_victory(proposed, rows, *, now=None):
    context = proposed.travel['instance']
    if not instance(context):
        return
    challenge = context['yulingong']
    if context['phase'] == 'complete':
        return
    if 'fire' in challenge:
        from yulingong_fire import won
        if not won(context):
            return
    elif 'wood' not in challenge and len(context['dead']) != len(rows):
        return
    if not challenge['training'] and 'wood' not in challenge:
        import dungeon_journal
        dungeon_journal.enqueue(proposed,
            f'yulingong:{context["id"]}:{challenge["node_id"]}',
            context['map_id'],challenge['node_id'],random_reward_items(context),
            now=int(time.time() if now is None else now))
    # 兼容修复前已开始、尚未在加载事务中领取必得奖励的挑战。
    prepare_fixed_reward(proposed)
    context['phase'] = 'complete'
    if 'wood' in challenge:
        challenge['wood']['phase'] = 'complete'
        score = challenge['wood']['score']
        challenge['wood']['reward_tier'] = 'high' if score >= 70 else 'medium' if score >= 40 else 'low'
        challenge['wood']['reward_until'] = int(time.time() if now is None else now) + WOOD_REWARD_WINDOW
    prepare_result(proposed, won=True, now=int(time.time() if now is None else now))
    if challenge['training']:
        return
    node = resources()['node_catalog'][str(challenge['node_id'])]
    from achievement_events import record, restore_historical_counts
    events = victory_achievement_events(proposed.travel)
    if 42001102 in events:
        from yulingong_history import outpost_achievement_counts

        previous = outpost_achievement_counts(proposed.travel)[42001102]
        restore_historical_counts(proposed, 212, {42001102: previous})
    for event in events:
        record(proposed, 212, (event,))
    state = ensure(proposed.travel)
    if challenge['node_id'] not in state['cleared_nodes']:
        state['forge_total_score'] += int(node.get('FirstPassForgeScore', 0))
        state['cleared_nodes'].append(challenge['node_id'])
        state['cleared_nodes'].sort()


def random_reward_items(context):
    """Roll one authored slot from each configured random-reward column."""
    node=resources()['node_catalog'][str(context['yulingong']['node_id'])]
    rows=resources()['common_rewards'];items=[]
    for column in ('RandomReward1Id','RandomReward2Id'):
        candidates=[value for value in node[column].split(';') if value]
        if not candidates:continue
        seed=hashlib.sha256(
            f'yulingong-reward-v1:{context["id"]}:{context["yulingong"]["node_id"]}:{column}'.encode()
        ).digest()
        reward=rows[candidates[random.Random(int.from_bytes(seed[:8],'big')).randrange(len(candidates))]]
        templates=reward['m_nItemIdArray'];counts=reward['m_nItemNumArray'];bindings=reward['m_nItemBindArray']
        if not templates or len(templates)!=len(counts) or len(templates)!=len(bindings):
            raise ValueError(f'东陵羽林宫随机奖励结构错误: {reward["m_nId"]}')
        if reward['m_nMoneyTypeArray'] or reward['m_nMoneyNumArray']:
            raise ValueError(f'东陵羽林宫随机奖励货币类型未支持: {reward["m_nId"]}')
        for template,count,bound in zip(templates,counts,bindings):
            if (type(template)is not int or not 1<=template<=2**32-1
                    or type(count)is not int or not 1<=count<=65535 or bound not in (0,1)):
                raise ValueError(f'东陵羽林宫随机奖励物品配置错误: {reward["m_nId"]}')
            # 本地双倍：复用同一随机结果，数量翻倍，不重新抽签。
            remaining = count * (1 + context['yulingong'].get('double_drop', 0))
            while remaining:
                quantity = min(65535, remaining)
                items.append(dict(template=template,count=quantity,bound=bool(bound)))
                remaining -= quantity
    return items


def prepare_death(proposed, rows, actor, *, root=None, now=None):
    context = proposed.travel['instance']
    challenge = context['yulingong']
    scene = scene_for(challenge['level'], context['plane_id'])
    if actor in context['dead']:
        raise ValueError('东陵羽林宫死亡目标重复')
    if 'wood' in challenge:
        wood = challenge['wood']
        row = next(row for row in rows if actor_id(context['id'], row['boss_id']) == actor)
        if wood['phase'] == 'capture' and row['wave'] != 0:
            raise ValueError('震木捕捉阶段不能击败首领')
        if wood['phase'] == 'boss' and row['template_id'] != 2692003:
            raise ValueError('震木首领阶段目标不匹配')
        if wood['phase'] not in ('capture', 'boss'):
            raise ValueError('震木事件不在战斗阶段')
        if row['template_id'] in WOOD_CAPTURE_TEMPLATES and root not in WOOD_CAPTURE_SKILLS:
            raise ValueError('树灵只能使用乾金环捕捉')
        if row['template_id'] in WOOD_CAPTURE_TEMPLATES and wood['phase'] == 'capture':
            if not wood['rings']:
                raise ValueError('乾金环已用尽')
            context['dead'].append(actor)
            wood['rings'] -= 1
            wood['score'] += 3 if row['template_id'] == 2692001 else 20
            wood['captured'].append(actor)
            if row['template_id'] == 2692002:
                wood['baby_buffs'] += 1
            return
        if row['template_id'] == 2692003 and wood['phase'] == 'boss':
            context['dead'].append(actor)
            wood['boss_actor'] = actor
            prepare_victory(proposed, rows, now=now)
            return
        raise ValueError('震木战斗目标与阶段不匹配')
    wave_rows = rows_for_wave(rows, context)
    if not wave_rows or actor not in {actor_id(context['id'], row['boss_id']) for row in wave_rows}:
        raise ValueError('东陵羽林宫死亡目标不属于当前波次')
    context['dead'].append(actor)
    if 'fire' in challenge:
        from yulingong_fire import death, won
        row = next(row for row in wave_rows if actor_id(context['id'], row['boss_id']) == actor)
        death(proposed, row, int(time.time() if now is None else now))
        if won(context):
            prepare_victory(proposed, rows, now=now)
            return
        if context['phase'] == 'complete':
            prepare_failure(proposed, now=now)
            return
    if not all(actor_id(context['id'], row['boss_id']) in context['dead'] for row in wave_rows):
        return
    if challenge['wave'] + 1 < 1 + max(group['wave'] for group in scene['groups']):
        challenge['wave'] += 1
        return
    prepare_victory(proposed, rows, now=now)


class Yulingong:
    def __init__(self, coordinator, emit, *, wall_clock=time.time,
                 prepare_profile=None, post_commit=None):
        self.c = coordinator
        self.emit = emit
        self.wall_clock = wall_clock
        self.prepare_profile = prepare_profile
        self.post_commit = post_commit

    @property
    def store(self):
        return self.c.active[2].store

    def _observe(self, proposed, profile=None):
        if self.prepare_profile is None:
            return
        from yulingong_state import ensure_campaign
        from yulingong_season import observe
        from yulingong_plans import rating

        ensure_campaign(proposed.travel)
        cleared = set(progress(proposed.travel)['cleared_nodes'])
        completed = max((level for level in range(1, 12)
                         if cleared.intersection(master_node_ids(level))), default=0)
        actual = self.c.profile if profile is None else profile
        measured = rating(actual)
        observe(proposed, completed, measured['zhanli'])
        context = proposed.travel['instance']
        if (measured['scope'] == 'yulingong' and instance(context)
                and context['phase'] in ('active', 'complete') and measured['instance'] == context['id']):
            from achievement_events import restore_historical_counts

            restore_historical_counts(proposed, 398, {1: measured['zhanli']})

    def prepare_runtime_commit(self, proposed):
        current = self.store.state.travel.get('instance')
        context = proposed.travel['instance']
        if (not instance(current) or not instance(context)
                or current['id'] != context['id']):
            return None
        before = progress(self.store.state.travel).get('local', {}).get('growth')
        after = progress(proposed.travel).get('local', {}).get('growth')
        profile = None
        if before != after and self.prepare_profile is not None:
            profile, proposed.powers = self.prepare_profile(proposed)
        if (context['yulingong'].get('cycle_result') == 'win'
                and 'cycle_result' not in current['yulingong']):
            self._observe(proposed, profile)
        return profile

    def prepare_inventory_commit(self, proposed):
        if not instance(proposed.travel.get('instance')) or self.prepare_profile is None:
            return None
        profile, proposed.powers = self.prepare_profile(proposed)
        self._observe(proposed, profile)
        return profile

    def prepare_arrival(self, proposed):
        profile, proposed.powers = self.prepare_profile(proposed)
        context = proposed.travel['instance']
        if instance(context) and context['phase'] in ('active', 'complete'):
            self._observe(proposed, profile)
        return profile

    def _snapshot(self, route_id):
        from native_purchase_store import transaction_lock
        from yulingong_smelter import forge_level
        now = int(self.wall_clock())
        with transaction_lock(self.store):
            proposed = copy.deepcopy(self.store.state)
            proposed.travel['yulingong'] = refreshed(progress(proposed.travel), now)
            prepare_cycle(proposed, route_id, now=now, can_reset=(
                proposed.travel['pending'] is None
                and not instance(proposed.travel.get('instance'))))
            self._observe(proposed)
            if proposed.travel != self.store.state.travel:
                self.store._commit(proposed)
            current = progress(self.store.state.travel)
        route_catalog = resources()
        max_level = max(route_catalog['route_levels'].values())
        masters = [master_node_ids(level) for level in range(1, max_level + 1)]
        cleared = set(current['cleared_nodes'])
        completed = max((level for level, ids in enumerate(masters, 1)
                         if any(node in cleared for node in ids)), default=0)
        challenge_level = min(max_level, completed + 1)
        return wire.query(route_id, challenge_level, current['cleared_nodes'], current['stamina'],
                          route_catalog['level_nodes'][str(route_id)], masters,
                          forge_level=forge_level(current['forge_total_score']),
                          forge_score=current['forge_total_score'], local=current.get('local'))

    def _local_action(self, mid, req, inner, *, gm_request=None):
        """本地交易：扣费、结果与重发凭证在同一存档提交。"""
        from native_purchase_store import transaction_lock
        from yulingong_state import ensure_campaign

        token = hashlib.sha256((b'yulingong-gm:' + gm_request[0].encode()) if gm_request is not None
                               else self.c.session_nonce.encode() + inner).hexdigest()
        mall = self.c.active[2]
        profile = None
        changes_attributes = (mid in (wire.IMPRINT_SELECT, wire.IMPRINT_RESET)
                              or mid == wire.FORGE_SAVE and req['is_save'])
        with transaction_lock(self.store):
            proposed = copy.deepcopy(self.store.state)
            local = ensure_campaign(proposed.travel)
            gm_id, gm_command = gm_request if gm_request is not None else (None, None)
            gm_entry = proposed.gm_history.get(gm_id) if gm_id is not None else None
            if gm_entry is not None:
                if gm_entry['command'] != gm_command:
                    raise ValueError('请求编号已用于其他操作')
                self.store.assert_current_save()
                replies = [bytes.fromhex(packet) for packet in gm_entry['result']['packets']]
            elif gm_request is None and token in local['receipts']:
                self.store.assert_current_save()
                replies = [bytes.fromhex(packet) for packet in local['receipts'][token]]
            else:
                if mid in wire.IMPRINT_REQUESTS or mid == wire.RECON:
                    prepare_cycle(proposed, req['level'], now=int(self.wall_clock()),
                                  can_reset=not instance(proposed.travel.get('instance'))
                                  and proposed.travel['pending'] is None)
                if gm_request is not None:
                    from native_items import EquipmentItem
                    expected = int(gm_command['item_guid'])
                    if gm_command['operation'] == 'discard':
                        pending = local['forge']['pending']
                        if pending is None or pending['guid'] != expected:
                            raise ValueError('待选战牌已变化，请刷新面板')
                    elif not any(isinstance(item, EquipmentItem) and item.container == 2
                                 and item.position == req['bag_pos'] and item.guid == expected
                                 for item in proposed.items):
                        raise ValueError('战牌位置或编号已变化，请刷新面板')
                if mid in wire.IMPRINT_REQUESTS:
                    from yulingong_imprints import apply
                    result = apply(proposed, mid, req)
                    reply = wire.imprint_result(mid, req, result)
                    message = result.get('message', '本地离线规则：印记操作已保存。')
                elif mid == wire.RECON:
                    if route_level(req['level']) == 11:
                        raise ValueError('本地终局词缀请在离线面板配置，不消耗普通刷新道具')
                    from yulingong_affixes import recon
                    result = recon(proposed, req)
                    reply = wire.recon(req['level'], req['camp_pos'], req['node_pos'],
                        0, progress(proposed.travel)['cleared_nodes'], info=result, local=local)
                    message = '本地离线规则：据点词缀已刷新，刷新道具已扣除。'
                else:
                    from yulingong_smelter import smelt, save
                    result = (smelt if mid == wire.FORGE_DO else save)(proposed, req)
                    outcome = result['fields']
                    fields = (outcome['ret'], outcome['item_guid'], outcome['bag_type'], outcome['bag_pos'])
                    reply = (wire.smelt_result(*fields, success=bool(outcome['is_success'])) if mid == wire.FORGE_DO
                             else wire.save_result(*fields))
                    message = result.get('message', '本地离线规则：战牌冶炼操作已保存。')
                replies = [reply, build_system_chat(message, server_time=int(self.wall_clock()))]
                if gm_request is not None:
                    proposed.gm_history[gm_id] = dict(command=copy.deepcopy(gm_command),
                        result=dict(message=message, packets=[packet.hex() for packet in replies]))
                else:
                    local['receipts'][token] = [packet.hex() for packet in replies]
                    while len(local['receipts']) > 256:
                        del local['receipts'][next(iter(local['receipts']))]
                if changes_attributes and self.prepare_profile is not None:
                    profile, proposed.powers = self.prepare_profile(proposed)
                self._observe(proposed, profile)
                self.store._commit(proposed)
                self.emit('yulingong_local_transaction', mid=mid, actor=self.c.role['actor_id'], token=token)
        mall._restore()
        if changes_attributes and self.prepare_profile is not None and profile is None:
            profile, _ = self.prepare_profile(self.store.state)
        updates = self.post_commit(profile) if profile is not None and self.post_commit is not None else []
        return [*replies, *updates, mall.money(), *mall.snapshot_packets(),
                forge_snapshot(self.store.state.travel)]

    def gm_smelter(self, command, request_id):
        """本地面板复用原冶炼事务，并将GM回执与扣费一起提交。"""
        if not self.c.scene_ready or self.store.state.travel['pending']:
            raise ValueError('请等待角色场景加载完成')
        req = dict(bag_type=2, bag_pos=command['bag_pos'])
        if command['operation'] == 'smelt':
            mid = wire.FORGE_DO
            req.update(forge_type=command['forge_type'], target_attr=command['target_attr'])
        else:
            mid = wire.FORGE_SAVE
            req['is_save'] = command['operation'] == 'keep'
        packets = self._local_action(mid, req, b'', gm_request=(request_id, command))
        result = self.store.state.gm_history[request_id]['result']
        return dict(message=result['message']), packets

    def _campaign_action(self, command, request_id, apply, *, changes_attributes=False):
        from native_purchase_store import transaction_lock
        from yulingong_state import ensure_campaign

        if not self.c.scene_ready or self.store.state.travel['pending']:
            raise ValueError('请等待角色场景加载完成')
        profile = None
        with transaction_lock(self.store):
            previous = self.store.state.gm_history.get(request_id)
            if previous is not None:
                if previous['command'] != command:
                    raise ValueError('请求编号已用于其他操作')
                self.store.assert_current_save()
                result = copy.deepcopy(previous['result'])
            else:
                if len(self.store.state.gm_history) >= 4096:
                    raise ValueError('GM 操作记录已满，请保留存档并联系维护')
                proposed = copy.deepcopy(self.store.state)
                ensure_campaign(proposed.travel)
                self._observe(proposed)
                result = apply(proposed)
                if changes_attributes and self.prepare_profile is not None:
                    profile, proposed.powers = self.prepare_profile(proposed)
                    self._observe(proposed, profile)
                proposed.gm_history[request_id] = dict(command=copy.deepcopy(command),
                                                      result=copy.deepcopy(result))
                self.store._commit(proposed)
                self.emit('yulingong_campaign_transaction', actor=self.c.role['actor_id'],
                          action=command['action'], request_id=request_id)
        mall = self.c.active[2]
        mall._restore()
        if changes_attributes and self.prepare_profile is not None and profile is None:
            profile, _ = self.prepare_profile(self.store.state)
        updates = self.post_commit(profile) if profile is not None and self.post_commit is not None else []
        return result, [build_system_chat(result['message'], server_time=int(self.wall_clock())),
                        *updates, mall.money(), *mall.snapshot_packets(),
                        forge_snapshot(self.store.state.travel)]

    def gm_season(self, command, request_id):
        from yulingong_season import settle, claim, inherit

        def apply(proposed):
            season = proposed.travel['yulingong']['local']['season']
            if command['season_id'] != season['id']:
                raise ValueError('本地赛季已变化，请刷新面板')
            operation = command['operation']
            now = int(self.wall_clock())
            if operation == 'settle':
                outcome = settle(proposed, now=now)
                message = '本地赛季资格已冻结；结算与继承奖励分别领取一次。'
            elif operation in ('claim', 'inherit'):
                outcome = (claim if operation == 'claim' else inherit)(
                    proposed, now=now, used_guids=self.store.inventory_guids(proposed))
                message = '本地赛季奖励已保存。' if operation == 'claim' else '本地赛季继承奖励已保存。'
            else:
                raise ValueError('本地赛季操作错误')
            return dict(message=message, outcome=outcome)

        return self._campaign_action(command, request_id, apply)

    def gm_final(self, command, request_id):
        from yulingong_final import configure

        def apply(proposed):
            route, node = command['route_id'], command['node_id']
            if (route_level(route) != 11
                    or not set(progress(proposed.travel)['cleared_nodes']).intersection(master_node_ids(10))):
                raise ValueError('请先完成普通十阶大统领，再配置本地终局挑战')
            context = proposed.travel.get('instance')
            if (instance(context) and context['phase'] != 'complete'
                    and context['yulingong']['level'] == route
                    and context['yulingong']['node_id'] == node):
                raise ValueError('当前挑战进行中，请先结束再修改本地终局配置')
            if command['operation'] != 'configure':
                raise ValueError('本地终局操作错误')
            outcome = configure(proposed.travel['yulingong']['local'], route, node,
                                command['affix_ids'], command['boss_value'])
            return dict(message='本地终局配置已保存，下次入场生效。', outcome=outcome)

        return self._campaign_action(command, request_id, apply)

    def gm_growth(self, command, request_id):
        from yulingong_growth import unlock_talent, upgrade_talent

        def apply(proposed):
            if command['operation'] not in ('unlock', 'upgrade'):
                raise ValueError('本地羽林天赋操作错误')
            outcome = (unlock_talent if command['operation'] == 'unlock' else upgrade_talent)(
                proposed, command['talent_id'])
            return dict(message='本地羽林天赋已保存，羽林宫内属性已同步。', outcome=outcome)

        return self._campaign_action(command, request_id, apply, changes_attributes=True)

    def gm_gear(self, command, request_id):
        from yulingong_gear import apply as gear_action
        from yulingong_plans import referenced_guids

        def apply(proposed):
            operation = command['operation']
            request = {key: value for key, value in command.items()
                       if key not in ('action', 'operation')}
            outcome = gear_action(proposed, operation, request,
                occupied_guids=self.store.inventory_guids(proposed),
                protected_guids=referenced_guids(proposed.travel))
            if operation in ('open', 'fuse'):
                from achievement_events import record, record_equipment_production
                from yulingong_season import active_season_id

                templates = ([outcome['template_id']] if operation == 'open' else
                             [item['template_id'] for item in outcome['outputs']])
                if operation == 'fuse':
                    record_equipment_production(proposed, templates)
                season_id = active_season_id(self.wall_clock())
                if season_id is not None:
                    for template_id in templates:
                        record(proposed, 400, (season_id, template_id))
            label = {'open': '开启', 'initialize': '初始化', 'polish': '打磨升级',
                     'quench': '独立淬炼', 'decompose': '分解', 'fuse': '四符合成',
                     'exchange': '兑换'}[operation]
            message = f'本地羽林装备{label}结果已保存。'
            if operation == 'quench':
                message = '本地羽林独立淬炼成功。' if outcome['success'] else '本地羽林独立淬炼未成功，材料已按规则消耗。'
            return dict(message=message, outcome=outcome)

        return self._campaign_action(command, request_id, apply, changes_attributes=True)

    def gm_plans(self, command, request_id):
        import yulingong_plans as plans

        def apply(proposed):
            operation, slot = command['operation'], command['plan_slot']
            if operation == 'save':
                outcome = plans.save(proposed, slot, command['slots'], command['name'])
            elif operation == 'rename':
                outcome = plans.rename(proposed, slot, command['name'])
            elif operation in ('load', 'delete', 'share'):
                outcome = {'load': plans.load, 'delete': plans.delete, 'share': plans.share}[operation](proposed, slot)
            else:
                raise ValueError('本地羽林方案操作错误')
            return dict(message='本地羽林方案操作已保存。', outcome=outcome)

        return self._campaign_action(command, request_id, apply, changes_attributes=True)

    def _enter(self, req, inner):
        c = self.c
        now = int(self.wall_clock())
        preview = copy.deepcopy(self.store.state)
        local = prepare_cycle(preview, req['level'], now=now, can_reset=(
            preview.travel['pending'] is None and not instance(preview.travel.get('instance'))))
        selected = challenge_node(req['level'], req['camp_pos'], req['node_pos'],
            progress(preview.travel)['cleared_nodes'],
            round_nodes=local['cycles'][str(req['level'])]['cleared_nodes'])
        if selected is None:
            raise ValueError('该东陵羽林宫节点尚未解锁或缺少完整场景资源')
        node, scene = selected
        if req['double_drop'] not in (0, 1):
            raise ValueError('羽林宫多倍掉落参数错误')
        if req['double_drop'] and req['training']:
            raise ValueError('训练模式不支持双倍掉落')
        if not c.dungeon:
            raise ValueError('羽林宫战斗尚未启用')
        state = self.store.state
        if not c.scene_ready or state.travel['pending']:
            raise ValueError('请等待地图加载完成')
        old = state.travel.get('instance')
        if old and (not instance(old) or old['phase'] != 'complete'):
            raise ValueError('请先退出当前位面或完成挑战')
        if c.role['level'] < 120:
            raise ValueError('东陵羽林宫需要等级120')
        if state.powers[0][0] <= 0:
            raise ValueError('重伤时不能开始羽林宫挑战')
        cost = 0 if req['training'] else int(node['Tili']) * (1 + req['double_drop'])
        challenge = dict(level=req['level'], camp_pos=req['camp_pos'], node_pos=req['node_pos'],
                         node_id=int(node['Id']), training=req['training'],
                         double_drop=req['double_drop'], wave=0)
        from yulingong_cycles import require_challenge
        _, boss_id, _ = campaign_nodes(req['level'])
        if not req['training']:
            require_challenge(preview, req['level'], int(node['Id']), boss_id=boss_id)
        if route_level(req['level']) == 11:
            from yulingong_final import snapshot
            challenge['final'] = snapshot(local, req['level'], int(node['Id']))
        else:
            from yulingong_affixes import node_info
            affixes = node_info(preview.travel, int(node['Id']))['affixes']
            if affixes:
                challenge['affixes'] = affixes
        if wood_event(scene['plane_id']) is not None:
            challenge['wood'] = dict(phase='capture', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)
        if scene['activity_map_id'] in (43001, 43002, 43003, 43004):
            from yulingong_fire import initial as initial_fire
            challenge['fire'] = initial_fire(scene['activity_map_id'], now)
        token = hashlib.sha256(c.session_nonce.encode() + inner).hexdigest()
        # 请求凭证用于防重；历史回收后新获准的挑战仍须拥有独立身份。
        instance_id = int.from_bytes(uuid.uuid4().bytes[:8], 'big')
        target = dict(map_id=scene['activity_map_id'], **scene['entry'])
        target['direction'] = math.radians(target['direction'])
        context = dict(id=instance_id, plane_id=scene['plane_id'], map_id=scene['activity_map_id'],
            origin=copy.deepcopy(old['origin']) if old else c.travel.current_location(),
            location=target.copy(), created=now, phase='loading', session=c.session_nonce,
            hp={}, dead=[], casts=[], yulingong=challenge)

        def spend_stamina(proposed):
            # 切图事务已装入loading实例；能否重开由进入前的世界状态决定。
            local = prepare_cycle(proposed, req['level'], now=now, can_reset=old is None)
            if challenge_node(req['level'], req['camp_pos'], req['node_pos'],
                    progress(proposed.travel)['cleared_nodes'],
                    round_nodes=local['cycles'][str(req['level'])]['cleared_nodes']) is None:
                raise ValueError('该东陵羽林宫节点本回合尚未解锁')
            if not req['training']:
                require_challenge(proposed, req['level'], int(node['Id']), boss_id=boss_id)
            self._observe(proposed)
            current = refreshed(progress(proposed.travel), now)
            if current['stamina'] < cost:
                raise ValueError('羽林宫体力不足')
            current['stamina'] -= cost
            proposed.travel['yulingong'] = current

        packets = c.travel.change_instance(target, context, token,
            [wire.challenge_reply(req['level'], req['camp_pos'], req['node_pos'], 0, c.role['actor_id'])],
            replace_instance=old is not None, prepare_entry=spend_stamina,yulingong_stamina=cost)
        self.emit('yulingong_entered', actor=c.role['actor_id'], node=int(node['Id']),
                  instance=instance_id, map_id=scene['activity_map_id'])
        return packets

    def handle_request(self, mid, inner):
        if mid not in wire.REQUESTS:
            return None
        req = wire.decode(inner, mid, self.c.role['actor_id'])
        if mid == wire.CHALLENGE and self.c.instances._seen(inner):
            return []
        if mid == wire.QUIT and self.c.instances._seen(inner, exiting=True):
            return []
        try:
            from native_yulingong_team_run import saved_team_entry
            if saved_team_entry(self.store) is not None and mid != wire.QUERY:
                raise ValueError('多人羽林宫由共享宿主管理，请使用本地组队面板操作')
            if mid in wire.IMPRINT_REQUESTS or mid in wire.SMELTER_REQUESTS or mid == wire.RECON:
                return self._local_action(mid, req, inner)
            if mid == wire.QUERY:
                if route_level(req['level']) is None:
                    raise ValueError('羽林宫路线不存在')
                return [self._snapshot(req['level'])]
            if mid == wire.CHALLENGE:
                return self._enter(req, inner)
            if not instance(self.store.state.travel.get('instance')):
                raise ValueError('当前不在东陵羽林宫')
            return self.c.instances._leave(inner, [wire.quit_reply()])
        except ValueError as error:
            self.emit('yulingong_action_rejected', mid=mid, error=str(error))
            if mid in wire.IMPRINT_REQUESTS:
                reply = wire.imprint_rejected(mid, req)
            elif mid in wire.SMELTER_REQUESTS:
                reply = wire.smelter_rejected(mid)
            elif mid == wire.CHALLENGE:
                reply = wire.challenge_reply(req['level'], req['camp_pos'], req['node_pos'], -1,
                                             self.c.role['actor_id'])
            elif mid == wire.QUIT:
                reply = wire.quit_reply(-1)
            elif mid == wire.RECON:
                reply = wire.recon(req['level'], req['camp_pos'], req['node_pos'],
                                   0, (), code=-1)
            else:
                reply = None
            return ([reply] if reply else []) + [build_system_chat(str(error), server_time=int(self.wall_clock()))]
