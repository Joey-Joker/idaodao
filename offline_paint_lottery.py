"""本地递增概率的青丝绘彩；原奖池、累计门槛及绘板归属。"""
import datetime
from functools import cache
import json
from pathlib import Path

from fitting_lottery_protocol import build_draw
from mall_period_policy import LOCAL_TIME
from native_hair_palette import unlock
from native_purchase_store import PurchaseError
from offline_lottery_probability import choose


SOURCE = Path(__file__).resolve().parent / 'static/mall/paint_lottery_original_activity14_20261120.json'
ACTIVITY = 14
ROOTS = (534, 645, 646, 647, 648, 649)
UNLOCK_COUNTS = {645: 100, 646: 50, 647: 10}


@cache
def catalog():
    return json.loads(SOURCE.read_bytes())


def draw(service, proposed, ssr_id, draw_num):
    data = catalog()
    activity = data['activity']
    if ssr_id not in (activity['nOneSSRId'], activity['nTenSSRId']):
        raise PurchaseError('绘彩奖池与活动不一致')
    cfg = data['configs'][str(ssr_id)]
    if draw_num == 0:
        draws = cfg['nOutputNum']
    elif ssr_id == activity['nAnySSRId'] and 1 <= draw_num <= 200:
        draws = draw_num
    else:
        raise PurchaseError('绘彩连续抽取次数或配置异常')
    cost, remainder = divmod(cfg['nItemNum'] * draws, cfg['nOutputNum'])
    if not 1 <= draws <= 200 or remainder:
        raise PurchaseError('绘彩抽取次数或扣券比例异常')
    local = datetime.datetime.fromtimestamp(service.clock(), LOCAL_TIME)
    if not activity['sStartTime'] <= local.strftime('%Y-%m-%d %H:%M:%S') <= activity['sEndTime']:
        raise PurchaseError('绘彩活动当前未开放')
    pool = proposed.fitting_lottery['pools'].setdefault(str(cfg['nPoolId']),
        dict(count=0, guarantee=[0] * 5, groups={}, special=0, extra=0))
    day = local.date().isoformat()
    if pool.get('day') != day:
        pool.update(day=day, daily=0)
    if pool['daily'] + draws > cfg['nLimitNum']:
        raise PurchaseError('已达到绘彩每日抽取上限')
    pool['daily'] += draws
    store = service.mall.store
    store._consume_exchange_items(proposed, cfg['nItemId'], cost)
    groups = data['groups']
    limits = tuple(zip(cfg['nGuaranteeArray'], cfg['eQualityArray'], strict=True))
    outputs = []
    for _ in range(draws):
        pool['count'] += 1
        pool['special'] += 1
        pool['extra'] += 1
        pool['guarantee'] = [value + 1 for value in pool['guarantee']]
        for record in pool['groups'].values():
            record[0] += 1
        candidates = [group for group in cfg['nOutputGroupArray']
                      if pool['count'] >= UNLOCK_COUNTS.get(group, 0)]
        due = [quality for count, quality in limits if pool['guarantee'][quality] >= count]
        if due:
            candidates = [group for group in candidates if groups[str(group)]['eQuality'] >= max(due)]
        rare = {group for group in candidates if groups[str(group)]['eQuality'] >= 1}
        if due and max(due) >= 1:
            root = candidates[service.randbelow(len(candidates))]
            misses = 0
        else:
            root, misses = choose(candidates, rare, pool.get('offline_misses', 0), service.randbelow)
        pool['offline_misses'] = misses
        root_row = groups[str(root)]
        leaf = root
        if root_row['eOutputType'] == 1:
            nested = root_row['nOutputGroupArray']
            leaf = nested[service.randbelow(len(nested))]
        leaf_row = groups[str(leaf)]
        reward_id = leaf_row['nRewardId']
        reward = data['rewards'][str(reward_id)]
        record = pool['groups'].setdefault(str(leaf), [0, 0])
        first = int(record[1] == 0)
        for group in dict.fromkeys((root, leaf)):
            record = pool['groups'].setdefault(str(group), [0, 0])
            record[0] = 0
            record[1] += 1
        kind, = reward['eRewardTypeArray']
        if kind == 5:
            board, = reward['nRewardParam1Array']
            unlock(store, proposed, board)
            payload = None
        elif kind == 0:
            payload = service.grant(proposed, reward_id, catalog=data)
        else:
            raise PurchaseError('绘彩奖励类型尚未恢复')
        quality = root_row['eQuality']
        for tier in range(quality + 1):
            pool['guarantee'][tier] = 0
        outputs.append((reward_id, 0, first, leaf, quality, pool['count'], kind, payload))
    return build_draw(ACTIVITY, ssr_id, draw_num, outputs)
