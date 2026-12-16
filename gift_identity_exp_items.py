"""原历练丹的整额入账、等级、冷却及共享使用限额。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

from gift_catalog import compile_row
from native_purchase_store import PurchaseError

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/identity/original_identity_exp_items8_20261206.json'
SOURCE_SHA256 = '02a4c08cb660c46d1453d6af38134ce96bd34e273d5480d0862fea331cf12284'
AMOUNTS = {2100141: 1000, 2100142: 2000, 2100143: 3000, 2100144: 4000,
           2100145: 5000, 2100146: 6000, 2100150: 10000, 2100151: 100000}


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original identity-exp item resources changed')
    return json.loads(raw)


def apply_rules(doc):
    from native_identity_cook_boxes import resources as count_resources
    original = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    bindings = {int(key): row['binding'] for key, row in policies.items()}
    limit = original['count_limit104']
    if limit != count_resources()['limits']['104']:
        raise ValueError('Original identity-exp shared use limit changed')
    for tid, amount in AMOUNTS.items():
        key = str(tid)
        source, row = original['items'][key], rows[key]
        condition = f'if ActorCanAddIdentityExp({amount})==false then LuaSetErrorCode(-120008) LuaSendNotice("历练已满，无法使用") else return true end'
        script = f'ActorAddIdentityExp({amount})'
        if ((row['other_effect'], row['condition'], row['batch_max']) != (script, condition, 1)
                or (row['min_level'], row['max_level']) != (source['nLimitLVMin'], source['nLimitLVMax'])
                or source['OtherEffect'] != script or source['UseCondition'] != condition
                or source['dwCountLimitID'] != (104 if tid <= 2100146 else 0)
                or any(source[field] for field in ('enumExpireType', 'enumExpireType2'))):
            raise ValueError('Original identity-exp item contract changed: ' + key)
        rule = compile_row(dict(row, condition='', other_effect=f'AddGoods({tid},1)'), items, bindings)
        rule.update(script=script, condition=condition, grants=[], batch_max=1,
                    mode='native_identity_exp', identity_exp_amount=amount)
        if source['dwCountLimitID']:
            rule['item_use_limit'] = limit
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)


def credit(engine, draft, amount):
    coordinator = engine.family_item_context
    if coordinator is None or coordinator.identity is None:
        raise PurchaseError('历练丹需要已启用的身份系统。')
    if not coordinator.scene_ready or draft.travel['pending'] or draft.powers[0][0] <= 0:
        raise PurchaseError('请在场景加载完成且角色存活时使用历练丹。')
    core = draft.identity['core']
    if not core:
        raise PurchaseError('身份历练尚未初始化。')
    exp = core['talent_exp']
    if exp['exp'] + amount > exp['max_exp']:
        raise PurchaseError('历练已满，无法使用')
    exp['exp'] += amount


def snapshot(engine):
    from identity_protocol import initial
    return initial(**engine.mall.store.state.identity['core'])
