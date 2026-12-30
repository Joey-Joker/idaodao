"""Original photography weather unlock and 0x55f1 status sync."""

import json
from pathlib import Path
import struct

from native_items import response


ITEM, DUNSHI, SYNC = 1083961, 37, 0x55f1
NOTICE = '已解锁天涯一瞬拍照系统的天气：遁世'
ROOT = Path(__file__).resolve().parent / 'static/gifts'


def apply_gift_rule(catalog):
    original = json.loads((ROOT/'item_gift_rows.json').read_bytes())['items'][str(ITEM)]
    script = f'LuaUnlockPicWeather({DUNSHI}) LuaSendNotice("{NOTICE}")'
    if (original['other_effect'] != script or original['condition'] or original['extra_type']
            or original['sex'] != [1, 2, 3] or original['careers'] != [-1]
            or (original['batch_max'], original['use_num'], original['cooldown']) != (1, 1, 0)):
        raise ValueError('Unexpected original photography weather item')
    catalog['items'][str(ITEM)] = dict(id=ITEM, name=original['name'], min_level=original['min_level'],
        max_level=original['max_level'], binding=2, cooldown_ms=0, mode='native_photo_weather',
        photo_weather=DUNSHI, script=script, grants=[])
    catalog['unsupported'].pop(str(ITEM), None)


def validate(owned):
    if type(owned) is not list or owned not in ([], [DUNSHI]) or any(type(weather) is not int for weather in owned):
        raise ValueError('Invalid photography weather ownership')


def unlock(state, weather):
    from native_purchase_store import PurchaseError

    if weather in state.photo_weather:
        raise PurchaseError('已解锁该拍照天气，道具未消耗。')
    state.photo_weather.append(weather)


def sync(state):
    owned = state.photo_weather
    return response(SYNC, struct.pack(f'>ii{len(owned)}i', 0, len(owned), *owned))
