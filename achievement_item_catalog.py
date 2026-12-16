"""原成就道具：指定成就、奖励与扣件在同一角色事务提交。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/gifts/achievement_item_resources_20261205.json'
SOURCE_SHA256='bc92dc9871e46716e0e17c64e85e2450c5c9185e9de906207c8c8b7ef40cadce'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original achievement item resources changed')
    value=json.loads(raw)
    if value['schema']!='original-achievement-items-v1':
        raise ValueError('Unsupported achievement item resources')
    return value


def apply_rules(catalog):
    from gift_catalog import compile_row
    root=SOURCE.parents[2]
    rows=json.loads((root/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((root/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((root/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    definitions=json.loads((root/'static/achievements/catalog.json').read_bytes())['definitions']
    for key,entry in resources()['items'].items():
        row=entry['item'];aid=entry['achievement_id']
        if (rows[key]!=row or policies[key]!=entry['policy']
                or definitions[str(aid)]!=entry['definition']):
            raise ValueError('Original achievement item, policy or definition changed: '+key)
        rule=compile_row(dict(row,other_effect=f'AddGoods({key},1,true)'),items,
                         {int(key):entry['policy']['binding']})
        rule.update(mode='native_achievement_item',achievement_item=aid,grants=[],
                    script=row['other_effect'])
        catalog['items'][key]=rule
        catalog['unsupported'].pop(key,None)


def complete(store, draft, role, achievement, token):
    from achievement_catalog import catalog
    from achievement_progress import completed
    from achievement_state import ensure
    from career_transfer_honors import resolve_achievement_item
    from native_achievements import grant
    achievement=resolve_achievement_item(draft,achievement)
    if achievement in completed(draft):
        return
    stamp=int(store.wall_clock())
    row=catalog()['definitions'][str(achievement)]
    ensure(draft)['completed'][str(achievement)]=stamp
    amount=grant(store,draft,row['rewards'],str(achievement),stamp,
                 mail=row['eAchvItemRewardType']==0)
    if amount:
        from actor_experience_state import credit
        from native_purchase_store import PurchaseError
        try:
            credit(draft,role,amount)
        except ValueError as error:
            raise PurchaseError(str(error)) from error
        if draft.actor_experience['level']!=role['level']:
            ensure(draft)['experience_receipts'][token]=[achievement]


def commit(gifts, draft, token):
    from actor_experience_rewards import commit_reward,ExperienceDeliveryError
    from native_purchase_store import PurchaseError
    context=gifts.achievement_context
    try:
        return commit_reward(gifts.mall,gifts.role,draft,'achievement',token,
                             None if context is None else context.experience)
    except ExperienceDeliveryError as error:
        from native_system_chat import build_system_chat
        return [build_system_chat(str(error),server_time=int(gifts.mall.store.wall_clock()))]
    except ValueError as error:
        raise PurchaseError(str(error)) from error


def packets(gifts, achievement, before=None):
    from achievement_progress import completed,levels,totals
    from achievement_protocol import build_achievement_complete
    from career_transfer_honors import resolve_achievement_item
    import wardrobe_title
    store=gifts.mall.store
    achievement=resolve_achievement_item(store.state,achievement)
    context=gifts.achievement_context
    other=None if context is None else context.fitting_lottery.shop.completed_achievements()
    points,score=totals(store.state,other)
    values=[build_achievement_complete(achievement,completed(store.state,other)[achievement],
                total_points=points,total_score=score,levels=levels(store.state,other)),gifts.mall.money()]
    if before is None:
        values.extend(wardrobe_title.initial(store.state,now=store.wall_clock()))
    else:
        values.extend(wardrobe_title.acquired(title,state=store.state)for title in
                      sorted(wardrobe_title.owned(store.state,now=store.wall_clock())-wardrobe_title.owned(before,now=store.wall_clock())))
    if store.state.actor_experience and store.state.actor_experience['level']==gifts.role['level']:
        from actor_experience_state import packet
        values.append(packet(store.state,gifts.role))
    return values
