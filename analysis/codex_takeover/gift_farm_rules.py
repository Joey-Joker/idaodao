"""收获与风水礼的独立阈值抽取，复用既有物品及钱包原子事务。"""
from hashlib import sha256
import json
from pathlib import Path
import re

from gift_catalog import reward_grants
from gift_simple_rules import bound_silver_capacity, compile_simple

ROOT = Path(__file__).resolve().parent
DEFINITIONS = {
    40102053: '0c2af326a308edbeb6f3817e4265a070087babf2befb0c7c6b6954c636605e2a',
    40102056: '00fd39d9cc6ab9e047d6fb696c00064903a561e0b2c4d50c06c2314ec5f832cd',
    40102059: 'a723c2a035e711206990e320f21933724c585f5e2cafe463ce975083de726204',
    40102062: 'ae537523d52d7aa6d8b5e3c048e8995fee36a9a58237c3d730e412a9fb604c1f',
    40102065: 'a204266f2a89831202d8fecad4ed4c32502512fb7bb3d4b2742b82edd10fa4cb',
    40102068: '56613052d67fcb6c617c9cda144a4cd0bf4aa864ea6fea17483248af819cfc46',
    40102071: 'acfaf7e18ce0c584c6e455ecde4e84ca6464914e664880ea0f3868b6533ef7c9',
    40102074: 'e0138be03ee095dfaf29cc110d62f6cdec846d568a564284489af63acb9a17b8',
    40102085: '9d4fa06aa9310f9c5f5a49aa8063604c3d622f5697830fcf391e513bbfa61577',
    40102086: 'fbf2c30d03a4eb1df79c788b4d322e2baad499bae73b871b14622bb20c3facd5',
    40102088: '9c0123b6a687a9713d4c9d12437cfe1209319490da5b38690e500cecaa62ac75',
    40103018: 'b4a1b5adf1c01a1041391cf2623aab687c35bf93c99802377c3c5fb94bb3c390',
    40103019: '56f768b1f4f9479b7c3df367ab873a55ca843f464ca9664bfecbd4e4c43fd4f7',
    40103021: '55d567995fefe0f5f167c5da78bbe8baba081a600132b0ce013484a2b3334a4c',
    40103022: 'e89570011799550e174ed8db27712ee1bd22c3a066ef7d63ff854d5eea8b00f8',
    40103024: 'fd967cc712b1ac9d94ba9a200f39ef1e0f0461405fa87cddc0aea09fba487681',
    40103025: '21355c31a9292522ef125e1fe05b2a9e81287926fd14c8f7eee99ac450d1e8b6',
    40103027: 'a5831a6ea36a5792ae1cad5c6b19895e3ec03f6d80106b11877f00012dcada65',
    40103028: '466f3f0f737f3674194661324514ed5322b5472cdb485fc54ddbd3134bdf25b2',
}
ASSIGN = re.compile(r'(?:local\s+)?a\s*=\s*LuaRandomInt\((\d+)\)\s*')
BRANCH = re.compile(r'(if|elseif)\s+a\s*<=\s*(\d+)\s+then\s*|\b(else)\s*')
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron_bytes', 'expire_cron2_bytes', 'count_limit_id')


def compile_farm(row, items, audit, *, definition_sha256=None):
    digest = sha256(json.dumps(row, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if digest != (DEFINITIONS[row['id']] if definition_sha256 is None else definition_sha256):
        raise ValueError('Original farm gift definition changed')
    policies = audit['item_policies']
    bindings = {int(k): v['binding'] for k, v in policies.items()}
    script = row['other_effect']
    draws = list(ASSIGN.finditer(script))
    prefix = script[:draws[0].start()]

    def body_rule(body):
        result = compile_simple(dict(row, other_effect=body or f'AddGoods({row["id"]},1)'),
                                items, bindings, money_limits=audit['money_limits'])
        if not body:
            result['grants'] = []
        return result

    rule = body_rule(prefix.strip())
    groups = []
    possible_wallets = []
    for index, draw in enumerate(draws):
        size = int(draw[1])
        body = script[draw.end():draws[index + 1].start() if index + 1 < len(draws) else len(script)].strip()
        if not body.endswith('end'):
            raise ValueError('Incomplete farm threshold block')
        body = body[:-3].strip()
        branches = list(BRANCH.finditer(body))
        if not branches or branches[0].start() or branches[0][1] != 'if':
            raise ValueError('Invalid farm threshold block')
        choices = []
        start = 0
        for bi, branch in enumerate(branches):
            end = size if branch[3] else min(size, int(branch[2]) + 1)
            if not start < end <= size:
                raise ValueError('Invalid farm threshold interval')
            branch_body = body[branch.end():branches[bi + 1].start() if bi + 1 < len(branches) else len(body)].strip()
            outcome = body_rule(branch_body)
            choices.append(dict(index=bi, weight=end - start, grants=outcome['grants'],
                                wallet_grants=outcome['wallet_grants']))
            possible_wallets.extend(outcome['wallet_grants'])
            start = end
        if start < size:
            choices.append(dict(index=len(choices), weight=size - start, grants=[], wallet_grants=[]))
        groups.append(dict(parcel_index=0, group_index=index, probability=dict(numerator=1, denominator=1),
                           rounds=1, total_weight=size, choices=choices))
    rule.update(script=script, mode='native_cached_random', batch_max=1,
                cached_pools=[dict(pool_id=0, groups=groups)],
                policy='Complete original independent farm thresholds use the established local LuaRandomInt(n) range 0..n-1. Pool 0 denotes literal script branches, not an original NPC drop pool; no historical server RNG is claimed.')
    required = {str(row['id']), *(str(g['template_id']) for g in reward_grants(rule))}
    if any(policies[k][f] for k in required for f in LIFETIME):
        raise ValueError('Unrecovered farm reward lifetime or use limit')
    if any(g['currency'] == 'bound_silver' for g in [*rule['wallet_grants'], *possible_wallets]):
        rule['wallet_capacity_checks'] = [bound_silver_capacity(audit['money_limits'])]
    if possible_wallets:
        rule['cached_wallets'] = possible_wallets
    return rule


def apply_rules(doc):
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies'] = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for tid in DEFINITIONS:
        key = str(tid)
        doc['items'][key] = compile_farm(rows[key], items, audit)
        doc['unsupported'].pop(key, None)
