"""海政司/四海商盟/绝智轩声望：原189D/E累计点数及0..6关系等级。"""
from functools import lru_cache
import json
from pathlib import Path

FORCE_IDS = (1, 2, 3)
MAX_POINT = 2**31 - 1


@lru_cache(maxsize=1)
def catalog():
    return json.loads((Path(__file__).resolve().parent / 'static/calendar/resources_force_point_catalog.json').read_text(encoding='utf-8'))


def validate_wallets(wallets):
    for identity in FORCE_IDS:
        value = wallets.get(f'native_force_{identity}', 0)
        if type(value) is not int or not 0 <= value <= MAX_POINT:
            raise ValueError('势力累计声望超出原生int32范围')


def level(identity, points):
    if type(identity) is not int or identity not in FORCE_IDS or type(points) is not int or not 0 <= points <= MAX_POINT:
        raise ValueError('势力编号或累计声望错误')
    return max(row['relation_level'] for row in catalog()['forces'][str(identity)]['levels']
               if row['cumulative_level_start'] <= points)


def rows(wallets):
    validate_wallets(wallets)
    return tuple((identity, level(identity, wallets.get(f'native_force_{identity}', 0)),
                  wallets.get(f'native_force_{identity}', 0)) for identity in FORCE_IDS)


def credit(state, identity, amount):
    if type(identity) is not int or identity not in FORCE_IDS or type(amount) is not int or not 0 <= amount <= MAX_POINT:
        raise ValueError('势力声望奖励编号或数量错误')
    validate_wallets(state.wallets)
    key = f'native_force_{identity}'
    total = state.wallets.get(key, 0) + amount
    if total > MAX_POINT:
        raise ValueError('势力累计声望将超出原生范围')
    state.wallets[key] = total
