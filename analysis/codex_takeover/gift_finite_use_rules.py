"""原有限次道具：逐实例次数、原数组顺序扣料及奖励共用一次提交。"""
from contextlib import nullcontext
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SAVE_VERSION=292
SOURCE=Path(__file__).resolve().parent/'static/gifts/offline_finite_use_original_20261208.json'
SOURCE_SHA256='c5dfb7f00429441bfb758a5ddc79492a2547199bffd19a9a5f948b49cd8ae328'
SOURCES={2410000:99,2500079:3}


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Frozen finite-use resources changed')
    data=json.loads(raw)
    if data['schema']!='offline-original-finite-use-v1' or {int(k):r['row']['use_num'] for k,r in data['items'].items()}!=SOURCES:
        raise ValueError('Original finite-use sources changed')
    return data


def apply_rules(doc):
    from gift_catalog import compile_row
    rows=json.loads(SOURCE.with_name('item_gift_rows.json').read_bytes())['items']
    data=resources()
    items={key:r['item'] for key,r in (data['items']|data['dependencies']).items()}
    bindings={int(key):r['policy']['binding'] for key,r in (data['items']|data['dependencies']).items()}
    for key,saved in data['items'].items():
        row=saved['row']
        if rows[key]!=row or saved['item']['stack_limit']!=1 or row['batch_max']!=1:
            raise ValueError('Original finite-use record changed:'+key)
        script=row['other_effect']
        if row['cost_item']:
            if (row['id']!=2500079 or row['cost_item_id']!=2500074 or row['cost_item_counts']!=[2,1,3]
                    or script!='ItemUseCostItem();AddGoods(1084403,30,true)'):
                raise ValueError('Original per-use cost changed')
            script=script.removeprefix('ItemUseCostItem();')
        rule=compile_row(dict(row,use_num=1,condition='',cost_item=0,cost_item_id=0,cost_item_counts=[],other_effect=script),items,bindings)
        rule.update(script=row['other_effect'],condition=row['condition'],batch_max=1,
                    finite_uses=row['use_num'],mode='native_finite_use_rewards')
        if row['cost_item']:
            rule.update(finite_cost_item=row['cost_item_id'],finite_cost_counts=row['cost_item_counts'],
                        finite_cost_notice='开启失败，请检查开启需要消耗的道具是否数量不足或被上锁')
        else:
            rule.update(finite_team_total=2,finite_free_slots=1,
                        finite_bag_notice='请至少留出一个包裹空间位置',
                        finite_team_notice='请与一名异性队友组成两人队伍')
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)


def lifetime_rules():
    return {key:{field:r['policy'][field] for field in (
        'expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')}
        for key,r in (resources()['items']|resources()['dependencies']).items() if r['policy']['expire_type']}


def team_guard(gifts,row):
    return gifts.region_context.team.registry.lock if row.get('finite_team_total') and gifts.region_context is not None and gifts.region_context.team is not None else nullcontext()


def prepare(gifts,proposed,source,row):
    from native_purchase_store import PurchaseError
    from native_raid_team import TeamRejected
    if source.count!=1 or not 1<=source.use_count<=row['finite_uses']:
        raise PurchaseError('finite_item_uses_exhausted')
    locked=set(gifts.role.get('locked_guids',()))
    if source.guid in locked:raise PurchaseError('finite_source_item_locked')
    if row.get('finite_free_slots'):
        occupied=sum(item.position<proposed.bag_slots for item in proposed.items)
        if proposed.bag_slots-occupied<row['finite_free_slots']:raise PurchaseError(row['finite_bag_notice'])
    if row.get('finite_team_total'):
        if gifts.region_context is None or gifts.region_context.team is None:raise PurchaseError(row['finite_team_notice'])
        team=gifts.region_context.team
        try:
            team.own_membership()
            total=len(team.member_actor_ids)
        except TeamRejected as error:raise PurchaseError(str(error)) from error
        if total!=row['finite_team_total']:raise PurchaseError(row['finite_team_notice'])
    if 'finite_cost_item' in row:
        amount=row['finite_cost_counts'][row['finite_uses']-source.use_count]
        material=row['finite_cost_item']
        candidates=sorted((i for i in gifts.mall.store._exchange_candidates(proposed,material)
                           if i.container==2 and i.guid not in locked and i.use_count==0),
                          key=lambda i:(not bool(i.flags&1),i.position))
        if sum(i.count for i in candidates)<amount:raise PurchaseError(row['finite_cost_notice'])
        for item in candidates:
            taken=min(amount,item.count)
            proposed.items.remove(item)
            if taken<item.count:proposed.items.append(replace(item,count=item.count-taken))
            amount-=taken
            if not amount:break
    proposed.items.remove(source)
    remaining=source.use_count-1
    if remaining:proposed.items.append(replace(source,use_count=remaining))
    return int(not remaining)
