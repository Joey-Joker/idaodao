"""琳琅奇珍15的用户授权本地概率；事务与持久回执由调用方提交。"""
import datetime
from functools import cache
import json
from pathlib import Path

from fitting_lottery_protocol import build_draw
from mall_period_policy import LOCAL_TIME
from native_purchase_store import PurchaseError
from offline_lottery_probability import choose


SOURCE = Path(__file__).resolve().parent / 'static/mall/qizhen_token_original_draw_20261119.json'
POLICY = (
    '用户授权本地概率：品质>=2为稀有，初始5%，每次未中增加5个百分点，20次必出；'
    '分区内等概率，命中清零。条件81本地定义为两次515至少相隔126抽，首次也须到第126抽；'
    '不是对原eCondRelation=2比较符的还原。保留350抽品质3保底；仅29每日首次免费，'
    '每日最多5000抽，十连另发奖励550。'
)


@cache
def catalog():
    doc = json.loads(SOURCE.read_bytes())
    condition = doc['conditions']['81']
    if (condition['eCondType'], condition['eCondRelation'], condition['nConditionParam1'],
            condition['nConditionParam2'], condition['nConditionParam3']) != (5, 2, 15, 126, 515):
        raise PurchaseError('奇珍间隔条件配置已变更')
    return doc


def draw(service, proposed, ssr_id, draw_num):
    if ssr_id not in (29, 30) or draw_num != 0:
        raise PurchaseError('奇珍单抽或十连配置异常')
    source = catalog()
    activity = source['activities']['15']
    cfg = source['configs'][str(ssr_id)]
    local = datetime.datetime.fromtimestamp(service.clock(), LOCAL_TIME)
    start = datetime.datetime.strptime(activity['sStartTime'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=LOCAL_TIME)
    end = datetime.datetime.strptime(activity['sEndTime'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=LOCAL_TIME)
    if not start <= local <= end:
        raise PurchaseError('琳琅奇珍活动当前未开放')
    if service.mall.role['level'] < activity['nLevelLimit']:
        raise PurchaseError('角色未解锁琳琅奇珍')
    draws = cfg['nOutputNum']
    if (cfg['nPoolId'] != 15 or cfg['nItemNum'] != draws or draws != (1 if ssr_id == 29 else 10)
            or cfg['nGuaranteeArray'] != [350] or cfg['eQualityArray'] != [3]
            or cfg['eLimitType'] != 1 or cfg['nLimitNum'] != 5000
            or cfg['nBonusReward'] != (0 if ssr_id == 29 else 550)
            or (cfg['nFreeDay'], cfg['nFreeNum']) != ((1, 1) if ssr_id == 29 else (0, 0))):
        raise PurchaseError('奇珍抽取附加配置已变更')
    groups = source['groups']
    candidates = cfg['nOutputGroupArray']
    if any(groups[str(g)]['eOutputType'] or groups[str(g)]['nCondition'] not in (0, 81)
           or groups[str(g)]['bNoPutBack'] or groups[str(g)]['iLimitNum'] for g in candidates):
        raise PurchaseError('奇珍奖池含未支持的条件')
    pool = proposed.fitting_lottery['pools'].setdefault('15',
        dict(count=0, guarantee=[0] * 5, groups={}, special=0, extra=0))
    pool.setdefault('offline_misses', 0)
    day = local.date().isoformat()
    if pool.get('day') != day:
        pool.update(day=day, daily=0, free=0)
    pool.setdefault('free', 0)
    if pool['daily'] + draws > cfg['nLimitNum']:
        raise PurchaseError('已达到琳琅奇珍每日抽取上限')
    free = ssr_id == 29 and pool['free'] < cfg['nFreeNum']
    if not free:
        service.mall.store._consume_exchange_items(proposed, cfg['nItemId'], cfg['nItemNum'])
    pool['daily'] += draws
    if free:
        pool['free'] += 1
    outputs = []
    for _ in range(draws):
        pool['count'] += 1
        pool['special'] += 1
        pool['extra'] += 1
        pool['guarantee'] = [n + 1 for n in pool['guarantee']]
        for record in pool['groups'].values():
            record[0] += 1
        gap = pool['groups'].get('515', [pool['count'], 0])[0]
        eligible = [g for g in candidates if groups[str(g)]['nCondition'] == 0 or gap >= 126]
        if pool['guarantee'][3] >= 350:
            guaranteed = [g for g in eligible if groups[str(g)]['eQuality'] >= 3]
            if not guaranteed:
                raise PurchaseError('奇珍品质保底奖池为空')
            chosen = guaranteed[service.randbelow(len(guaranteed))]
            pool['offline_misses'] = 0
        else:
            rare = {g for g in eligible if groups[str(g)]['eQuality'] >= 2}
            chosen, pool['offline_misses'] = choose(eligible, rare, pool['offline_misses'], service.randbelow)
        group = groups[str(chosen)]
        record = pool['groups'].setdefault(str(chosen), [0, 0])
        first = int(record[1] == 0)
        record[0] = 0
        record[1] += 1
        guid = service.grant(proposed, group['nRewardId'], catalog=source)
        for tier in range(group['eQuality'] + 1):
            pool['guarantee'][tier] = 0
        if group['bSpecialItem']:
            pool['special'] = 0
        outputs.append((group['nRewardId'], 0, first, chosen, group['eQuality'], pool['count'], 0, guid))
    if cfg['nBonusReward']:
        reward = cfg['nBonusReward']
        guid = service.grant(proposed, reward, catalog=source)
        outputs.append((reward, 0, 0, 0, 0, pool['count'], 0, guid))
    return build_draw(15, ssr_id, draw_num, outputs)
