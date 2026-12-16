"""本地赛季6、原表变体18：冻结一次资格，结算和继承分别领取一次。

只修改调用者的State草稿，不提交。调用者在同一事务中初始化local.season，
由宿主用历史通关和实际profile战力调用observe；settle只读取已观察记录。
observed只代表接线后本地羽林玩法观察到的最高值，不追溯未记录的历史战力。
领取时传Store.inventory_guids(proposed)。
最高档11按其以内最高非零普通奖励档结算；继承六个门槛按本地下限解释。
周重置不修改本模块的快照或领取记录；重试settle返回原快照，不提高资格。
"""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from functools import cache
import json
from pathlib import Path

from native_items import NormalItem
from weekly_calendar_state import LOCAL_TIME


MAX_MONEY = 2**63 - 1
MAX_TIME = 2**32 - 1
CURRENCIES = {1: 'bound_silver', 26: 'native_money_26', 27: 'native_money_27'}
STONE_GIFT = 19804
STONE_SEASON_NOTICE = '东陵羽林宫赛季开启期间方可使用'
STONE_PRACTICE_NOTICE = '练习模式下无法使用溟泉石母。'


@cache
def catalog():
    path = Path(__file__).parent / 'static/yulingong/local_season_rewards_20261128.json'
    value = json.loads(path.read_text(encoding='utf-8'))
    if (value['schema'] != 'yulingong-local-season-rewards-v1'
            or value['season_id'] != 6 or value['source_variant'] != 18):
        raise ValueError('本地赛季目录身份错误')
    return value


@cache
def stone_window():
    season = catalog()['season']
    start, end = (datetime(*map(int, season[field].split(';')), tzinfo=LOCAL_TIME).timestamp()
                  for field in ('StartTime', 'EndTime'))
    return start, end + 1


def active_season_id(now):
    start, end = stone_window()
    return catalog()['season_id'] if start <= now < end else None


def stone_use_issue(template_id, now, travel):
    if template_id != STONE_GIFT:
        return None
    if active_season_id(now) is None:
        return STONE_SEASON_NOTICE
    context = travel['instance']
    if context and (('yulingong' in context and context['yulingong']['training'])
                    or ('hunyuan' in context and context['hunyuan']['drop_index'] == 0)):
        return STONE_PRACTICE_NOTICE
    return None


def _int(value, lower, upper, label):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError('本地赛季' + label + '错误')
    return value


def initial():
    return dict(id=6, source_variant=18, observed=None, settled=None, claims={})


def observe(proposed, highest_level, highest_zhanli):
    """宿主实际核算后调用；两项各自单调取高，不采信网页资格输入。"""
    _int(highest_level, 0, 11, '观察最高档')
    _int(highest_zhanli, 0, MAX_MONEY, '观察最高战力')
    season = proposed.travel['yulingong']['local']['season']
    previous = season['observed']
    if previous is not None:
        highest_level = max(highest_level, previous['highest_level'])
        highest_zhanli = max(highest_zhanli, previous['highest_zhanli'])
    observed = dict(highest_level=highest_level, highest_zhanli=highest_zhanli)
    season['observed'] = observed
    return dict(observed)


def _reward_ids(highest_level, highest_zhanli):
    row = catalog()['season']
    normal = [int(n) for n in row['iSeasonReward'].split(';')]
    reward = next((n for n in reversed(normal[:highest_level]) if n), 0)
    thresholds = [int(n) for n in row['iSeasonZhanli'].split(';')]
    rewards = [int(n) for n in row['iSeasonZhanliReward'].split(';')]
    inheritance = 0
    # 原表最后一个999999没有对应奖励，明确不把它变成第七档。
    for minimum, reward_id in zip(thresholds[:len(rewards)], rewards, strict=True):
        if highest_zhanli >= minimum:
            inheritance = reward_id
    return reward, inheritance


