"""ShenSi level entry and return requests."""
import copy
import hashlib
import json
import math
import struct
from functools import cache
from pathlib import Path

from native_system_chat import build_system_chat
from shensi_state import SEASON, progress
from static.dungeons.entry_protocol import _request

# The DX12 message registry assigns 1A9F to the panel's honor query and 1AA2 to the affix request.
ENTER_LEVEL = 0x1A99
ENTER_LEVEL_RSP = 0x1A9A
LEAVE_LEVEL = 0x1AA7
LEAVE_LEVEL_RSP = 0x1AA8


@cache
def resources():
    return json.loads((Path(__file__).parent / 'static/shensi/runtime.json').read_text('utf8'))


@cache
def first_pass_rewards():
    path = Path(__file__).parent / 'static/mall/medal_resources/common_reward_ptt_decoded_20261112.json'
    rows = json.loads(path.read_text('utf8'))
    ids = {int(level['nFirstPassReward']) for level in resources()['levels'] if level.get('nFirstPassReward')}
    result = {row['m_nId']: row for row in rows if row['m_nId'] in ids}
    if result.keys() != ids:
        raise ValueError('神思之战首通奖励资源不完整')
    return result


def level_row(season, level):
    levels = resources()['levels']
    if type(season) is not int or season != SEASON or type(level) is not int or not 1 <= level <= len(levels):
        raise ValueError('神思之战关卡不存在')
    return levels[level - 1]


def battle_rows(season, level_no):
    data = resources()
    rows = []
    for placement in data['level_spawns'][str(level_no)]:
        definition = data['definitions'][str(placement['template_id'])]
        attrs = definition['attributes']
        rows.append(dict(boss_id=placement['boss_id'], template_id=placement['template_id'],
                         name=placement['name'], level=int(attrs['nLevel']),
                         max_hp=int(attrs['nMAX_HP']), position=placement['position'],
                         skills=definition['skills'], original_definition=definition,
                         basic_attack_skill=62105))
    return rows


def response(mid, error):
    body = struct.pack('>i', error)
    return struct.pack('>III', 12 + len(body), mid, mid) + body


def enter(c, inner, emit):
    store = c.active[2].store
    level_no, _multi_rates_idx, training_mode = struct.unpack(
        '>iiB', _request(inner, ENTER_LEVEL, c.role['actor_id'], 9))
    if training_mode:
        raise ValueError('离线神思之战当前仅支持普通挑战')
    level = level_row(SEASON, level_no)
    if level_no > progress(store.state.travel)['cleared'] + 1:
        raise ValueError('请先完成上一关')
    if not c.scene_ready or store.state.travel['pending']:
        raise ValueError('请等待地图加载完成')
    old = store.state.travel.get('instance')
    if old and ('shensi' not in old or old['phase'] != 'complete'):
        raise ValueError('请先退出当前位面或完成挑战')
    target = dict(map_id=int(level['nMapId']), x=int(level['nEnterX']), y=int(level['nEnterY']),
                  z=0, layer=int(level['nEnterLayer']), direction=math.radians(float(level['fEnterDir'])))
    token = hashlib.sha256(c.session_nonce.encode() + inner).hexdigest()
    instance_id = int.from_bytes(hashlib.sha256(b'local-shensi-level' + token.encode()).digest()[:8], 'big') or 1
    context = dict(id=instance_id, plane_id=target['map_id'], map_id=target['map_id'],
                   origin=copy.deepcopy(old['origin']) if old else c.travel.current_location(),
                   location=target, created=int(store.wall_clock()), phase='loading',
                   session=c.session_nonce, hp={}, dead=[], casts=[],
                   shensi=dict(season=SEASON, level=level_no, script_id=int(level['nScriptId'])))
    packets = c.travel.change_instance(target, context, token, [response(ENTER_LEVEL_RSP, 0)],
                                       replace_instance=old is not None)
    emit('shensi_level_entered', actor=c.role['actor_id'], season=SEASON, level=level_no,
         instance=instance_id, map_id=target['map_id'])
    return packets


def random_reward_items(level, rng):
    raw_ids = level.get('mRandomRewardItemIds')
    raw_counts = level.get('mRandomRewardItemNums')
    if raw_ids is None and raw_counts is None:
        return []
    if type(raw_ids) is not str or type(raw_counts) is not str:
        raise ValueError('神思之战随机奖励候选结构错误')
    templates = [int(value) for value in raw_ids.split(';')]
    counts = [int(value) for value in raw_counts.split(';')]
    if (not templates or len(templates) != len(counts)
            or any(not 1 <= template <= 2**32 - 1 for template in templates)
            or any(not 1 <= count <= 65535 for count in counts)):
        raise ValueError('神思之战随机奖励候选配置错误')
    # Follow the existing offline script-candidate drop contract: one uniform bound item.
    index = rng.randrange(len(templates))
    return [dict(template=templates[index], count=counts[index], bound=True)]


