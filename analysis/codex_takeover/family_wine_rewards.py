"""驻地聚饮、醉侠与帮派俸禄礼盒的原物品规则。"""
import json
from functools import cache
from pathlib import Path

from family_drunk_state import CHALLENGE_BOXES, QUICK_BOXES, RANK_BOXES
from family_gift_depot import rules as depot_rules
from family_salary_rewards import compile_gifts
from gift_cached_random_rules import compile_cached
from gift_decoded_cached_rules import compile_pool
from gift_simple_rules import compile_simple, gift_money_capacity

WINE = 1083010
LEGACY_WINE = 1083006
HELP_GIFT = 1001407
CELLAR_WINE = 88143
SOUL_ITEM = 20251034
SOUL_FIVE_ITEM = 18031305
GIFT = 1001406
GOLD_GIFT = 2500062
XIUWEI = 380000
HERE = Path(__file__).resolve().parent


@cache
def resources():
    items = json.loads((HERE / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((HERE / 'static/mall/general_item_resources_20261112/normal_item_policy_rows.json').read_bytes())
    scripts = json.loads((HERE / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    limits = json.loads((HERE / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    source = json.loads((HERE / 'static/social/family_wine_drop_pools.json').read_bytes())
    pools = {row['m_nId']: row for row in source['pools']}
    bindings = {int(key): row['binding'] for key, row in policies.items()}
    rules = {tid: compile_simple(scripts[str(tid)], items, bindings, money_limits=limits)
             for tid in (SOUL_ITEM, SOUL_FIVE_ITEM, *CHALLENGE_BOXES, *QUICK_BOXES, *RANK_BOXES)}
    rules.update(compile_gifts(items, policies, scripts, limits))
    for tid, pool_id in ((GIFT, 30248), (GOLD_GIFT, 130)):
        gift = compile_pool(pools[pool_id], items, policies)
        gift_items = {str(tid), *(str(grant['template_id']) for group in gift['groups']
                                 for choice in group['choices'] for grant in choice['grants'])}
        audit = dict(item_policies={key: dict(policies[key], expire_cron_bytes=policies[key]['expire_cron'],
                                              expire_cron2_bytes=policies[key]['expire_cron2']) for key in gift_items},
                     npc_drop_client={'matches': []}, money_limits=limits)
        limit = depot_rules()['gold_use_limit'] if tid == GOLD_GIFT else None
        rules[tid] = compile_cached(scripts[str(tid)], items, audit, decoded_pools=pools,
                                    restored_use_limits={tid: limit['id']} if limit else None)
        if limit:
            rules[tid]['family_gold_weekly'] = limit['week']
    score_wine = dict(items={tid: scripts[str(tid)] for tid in (HELP_GIFT, CELLAR_WINE, LEGACY_WINE)},
                      cellar_region=source['cellar_region'],
                      attendant=source['attendant'],
                      box_pool=compile_pool(pools[30250], items, policies),
                      legacy_pool=compile_pool(pools[30249], items, policies))
    return rules, compile_pool(pools[30262], items, policies), gift_money_capacity(limits, 13)['maximum'], score_wine


def apply_gift_rules(catalog):
    rules, _, _, _ = resources()
    for tid, rule in rules.items():
        key = str(tid)
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)