def validate_season(value):
    """供共享存档校验调用；不扫描运行地图或完整物品目录。"""
    if (type(value) is not dict
            or value.keys() != {'id', 'source_variant', 'observed', 'settled', 'claims'}
            or type(value['id']) is not int or value['id'] != 6
            or type(value['source_variant']) is not int or value['source_variant'] != 18
            or type(value['claims']) is not dict
            or not value['claims'].keys() <= {'claim', 'inherit'}):
        raise ValueError('本地赛季存档字段错误')
    observed = value['observed']
    if observed is not None:
        if (type(observed) is not dict
                or observed.keys() != {'highest_level', 'highest_zhanli'}):
            raise ValueError('本地赛季观察记录错误')
        _int(observed['highest_level'], 0, 11, '观察最高档')
        _int(observed['highest_zhanli'], 0, MAX_MONEY, '观察最高战力')
    frozen = value['settled']
    if frozen is None:
        if value['claims']:
            raise ValueError('本地赛季未结算不能已有领取记录')
        return
    if (type(frozen) is not dict or frozen.keys() != {
            'at', 'highest_level', 'highest_zhanli', 'reward_id', 'inherit_reward_id'}):
        raise ValueError('本地赛季结算快照错误')
    _int(frozen['at'], 0, MAX_TIME, '结算时间')
    _int(frozen['highest_level'], 0, 11, '最高档')
    _int(frozen['highest_zhanli'], 0, MAX_MONEY, '最高战力')
    expected = _reward_ids(frozen['highest_level'], frozen['highest_zhanli'])
    for name, reward in zip(('reward_id', 'inherit_reward_id'), expected, strict=True):
        _int(frozen[name], 0, 2**31 - 1, '奖励编号')
        if frozen[name] != reward:
            raise ValueError('本地赛季奖励与冻结资格不符')
    for kind, receipt in value['claims'].items():
        reward = frozen['reward_id' if kind == 'claim' else 'inherit_reward_id']
        if (type(receipt) is not dict or receipt.keys() != {'at', 'reward_id'}
                or type(receipt['reward_id']) is not int
                or receipt['reward_id'] != reward or reward == 0):
            raise ValueError('本地赛季领取凭证错误')
        _int(receipt['at'], frozen['at'], MAX_TIME, '领取时间')


def settle(proposed, *, now):
    """仅从宿主已观察记录冻结一次；重试返回原资格。"""
    _int(now, 0, MAX_TIME, '结算时间')
    season = proposed.travel['yulingong']['local']['season']
    if season['settled'] is not None:
        return deepcopy(season['settled'])
    observed = season['observed']
    if observed is None:
        raise ValueError('请先由宿主观察实际羽林宫通关和战力，再结算本地赛季')
    highest_level = observed['highest_level']
    highest_zhanli = observed['highest_zhanli']
    reward, inheritance = _reward_ids(highest_level, highest_zhanli)
    frozen = dict(at=now, highest_level=highest_level, highest_zhanli=highest_zhanli,
                  reward_id=reward, inherit_reward_id=inheritance)
    season['settled'] = frozen
    return deepcopy(frozen)


