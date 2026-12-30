"""魂渊本地规则：原表999层、真实十波战斗、单次层奖励；仅改State草稿。

宿主迁移可选local.hunyuan=initial()，并调用validate_hunyuan做存档边界校验。
字段为highest_layer、claimed_layers、pending_rewards、current_run。前两者是
历史正式进度和已领取层号；pending_rewards以规范层号字符串为键，保存
{drop_index, started_at, won_at}，覆盖已过但未领的1..100层，不随周重置清除。
current_run为None或{instance_id, layer, drop_index, started_at, waves, wave}；
waves是宿主实际生成的十波非空actor ID数组，wave是0..9的当前波次。

接线：43CF准入事务调用challenge；宿主安装map/plane=20501的真实实例，
用现有战斗模板生成前九波怪物/精英、第十波首领。基础战斗行准备好以后调用
apply_npc_row一次，按层线性缩放HP/攻击；不借用原服未恢复的专属机制。
实际击杀后advance_wave核验当前波dead；第十波用record_victory核验全部
actor死亡。宿主随返回值刷怪/结束实例，失败或43D1退出调用finish_failure。
43D3调用claim_layer，used_guids传Store.inventory_guids(proposed)，宿主同锁
提交一次后发送物品/钱包增量。无store、commit、系统时钟或网页胜利入口。

drop_index=0免费训练不推进；1/2/3本地解释为1/3/5倍，后两档满28/56天。
按固定赛季6变体18起点计算整秒，入场冻结倍率。体力与层/十波奖励同倍；
1..12层首通各一份、不乘倍。所有奖励每层合并一次领取，不因重打反复发。
101..999无原表奖励和体力字段：index1免费正常爬层，index0免费训练。
完整原行、奖励、物品来源与本地解释见static/yulingong/hunyuan_catalog.json。
"""
from copy import deepcopy
from dataclasses import replace
from functools import cache
import json
from pathlib import Path

from native_items import NormalItem
from yulingong_state import refreshed


MAX_LAYER = 999
REWARDED_LAYERS = 100
WAVES = 10
MAX_TIME = 2**32 - 1
MAX_MONEY = 2**63 - 1
MAX_GUID = 2**64 - 1
CURRENCIES = {0: 'silver', 26: 'native_money_26', 27: 'native_money_27'}
_ATTACKS = ('nWAIGONG_ATK_MIN', 'nWAIGONG_ATK_MAX',
            'nNEIGONG_ATK_MIN', 'nNEIGONG_ATK_MAX')


@cache
def catalog():
    path = Path(__file__).parent / 'static/yulingong/hunyuan_catalog.json'
    value = json.loads(path.read_text(encoding='utf-8'))
    if (value['schema'] != 'yulingong-local-hunyuan-v1' or value['version'] != 1
            or value['season']['id'] != 6 or value['season']['source_variant'] != 18
            or set(value['layers']) != {str(n) for n in range(1, MAX_LAYER + 1)}):
        raise ValueError('本地魂渊目录身份错误')
    return value


def _int(value, lo, hi, label):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError('本地魂渊' + label + '错误')
    return value


def initial():
    return dict(highest_layer=0, claimed_layers=[], pending_rewards={}, current_run=None)


def layer_info(layer):
    _int(layer, 1, MAX_LAYER, '层号')
    row = catalog()['layers'][str(layer)]
    return dict(layer=layer, infinite=row['bIsInfinity'] == 'TRUE',
        map_id=int(row['iMapId']), plane_id=int(row['iPlaneId']),
        transfer_id=int(row['iTransferId']),
        recommended_zhanli=int(row['basicZhanLi']) if 'basicZhanLi' in row else None,
        affix_ids=[int(n) for n in row.get('affixId', '').split(';') if n],
        max_level_addition=int(row.get('iMaxLevelAddition', '0')),
        configured_rewards='iTiliRewardId' in row, local_rules=True)


