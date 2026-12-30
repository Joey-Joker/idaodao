"""Register the source-frozen ordinary random subset of the approved offline policy."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_policy_random15_20261206.json'
SOURCE_SHA256 = 'd18e4f410c5755f9d62900e1af645f96fefcfeddee9563fa8b8f05f7bfbdc865'


def apply_rules(catalog):
    from gift_cached_random_rules import (CLIENT_POOL_SOURCE, CLIENT_POLICY_SOURCE,
        CLIENT_POOL_SHA256, CLIENT_POLICY_SHA256, LIFETIME, compile_cached)
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes
    from gift_inventory_rules import resources as inventory_resources

    raw = SOURCE.read_bytes()
    pool_raw = CLIENT_POOL_SOURCE.read_bytes()
    policy_raw = CLIENT_POLICY_SOURCE.read_bytes()
    if (hashlib.sha256(raw).hexdigest() != SOURCE_SHA256
            or hashlib.sha256(pool_raw).hexdigest() != CLIENT_POOL_SHA256
            or hashlib.sha256(policy_raw).hexdigest() != CLIENT_POLICY_SHA256):
        raise ValueError('Frozen offline gift batch resources changed')
    batch = json.loads(raw)['items']
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads(policy_raw)
    items.update({key: {'kind': policy['kind']} for key, policy in policies.items() if key not in items})
    pools = {pool['m_nId']: dict(pool, is_limitplay=0) for pool in json.loads(pool_raw)}
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies'] = policies
    audit['npc_drop_client']['matches'] = []
    restored = {key: {field: row[field] or 0 for field in LIFETIME[:-1]}
                for key, row in lifetime_rules().items()}
    limits = dict(inventory_resources()['item_use_limits'])
    limits.update({key: row['id'] for key, row in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key): value for key, value in limits.items()}
    compiled_batch = {}
    for key, frozen in batch.items():
        if rows[key] != frozen['item']:
            raise ValueError(f'Original offline random gift source changed: {key}')
        compiled = compile_cached(rows[key], items, audit, decoded_pools=pools,
                                  restored_lifetimes=restored, restored_use_limits=limits,
                                  allow_random_counts=True)
        if [pool['pool_id'] for pool in compiled['cached_pools']] != frozen['pool_ids']:
            raise ValueError(f'Original offline random gift pools changed: {key}')
        compiled_batch[key] = compiled
    catalog['items'].update(compiled_batch)
    for key in compiled_batch:
        catalog['unsupported'].pop(key, None)
