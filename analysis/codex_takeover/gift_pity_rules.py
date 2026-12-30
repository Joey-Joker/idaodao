"""Original type-1 gift drop pool, saved streak, and client progress snapshot."""
from dataclasses import dataclass
import json
from pathlib import Path
import struct

from gift_catalog import compile_row
from gift_simple_rules import MONEY, bound_silver_capacity
from gift_weighted_rules import DROP as DROP_CALL, LIFETIME, LOOP, OTHER_REWARDS, SPECIAL_DROP, compile_weighted, draw_weighted
from skill_protocol import request_body, response
from offline_gift_probability import COUNTER_KEYS as OFFLINE_COUNTER_KEYS, LIMIT as OFFLINE_LIMIT


ROOT = Path(__file__).resolve().parent
GIFT, CONTROL, DROP, LIMIT = 2220478, 1070, 10635, 60
SHENBING_SUPPLY = 2220448
NIUYIN_BOX = 1801391
AFFIX_SUPPLY = 1801611
SHENBING_FIXED_SCRIPT = (
    'AddGoods(1082001,100*GetItemBatchUseCount(),true);'
    'AddGoods(2491081,3*GetItemBatchUseCount(),true);'
)
MODE = 'native_weighted_pity'
QUERY, SNAPSHOT = 0x514e, 0x514f
PITY_TYPE = 1
POOLS = {
    GIFT: (CONTROL, DROP, LIMIT, 1000, tuple(range(10628, 10637))),
    2490699: (1014, 10178, 100, 1000, (*range(10171, 10177), 10178)),
    1801586: (1030, 10343, 200, 1000, (*range(10343, 10359), 10511, 10512)),
    SHENBING_SUPPLY: (1065, 10597, 120, 10000, tuple(range(10592, 10598))),
    NIUYIN_BOX: (1008, 10139, 25, 200, tuple(range(10139, 10146))),
    AFFIX_SUPPLY: (1041, 10396, 100, 5000, tuple(range(10396, 10400))),
}
TIE_DYE_BOXES = {
    2220405: (1037, 1, 10000, (10373, *range(10375, 10380)),
              dict(zip(range(10375, 10379), (150, 180, 220, 260), strict=True))),
    3000445: (1050, 99, 10000, tuple(range(10468, 10475)),
              dict(zip(range(10469, 10474), (100, 140, 180, 220, 260), strict=True))),
    2491486: (1145, 999, 1000, tuple(range(11234, 11241)),
              dict(zip(range(11235, 11240), (150, 180, 210, 240, 270), strict=True))),
}
FAME_GIFT_MILESTONES = (5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100)
FAME_GIFTS = {18031390: (1157, 11333, 18031387), 18031391: (1160, 11376, 18031388)}
COLLECTOR_GIFT_PITY = (10, 25, 40, 75, 100, 120, 160, 200)
COLLECTOR_GIFTS = {2491662: (1159, 11363), 2491741: (1163, 11415)}
COLLECTOR_SILVER_VOUCHER = 18010010
SNOW_COLLECTOR_GIFT, SNOW_COLLECTOR_CONTROL = 2491676, 1161
SNOW_COLLECTOR_DROPS = tuple(range(11396, 11412))
SNOW_COLLECTOR_WEIGHT = 35470
SNOW_COLLECTOR_PITY = {
    11398: (5, 0), 11399: (10, 0), 11400: (25, 0),
    11401: (50, 0), 11402: (75, 0), 11403: (100, 0),
    11406: (105, 0), 11407: (110, 0), 11408: (125, 0),
    11409: (150, 0), 11410: (175, 0), 11411: (200, 0),
}


@dataclass(frozen=True)
class SeasonalGift:
    control: int
    drops: tuple
    pity: dict
    empty: int
    silver: int
    fixed: tuple
    weight: int = 100000
    bonus_control: int = 0


