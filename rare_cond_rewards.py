"""奇珍与书画的套系完成条件及一次性领奖记录。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
from rare_collection_state import atlas_catalog, collected

SAVE_VERSION = 288
RESOURCE = Path(__file__).parent/'static/gifts/offline_rare_cond_rewards_20261207.json'
RESOURCE_SHA256 = '576801fd50cbd5b341d77726a7666286db20cab26b4d6df21fe0922d0a8f6492'


@cache
def catalog():
    raw = RESOURCE.read_bytes()
    if sha256(raw).hexdigest() != RESOURCE_SHA256:
        raise ValueError('奇珍套系原完成条件或奖励记录已变更')
    data = json.loads(raw)
    result = {row['condition_id']: dict(row, reward=data['reward']) for row in data['groups']}
    result.update((row['condition_id'],dict(row, reward=None)) for row in atlas_catalog()['groups'])
    return result


def eligible(data, condition_id):
    row = catalog()[condition_id]
    count = sum(str(cid) in data for cid in row['card_ids'])
    return count*100 >= int(row['condition']['iReqVal'])*int(row['third_type']['iCompleteCount'])


def validate(state):
    claimed = state.rare_cond_rewards
    definitions = catalog()
    cards = collected(state)
    if (type(claimed) is not list or len(claimed) > len(definitions)
            or any(type(cid) is not int or cid not in definitions for cid in claimed)
            or len(set(claimed)) != len(claimed)
            or any(not eligible(cards, cid) for cid in claimed)):
        raise ValueError('收藏套系领取记录、重复领取或收藏资格错误')
