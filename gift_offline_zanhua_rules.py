"""用户授权的簪花递增概率；保留原奖励与独立附加池。"""
from functools import cache
import hashlib
import json
from pathlib import Path

from gift_catalog import compile_row, reward_grants
from gift_decoded_cached_rules import compile_pool as compile_decoded_pool
from gift_weighted_rules import LIFETIME, OTHER_REWARDS, SPECIAL_DROP
from offline_gift_probability import COUNTER_KEYS, MODE


ROOT = Path(__file__).resolve().parent
GIFT, CONTROL, BONUS_POOL = 1801419, 1010, 30288
BONUS_SOURCE = ROOT / 'static/mall/pending_mall_split_npc_pools_20261119.json'
BONUS_SHA256 = 'b3ee51d53dec4042201ea19295a6c905cfc5401628fceb97fea053266caec1fa'
SCRIPT = 'ItemGiftDropReward(1010);LuaActorUseRandomBox(30288)'
STEP_FIELDS = ('step_left', 'step_right', 'step_length', 'step_inc_prob')


@cache
def rules():
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    row = rows[str(GIFT)]
    control = next(control for control in audit['controls'] if control['id'] == CONTROL)
    if (row['other_effect'] != SCRIPT or row['gift_drop_ctrl'] != CONTROL or row['batch_max'] != 1
            or control['type'] != 3 or control['put_back_refresh']
            or tuple(control['drop_ids']) != tuple(range(10155, 10162))):
        raise ValueError('Changed original Zanhua gift script or control')
    policies = audit['item_policies']
    bindings = {int(key): policy['binding'] for key, policy in policies.items()}
    drops = {drop['id']: drop for drop in audit['drops']}
    choices = []
    for drop_id in control['drop_ids']:
        drop = drops[drop_id]
        rare = drop['type'] == 3
        allowed = STEP_FIELDS if rare else ()
        if (drop['type'] not in (0, 3) or drop['prob'] <= 0
                or any(drop[field] for field in SPECIAL_DROP if field not in allowed)
                or rare and not (0 <= drop['step_left'] < drop['step_right']
                                 and drop['step_length'] > 0 and drop['step_inc_prob'] > 0)):
            raise ValueError(f'Unrecovered Zanhua gift drop {drop_id}')
        reward = audit['rewards'][str(drop['reward_id'])]
        if any(reward[field] for field in OTHER_REWARDS):
            raise ValueError(f'Unrecovered Zanhua gift reward {drop_id}')
        grants = []
        for tid, count, bound in zip(reward['item_ids'], reward['item_counts'], reward['item_bind'], strict=True):
            if bound not in (0, 1):
                raise ValueError(f'Invalid Zanhua reward binding {drop_id}')
            grants.append(dict(template_id=tid, count=count, bound=bool(bound), binding=bindings[tid]))
        if not grants:
            raise ValueError(f'Empty Zanhua gift reward {drop_id}')
        choices.append(dict(choice_id=drop_id, weight=drop['prob'], rare=rare, grants=grants, wallets=[]))
    if {choice['rare'] for choice in choices} != {False, True}:
        raise ValueError('Zanhua progressive gift requires both reward partitions')
    raw = BONUS_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BONUS_SHA256:
        raise ValueError('Original Zanhua bonus pool evidence changed')
    bonus = compile_decoded_pool(json.loads(raw)['pools'][str(BONUS_POOL)], items, policies, item_template=GIFT)
    possible = reward_grants(dict(progressive_choices=choices, cached_pools=[bonus]))
    keys = {str(GIFT), *(str(grant['template_id']) for grant in possible)}
    if any(policies[key][field] for key in keys for field in LIFETIME):
        raise ValueError('Unrecovered Zanhua gift lifetime or purchase limit')
    script = ';'.join(f'AddGoods({g["template_id"]},{g["count"]},{str(g["bound"]).lower()})' for g in possible)
    rule = compile_row(dict(row, other_effect=script, gift_drop_ctrl=0), items, bindings)
    rule.update(mode=MODE, progress_key=COUNTER_KEYS[GIFT], batch_max=row['batch_max'], script=SCRIPT,
                grants=[], wallet_grants=[], progressive_choices=choices, cached_pools=[bonus],
                policy='User-approved local rising rare chance: 5% plus 5 percentage points per miss, '
                       'forced on opening 20, reset on a rare hit. Preserve original within-partition '
                       'weights and the independent original 30288 bonus pool; not original step odds.')
    return {GIFT: rule}


def apply_rules(catalog):
    key = str(GIFT)
    catalog['items'][key] = rules()[GIFT]
    catalog['unsupported'].pop(key, None)