SEASONAL_BOXES = {
    2220423: SeasonalGift(1051, tuple(range(10475, 10484)), {10479: (150, 1)}, 10483, 2000000,
                          ((2220213, 10), (1801578, 1), (1801650, 1))),
    2220429: SeasonalGift(1053, (*range(10491, 10499), *range(10503, 10508)),
                          {10503: (150, 1), 10504: (120, 1)}, 10498, 2000000,
                          ((2220213, 15), (1801653, 2), (150242, 1)), weight=101500),
    3000474: SeasonalGift(1059, tuple(range(10531, 10543)), {10531: (180, 1)}, 10542, 2000000,
                          ((1801666, 15), (1801674, 2), (150242, 1))),
    2220418: SeasonalGift(1046, tuple(range(10420, 10425)), {10423: (150, 1)}, 10424, 1500000,
                          ((3000383, 3),), weight=1000, bonus_control=1045),
    2220473: SeasonalGift(1068, (*range(10491, 10499), 10621, 10619, 10620, 10622, 10623),
                          {10622: (150, 1), 10623: (120, 1)}, 10498, 2000000,
                          ((2220213, 15), (1801684, 2), (1801687, 1))),
    2491202: SeasonalGift(1089, tuple(range(10839, 10850)), {10839: (10, 0)}, 10849, 2880000,
                          ((450041001, 50), (2491201, 2))),
    2491511: SeasonalGift(1149, tuple(range(11261, 11273)), {11261: (30, 1)}, 11272, 5200000,
                          ((3000392, 1), (3000383, 1)), weight=10000),
}
LIMITS = {str(drop): limit for _, drop, limit, _, _ in POOLS.values()}
LIMITS.update((str(drop), limit) for *_, limits in TIE_DYE_BOXES.values() for drop, limit in limits.items())
LIMITS.update((str(drop), limit) for box in SEASONAL_BOXES.values() for drop, (limit, _) in box.pity.items())
LIMITS.update((str(start + 8 + index), limit) for _, start, _ in FAME_GIFTS.values()
              for index, limit in enumerate(FAME_GIFT_MILESTONES))
LIMITS.update((str(start + 5 + index), limit) for _, start in COLLECTOR_GIFTS.values()
              for index, limit in enumerate(COLLECTOR_GIFT_PITY))
LIMITS.update((str(drop), limit) for drop, (limit, _) in SNOW_COLLECTOR_PITY.items())
LIMITS.update((key, OFFLINE_LIMIT) for key in OFFLINE_COUNTER_KEYS.values())
LIMITS.update({
    '10001':80,'10002':100,'10003':90,'10004':95,'10005':100,'10007':25,
    '10120':25,'10146':60,'10177':100,'10205':40,'10300':60,
})


