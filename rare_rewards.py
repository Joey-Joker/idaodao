"""原收藏心力60档奖励及精确的档位、数组索引领取记录。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from rare_collection_state import collected, xinli

SAVE_VERSION = 287
RESOURCE = Path(__file__).parent/'static/gifts/offline_rare_rewards60_20261207.json'
RESOURCE_SHA256 = '953729935a9dc95150bb3dd7155ae2a5d16e98666ff7e738a374cb4d1944f77d'


@cache
def catalog():
    raw = RESOURCE.read_bytes()
    if sha256(raw).hexdigest() != RESOURCE_SHA256:
        raise ValueError('原收藏心力奖励记录已变更')
    data = json.loads(raw)
    return {int(row['iXinliExp']): [data['rewards'][str(rid)] for rid in row['iRewardIdArray']]
            for row in data['exp_rows']}


def points(state):
    return xinli(collected(state), state.rare_cond_rewards)


def validate(state):
    rows = state.rare_rewards
    tiers = catalog()
    if type(rows) is not list or len(rows) > 60:
        raise ValueError('收藏心力奖励记录数量错误')
    total = points(state)
    seen = set()
    for row in rows:
        if (type(row) is not list or len(row) != 2 or any(type(v) is not int for v in row)
                or row[0] not in tiers or not 0 <= row[1] < len(tiers[row[0]])
                or row[0] > total or tuple(row) in seen):
            raise ValueError('收藏心力档位、索引、资格或重复领取记录错误')
        seen.add(tuple(row))
