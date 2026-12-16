"""红叶秘匣：沿用本地LuaRandomInt端点约定及既有满级质料转魂模型。"""
import json
from pathlib import Path

from family_league_rewards import VICTORY_GIFT_MODE
from gift_catalog import compile_row
from gift_simple_rules import gift_money_capacity
from native_shenbing_catalog import default_catalog


ROOT = Path(__file__).resolve().parent
GIFT = 1300045
POLICY_SOURCE = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
ENTRIES = ((9, 1080901, 1, 50, 25, 901),
           (9, 1080902, 51, 100, 25, 902),
           (9, 1080903, 101, 150, 25, 903))
SCRIPT = (
    'local a={\r\n'
    '{9,1080901,1,50,25,901},\r\n'
    '{9,1080902,51,100,25,902},\r\n'
    '{9,1080903,101,150,25,903},\r\n'
    '};\r\n'
    'b=LuaRandomInt(149)+1 for i = 1, 3 do if b >=a[i][3]  then if b <=a[i][4]  then '
    'if LuaGetShenbingLv(a[i][1],a[i][6])==16 then LuaAddActorMoney(13,a[i][5],true) '
    'return else AddGoods(a[i][2],1) return end end end end'
)
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron', 'expire_cron2', 'expire_cron_bytes', 'expire_cron2_bytes', 'count_limit_id')
POLICY = (
    '本地LuaRandomInt(n)沿用0..n-1端点约定；LuaRandomInt(149)+1得到1..149，'
    '三个原分支权重为50/50/49，总149，不声称是原服概率。'
    '仅当抽中分支对应神兵9的指定质料901/902/903等级恰为16时，改发25神魄；'
    '否则发原物品一个。保留原AddGoods省略绑定参数及源binding=2的绑定继承。'
)


def compile_redleaf(row, items, policies, money_limits, shenbing):
    if (row['id'], row['other_effect'], row['min_level'], row['max_level'],
            row['batch_max'], row['cooldown'], row['active_open'],
            row['extra_type'], row['extra_param']) != (GIFT, SCRIPT, 80, 0, 1, 200, 0, 0, 0):
        raise ValueError('Unexpected original Redleaf script or use limits')
    required = (GIFT, *(entry[1] for entry in ENTRIES))
    bindings = {}
    for tid in required:
        policy = policies[str(tid)]
        if ((policy['id'], policy['kind'], policy['binding']) !=
                (tid, 'normal', 2 if tid == GIFT else 0)
                or any(policy[field] for field in LIFETIME)):
            raise ValueError(f'Unexpected Redleaf binding, lifetime or use limit: {tid}')
        bindings[tid] = policy['binding']
    for weapon, tid, _, _, _, chapter in ENTRIES:
        if shenbing.parents.get(chapter) != weapon or (chapter, 16) not in shenbing.child_levels:
            raise ValueError(f'Redleaf chapter does not belong to the original Shenbing: {chapter}')
        first = shenbing.child_levels[chapter, 1]
        costs = dict(zip(first['dwCostItemIdArray'], first['m_nCostItemNumArray'], strict=True))
        if costs.get(tid, 0) <= 0:
            raise ValueError(f'Redleaf material has no original chapter consumer: {tid}')
    literals = ';'.join(f'AddGoods({tid},1)' for _, tid, _, _, _, _ in ENTRIES)
    rule = compile_row(dict(row, other_effect=literals), items, bindings)
    choices = [dict(drop_id=0, reward_id=tid, weight=min(last, 149) - first + 1, grants=[grant])
               for grant, (_, tid, first, last, _, _) in zip(rule['grants'], ENTRIES, strict=True)]
    rule.update(script=SCRIPT, mode=VICTORY_GIFT_MODE, grants=[], batch_max=1,
                weighted_draws=[dict(control_id=0, batch_scaled=False, total_weight=149, choices=choices)],
                league_victory_chapters={tid: (weapon, chapter, soul)
                                         for weapon, tid, _, _, soul, chapter in ENTRIES},
                cached_wallets=[dict(currency='shenbing_soul', count=25)],
                wallet_capacity_checks=[gift_money_capacity(money_limits, 13, required=0)],
                policy=POLICY)
    return rule


def apply_rules(doc):
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads(POLICY_SOURCE.read_bytes())
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    rule = compile_redleaf(rows[str(GIFT)], items, policies, audit['money_limits'], default_catalog())
    doc['items'][str(GIFT)] = rule
    doc['unsupported'].pop(str(GIFT), None)
