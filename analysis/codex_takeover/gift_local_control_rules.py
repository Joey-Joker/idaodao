"""获批角色级控制计数；保留原池概率、互斥节点及完整奖励事务。"""
from collections import OrderedDict
from functools import cache
from hashlib import sha256
from pathlib import Path
import json
import math
import re

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/local_control49_resources_20261205.json'
SOURCE_SHA256 = '8b813a4000a0d316b5f1b2e4bd59469eefe882fcfaacde6e5d9251069b6de701'
MODE = 'local_role_controlled_cached_groups'
SAVE_VERSION = 281
CONTROL_IDS = frozenset(('103', '558', '559'))
SOURCE77 = ROOT / 'static/gifts/local_control77_resources_20261206.json'
SOURCE77_SHA256 = '1c375aedabf2fd741959d3bc70a553d202bc93aed54826f93e03179035d106ec'
SOURCE77_IDS = frozenset(('1000299', '1001551', '1001654', '1001878', '1090178', '1801186', '1801199', '1801212', '1801213', '1801214', '1801313', '1801567', '1801665', '2220180', '2220185', '2220186', '2220187', '2220188', '2220189', '2220197', '2220202', '2220203', '2220204', '2220209', '2220210', '2490926', '2490938', '2490955', '2490956', '2490961', '2490978', '2491000', '2491009', '2491016', '2491026', '2491047', '2491054', '2491055', '2491063', '2491068', '2491069', '2491072', '2491080', '2491105', '2491108', '2491112', '2491116', '2491121', '2491139', '2491146', '2491154', '2491156', '2491170', '2491184', '2491196', '2491200', '2491237', '2491238', '2491257', '2491275', '2491317', '2491324', '2491357', '2491365', '2491371', '2491405', '2491428', '2491475', '2491480', '2491491', '2491512', '2491516', '2491544', '2491560', '2491615', '3000327', '3000330'))
CONTROL77_IDS = frozenset(('240', '241', '242', '243', '244', '245', '246', '247', '248', '249', '250', '251', '252', '253', '254', '255', '256', '257', '258', '259', '261', '262', '273', '274', '275', '276', '277', '278', '279', '280', '281', '282', '283', '284', '285', '286', '287', '296', '297', '298', '299', '300', '301', '308', '313', '314', '316', '317', '318', '319', '320', '321', '322', '323', '324', '325', '326', '339', '340', '341', '343', '344', '352', '353', '354', '355', '356', '357', '358', '359', '360', '361', '363', '364', '365', '366', '367', '368', '369', '370', '381', '382', '383', '384', '385', '386', '387', '388', '389', '390', '391', '392', '399', '400', '401', '402', '403', '404', '405', '406', '407', '408', '409', '410', '411', '412', '413', '414', '415', '416', '417', '418', '419', '420', '421', '422', '423', '424', '425', '426', '427', '428', '429', '439', '440', '441', '442', '443', '447', '448', '449', '450', '451', '453', '551'))
from gift_offline_controlled_rules import CONTROL_IDS as CONTROL646_IDS
CONTROL_IDS = CONTROL_IDS | CONTROL77_IDS | CONTROL646_IDS
POLICY_FIELDS = ('binding', 'expire_type', 'expire_duration', 'expire_type2',
                 'expire_duration2', 'expire_cron_bytes', 'expire_cron2_bytes', 'count_limit_id')
RANDOM = re.compile(r'\s*LuaActorUseRandomBox\(\s*(\d+)\s*\)\s*;?\s*')
LEVEL_TAIL = re.compile(r'(.+?)\s+if CheckActorMinLevel\((160)\) then (AddGoods\(\d+,\d+\)) end')


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Local control49 original resources changed')
    data = json.loads(raw)
    if (data['schema'] != 'local-control49-original-resource-v1'
            or data['local_policy']['status'] != 'approved_local_policy'
            or data['local_policy']['original_server_equivalence'] is not False
            or data['local_policy']['control_ids'] != [103, 558, 559]):
        raise ValueError('Local control49 policy changed')
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original local-control source projection changed:' + key)
    for key, entry in data['original_items'].items():
        if (items[key] != entry['item'] or any(policies[key][f] != entry['policy'][f] for f in POLICY_FIELDS)):
            raise ValueError('Original local-control item or policy changed:' + key)
    return data


