"""646批准范围的原掉落池；沿用本地阶梯权重和保底事务契约。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_drop10_20261207.json'
SOURCE_SHA256 = '09f12bbdd6e869e0ade8f83f59c78d8e1b4832f76d0c631b9ee7b838343dc8a4'
MODE = 'offline_original_drop_pool'
SOURCE_IDS = (1801152, 1801153, 1801155, 1801158, 1801454, 2220432, 2491510, 2491521, 3330899, 3330900)


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen offline drop batch changed')
    return json.loads(raw)


def compile_source(key, data):
    from gift_catalog import compile_row
    from gift_generic_batch_rules import fashion_ownership
    from gift_simple_rules import CALL, MONEY
    from gift_weighted_rules import DROP, LOOP, OTHER_REWARDS

    if key not in data['enabled_sources']:
        raise ValueError('Original fixed reward and random script join unresolved: ' + key)
    row = data['sources'][key]['row']
    items = {k: v['item'] for k, v in data['original_items'].items()}
    bindings = {int(k): v['policy']['binding'] for k, v in data['original_items'].items()}
    offset, draws, wallets, virtual = 0, [], [], []
    fixed_grants, fixed_virtual = [], []
    if row['reward_id']:
        reward = data['extra_common_rewards'][str(row['reward_id'])]['decoded_original_20_fields']
        if reward['m_nId'] != row['reward_id'] or any(reward[field] for field in (
                'm_nFriendlyValue', 'm_eFriendlyValueOpType', 'm_iFriendlyValueOpId', 'm_nXiuwei',
                'm_nTitleIdArray', 'm_nAchvIdArray', 'm_nForceIdArray', 'm_nForcePointArray',
                'm_nTongXinExp', 'm_nMentorPointForAllMaster', 'm_nScoreTypeArray',
                'm_nScoreNumArray', 'm_bNeedNotify')):
            raise ValueError('Unrecovered fixed common reward side effect')
        for tid, count, flag in zip(reward['m_nItemIdArray'], reward['m_nItemNumArray'],
                                    reward['m_nItemBindArray'], strict=True):
            if flag not in (0, 1):
                raise ValueError('Unknown fixed common reward binding')
            fixed_grants.append(dict(template_id=tid, count=count, bound=bool(flag), binding=bindings[tid]))
            fixed_virtual.append(f'AddGoods({tid},{count},{str(bool(flag)).lower()})')
        for kind, count in zip(reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray'], strict=True):
            if kind not in MONEY:
                raise ValueError('Unknown fixed common reward currency')
            wallets.append(dict(currency=MONEY[kind], count=count, batch_scaled=True))
    script = row['other_effect']
    while offset < len(script):
        money = CALL.match(script, offset)
        if money is not None:
            fn, kind, amount, scale, bound = money.groups()
            if fn != 'LuaAddActorMoney' or int(kind) not in MONEY or bound != 'true' or not scale:
                raise ValueError('Unrecovered original drop money statement')
            wallets.append(dict(currency=MONEY[int(kind)], count=int(amount), batch_scaled=True))
            offset = money.end()
            continue
        call = LOOP.match(script, offset)
        scaled = call is not None
        if call is None:
            call = DROP.match(script, offset)
        if call is None:
            raise ValueError('Unparsed original drop statement')
        cid = str(int(call[1]))
        offset = call.end()
        original = data['controls'][cid]
        control = original['original_control']
        if control['type'] not in (1, 2, 3, 5) or control['put_back_refresh']:
            raise ValueError('Unrecovered original drop root')
        choices = []
        for drop in original['original_drops']:
            if (drop['type'] not in {1: (0,), 2: (0, 2), 3: (0, 3), 5: (0, 4)}[control['type']]
                    or drop['prob'] <= 0 or any(drop[f] for f in
                    ('expired', 'limit_type', 'limit_level_intervals', 'limit_reward_ids'))):
                raise ValueError('Unrecovered original drop branch')
            reward = original['original_common_rewards'][str(drop['reward_id'])]
            if any(reward[f] for f in OTHER_REWARDS if f not in ('money_types', 'money_counts')):
                raise ValueError('Unrecovered original common-reward side effect')
            grants = []
            for tid, count, flag in zip(reward['item_ids'], reward['item_counts'], reward['item_bind'], strict=True):
                if flag not in (0, 1):
                    raise ValueError('Unknown original drop binding')
                grants.append(dict(template_id=tid, count=count, bound=bool(flag), binding=bindings[tid]))
                virtual.append(f'AddGoods({tid},{count},{str(bool(flag)).lower()})')
            money_grants = [dict(currency=MONEY[kind], count=count) for kind, count in
                            zip(reward['money_types'], reward['money_counts'], strict=True)]
            choice = dict(drop_id=drop['id'], reward_id=drop['reward_id'], weight=drop['prob'],
                          grants=grants, wallet_grants=money_grants, guarantee=drop['guarantee_num'],
                          cycle=bool(drop['guarantee_cycle']),
                          once=drop['type'] == 2 or bool(drop['generic_not_put_back']))
            step = [drop[f] for f in ('step_left', 'step_right', 'step_length', 'step_inc_prob')]
            if any(step):
                left, right, length, increment = step
                if not 0 <= left < right or length <= 0 or increment < 0:
                    raise ValueError('Invalid original drop step')
                choice['weight_step'] = step
            if choice['once'] and (wardrobe := fashion_ownership(grants)):
                choice['wardrobe'] = wardrobe
            choices.append(choice)
        if [c['drop_id'] for c in choices] != control['drop_ids']:
            raise ValueError('Original drop order changed')
        draws.append(dict(control_id=int(cid), batch_scaled=scaled, choices=choices,
                          total_weight=sum(c['weight'] for c in choices)))
    if row['gift_drop_ctrl'] != draws[0]['control_id']:
        raise ValueError('Original primary control changed')
    virtual.extend(fixed_virtual)
    rule = compile_row(dict(row, other_effect=';'.join(virtual), gift_drop_ctrl=0, reward_id=0), items, bindings)
    compiled_fixed_grants = rule['grants'][-len(fixed_grants):] if fixed_grants else []
    currencies = {w['currency'] for w in wallets}
    currencies.update(w['currency'] for d in draws for c in d['choices'] for w in c['wallet_grants'])
    rule.update(mode=MODE, script=script, grants=compiled_fixed_grants, batch_max=row['batch_max'], weighted_draws=draws,
                wallet_grants=wallets, wallet_capacity_checks=[data['capacity_checks'][k] for k in sorted(currencies)],
                policy=data['local_execution_contract'])
    return rule


@cache
def rules():
    data = resources()
    compiled = {key: compile_source(key, data) for key in data['enabled_sources']}
    if compiled != data['expected_rules']:
        raise ValueError('Offline drop compiled contract changed')
    return compiled


def apply_rules(catalog):
    from gift_simple_rules import bound_silver_capacity, qingmei_capacity

    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    controls = {str(v['id']): v for v in audit['controls']}
    drops = {v['id']: v for v in audit['drops']}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original offline drop source changed: ' + key)
    for key, entry in data['original_items'].items():
        if items[key] != entry['item'] or policies[key] != entry['policy']:
            raise ValueError('Original offline drop item policy changed: ' + key)
    for key, entry in data['controls'].items():
        if controls[key] != entry['original_control']:
            raise ValueError('Original offline drop control changed: ' + key)
        for drop in entry['original_drops']:
            if drops[drop['id']] != drop or audit['rewards'][str(drop['reward_id'])] != entry['original_common_rewards'][str(drop['reward_id'])]:
                raise ValueError('Original offline drop reward changed: ' + str(drop['id']))
    if data['capacity_checks'] != dict(bound_silver=bound_silver_capacity(audit['money_limits']),
                                       qingmei_tokens=qingmei_capacity(audit['money_limits'])):
        raise ValueError('Original offline drop money capacities changed')
    compiled = rules()
    if compiled.keys() & catalog['items'].keys():
        raise ValueError('Offline drop source already has a consumer')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)


@cache
def progress_definitions():
    data = resources()
    cids = {cid for key in data['enabled_sources'] for cid in data['sources'][key]['control_ids']}
    return {str(cid): data['controls'][str(cid)]['original_drops'] for cid in cids}


def validate_progress(progress):
    """校验本批在既有gift_generic中的独立控制，再交回原校验器。"""
    if type(progress) is not dict:
        raise ValueError('Invalid offline drop progress')
    definitions = progress_definitions()
    for key in progress.keys() & definitions.keys():
        value = progress[key]
        if type(value) is not dict or set(value) != {'opened', 'received', 'counters'}:
            raise ValueError('Invalid offline drop control state')
        opened, received, counters = value['opened'], value['received'], value['counters']
        once = {d['id'] for d in definitions[key] if d['type'] == 2 or d['generic_not_put_back']}
        repeat = {str(d['id']): d['guarantee_num'] for d in definitions[key]
                  if d['type'] == 4 and not d['generic_not_put_back'] and d['guarantee_num']}
        if (type(opened) is not int or not 1 <= opened < 2**63 or type(received) is not list
                or any(type(d) is not int or d not in once for d in received)
                or len(set(received)) != len(received) or len(received) > opened
                or type(counters) is not dict or counters.keys() != repeat.keys()):
            raise ValueError('Invalid offline drop opening identities')
        for did, pair in counters.items():
            if (type(pair) is not list or len(pair) != 2 or any(type(n) is not int for n in pair)
                    or not 0 <= pair[0] < repeat[did] or pair[0] > opened
                    or not 0 <= pair[1] <= min(opened, 65535)):
                raise ValueError('Invalid offline repeatable drop counter')
    return {k: v for k, v in progress.items() if k not in definitions}


def draw(rule, batch, state, randbelow):
    from gift_generic_rules import weight_at
    from native_purchase_store import MAX_LINES, PurchaseError

    planned = [(grant, batch) for grant in rule['grants']]
    outcomes, wallets = [], []
    held = {item.template_id for item in (*state.items, *state.equipped)}
    for pool in rule['weighted_draws']:
        repeat = {str(c['drop_id']): c for c in pool['choices'] if c['guarantee'] and not c['once']}
        progress = state.gift_generic.setdefault(str(pool['control_id']),
                    dict(opened=0, received=[], counters={did: [0, 0] for did in repeat}))
        received = set(progress['received'])
        for _ in range(batch if pool['batch_scaled'] else 1):
            opening = progress['opened'] + 1
            if opening >= 2**63:
                raise PurchaseError('offline_drop_opening_overflow')
            choices = [c for c in pool['choices'] if c['drop_id'] not in received and not (
                'wardrobe' in c and all(tid in held or any(state.fashion_owned.get(fid) == 0 for fid in fids)
                                       for tid, fids in c['wardrobe']))]
            if not choices:
                raise PurchaseError('nonrepeat_fashions_exhausted')
            due = []
            for choice in choices:
                if not choice['guarantee']:
                    continue
                if choice['once']:
                    ready = opening >= choice['guarantee']
                else:
                    misses, hits = progress['counters'][str(choice['drop_id'])]
                    ready = misses + 1 >= choice['guarantee'] and (choice['cycle'] or hits == 0)
                if ready:
                    due.append(choice)
            if due:
                selected = min(due, key=lambda c: c['guarantee'])
            else:
                weights = [weight_at(c, opening) for c in choices]
                ticket = randbelow(sum(weights))
                for selected, weight in zip(choices, weights, strict=True):
                    if ticket < weight:
                        break
                    ticket -= weight
            progress['opened'] = opening
            if selected['once']:
                received.add(selected['drop_id'])
                progress['received'].append(selected['drop_id'])
            for did, choice in repeat.items():
                misses, hits = progress['counters'][did]
                if selected['drop_id'] == int(did):
                    progress['counters'][did] = [0, min(65535, hits + 1)]
                elif choice['cycle'] or hits == 0:
                    progress['counters'][did][0] = min(choice['guarantee'] - 1, misses + 1)
            planned.extend((g, 1) for g in selected['grants'])
            wallets.extend(dict(w) for w in selected['wallet_grants'])
            outcomes.append(dict(control_id=pool['control_id'], drop_id=selected['drop_id'],
                                 reward_id=selected['reward_id'], opening=opening, guaranteed=bool(due)))
    if len(planned) > MAX_LINES:
        merged = {}
        for grant, quantity in planned:
            key = json.dumps(grant, sort_keys=True)
            if key in merged:
                merged[key][1] += quantity
            else:
                merged[key] = [grant, quantity]
        planned = [(g, min(65535, n - start)) for g, n in merged.values() for start in range(0, n, 65535)]
    return planned, outcomes, wallets
