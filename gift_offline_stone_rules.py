"""用户授权的三种溟泉石母本地递增概率规则。"""
import hashlib
import json
from pathlib import Path

from gift_catalog import compile_row


ROOT = Path(__file__).resolve().parent
SOURCES = {19231: 19301, 19232: 19302, 19724: 19303}
POLICY_SOURCE = Path('static/mall/general_item_resources_20261112/normal_item_policy_rows.json')
POLICY_SHA256 = '9746cced4056874bf642e378a6d5e40544136a914b922ea6335bde55bdce7bd0'
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron', 'expire_cron2', 'count_limit_id')
POLICY = (
    '用户授权本地规则：原5个奖励分支定义为稀有，1个奖励分支定义为普通；'
    '稀有初始5%，每次未中增加5个百分点，第20次必出，命中后清零。'
    '各源独立持久化，同请求重放不推进；替代原LuaRandomInt分支概率，'
    '不声称复现原端点或分布。choice_id=1为稀有5个，choice_id=2为普通1个。'
)


def apply_rules(catalog):
    from offline_gift_probability import COUNTER_KEYS, MODE

    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    raw = (ROOT / POLICY_SOURCE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != POLICY_SHA256:
        raise ValueError('Original stone item policy evidence changed')
    policies = json.loads(raw)
    required = {*SOURCES, *SOURCES.values()}
    for tid in required:
        policy = policies[str(tid)]
        if policy['binding'] != 0 or any(policy[field] for field in LIFETIME):
            raise ValueError(f'Unexpected stone binding, lifetime or use limit: {tid}')
    bindings = {tid: policies[str(tid)]['binding'] for tid in required}
    rules = {}
    for source, target in SOURCES.items():
        row = rows[str(source)]
        script = (f'local a = LuaRandomInt(100) if a<=10 then AddGoods({target},5) '
                  f'elseif a<=100 then AddGoods({target},1) end')
        if (row['other_effect'] != script or
                (row['min_level'], row['max_level'], row['batch_max'],
                 row['cooldown'], row['active_open']) != (120, 0, 1, 0, 0)):
            raise ValueError(f'Unexpected original stone script or use limits: {source}')
        rule = compile_row(dict(row, other_effect=f'AddGoods({target},5);AddGoods({target},1)'),
                           items, bindings)
        rare, ordinary = rule.pop('grants')
        rule.update(script=script, mode=MODE, progress_key=COUNTER_KEYS[source],
                    batch_max=row['batch_max'], grants=[], wallet_grants=[],
                    progressive_choices=[
                        dict(choice_id=1, weight=1, rare=True, grants=[rare], wallets=[]),
                        dict(choice_id=2, weight=1, rare=False, grants=[ordinary], wallets=[])],
                    policy=POLICY)
        rules[str(source)] = rule
    catalog['items'].update(rules)
    for key in rules:
        catalog['unsupported'].pop(key, None)