def apply_pity_rules(catalog):
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    for item, definition in POOLS.items():
        key = str(item)
        control, pity_id, limit, weight, drops = definition
        batch = 99 if item in (GIFT, SHENBING_SUPPLY) else 1
        script = SHENBING_FIXED_SCRIPT if item == SHENBING_SUPPLY else ''
        fixed = [(1082001, 100), (2491081, 3)] if script else []
        catalog['items'][key] = compile_pool(
            rows[key], items, audit, control, batch, weight, drops,
            {pity_id: (limit, int(item != NIUYIN_BOX))}, script, fixed)
        catalog['unsupported'].pop(key, None)
    for item, (control, batch, weight, drops, limits) in TIE_DYE_BOXES.items():
        key = str(item)
        scaled = '*GetItemBatchUseCount()' if batch > 1 else ''
        catalog['items'][key] = compile_pool(
            rows[key], items, audit, control, batch, weight, drops,
            {drop: (limit, 0) for drop, limit in limits.items()},
            f'AddGoods(3000414,1{scaled},true);', [(3000414, 1)], empty_drop=drops[-1])
        catalog['unsupported'].pop(key, None)
    for item, (control, start, ticket) in FAME_GIFTS.items():
        key = str(item)
        drops = tuple(range(start, start + 8 + len(FAME_GIFT_MILESTONES)))
        milestones = dict(zip(drops[8:], ((limit, 0) for limit in FAME_GIFT_MILESTONES), strict=True))
        rule = compile_pool(rows[key], items, audit, control, 999, 5970, drops, milestones,
                            f'AddGoods({ticket},2*GetItemBatchUseCount(),2);', [(ticket, 2)])
        # The source tooltip specifies the opening number even after a random hit.
        rule['opening_milestones'] = True
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)
    for item, (control, start) in COLLECTOR_GIFTS.items():
        key = str(item)
        drops = tuple(range(start, start + 5 + len(COLLECTOR_GIFT_PITY)))
        pity = dict(zip(drops[5:], ((limit, 0) for limit in COLLECTOR_GIFT_PITY), strict=True))
        catalog['items'][key] = compile_pool(rows[key], items, audit, control, 999, 25000, drops, pity,
                                            f'AddGoods({COLLECTOR_SILVER_VOUCHER},1*GetItemBatchUseCount(),true);',
                                            [(COLLECTOR_SILVER_VOUCHER, 1)])
        catalog['unsupported'].pop(key, None)
    key = str(SNOW_COLLECTOR_GIFT)
    catalog['items'][key] = compile_pool(
        rows[key], items, audit, SNOW_COLLECTOR_CONTROL, 999, SNOW_COLLECTOR_WEIGHT,
        SNOW_COLLECTOR_DROPS, SNOW_COLLECTOR_PITY,
        f'AddGoods({COLLECTOR_SILVER_VOUCHER},1*GetItemBatchUseCount(),true);',
        [(COLLECTOR_SILVER_VOUCHER, 1)])
    catalog['unsupported'].pop(key, None)
    for item, box in SEASONAL_BOXES.items():
        key = str(item)
        row = rows[key]
        prefix = f'LuaAddActorMoney(1,{box.silver}*GetItemBatchUseCount(),true);'
        prefix += ''.join(f'AddGoods({tid},{count}*GetItemBatchUseCount(),true);' for tid, count in box.fixed)
        bonus = None
        if box.bonus_control:
            bonus_script = f'for i=1,GetItemBatchUseCount() do ItemGiftDropReward({box.bonus_control}) end'
            if row['gift_drop_ctrl'] != box.bonus_control or not row['other_effect'].startswith(prefix + bonus_script + ';'):
                raise ValueError('Unexpected original seasonal bonus pool')
            bonus = compile_weighted(dict(row, other_effect=bonus_script), items, audit)
            if len(bonus['weighted_draws']) != 1 or bonus['weighted_draws'][0]['total_weight'] != 100:
                raise ValueError('Unexpected original seasonal bonus weight')
            row = dict(row, gift_drop_ctrl=box.control,
                       other_effect=prefix + row['other_effect'][len(prefix + bonus_script + ';'):])
        compiled = compile_pool(row, items, audit, box.control, 99, box.weight, box.drops, box.pity, prefix,
                                box.fixed, empty_drop=box.empty, fixed_silver=box.silver)
        if bonus is not None:
            compiled['weighted_draws'][:0] = bonus['weighted_draws']
            compiled['script'] = rows[key]['other_effect']
        catalog['items'][key] = compiled
        catalog['unsupported'].pop(key, None)


