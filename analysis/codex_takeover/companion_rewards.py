"""已提取的师妹、伙伴原奖励，在调用方事务内发放。"""
import json
from functools import cache
from pathlib import Path
from native_purchase_store import Offer, PurchaseError, MAX_MONEY


@cache
def rows():
    return json.loads((Path(__file__).parent / 'static/companions/common_rewards.json').read_text(encoding='utf-8'))['rewards']


def deliver(store, proposed, reward_id):
    row = rows()[str(reward_id)]
    _validate(row)
    _deliver_money(proposed, row)
    for tid, count, bound in zip(row['m_nItemIdArray'], row['m_nItemNumArray'], row['m_nItemBindArray'], strict=True):
        offer = Offer('companion.reward.' + str(reward_id), tid, count, 'points', 0, bound)
        store._offer(offer)
        store._deliver(proposed, offer, 1)


def deliver_promotion_quest_rewards(store, proposed, rule, rewarded_mask=0):
    reward_ids = [int(value) for value in rule['nRewardIds'].split(';') if value]
    item_id, item_count = int(rule['nCostItemId']), int(rule['nCostItemNum'])
    items = {}
    rewards = [rows()[str(reward_id)] for reward_id in reward_ids]
    for row in rewards:
        _validate(row)
        for tid, count in zip(row['m_nItemIdArray'], row['m_nItemNumArray'], strict=True):
            items[tid] = items.get(tid, 0) + count
    if items != {item_id: item_count}:
        raise PurchaseError('伙伴晋升任务奖励与原晋升材料不一致。')
    for index, row in enumerate(rewards):
        if not rewarded_mask & (1 << index):
            _deliver_money(proposed, row)


def _validate(row):
    for field in ('m_nFriendlyValue', 'm_nXiuwei', 'm_nTitleIdArray', 'm_nAchvIdArray', 'm_nForceIdArray',
                  'm_nTongXinExp', 'm_nMentorPointForAllMaster', 'm_nScoreTypeArray'):
        if row[field]:
            raise PurchaseError('养成奖励含未接通效果：' + field)


def _deliver_money(proposed, row):
    money = {1: 'bound_silver', 6: 'native_money_6', 9: 'tiankui', 11: 'native_money_11', 15: 'qingmei_tokens'}
    for kind, count in zip(row['m_nMoneyTypeArray'], row['m_nMoneyNumArray'], strict=True):
        balance = proposed.wallets.get(money[kind], 0) + count
        if balance > MAX_MONEY:
            raise PurchaseError('养成奖励货币已达上限。')
        proposed.wallets[money[kind]] = balance
