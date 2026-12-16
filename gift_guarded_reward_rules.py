"""原赛季、等级与容量条件奖励及受帮派、决斗限制的修为礼包。"""
import json
from pathlib import Path

from gift_catalog import compile_row, reward_grants
from gift_simple_rules import (bound_silver_capacity, compile_simple, compile_xiuwei,
                               gift_money_capacity, XIUWEI_LIMIT_SOURCE)
from native_purchase_store import PurchaseError

ROOT = Path(__file__).resolve().parent
SEASONAL = {1001112: (30,15000,30000000),1001113: (20,13000,20000000),
            1001114: (10,11000,10000000),1001115: (8,9000,5000000),
            1001116: (6,7500,3000000),1001117: (5,6000,2000000)}
FAMILY = {2500071: 200000,2500072: 300000,2500073: 500000}
PARENT = 2500074
FIXED = {
    1002209: ('AddGoods(2500046,1000,true);LuaAddActorMoney(1,10000000);',
              'return CheckActorMinLevel(73)'),
    2490088: ('AddGoods(150020,30,true);AddGoods(110603,1,true);AddGoods(3000007,500,true);LuaAddActorMoney(9,1000,true);LuaAddActorMoney(1,6000000);',
              'if not LuaCanAddActorMoney(9,1000,true) then LuaSendNotice("你天魁币的限额已达上限无法使用。") return false else return true end'),
}
DUEL_NOTICE = '不能在决斗中使用'
ARENA_NOTICE = '不能在论剑和极限挑战中使用'
SPAR_NOTICE = '不能在论剑或切磋时使用'


def compile_guarded(row,items,bindings,money_limits,xiuwei_limits):
    tid = row['id']
    if row['batch_max'] != 1 or row['extra_type']:
        raise ValueError('Original guarded reward controls changed')
    if tid in FIXED:
        if (row['other_effect'],row['condition']) != FIXED[tid] or (tid == 1002209 and row['min_level'] != 105):
            raise ValueError('Original fixed guarded reward changed')
        rule = compile_simple(dict(row,condition=''),items,bindings,money_limits=money_limits)
        rule['condition'] = row['condition']
        if tid == 2490088:
            capacity = next(c for c in rule['wallet_capacity_checks']if c['currency']=='tiankui')
            capacity.update(required=1000,notice='你天魁币的限额已达上限无法使用。')
        return rule
    if tid in SEASONAL:
        pills,coins,silver = SEASONAL[tid]
        script = f'AddGoods(150020,{pills},true);LuaAddActorMoney(9,{coins},false);LuaAddActorMoney(1,{silver})'
        condition = f'if LuaCanAddActorMoney(9,{coins},false) then return true else LuaSendNotice("你代币已达上限无法使用。") return false end'
        if (row['other_effect'],row['condition']) != (script,condition):
            raise ValueError('Original seasonal reward script changed')
        rule = compile_row(dict(row,condition='',other_effect=f'AddGoods(150020,{pills},true)'),items,bindings)
        capacity = gift_money_capacity(money_limits,9,coins)
        capacity['notice'] = '你代币已达上限无法使用。'
        rule.update(script=script,condition=condition,mode='native_simple_rewards',batch_max=1,
                    wallet_grants=[dict(currency='tiankui',count=coins),dict(currency='bound_silver',count=silver)],
                    wallet_capacity_checks=[capacity,bound_silver_capacity(money_limits)])
        return rule
    if tid in FAMILY:
        amount = FAMILY[tid]
        condition = (f'if LuaCheckUseForFight()~=true then LuaSetErrorCode(-120008) LuaSendNotice("{DUEL_NOTICE}") return false '
            f'elseif CheckBuffLayerNum(30001,1) or CheckBuffLayerNum(30002,1) then LuaSetErrorCode(-120008) LuaSendNotice("{ARENA_NOTICE}") return false '
            f'elseif CheckBuffLayerNum(3401,1) then LuaSendNotice("{SPAR_NOTICE}") return false '
            f'elseif LuaCheckActorJoinFamily()~=true then return false elseif LuaCanAddActorXiuwei({amount}) then return true '
            f'else LuaSendNotice("修为槽空余不足，请留出{amount}修为槽才可使用") return false end')
        if (row['other_effect'],row['condition']) != (f'LuaAddActorXiuwei({amount})',condition):
            raise ValueError('Original family Xiuwei script changed')
        rule = compile_xiuwei(dict(row,condition=''),items,bindings,xiuwei_limits)
        rule.update(condition=condition,family_xiuwei=True)
        rule['wallet_capacity_checks'][0]['notice'] = f'修为槽空余不足，请留出{amount}修为槽才可使用'
        return rule
    if tid != PARENT or row['condition'] or row['other_effect'] != 'if CheckActorMinLevel(81) then AddGoods(2500073,1) elseif CheckActorMinLevel(61) then AddGoods(2500072,1) else AddGoods(2500071,1) end':
        raise ValueError('Original family Xiuwei parent script changed')
    variants = []
    for minimum,maximum,child in ((1,60,2500071),(61,80,2500072),(81,255,2500073)):
        rule = compile_simple(dict(row,other_effect=f'AddGoods({child},1)'),items,bindings,money_limits=money_limits)
        rule['script'] = row['other_effect']
        variants.append(dict(min_level=minimum,max_level=maximum,rule=rule))
    return dict(variants[-1]['rule'],level_variants=variants)


def check_family_xiuwei(coordinator):
    if coordinator is None:
        raise PurchaseError('family_xiuwei_session_context_missing')
    owner = coordinator.player_combat
    if owner is not None and owner.lease.token in owner.manager.relations.members:
        raise PurchaseError(DUEL_NOTICE)
    entry = coordinator.active[0].entry_skills
    if entry is not None and entry.state is not None:
        now = entry.clock()
        if any(entry._buff(entry.state,coordinator.role['actor_id'],buff,now)for buff in (30001,30002)):
            raise PurchaseError(ARENA_NOTICE)
        if entry._buff(entry.state,coordinator.role['actor_id'],3401,now):
            raise PurchaseError(SPAR_NOTICE)
    if coordinator.social.family_for(coordinator.role['actor_id']) is None:
        raise PurchaseError('family_xiuwei_membership_required')


def apply_rules(doc):
    rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    bindings = {int(k):v['binding']for k,v in policies.items()}
    audit = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    growth = json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())
    if not growth['read_only'] or not growth['capture_complete']:
        raise ValueError('Original Xiuwei limit evidence incomplete')
    from native_item_lifetime import rules as lifetimes
    restored = lifetimes()
    life = ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')
    for tid in (*SEASONAL,*FAMILY,PARENT,*FIXED):
        key = str(tid)
        rule = compile_guarded(rows[key],items,bindings,audit['money_limits'],growth['tables']['xiuwei_limits'])
        for required in {key,*(str(g['template_id'])for g in reward_grants(rule))}:
            policy = policies[required]
            lifetime = {f:policy[f]for f in life}
            if policy['count_limit_id'] or (any(lifetime.values())and lifetime != restored.get(required)):
                raise ValueError('Original guarded reward lifetime or use limit changed')
        doc['items'][key] = rule
        doc['unsupported'].pop(key,None)