def prepare_victory(runtime, proposed, rng):
    context = proposed.travel['instance']
    from native_dungeon_runtime import actor_id
    defeated = {int(actor) for actor in context['dead']}
    expected = {actor_id(context['id'], row['boss_id'])
                for row in runtime.rows}
    if defeated != expected:
        if len(defeated) < len(expected):
            return
        raise ValueError('神思之战击败名单与本关敌人不符')
    if len(context['dead']) != len(expected):
        raise ValueError('神思之战存在重复击败记录')
    if context['phase'] == 'complete':
        raise ValueError('神思之战关卡重复结算')
    from shensi_state import ensure
    state = ensure(proposed.travel)
    level_no = context['shensi']['level']
    if level_no > state['cleared'] + 1:
        raise ValueError('神思之战通关进度不连续')
    level = level_row(context['shensi']['season'], level_no)
    if level['nRewardMoneyType'] != 'MONEY_EXPEDITION':
        raise ValueError('神思之战货币类型未支持')
    currency = 'expedition_money'
    amount = int(level['nRewardMoneyNum'])
    if amount < 0 or proposed.wallets.get(currency, 0) + amount > 2**63 - 1:
        raise ValueError('神思之战奖励货币超出存档范围')
    proposed.wallets[currency] = proposed.wallets.get(currency, 0) + amount
    import actor_experience_state
    from gm_online_level import xp_thresholds
    role = runtime.c.role
    experience = actor_experience_state.view(proposed, role)
    thresholds = xp_thresholds()
    capacity = sum(thresholds[(role['career'], level)] for level in range(role['level'], 201)) - experience['current'] - 1
    experience_amount = min(int(level['nExpReward']), max(0, capacity))
    actor_experience_state.credit(proposed, role, experience_amount)
    if proposed.actor_experience['level'] > role['level']:
        token = experience_token(role['actor_id'], context)
        history = state['experience_history']
        if token in history:
            raise ValueError('神思之战阅历奖励重复入账')
        if len(history) >= 4096:
            raise ValueError('神思之战阅历升级回执已满')
        history[token] = experience_amount
    items = random_reward_items(level, rng)
    first_clear = level_no > state['cleared']
    first_reward = None
    if first_clear and level.get('nFirstPassReward'):
        first_reward = first_pass_rewards()[int(level['nFirstPassReward'])]
        if (first_reward['m_nMoneyTypeArray'] != [34]
                or len(first_reward['m_nMoneyTypeArray']) != len(first_reward['m_nMoneyNumArray'])
                or len(first_reward['m_nItemIdArray']) != len(first_reward['m_nItemNumArray'])
                or len(first_reward['m_nItemIdArray']) != len(first_reward['m_nItemBindArray'])):
            raise ValueError('神思之战首通奖励结构错误')
        extra_money = sum(first_reward['m_nMoneyNumArray'])
        if extra_money < 0 or proposed.wallets[currency] + extra_money > 2**63 - 1:
            raise ValueError('神思之战首通货币超出存档范围')
        proposed.wallets[currency] += extra_money
        for template, count, bound in zip(first_reward['m_nItemIdArray'], first_reward['m_nItemNumArray'],
                                          first_reward['m_nItemBindArray']):
            if not 1 <= template <= 2**32 - 1 or not 1 <= count <= 65535 or bound not in (0, 1):
                raise ValueError('神思之战首通物品配置错误')
            items.append(dict(template=template, count=count, bound=bool(bound)))
    if items:
        import dungeon_journal
        dungeon_journal.death(proposed, context['id'], context['map_id'], runtime.rows[-1]['boss_id'], items,
                              final=True, now=int(runtime.store.wall_clock()))
    state['cleared'] = max(state['cleared'], level_no)
    context['phase'] = 'complete'


def experience_token(actor, context):
    identity = f"{actor}:{context['shensi']['season']}:{context['shensi']['level']}:{context['id']}"
    return (hashlib.sha256(identity.encode()).hexdigest()[:32] + '.'
            + hashlib.sha256(('shensi-experience:' + identity).encode()).hexdigest())


def commit_victory(runtime, proposed):
    from actor_experience_rewards import commit_reward, ExperienceDeliveryError
    from native_system_chat import build_system_chat
    context = proposed.travel['instance']
    role = runtime.c.role
    old_level = role['level']
    leveled_up = proposed.actor_experience['level'] > old_level
    token = experience_token(role['actor_id'], context)
    try:
        packets = commit_reward(runtime.mall, role, proposed, 'shensi', token, runtime.c.experience)
    except ExperienceDeliveryError as error:
        packets = [build_system_chat(str(error), server_time=int(runtime.store.wall_clock()))]
        if not leveled_up:
            import actor_experience_state
            packets.append(actor_experience_state.packet(runtime.store.state, role))
    else:
        if not leveled_up:
            import actor_experience_state
            packets.append(actor_experience_state.packet(runtime.store.state, role))
    packets.append(runtime.mall.money())
    return packets


def handle_request(c, mid, inner, emit):
    if mid not in (ENTER_LEVEL, LEAVE_LEVEL):
        return None
    if mid == ENTER_LEVEL and c.instances._seen(inner):
        return []
    if mid == LEAVE_LEVEL and c.instances._seen(inner, exiting=True):
        return []
    store = c.active[2].store
    try:
        if mid == ENTER_LEVEL:
            return enter(c, inner, emit)
        _request(inner, LEAVE_LEVEL, c.role['actor_id'], 1)
        context = store.state.travel.get('instance')
        if not context or 'shensi' not in context:
            raise ValueError('当前不在神思之战')
        packets = c.instances._leave(inner, [response(LEAVE_LEVEL_RSP, 0)])
        emit('shensi_level_left', actor=c.role['actor_id'], season=context['shensi']['season'],
             level=context['shensi']['level'], instance=context['id'])
        return packets
    except ValueError as error:
        emit('shensi_action_rejected', mid=mid, error=str(error))
        return [response(ENTER_LEVEL_RSP if mid == ENTER_LEVEL else LEAVE_LEVEL_RSP, -1),
                build_system_chat(str(error), server_time=int(store.wall_clock()))]
