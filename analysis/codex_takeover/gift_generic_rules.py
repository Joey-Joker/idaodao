"""Original generic gift pools with one-time rewards and stepped weights."""
from functools import cache
import json
from pathlib import Path

from gift_catalog import compile_row
from gift_simple_rules import bound_silver_capacity
from gift_weighted_rules import DROP, LIFETIME, LOOP, OTHER_REWARDS, SPECIAL_DROP
from mall_promotions import primary_commodity
from native_purchase_store import PurchaseError


ROOT = Path(__file__).resolve().parent
MODE = 'native_weighted_generic'
TIANYI, OCEAN = 1801170, 2220492
OCEAN_PRODUCTS = (10511, 10512)
TIANYI_SET = 1802103
SET_ITEMS = (8101790, 8101791, 8101792, 8101793)
POOLS = {
    TIANYI: (1007, tuple(range(10131, 10139)), (240, 50)),
    OCEAN: (1078, tuple(range(10766, 10770)), (0, 0, 0, 0)),
}


@cache
def rules():
    rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    appearances = json.loads((ROOT/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['by_item']
    policies = audit['item_policies']
    bindings = {int(key): row['binding'] for key, row in policies.items()}
    controls = {control['id']: control for control in audit['controls']}
    drops = {drop['id']: drop for drop in audit['drops']}
    result = {}
    for item, (control_id, drop_ids, guarantees) in POOLS.items():
        row = rows[str(item)]
        control = controls[control_id]
        call = (LOOP if item == OCEAN else DROP).fullmatch(row['other_effect'])
        if (call is None or int(call[1]) != control_id or row['gift_drop_ctrl'] != control_id or row['batch_max'] != 1
                or control['type'] != 5 or control['put_back_refresh'] or tuple(control['drop_ids']) != drop_ids):
            raise ValueError(f'Changed original generic gift pool {control_id}')
        choices, effects = [], []
        keys = {str(item)}
        for index, drop_id in enumerate(drop_ids):
            drop = drops[drop_id]
            once = index < len(guarantees)
            allowed = ('guarantee_num', 'generic_not_put_back', 'step_left', 'step_right', 'step_length', 'step_inc_prob')
            unexpected = [key for key in SPECIAL_DROP if not once or key not in allowed]
            if (drop['type'] != (4 if once else 0) or drop['prob'] <= 0 or any(drop[key] for key in unexpected)
                    or once and (drop['guarantee_num'] != guarantees[index] or drop['generic_not_put_back'] != 1)):
                raise ValueError(f'Changed original generic gift drop {drop_id}')
            reward = audit['rewards'][str(drop['reward_id'])]
            if any(reward[key] for key in OTHER_REWARDS if key not in ('money_types', 'money_counts')):
                raise ValueError(f'Unrecovered generic gift reward {drop_id}')
            choice = dict(drop_id=drop_id, reward_id=reward['id'], weight=drop['prob'], grants=[], wallets=[])
            if reward['item_ids']:
                tid, = reward['item_ids']
                count, = reward['item_counts']
                if reward['item_bind'] != [1] or reward['money_types'] or reward['money_counts']:
                    raise ValueError(f'Unexpected original generic item award {drop_id}')
                choice['grants'] = [dict(template_id=tid, count=count, bound=True, binding=bindings[tid])]
                effects.append(f'AddGoods({tid},{count},true)')
                keys.add(str(tid))
                if once:
                    parts = (tid,) if tid != TIANYI_SET else SET_ITEMS
                    if tid == TIANYI_SET:
                        wrapper = compile_row(rows[str(tid)], items, bindings)
                        if [(grant['template_id'], grant['count'], grant['bound']) for grant in wrapper['grants']] != [
                                (part, 1, True) for part in parts]:
                            raise ValueError('Changed original Tianyi wrapper')
                    choice['wardrobe'] = [(part, tuple(appearances[str(part)])) for part in parts]
                    choice['guarantee'] = drop['guarantee_num']
                    left, right, length, increment = (drop[key] for key in
                                                      ('step_left', 'step_right', 'step_length', 'step_inc_prob'))
                    if not 0 <= left < right or length <= 0 or increment < 0:
                        raise ValueError(f'Invalid original weight step {drop_id}')
                    choice['weight_step'] = (left, right, length, increment)
            elif once or reward['money_types'] != [1] or len(reward['money_counts']) != 1:
                raise ValueError(f'Unexpected original generic currency award {drop_id}')
            else:
                choice['wallets'] = [dict(currency='bound_silver', count=reward['money_counts'][0])]
            choices.append(choice)
        if any(policies[key][field] for key in keys for field in LIFETIME):
            raise ValueError('Unrecovered generic gift expiration or purchase limit')
        rule = compile_row(dict(row, other_effect=';'.join(effects), gift_drop_ctrl=0), items, bindings)
        rule.update(mode=MODE, script=row['other_effect'], batch_max=1, grants=[],
                    weighted_draws=[dict(control_id=control_id, total_weight=sum(c['weight'] for c in choices),
                                         choices=choices)])
        if item == TIANYI:
            rule['wallet_capacity_checks'] = [bound_silver_capacity(audit['money_limits'])]
        result[item] = rule
    return result


def apply_rules(catalog):
    for tid, rule in rules().items():
        key = str(tid)
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)


def available(rule, store):
    """Committed single-box receipts survive collection, discard and relogin."""
    state = store.state
    prefix = f"use.{rule['id']}."
    opened = 0
    received = set()
    for receipt in state.receipts.values():
        lines = store._receipt_lines(receipt)
        if not lines:
            continue
        first = lines[0]
        if first['product_id'].startswith(prefix):
            opened += 1
            received.add(first['template_id'])
    held = {item.template_id for item in (*state.items, *state.equipped)}
    awarded_or_held = received | held
    pool, = rule['weighted_draws']
    choices = [
        choice for choice in pool['choices']
        if 'wardrobe' not in choice or (
            choice['grants'][0]['template_id'] not in awarded_or_held
            and not all(part in held or any(state.fashion_owned.get(fid) == 0 for fid in fashion_ids)
                        for part, fashion_ids in choice['wardrobe']))
    ]
    return opened, choices


def weight_at(choice, opening):
    if 'weight_step' not in choice:
        return choice['weight']
    left, right, length, increment = choice['weight_step']
    # Use inclusive capped opening indices locally. Server-side step boundary
    # arithmetic was not present in the extracted client resources.
    return choice['weight'] + max(0, min(opening, right) - left) // length * increment


def draw(rule, store, randbelow):
    pool, = rule['weighted_draws']
    opened, choices = available(rule, store)
    if not choices:
        raise PurchaseError('nonrepeat_fashions_exhausted')
    opening = opened + 1
    due = [choice for choice in choices if 0 < choice.get('guarantee', 0) <= opening]
    if due:
        selected = min(due, key=lambda choice: choice['guarantee'])
    else:
        weights = [weight_at(choice, opening) for choice in choices]
        ticket = randbelow(sum(weights))
        for selected, weight in zip(choices, weights, strict=True):
            if ticket < weight:
                break
            ticket -= weight
    result = dict(control_id=pool['control_id'], drop_id=selected['drop_id'], reward_id=selected['reward_id'],
                  opening=opening, guaranteed=bool(due))
    return [(grant, 1) for grant in selected['grants']], [result], selected['wallets']


def check_purchase(store, entries):
    quantity = sum(offer.pack_count*count for offer, count in entries
                   if offer.template_id == OCEAN and primary_commodity(offer.product_id) in OCEAN_PRODUCTS)
    if quantity:
        _, prizes = available(rules()[OCEAN], store)
        unopened = sum(item.count for item in store.state.items if item.template_id == OCEAN)
        if quantity + unopened > len(prizes):
            raise PurchaseError('Nonrepeat purchase exceeds remaining rewards')