def compile_pool(row, items, audit, control_id, batch, total_weight, drop_ids, pity, prefix, fixed,
                 *, empty_drop=None, fixed_silver=0, suffix=''):
    script = LOOP if batch > 1 else DROP_CALL
    effect = row['other_effect']
    if suffix:
        from gift_weighted_pity_bridge import resources, verify_source
        verify_source(row, audit, 2490958)
        expected = resources()['pity_definition']
        actual = dict(source_id=row['id'], control_id=control_id, batch=batch, total_weight=total_weight,
            drop_ids=list(drop_ids), pity={str(k): list(v) for k, v in pity.items()},
            prefix=prefix, fixed=[list(v) for v in fixed], suffix=suffix)
        if actual != expected or not effect.endswith(suffix):
            raise ValueError('Unexpected original gift fixed suffix')
        effect = effect[:-len(suffix)]
    if not effect.startswith(prefix):
        raise ValueError('Unexpected original gift fixed rewards')
    match = script.fullmatch(effect[len(prefix):])
    if match is None or int(match[1]) != control_id or row['gift_drop_ctrl'] != control_id or row['batch_max'] != batch:
        raise ValueError('Unexpected original gift pity script')
    control = next(control for control in audit['controls'] if control['id'] == control_id)
    if control['type'] != PITY_TYPE or control['put_back_refresh'] or tuple(control['drop_ids']) != drop_ids:
        raise ValueError('Unexpected original gift pity pool')
    drops = {drop['id']:drop for drop in audit['drops']}
    policies = audit['item_policies']
    choices = []
    for drop_id in control['drop_ids']:
        drop = drops[drop_id]
        expected = (1, *pity[drop_id]) if drop_id in pity else (0, 0, 0)
        if ((drop['type'], drop['guarantee_num'], drop['guarantee_cycle']) != expected
                or drop['prob'] <= 0 or any(drop[f] for f in SPECIAL_DROP if f not in ('guarantee_num', 'guarantee_cycle'))):
            raise ValueError(f'Unexpected original gift drop {drop_id}')
        reward = audit['rewards'][str(drop['reward_id'])]
        if any(reward[f] for f in OTHER_REWARDS if f not in ('money_types', 'money_counts')):
            raise ValueError(f'Unexpected original gift reward {drop_id}')
        grants = [
            dict(template_id=tid, count=count, bound=bool(bound), binding=policies[str(tid)]['binding'])
            for tid, count, bound in zip(reward['item_ids'], reward['item_counts'], reward['item_bind'], strict=True)
        ]
        wallets = [
            dict(currency=MONEY[kind], count=count)
            for kind, count in zip(reward['money_types'], reward['money_counts'], strict=True)
        ]
        if len(grants) + len(wallets) != int(drop_id != empty_drop):
            raise ValueError(f'Unexpected original gift reward count in {drop_id}')
        choices.append(dict(drop_id=drop_id, reward_id=reward['id'], weight=drop['prob'],
                            grants=grants, wallets=wallets))
    grants = [grant for choice in choices for grant in choice['grants']]
    keys = {str(row['id']), *(str(grant['template_id']) for grant in grants), *(str(tid) for tid, _ in fixed)}
    if any(policies[key][field] for key in keys for field in LIFETIME):
        raise ValueError('Unrecovered original gift lifetime or purchase limit')
    total = sum(choice['weight'] for choice in choices)
    if total != total_weight:
        raise ValueError('Unexpected original gift weight total')
    display = ';'.join([*(f'AddGoods({tid},{count},true)' for tid, count in fixed),
                        *(f'AddGoods({g["template_id"]},{g["count"]},{str(g["bound"]).lower()})' for g in grants)])
    rule = compile_row(dict(row, other_effect=display, gift_drop_ctrl=0),
                       items, {int(key):policies[key]['binding'] for key in keys})
    rule.update(mode=MODE, script=row['other_effect'], grants=rule['grants'][:len(fixed)], batch_max=row['batch_max'],
                weighted_draws=[dict(control_id=control_id, total_weight=total, choices=choices)],
                pity_rules=pity)
    if suffix:rule['fixed_suffix'] = suffix
    if len(pity) == 1:
        (pity_id, (limit, cycle)), = pity.items()
        rule.update(pity_drop=pity_id, pity_limit=limit, pity_cycle=bool(cycle))
    if fixed_silver:
        rule['wallet_grants'] = [dict(currency='bound_silver', count=fixed_silver, batch_scaled=True)]
    if fixed_silver or any(wallet['currency'] == 'bound_silver' for choice in choices for wallet in choice['wallets']):
        rule['wallet_capacity_checks'] = [bound_silver_capacity(audit['money_limits'])]
    return rule


