"""Compile the original fixed level-20 fragment gifts sold by the Dunwu shop."""
from functools import lru_cache
from pathlib import Path
import copy
import json
import re

from gift_catalog import compile_row
from xinfa_fragment_item import _catalog, validate_item

ROOT = Path(__file__).resolve().parent
EFFECT = re.compile(r'LuaAddCanpianItem\((\d+),20,1,1,(\d+),(\d+),(\d+),(\d+),(\d+)\)')


@lru_cache(maxsize=1)
def trade_rules():
    shop = json.loads((ROOT/'static/market/voucher_xinfa_exchange_20261118.json').read_bytes())
    source = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    bindings = {int(key): value for key, value in shop['checked_policy_bindings'].items()}
    primes = {int(row['nItemID']): attr for attr, row in _catalog()['prime'].items() if int(row['nLevel']) == 20}
    rules = {}
    for shelf in shop['shelves'].values():
        key = str(shelf['item_id'])
        original = source[key]
        match = EFFECT.fullmatch(original['other_effect'])
        if match is None or original['batch_max'] != 1 or original['active_open'] != 0:
            raise ValueError('顿悟兑换原洞见脚本不符：'+key)
        template, skill, *sub_attributes = map(int, match.groups())
        payload = validate_item(template, dict(exp=0, prime_attr_id=primes[template],
                                sub_attr_ids=sub_attributes, teji_attr_ids=[skill]))
        rule = compile_row(dict(original, other_effect=f'AddGoods({template},1,true)'), items, bindings)
        rule['script'] = original['other_effect']
        rule['grants'][0]['fragment_reward'] = payload
        rules[key] = rule
    return rules


def apply_xinfa_trade_rules(catalog):
    for key, rule in trade_rules().items():
        catalog['items'][key] = copy.deepcopy(rule)
        catalog['unsupported'].pop(key, None)