def validate(progress):
    if type(progress) is not dict or progress.keys() - CONTROL_IDS:
        raise ValueError('Invalid local drop control identities')
    for record in progress.values():
        if (type(record) is not dict or set(record) != {'attempts', 'hits'}
                or any(type(v) is not int for v in record.values())
                or not 1 <= record['attempts'] < 2**63
                or not 0 <= record['hits'] <= record['attempts']):
            raise ValueError('Invalid cumulative local drop control counters')


def _probability(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('Invalid original local-control probability')
    n, d = value.as_integer_ratio()
    return dict(numerator=n, denominator=d)


def _pool(pool, data):
    pid = pool['m_nId']
    if (pool['m_eGroupType'] or pool['m_fPosibility'] != 1 or pool['m_enDispatchMode']
            or (pool['m_fDispatchParam1'], pool['m_fDispatchParam2']) != (1, 1)
            or pool['m_ePracticePlayType'] != -1 or pool['m_iActivityArray']
            or pool['m_training_nodrop'] or pool['m_bNeedCheckPickCondion']
            or pool['is_limitplay'] != (4 if pid == 6915 else 0)):
        raise ValueError('Unapproved local-control root semantics')
    groups = []
    for pi, parcel in enumerate(pool['m_vecNpcDropParcels']):
        if (parcel['m_eDurationType'] or parcel['m_fPosibility'] != 1
                or parcel['m_nEntityID'] != (0 if pid == 6915 else 30202037)
                or parcel['m_enParcelType'] or parcel['m_nItemGroupListId']):
            raise ValueError('Unrecovered local-control parcel semantics')
        for gi, group in enumerate(parcel['m_vecNpcDropItemGroups']):
            control = group['m_nDropCtrlId']
            if (group['m_nRound'] != 1 or group['m_nItemListId'] or group['m_bPracticePlayDeco']
                    or group['m_iMinSvrLevel'] or group['m_iMaxSvrLevel']
                    or control not in (0, 103) or control and (pid, pi, gi) != (6915, 0, 1)):
                raise ValueError('Unapproved local-control item group')
            bound = pool['m_bBound'] or parcel['m_bBound'] or group['m_bBound']
            choices = []
            for ii, node in enumerate(group['m_vecNpcDropItems']):
                cid, tid = node['m_nIndepDropCtrlId'], node['m_nItemId']
                count, ext, kind = node['m_nCount'], node['m_nExtCount'], node['m_enType']
                if (cid not in (0, 558, 559) or cid and pid == 6915 or node['m_nWeight'] <= 0
                        or any(node[f] for f in ('m_nValueLevelMin', 'm_nValueLevelMax', 'm_eEquipPosition', 'm_eEquipType'))):
                    raise ValueError('Unapproved local-control reward node')
                choice = dict(index=ii, weight=node['m_nWeight'], control_id=cid, grants=[])
                if kind == 2:
                    if tid or ext or node['m_enMoneyType'] not in (0, 1, 3) or not 1 <= count < 2**31:
                        raise ValueError('Unrecovered local-control currency node')
                    choice['wallet_grants'] = [dict(currency={0:'silver',1:'bound_silver',3:'bound_points'}[node['m_enMoneyType']], count=count)]
                else:
                    if kind not in (0, 1) or not 1 <= count <= 65535 or not 0 <= ext <= 65535 - count:
                        raise ValueError('Invalid original local-control reward quantity')
                    entry = data['original_items'][str(tid)]
                    if entry['item']['kind'] != ('normal' if kind == 0 else 'equipment'):
                        raise ValueError('Original local-control reward kind changed')
                    item_bound = bound or node['m_bBound']
                    binding = entry['policy']['binding']
                    if (any(p[f] for p in (pool, group) for f in ('m_iBoundSvrLevel','m_iBoundSealLevel'))
                            and not (item_bound or binding == 2)):
                        raise ValueError('Unrecovered local-control conditional binding')
                    grant = dict(template_id=tid, count=count, bound=item_bound, binding=binding)
                    if ext:
                        grant['random_count'] = ext
                    choice['grants'] = [grant]
                choices.append(choice)
            if not choices:
                raise ValueError('Empty original local-control group')
            controls = sorted(({control} if control else set()) | {c['control_id'] for c in choices if c['control_id']})
            groups.append(dict(parcel_index=pi, group_index=gi, probability=_probability(group['m_fPosibility']),
                               rounds=group['m_nRound'], control_id=control, control_ids=controls,
                               total_weight=sum(c['weight'] for c in choices), choices=choices))
    return dict(pool_id=pid, groups=groups, original_limitplay=pool['is_limitplay'])


def _compile(row, script, data):
    from gift_catalog import compile_row
    from gift_simple_rules import CALL, compile_simple
    items = {k:v['item'] for k,v in data['original_items'].items()}
    bindings = {int(k):v['policy']['binding'] for k,v in data['original_items'].items()}
    fixed, pools, offset = [], [], 0
    while offset < len(script):
        call = CALL.match(script, offset)
        if call:
            fixed.append(call[0].strip().rstrip(';')); offset = call.end()
            continue
        call = RANDOM.match(script, offset)
        if call is None:
            raise ValueError('Incomplete original local-control script')
        pools.append(_pool(data['pools'][call[1]]['row'], data))
        offset = call.end()
    if not pools:
        raise ValueError('Missing original local-control pool call')
    batch_script = row['other_batch_effect']
    if batch_script and not (row['id'] == 1001692 and batch_script == 'LuaActorBatchUseRandomBox(6915)'):
        raise ValueError('Unrecovered local-control batch script')
    source = dict(row, other_batch_effect='')
    if fixed:
        rule = compile_simple(dict(source, other_effect=';'.join(fixed)), items, bindings, money_limits=data['money_limits'])
    else:
        first = pools[0]['groups'][0]['choices'][0]['grants'][0]
        literal = f'AddGoods({first["template_id"]},{first["count"]},{str(first["bound"]).lower()})'
        rule = compile_row(dict(source, other_effect=literal), items, bindings)
        rule['grants'] = []
    rule.update(mode=MODE, script=row['other_effect'], batch_script=batch_script,
                batch_max=row['batch_max'], cached_pools=pools,
                local_control_policy=data['local_policy']['policy'])
    cached_wallets = [g for pool in pools for group in pool['groups'] for c in group['choices'] for g in c.get('wallet_grants', [])]
    if cached_wallets:
        from gift_simple_rules import bound_silver_capacity
        rule['cached_wallets'] = cached_wallets
        if any(g['currency'] == 'bound_silver' for g in cached_wallets):
            rule.setdefault('wallet_capacity_checks', []).append(bound_silver_capacity(data['money_limits']))
    return rule


def compile_source(key, data):
    row = data['sources'][key]['row']
    tail = LEVEL_TAIL.fullmatch(row['other_effect'])
    if tail:
        if key not in ('1002644', '1002664'):
            raise ValueError('Unknown local-control level tail')
        prefix, level, reward = tail.groups()
        low = _compile(row, prefix, data)
        high = _compile(row, prefix + ';' + reward, data)
        return dict(low, level_variants=[dict(min_level=0, max_level=int(level)-1, rule=low),
                                        dict(min_level=int(level), max_level=255, rule=high)])
    return _compile(row, row['other_effect'], data)


@cache
def resources77():
    raw = SOURCE77.read_bytes()
    if sha256(raw).hexdigest() != SOURCE77_SHA256:
        raise ValueError('Local control77 frozen resources changed')
    data = json.loads(raw)
    policy = data['local_policy']
    if (data['schema'] != 'local-control77-original-resource-v1'
            or policy['status'] != 'approved_local_policy' or policy['approved'] is not True
            or policy['original_server_equivalence'] is not False
            or set(data['sources']) != SOURCE77_IDS
            or set(policy['source_ids']) != SOURCE77_IDS
            or {str(cid) for cid in policy['control_ids']} != CONTROL77_IDS):
        raise ValueError('Local control77 approved scope changed')
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original local-control77 source changed:' + key)
    for key, entry in data['original_items'].items():
        if items[key] != entry['item'] or policies[key] != entry['policy']:
            raise ValueError('Original local-control77 item or policy changed:' + key)
    return data


def _approved_pool77(original):
    from copy import deepcopy
    pool = deepcopy(original)
    if pool['is_limitplay'] not in (0, 4, 24, 25):
        raise ValueError('Unapproved local-control77 limitplay')
    pool['is_limitplay'] = 0
    for parcel in pool['m_vecNpcDropParcels']:
        for group in parcel['m_vecNpcDropItemGroups']:
            cid = group['m_nDropCtrlId']
            if cid and str(cid) not in CONTROL77_IDS:
                raise ValueError('Unapproved local-control77 group control')
            group['m_nDropCtrlId'] = 0
            for node in group['m_vecNpcDropItems']:
                cid = node['m_nIndepDropCtrlId']
                if cid and str(cid) not in CONTROL77_IDS:
                    raise ValueError('Unapproved local-control77 node control')
                node['m_nIndepDropCtrlId'] = 0
    return pool


def compile_source77(key, data):
    from gift_cached_random_rules import compile_cached, LIFETIME
    from native_item_lifetime import rules as lifetime_rules
    if key not in SOURCE77_IDS:
        raise ValueError('Unapproved local-control77 source')
    entry = data['sources'][key]
    items = {k: v['item'] for k, v in data['original_items'].items()}
    policies = {k: v['policy'] for k, v in data['original_items'].items()}
    lifetimes = lifetime_rules()
    restored = {k: {f: policies[k][f] for f in LIFETIME if f != 'count_limit_id'}
                for k in lifetimes if k in policies}
    decoded = {pid: _approved_pool77(data['pools'][str(pid)]['row']) for pid in entry['pool_ids']}
    audit = dict(item_policies=policies, money_limits=data['money_limits'], npc_drop_client=dict(matches=[]))
    rule = compile_cached(entry['row'], items, audit, decoded_pools=decoded, restored_lifetimes=restored)
    for pool in rule['cached_pools']:
        original = data['pools'][str(pool['pool_id'])]['row']
        pool['original_limitplay'] = original['is_limitplay']
        for group in pool['groups']:
            old = original['m_vecNpcDropParcels'][group['parcel_index']]['m_vecNpcDropItemGroups'][group['group_index']]
            group['control_id'] = old['m_nDropCtrlId']
            for choice in group['choices']:
                choice['control_id'] = old['m_vecNpcDropItems'][choice['index']]['m_nIndepDropCtrlId']
            group['control_ids'] = sorted(({group['control_id']} | {c['control_id'] for c in group['choices']}) - {0})
    rule.update(mode=MODE, batch_script=entry['row']['other_batch_effect'],
                local_control_policy=data['local_policy']['schema'])
    return rule


def apply_rules(catalog):
    data = resources()
    rules = {key:compile_source(key, data) for key in data['sources']}
    data77 = resources77()
    rules.update((key, compile_source77(key, data77)) for key in data77['sources'])
    if set(rules) & catalog['items'].keys():
        raise ValueError('Local-control sources already have an existing consumer')
    catalog['items'].update(rules)
    for key in rules:
        catalog['unsupported'].pop(key, None)


def draw(row, batch, progress, randbelow):
    planned = [(g, batch) for g in row['grants']]
    outcomes, wallets = [], []
    for _ in range(batch):
        for pool in row['cached_pools']:
            for group in pool['groups']:
                for cid in group['control_ids']:
                    progress.setdefault(str(cid), dict(attempts=0, hits=0))['attempts'] += group['rounds']
                chance = group['probability']; n, d = chance['numerator'], chance['denominator']
                if n == 0 or n < d and randbelow(d) >= n:
                    continue
                for _ in range(group['rounds']):
                    ticket = randbelow(group['total_weight'])
                    for choice in group['choices']:
                        if ticket < choice['weight']:
                            break
                        ticket -= choice['weight']
                    for cid in {group['control_id'], choice['control_id']} - {0}:
                        progress[str(cid)]['hits'] += 1
                    for grant in choice['grants']:
                        if grant.get('random_count'):
                            grant = dict(grant, count=grant['count'] + randbelow(grant['random_count'] + 1))
                        planned.append((grant, 1))
                    wallets.extend(choice.get('wallet_grants', []))
                    outcomes.append(dict(pool_id=pool['pool_id'], parcel_index=group['parcel_index'],
                                         group_index=group['group_index'], item_index=choice['index']))
    merged = OrderedDict()
    for grant, quantity in planned:
        key = json.dumps(grant, sort_keys=True)
        if key not in merged:
            merged[key] = [grant, 0]
        merged[key][1] += quantity
    return list(merged.values()), outcomes, wallets