def validate(progress):
    if type(progress) is not dict or progress.keys() - LIMITS.keys():
        raise ValueError('Invalid gift pity progress')
    for key, record in progress.items():
        if (type(record) is not list or len(record) != 2 or any(type(value) is not int for value in record)
                or not 0 <= record[0] < LIMITS[key] or not 0 <= record[1] <= 65535):
            raise ValueError('Invalid gift pity counter')


def draw(rule, batch, progress, randbelow):
    *bonus, pool = rule['weighted_draws']
    choices = pool['choices']
    pity = rule['pity_rules']
    milestones = rule.get('opening_milestones', False)
    targets = [choice for choice in choices if choice['drop_id'] in pity]
    counters = {drop: list(progress.get(str(drop), (0, 0))) for drop in pity}
    fixed = [(grant, batch) for grant in rule['grants']]
    items, outcomes, wallets = ([] if rule.get('fixed_suffix') else fixed), [], []
    if bonus:
        grants, results = draw_weighted(dict(grants=[], weighted_draws=bonus), batch, {}, randbelow)
        items.extend(grants)
        outcomes.extend(results)
    reward_counts = {choice['drop_id']: 0 for choice in choices} if len(pity) > 1 else None
    for _ in range(batch):
        choice = next((target for target in targets
                       if counters[target['drop_id']][0] + 1 == pity[target['drop_id']][0]
                       and (pity[target['drop_id']][1] or counters[target['drop_id']][1] == 0)), None)
        forced = choice is not None
        if choice is None:
            ticket = randbelow(pool['total_weight'])
            for choice in choices:
                if ticket < choice['weight']:
                    break
                ticket -= choice['weight']
        selected = choice['drop_id']
        for drop, (limit, cycle) in pity.items():
            misses, hits = counters[drop]
            if milestones:
                if forced and selected == drop:
                    counters[drop] = [0, 1]
                elif not hits:
                    counters[drop][0] = min(limit - 1, misses + 1)
            elif selected == drop:
                counters[drop] = [0, min(65535, hits + 1)]
            elif cycle or hits == 0:
                counters[drop][0] = min(limit - 1, misses + 1)
        if reward_counts is None:
            items.extend((grant, 1) for grant in choice['grants'])
        else:
            reward_counts[selected] += 1
        wallets.extend(choice['wallets'])
        outcomes.append(dict(control_id=pool['control_id'], drop_id=selected,
                             reward_id=choice['reward_id'], guaranteed=forced))
    if reward_counts is not None:
        # A 999-box batch can exceed the receipt line limit if every draw grants a physical item.
        for choice in choices:
            if count := reward_counts[choice['drop_id']]:
                items.extend((grant, count) for grant in choice['grants'])
    if rule.get('fixed_suffix'):items.extend(fixed)
    progress.update((str(drop), record) for drop, record in counters.items())
    return items, outcomes, wallets


def snapshot(progress, kind=PITY_TYPE):
    # Native 3C579D0 decodes two i32s and up to 300 (id, drop, reward) u16 triples.
    rows = sorted((int(key), *record) for key, record in progress.items()
                  if key not in OFFLINE_COUNTER_KEYS.values()) if kind == PITY_TYPE else []
    payload = struct.pack('>ii', kind, len(rows)) + b''.join(struct.pack('>HHH', *row) for row in rows)
    return response(SNAPSHOT, payload)


def query(inner, actor, progress):
    try:
        body = request_body(QUERY, inner)
    except ValueError:
        return []
    if len(body) != 4 or struct.unpack_from('>Q', inner, 16)[0] != actor:
        return []
    kind, = struct.unpack('>i', body)
    return [snapshot(progress, kind)] if kind in (1, 2, 3) else []
