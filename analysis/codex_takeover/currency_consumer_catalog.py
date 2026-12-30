"""原非商城货币及修为道具，沿用现有完整脚本编译及原子事务。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/gifts/currency_consumer_items_v8_20261205.json'
SOURCE_SHA256='a8c75b23a9dc2fced5ba65b88387384f6c6130eac6fe6e81c37fd410ea90f302'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original currency consumer resources changed')
    value=json.loads(raw)
    if value['schema']!='original-currency-consumer-items-v1':
        raise ValueError('Unsupported currency consumer resources')
    return value


def apply_rules(catalog):
    from gift_simple_rules import compile_simple,compile_xiuwei,XIUWEI_LIMIT_SOURCE
    from gift_catalog import compile_row
    from native_identity_cook_boxes import resources as shared_resources
    root=SOURCE.parents[2];data=resources()
    rows=json.loads((root/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((root/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((root/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    money=json.loads((root/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    growth=json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())['tables']['xiuwei_limits']
    if money!=data['money_limits']or growth!=data['xiuwei_limits']:
        raise ValueError('Original currency consumer limits changed')
    shared_limits=shared_resources()['limits']
    if any(shared_limits[k]!=v for k,v in data['count_limit_rows'].items()):
        raise ValueError('Original currency consumer shared use limits changed')
    for key,entry in data['items'].items():
        row=entry['item']
        if rows[key]!=row or policies[key]!=entry['policy']:
            raise ValueError('Original currency consumer item or policy changed: '+key)
        bindings={int(key):entry['policy']['binding']}
        compiled_row=dict(row,other_effect=entry.get('fixed_effect',row['other_effect']))
        if entry['compiler']=='local_currency_firework':
            from native_currency_fireworks import compile_rule
            rule=compile_rule(row,items,bindings,growth,entry['currency_firework'])
        elif entry['compiler']=='local_book_shells':
            from gift_simple_rules import gift_money_capacity
            rule=compile_row(dict(row,condition='',other_effect=f'AddGoods({row["id"]},1,true)'),items,bindings)
            rule.update(grants=[],mode='native_simple_rewards',batch_max=row['batch_max'],
                        wallet_grants=entry['wallet_grants'],
                        wallet_capacity_checks=[dict(gift_money_capacity(money,21),
                            notice='少侠的缘起之书货币已达上限，无法使用。')],
                        system_recovery=entry['system_recovery'])
        elif entry['compiler']=='literal_wallet':
            rule=compile_row(dict(row,other_effect=f'AddGoods({row["id"]},1,true)'),items,bindings)
            rule.update(grants=[],mode='native_weighted_normal',batch_max=1,wallet_grants=entry['wallet_grants'],
                        weighted_draws=entry['weighted_draws'],wallet_capacity_checks=entry['wallet_capacity_checks'],policy=entry['policy_text'])
        elif 'capacity_checks'in entry:
            rule=compile_row(dict(row,condition='',other_effect=f'AddGoods({row["id"]},1,true)'),items,bindings)
            rule.update(grants=[],mode='native_simple_rewards',batch_max=row['batch_max'],
                        wallet_grants=entry['wallet_grants'],wallet_capacity_checks=entry['capacity_checks'])
        else:
            rule=(compile_xiuwei(compiled_row,items,bindings,growth)if entry['compiler']=='xiuwei'else
                  compile_simple(compiled_row,items,bindings,money_limits=money,
                                 additional_money_types=entry.get('additional_money_types',())))
        if 'local_money6_policy'in entry:
            rule['local_money6_policy']=entry['local_money6_policy']
            rule['original_money6_calls']=entry['original_money6_calls']
        if 'local_currency_policy'in entry:
            rule['local_currency_policy']=entry['local_currency_policy']
            rule['original_currency_calls']=entry['original_currency_calls']
        if 'local_currency4_policy'in entry:
            rule['local_currency4_policy']=entry['local_currency4_policy']
            rule['original_currency_calls']=entry['original_currency_calls']
        if 'presentation'in entry:rule['presentation']=entry['presentation']
        for name in('island_profit','island_profit_notice','item_use_limit'):
            if name in entry:rule[name]=entry[name]
        rule['script']=row['other_effect']
        if row['condition']:rule['condition']=row['condition']
        catalog['items'][key]=rule
        catalog['unsupported'].pop(key,None)


def recover_books(mall,event_id,quantities):
    """服务端显式回收事件：{实际guid:件数}；不供丢弃/普通删除调用。

    event_id在重试/冷登间稳定。与正常使用竞争同一存档/实际件数，
    原1904556只作冻结证据，不再另发奖励。系统回收不是物品使用，
    不触发使用冷却；普通使用仍保留原20ms/9999。
    """
    from copy import deepcopy
    from dataclasses import asdict,replace
    from gift_simple_rules import gift_money_capacity
    from native_items import NormalItem
    from native_purchase_store import Offer,PurchaseError,MAX_RECEIPTS,MAX_LINES,transaction_lock

    if type(event_id)is not str or not 1<=len(event_id)<=256:
        raise PurchaseError('Invalid currency recovery event')
    if (type(quantities)is not dict or not 1<=len(quantities)<=MAX_LINES
            or any(type(guid)is not int or not 0<guid<2**64 or type(count)is not int
                   or not 1<=count<=9999 for guid,count in quantities.items())):
        raise PurchaseError('Invalid currency recovery quantities')
    token='currency.recovery.'+sha256(event_id.encode('utf-8')).hexdigest()
    store=mall.store
    with transaction_lock(store):
        store.assert_current_save()
        previous=store.state.receipts.get(token)
        if previous is not None:
            recorded={int(line['product_id'].rsplit('.',1)[1]):line['quantity']
                      for line in store._receipt_lines(previous)}
            if recorded!=quantities:raise PurchaseError('Currency recovery event contents changed')
            return [*mall.snapshot_packets(),mall.money()]
        entry=resources()['items']['10530001'];definition=entry['system_recovery']
        capacity=gift_money_capacity(resources()['money_limits'],definition['wallet_slot'])
        if not capacity['min_level']<=mall.role['level']<=capacity['max_level']:
            raise PurchaseError('unrecovered_money_limit_level')
        selected={item.guid:item for item in store.state.items if item.guid in quantities}
        if set(selected)!=quantities.keys():raise PurchaseError('Currency recovery source no longer exists')
        for guid,source in selected.items():
            if (type(source)is not NormalItem or source.template_id!=10530001
                    or source.container!=2 or quantities[guid]>source.count):
                raise PurchaseError('Invalid owned currency recovery source')
        amount=sum(quantities.values())*definition['per_item']
        balance=store.state.wallets.get(definition['wallet'],0)+amount
        if balance>capacity['maximum']:raise PurchaseError('reward_currency_capacity_exceeded')
        if len(store.state.receipts)>=MAX_RECEIPTS:raise PurchaseError('Receipt capacity reached')
        draft=deepcopy(store.state);lines=[]
        for guid,source in sorted(selected.items()):
            count=quantities[guid];draft.items.remove(source)
            if count<source.count:draft.items.append(replace(source,count=source.count-count))
            marker=Offer(f'recover.10530001.{guid}',10530001,1,'points',0,source.flags)
            lines.append(dict(asdict(marker),quantity=count))
        draft.wallets[definition['wallet']]=balance
        draft.receipts[token]=dict(lines=lines)
        packets=mall.snapshot_packets(draft)
        store._commit(draft)
        mall._restore()
    return [*packets,mall.money()]
