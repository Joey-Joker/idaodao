"""须弥山室礼包按原 LuaSDUE 解锁，不计入别业仓库。"""
from functools import cache
import json
from pathlib import Path
import re

from housing_villa_catalog import furniture

SOURCE = Path(__file__).parent/'static/gifts/item_gift_rows.json'
DUPLICATE = '这份礼物中的须弥山室物件均已解锁，礼物已保留。'


@cache
def gifts():
    rows = json.loads(SOURCE.read_bytes())['items']
    catalog = furniture()
    result = {}
    for key, row in rows.items():
        script = row['other_effect']
        if not re.fullmatch(r'(?:LuaSDUE\(\d+\)\s*)+',script):
            continue
        ids = [int(tid) for tid in re.findall(r'LuaSDUE\((\d+)\)',script)]
        result[int(key)] = frozenset(tid for tid in ids if catalog[tid].get('bVillaOnly')!='TRUE')
    if len(result)!=17 or len(set().union(*result.values()))!=1807:
        raise ValueError('须弥山室礼包或可用物件范围已变更')
    return result


def unlocked(room):
    return set().union(*(gifts()[key] for key in room.get('gifts',())))


def unlock(state, key):
    from native_purchase_store import PurchaseError

    room = state.sumeru_furniture
    if not (gifts()[key] - unlocked(room)):
        raise PurchaseError(DUPLICATE)
    if not room:
        room.update(entities=[],receipts={})
    room.setdefault('gifts',[]).append(key)
    room.setdefault('gift_entities',[])


def validate(room, entities):
    keys, placed = room['gifts'],room['gift_entities']
    if (type(keys) is not list or not keys or len(keys)>len(gifts())
            or any(type(k) is not int or k not in gifts() for k in keys)):
        raise ValueError('须弥山室物件解锁记录无效')
    seen = set()
    for key in keys:
        if gifts()[key] <= seen:
            raise ValueError('须弥山室礼包没有新增物件')
        seen.update(gifts()[key])
    if (type(placed) is not list or len(placed)>len(entities)
            or any(type(rid) is not int or rid not in entities or entities[rid].template not in seen for rid in placed)
            or placed != sorted(set(placed))):
        raise ValueError('须弥山室摆放物件与礼包解锁记录不符')
