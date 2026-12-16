"""两种原钱物/固定尾奖礼包的精确冻结注册。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/weighted_pity_bridge2_20261206.json'
SOURCE_SHA256 = '45f639913e3ddee071e30aa6a2b75af39962c35d20b851b90b2bf71d29c297ba'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Weighted/pity bridge original resources changed')
    return json.loads(raw)


def verify_source(row, audit, source_id):
    data = resources()
    key = str(source_id)
    if key not in data['sources'] or row != data['sources'][key]['row']:
        raise ValueError('Weighted/pity bridge original source changed')
    control_id = row['gift_drop_ctrl']
    controls = {r['id']: r for r in audit['controls']}
    expected = next(r for r in data['controls'] if r['id'] == control_id)
    if controls.get(control_id) != expected:
        raise ValueError('Weighted/pity bridge original control changed')
    drops = {r['id']: r for r in audit['drops']}
    for expected in data['drops']:
        if expected['id'] in controls[control_id]['drop_ids']:
            if drops.get(expected['id']) != expected or audit['rewards'].get(str(expected['reward_id'])) != data['rewards'][str(expected['reward_id'])]:
                raise ValueError('Weighted/pity bridge original drop/reward changed')
    for k, entry in data['original_items'].items():
        if audit['item_policies'].get(k) != entry['policy']:
            raise ValueError('Weighted/pity bridge original policy changed: ' + k)


def apply_rules(catalog):
    from gift_weighted_rules import compile_weighted
    from gift_pity_rules import compile_pool

    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit = dict(audit, item_policies=policies)
    for k, entry in data['original_items'].items():
        if items[k] != entry['item'] or policies[k] != entry['policy']:
            raise ValueError('Weighted/pity bridge original item changed: ' + k)
    if audit['money_limits'] != data['money_limits']:
        raise ValueError('Weighted/pity bridge original money limits changed')
    for k, entry in data['sources'].items():
        if rows[k] != entry['row']:
            raise ValueError('Weighted/pity bridge original source changed: ' + k)
        verify_source(rows[k], audit, int(k))
    rules = {'2491057': compile_weighted(rows['2491057'], items, audit, wallet_source=2491057)}
    p = data['pity_definition']
    rules['2490958'] = compile_pool(rows['2490958'], items, audit, p['control_id'], p['batch'],
        p['total_weight'], tuple(p['drop_ids']), {int(k): tuple(v) for k, v in p['pity'].items()},
        p['prefix'], [tuple(v) for v in p['fixed']], suffix=p['suffix'])
    if rules.keys() & catalog['items'].keys():
        raise ValueError('Weighted/pity bridge source already has a consumer')
    catalog['items'].update(rules)
    for k in rules:
        catalog['unsupported'].pop(k, None)