def panel_snapshot(state):
    """只读、可JSON序列化；enabled表示资格，发放仍由事务校验空间/余额/GUID。"""
    local = state.travel.get('yulingong', {}).get('local', {})
    season = local['season'] if 'season' in local else initial()
    observed = season['observed']
    frozen = season['settled']
    qualification = frozen if frozen is not None else observed
    if frozen is not None:
        reward_ids = frozen['reward_id'], frozen['inherit_reward_id']
    elif observed is not None:
        reward_ids = _reward_ids(observed['highest_level'], observed['highest_zhanli'])
    else:
        reward_ids = None, None
    result = dict(
        season_id=season['id'], source_variant=season['source_variant'], local_rules=True,
        observation_scope='local_yulingong_since_tracking', observed=deepcopy(observed),
        qualification_source=('settled' if frozen is not None else
                              'observed' if observed is not None else 'unavailable'),
        highest_level=qualification['highest_level'] if qualification is not None else None,
        highest_zhanli=qualification['highest_zhanli'] if qualification is not None else None,
        settled=frozen is not None, settled_at=frozen['at'] if frozen is not None else None,
        settle_enabled=frozen is None and observed is not None,
        settle_reason=('本季资格已冻结' if frozen is not None else
                       '等待宿主自动记录实际通关和战力' if observed is None else ''),
        enabled_scope='eligibility')
    for kind, reward_id in zip(('claim', 'inherit'), reward_ids, strict=True):
        receipt = season['claims'].get(kind)
        eligible = reward_id is not None and reward_id != 0
        items, currencies = [], []
        if eligible:
            data = catalog()
            reward = data['rewards'][str(reward_id)]
            items = [dict(template_id=tid, name=data['items'][str(tid)]['name'],
                          count=count, bound=bool(bound))
                     for tid, count, bound in zip(
                         reward['m_nItemIdArray'], reward['m_nItemNumArray'],
                         reward['m_nItemBindArray'], strict=True)]
            currencies = [dict(money_type=money_type, wallet=CURRENCIES[money_type], amount=amount)
                          for money_type, amount in zip(
                              reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray'], strict=True)]
        result[kind + '_enabled'] = frozen is not None and eligible and receipt is None
        reason = ('本季该类奖励已领取' if receipt is not None else
                  '等待宿主自动记录实际通关和战力' if qualification is None else
                  '未达到该类奖励门槛' if not eligible else
                  '请先主动结算，冻结奖励资格' if frozen is None else '')
        result[kind] = dict(eligible=eligible, claimed=receipt is not None,
                            claimed_at=receipt['at'] if receipt is not None else None,
                            reward_id=reward_id, items=items, currencies=currencies, reason=reason)
    return result


def _items(proposed, reward, used_guids):
    """整批先在独立列表规划，背包不足/GUID耗尽不会留下半批奖励。"""
    items = list(proposed.items)
    occupied = {item.position for item in items if item.container == 2}
    guids = set(used_guids) | {item.guid for item in items}
    next_guid = proposed.next_guid
    grants = []
    for tid, count, bound in zip(reward['m_nItemIdArray'], reward['m_nItemNumArray'],
                                 reward['m_nItemBindArray'], strict=True):
        policy = catalog()['items'][str(tid)]
        if policy['kind'] != 'normal' or policy['ext_param_type'] != 0:
            raise ValueError('本地赛季奖励不属于已核实普通物品')
        remaining = count
        plain = NormalItem(tid, 1, 1, 0, flags=bound)
        for index, item in enumerate(items):
            if (type(item) is NormalItem
                    and replace(item, guid=1, count=1, position=0) == plain):
                add = min(remaining, policy['stack_limit'] - item.count)
                if add:
                    items[index] = replace(item, count=item.count + add)
                    remaining -= add
                if not remaining:
                    break
        while remaining:
            position = next((i for i in range(proposed.bag_slots) if i not in occupied), None)
            if position is None:
                raise ValueError('背包空间不足，赛季奖励尚未领取')
            while next_guid in guids:
                next_guid += 1
            _int(next_guid, 1, 2**64 - 2, '物品GUID')
            count_here = min(remaining, policy['stack_limit'])
            items.append(NormalItem(tid, next_guid, count_here, position, flags=bound))
            guids.add(next_guid)
            next_guid += 1
            occupied.add(position)
            remaining -= count_here
        grants.append(dict(template_id=tid, count=count, bound=bool(bound)))
    return items, next_guid, grants


def _claim(proposed, kind, now, used_guids):
    _int(now, 0, MAX_TIME, '领取时间')
    season = proposed.travel['yulingong']['local']['season']
    frozen = season['settled']
    if frozen is None:
        raise ValueError('请先主动结算本地赛季，冻结领取资格')
    if kind in season['claims']:
        raise ValueError('本地赛季该类奖励已领取')
    if now < frozen['at']:
        raise ValueError('本地赛季领取时间早于结算')
    reward_id = frozen['reward_id' if kind == 'claim' else 'inherit_reward_id']
    if reward_id == 0:
        raise ValueError('冻结资格未达到本地赛季该类奖励门槛')
    reward = catalog()['rewards'][str(reward_id)]
    wallets = dict(proposed.wallets)
    credits = {}
    for kind_id, amount in zip(reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray'], strict=True):
        currency = CURRENCIES[kind_id]
        wallets[currency] = _int(wallets.get(currency, 0) + amount, 0, MAX_MONEY, '奖励余额')
        credits[currency] = credits.get(currency, 0) + amount
    items, next_guid, grants = _items(proposed, reward, used_guids)
    proposed.wallets = wallets
    proposed.items = items
    proposed.next_guid = next_guid
    season['claims'][kind] = dict(at=now, reward_id=reward_id)
    return dict(reward_id=reward_id, items=grants, credits=credits,
                message='本地离线规则：赛季奖励已实际发放，本季该类仅可领取一次。')


def claim(proposed, *, now, used_guids):
    return _claim(proposed, 'claim', now, used_guids)


def inherit(proposed, *, now, used_guids):
    return _claim(proposed, 'inherit', now, used_guids)
