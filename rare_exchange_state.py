"""奇珍玩家互赠的原周限次、累计次数与6档原领奖条件。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from rare_collection_state import catalog as cards
from rare_merchant_rules import resources,week_start

SAVE_VERSION = 291
RESOURCE = Path(__file__).parent/'static/gifts/offline_rare_exchange_20261207.json'
RESOURCE_SHA256 = '72d66bee660e3962a079185c5845aacc2acd35f7ef8079b4f3f8f7a872c3be32'


@cache
def rewards():
    raw = RESOURCE.read_bytes()
    if sha256(raw).hexdigest() != RESOURCE_SHA256:
        raise ValueError('奇珍互赠原条件与奖励记录已变更')
    data = json.loads(raw)
    rows = {r['m_nId']:r for r in data['rewards']}
    return {int(r['iId']):dict(condition=r,reward=rows[int(r['iRewardId'])])
            for r in data['conditions']}


def limit():
    return int(resources()['common']['iWeekSendWareMaxCnt'])


def view(data,now):
    from native_purchase_store import PurchaseError
    if data and now < data['last_time']:
        raise PurchaseError('奇珍互赠时间早于上次事务')
    current = week_start(now)
    if not data:
        return dict(week=current,last_time=now,sent=[],received=[],total=0,claimed=[])
    row = deepcopy(data)
    if row['week'] != current:
        row.update(week=current,sent=[],received=[])
    return row


def claimed(state):
    return state.rare_exchange['claimed'] if state.rare_exchange else []


def validate(data,actor):
    if data == {}:
        return
    if (type(data) is not dict or data.keys() != {'week','last_time','sent','received','total','claimed'}
            or any(type(data[key]) is not int for key in ('week','last_time','total'))
            or not 1<=data['last_time']<=2**31-1 or data['week'] != week_start(data['last_time'])
            or not 0<=data['total']<=2**32-1):
        raise ValueError('奇珍互赠时间、累计次数或字段错误')
    items = cards()[1]
    for key,maximum in (('sent',limit()),('received',20)):
        rows = data[key]
        if type(rows) is not list or len(rows)>maximum:
            raise ValueError('奇珍互赠周记录容量错误')
        seen = set()
        for row in rows:
            if (type(row) is not list or len(row)!=3 or any(type(v) is not int for v in row)
                    or not 0<row[0]<2**64 or row[0]==actor
                    or row[2] not in items or items[row[2]][0]!=row[1]):
                raise ValueError('奇珍互赠角色、卡片或阶段物品错误')
            unique = tuple(row) if key=='sent' else tuple(row[1:])
            if unique in seen:
                raise ValueError('奇珍互赠周记录重复')
            seen.add(unique)
    definitions = rewards()
    values = data['claimed']
    if (data['total']<len(data['sent']) or type(values) is not list or len(values)>len(definitions)
            or any(type(cid) is not int or cid not in definitions for cid in values)
            or len(set(values))!=len(values)
            or any(data['total']<int(definitions[cid]['condition']['iReqVal']) for cid in values)):
        raise ValueError('奇珍互赠累计次数或领奖资格错误')