def drop_options(layer, *, now):
    _int(layer, 1, MAX_LAYER, '层号')
    _int(now, 0, MAX_TIME, '时间')
    data = catalog()
    row = data['layers'][str(layer)]
    starts = data['season']['starts_at']
    if 'multiDropTime' in row:
        days = list(map(int, row['multiDropTime'].split(';')))
        factors = [int(n) // 100 for n in row['multiDrop'].split(';')]
        rewards = [int(n) // 100 for n in row['multiDropReward'].split(';')]
    else:
        days, factors, rewards = [0, 0], [0, 1], [0, 1]
    return [dict(drop_index=index, days=day, available_at=starts + day * 86400,
                 enabled=now >= starts + day * 86400, training=index == 0,
                 factor=factor, reward_factor=reward,
                 stamina_cost=int(row.get('iTili', '0')) * factor)
            for index, (day, factor, reward) in enumerate(zip(days, factors, rewards, strict=True))]


def _mode(layer, drop_index, now):
    _int(drop_index, 0, 3, '掉落档位')
    modes = drop_options(layer, now=now)
    if drop_index >= len(modes):
        raise ValueError('本层原表没有多倍掉落配置')
    mode = modes[drop_index]
    if not mode['enabled']:
        raise ValueError('本地魂渊赛季天数未达到该倍率门槛')
    return mode


def _waves(waves):
    if type(waves) is not list or len(waves) != WAVES:
        raise ValueError('魂渊需要十波实际敌人计划')
    seen = set()
    for wave in waves:
        if type(wave) is not list or not wave:
            raise ValueError('魂渊每波必须有实际敌人')
        for actor in wave:
            _int(actor, 1, MAX_GUID, '敌人actor ID')
            if actor in seen:
                raise ValueError('魂渊敌人actor ID不能跨波重复')
            seen.add(actor)
    return deepcopy(waves)


def validate_hunyuan(value):
    """小型存档边界；不迁移、不扫描地图、物品或完整角色资源。"""
    if type(value) is not dict or value.keys() != {
            'highest_layer', 'claimed_layers', 'pending_rewards', 'current_run'}:
        raise ValueError('本地魂渊存档字段错误')
    highest = _int(value['highest_layer'], 0, MAX_LAYER, '最高层')
    claimed = value['claimed_layers']
    if type(claimed) is not list:
        raise ValueError('本地魂渊已领层列表错误')
    for layer in claimed:
        _int(layer, 1, min(highest, REWARDED_LAYERS), '已领层号')
    if claimed != sorted(set(claimed)):
        raise ValueError('本地魂渊已领层列表须排序且不重复')
    pending = value['pending_rewards']
    if type(pending) is not dict:
        raise ValueError('本地魂渊待领奖励错误')
    expected = {str(n) for n in range(1, min(highest, REWARDED_LAYERS) + 1)
                if n not in claimed}
    if set(pending) != expected:
        raise ValueError('本地魂渊已通过的奖励层必须恰有待领或已领记录')
    for key, reward in pending.items():
        if type(reward) is not dict or reward.keys() != {'drop_index', 'started_at', 'won_at'}:
            raise ValueError('本地魂渊奖励快照字段错误')
        _int(reward['drop_index'], 1, 3, '奖励档位')
        _mode(int(key), reward['drop_index'], reward['started_at'])
        _int(reward['won_at'], reward['started_at'], MAX_TIME, '胜利时间')
    run = value['current_run']
    if run is None:
        return
    if type(run) is not dict or run.keys() != {
            'instance_id', 'layer', 'drop_index', 'started_at', 'waves', 'wave'}:
        raise ValueError('本地魂渊当前挑战字段错误')
    _int(run['instance_id'], 1, MAX_GUID, '实例ID')
    _int(run['layer'], 1, min(MAX_LAYER, highest + 1), '挑战层号')
    _mode(run['layer'], run['drop_index'], run['started_at'])
    _int(run['wave'], 0, WAVES - 1, '当前波次')
    _waves(run['waves'])


def challenge(proposed, layer, drop_index, *, now, instance_id, waves):
    """入场草稿冻结真正生成的十波actor ID；宿主同时安装同ID的loading实例。"""
    mode = _mode(layer, drop_index, now)
    _int(instance_id, 1, MAX_GUID, '实例ID')
    plan = _waves(waves)
    progress = proposed.travel['yulingong']
    hunyuan = progress['local']['hunyuan']
    if hunyuan['current_run'] is not None:
        raise ValueError('请先结束或退出当前魂渊挑战')
    if layer > hunyuan['highest_layer'] + 1:
        raise ValueError('请逐层通过魂渊，不能跳层')
    current = refreshed(progress, now)
    if current['stamina'] < mode['stamina_cost']:
        raise ValueError('羽林宫体力不足')
    run = dict(instance_id=instance_id, layer=layer, drop_index=drop_index,
               started_at=now, waves=plan, wave=0)
    current['stamina'] -= mode['stamina_cost']
    hunyuan['current_run'] = run
    proposed.travel['yulingong'] = current
    return deepcopy(run)


def _combat(proposed):
    hunyuan = proposed.travel['yulingong']['local']['hunyuan']
    run = hunyuan['current_run']
    if run is None:
        raise ValueError('没有进行中的魂渊挑战')
    context = proposed.travel['instance']
    if (context is None or context['id'] != run['instance_id']
            or context['map_id'] != 20501 or context['plane_id'] != 20501
            or context['phase'] != 'active'):
        raise ValueError('魂渊战斗证据不属于当前活动实例')
    return hunyuan, run, set(context['dead'])


def advance_wave(proposed):
    """仅在实际死亡记录覆盖当前整波后推进；返回0基下一波，不生成击杀。"""
    _, run, dead = _combat(proposed)
    if run['wave'] == WAVES - 1:
        raise ValueError('魂渊末波须通过record_victory完整核验')
    if not set(run['waves'][run['wave']]) <= dead:
        raise ValueError('魂渊当前波次尚未全灭')
    run['wave'] += 1
    return run['wave']


def record_victory(proposed, *, now):
    """同实例十波真实击杀后才推进层数；首胜冻结一次，重打不改倍率。"""
    hunyuan, run, dead = _combat(proposed)
    _int(now, run['started_at'], MAX_TIME, '胜利时间')
    if run['wave'] != WAVES - 1 or not {
            actor for wave in run['waves'] for actor in wave} <= dead:
        raise ValueError('魂渊十波战斗尚未完成')
    layer = run['layer']
    training = run['drop_index'] == 0
    advanced = not training and layer > hunyuan['highest_layer']
    if advanced:
        hunyuan['highest_layer'] = layer
        if layer <= REWARDED_LAYERS:
            hunyuan['pending_rewards'][str(layer)] = dict(
                drop_index=run['drop_index'], started_at=run['started_at'], won_at=now)
    hunyuan['current_run'] = None
    return dict(won=True, layer=layer, training=training, advanced=advanced,
                reward_pending=str(layer) in hunyuan['pending_rewards'])


def finish_failure(proposed, *, instance_id):
    """失败/超时/退出统一清当前挑战，不退入场体力；重复结束不改历史。"""
    _int(instance_id, 1, MAX_GUID, '实例ID')
    hunyuan = proposed.travel['yulingong']['local']['hunyuan']
    run = hunyuan['current_run']
    if run is None:
        return dict(changed=False)
    if run['instance_id'] != instance_id:
        raise ValueError('不能结束其他实例的魂渊挑战')
    hunyuan['current_run'] = None
    return dict(changed=True)


def reward_quote(layer, drop_index):
    """展示用真实奖励聚合；是否有资格由已冻结的胜利凭证决定。"""
    _int(layer, 1, MAX_LAYER, '层号')
    mode = _mode(layer, drop_index, MAX_TIME)
    data = catalog()
    row = data['layers'][str(layer)]
    components = []
    if drop_index and 'iTiliRewardId' in row:
        factor = mode['reward_factor']
        components = [dict(kind='layer', reward_id=int(row['iTiliRewardId']), count=factor),
                      dict(kind='waves', reward_id=int(row['iWaveRewardId']), count=WAVES * factor)]
        if 'specialRewardId' in row:
            components.append(dict(kind='first_clear',
                reward_id=int(row['specialRewardId'].split(';')[0]), count=1))
    items, wallets = {}, {}
    for component in components:
        reward = data['rewards'][str(component['reward_id'])]
        multiplier = component['count']
        for tid, count, bound in zip(reward['m_nItemIdArray'], reward['m_nItemNumArray'],
                                     reward['m_nItemBindArray'], strict=True):
            key = tid, bound
            items[key] = items.get(key, 0) + count * multiplier
        for money_type, amount in zip(reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray'], strict=True):
            wallet = CURRENCIES[money_type]
            wallets[wallet] = wallets.get(wallet, 0) + amount * multiplier
    return dict(layer=layer, drop_index=drop_index, local_rules=True,
        components=components, wallets=wallets,
        items=[dict(template_id=tid, name=data['items'][str(tid)]['name'],
                    count=count, flags=bound) for (tid, bound), count in sorted(items.items())])


def claim_layer(proposed, layer, *, now, used_guids):
    """整批先在独立列表规划；空间/余额/GUID错误时不留半批或成功标记。"""
    _int(layer, 1, MAX_LAYER, '层号')
    hunyuan = proposed.travel['yulingong']['local']['hunyuan']
    pending = hunyuan['pending_rewards'].get(str(layer))
    if pending is None:
        raise ValueError('本层没有待领魂渊奖励，或已经领取')
    _int(now, pending['won_at'], MAX_TIME, '领奖时间')
    quote = reward_quote(layer, pending['drop_index'])
    wallets = dict(proposed.wallets)
    for currency, amount in quote['wallets'].items():
        wallets[currency] = _int(wallets.get(currency, 0) + amount, 0, MAX_MONEY, '奖励钱包余额')
    items = list(proposed.items)
    occupied = {item.position for item in items if item.container == 2}
    guids = set(used_guids) | {item.guid for item in items}
    next_guid = proposed.next_guid
    for grant in quote['items']:
        tid, bound = grant['template_id'], grant['flags']
        limit = catalog()['items'][str(tid)]['stack_limit']
        remaining = grant['count']
        plain = NormalItem(tid, 1, 1, 0, flags=bound)
        # 两个已核实奖励模板均非专用包类(ext23/28)，使用普通格，不扫描大目录。
        for index, item in enumerate(items):
            if type(item) is NormalItem and replace(item, guid=1, count=1, position=0) == plain:
                add = min(remaining, limit - item.count)
                if add:
                    items[index] = replace(item, count=item.count + add)
                    remaining -= add
                if not remaining:
                    break
        while remaining:
            position = next((n for n in range(proposed.bag_slots) if n not in occupied), None)
            if position is None:
                raise ValueError('背包空间不足，魂渊奖励尚未领取')
            while next_guid in guids:
                next_guid += 1
            _int(next_guid, 1, MAX_GUID - 1, '新物品GUID')
            amount = min(remaining, limit)
            items.append(NormalItem(tid, next_guid, amount, position, flags=bound))
            next_guid += 1
            guids.add(items[-1].guid)
            occupied.add(position)
            remaining -= amount
    proposed.items = items
    proposed.next_guid = next_guid
    proposed.wallets = wallets
    del hunyuan['pending_rewards'][str(layer)]
    hunyuan['claimed_layers'] = sorted([*hunyuan['claimed_layers'], layer])
    return dict(quote, claimed=True, claimed_at=now)


def apply_npc_row(row, run):
    """宿主先准备可战斗基础行，再按本地每层+10%缩放一次；绝不改原行。"""
    layer = _int(run['layer'], 1, MAX_LAYER, '缩放层号')
    source = row['original_definition']['attributes']
    attacks = [float(source.get(name, 0)) for name in _ATTACKS]
    if row['max_hp'] <= 1 or not any(n > 0 for n in attacks) or any(n < 0 for n in attacks):
        raise ValueError('魂渊必须复用已准备好气血和攻击的真实战斗模板')
    result = deepcopy(row)
    attrs = result['original_definition']['attributes']
    percent = 100 + 10 * (layer - 1)
    result['max_hp'] = min(2**31 - 1, row['max_hp'] * percent // 100)
    attrs['nMAX_HP'] = str(result['max_hp'])
    for name, attack in zip(_ATTACKS, attacks, strict=True):
        attrs[name] = str(min(2**31 - 1, int(attack * percent // 100)))
    return result


def panel_snapshot(state, *, now):
    """只读JSON视图；不初始化角色，不替宿主生成胜利或commit。"""
    _int(now, 0, MAX_TIME, '面板时间')
    local = state.travel.get('yulingong', {}).get('local', {})
    hunyuan = local['hunyuan'] if 'hunyuan' in local else initial()
    highest = hunyuan['highest_layer']
    next_layer = highest + 1 if highest < MAX_LAYER else None
    selected = next_layer or MAX_LAYER
    return dict(policy='local-yulingong-hunyuan-v1', local_rules=True,
        season_id=6, source_variant=18, season_starts_at=catalog()['season']['starts_at'],
        highest_layer=highest, max_layer=MAX_LAYER, next_layer=next_layer,
        infinite_unlocked=highest >= 12, claimed_layers=list(hunyuan['claimed_layers']),
        pending_layers=sorted(map(int, hunyuan['pending_rewards'])),
        current_run=deepcopy(hunyuan['current_run']), next_layer_info=layer_info(selected),
        drop_options=drop_options(selected, now=now),
        challenge_enabled=hunyuan['current_run'] is None and now >= catalog()['season']['starts_at'],
        battle_rule='本地复用现有真实战斗模板，每层气血/攻击+10%，九波清场加一波首领')
