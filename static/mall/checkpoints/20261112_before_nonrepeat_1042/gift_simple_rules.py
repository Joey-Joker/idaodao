"""原始固定物品和已核实货币脚本；只编译完整匹配的调用序列。"""
import json,re,struct
from pathlib import Path
from gift_catalog import compile_row,reward_grants
from gift_reward_roots import reward_item_roots,consumer_rewards

ROOT=Path(__file__).resolve().parent
CALL=re.compile(r'\s*(AddGoods|LuaAddActorMoney)\(\s*(\d+)\s*,\s*(\d+)\s*(\*\s*GetItemBatchUseCount\(\))?\s*(?:,\s*(true|false|ture|2)\s*)?\)\s*;?\s*')
MONEY={0:'silver',1:'bound_silver',2:'bound_points',13:'shenbing_soul',15:'qingmei_tokens',19:'langwen_smelt_points'}
CAPPED_MONEY={6:('native_money_6',0x80),9:('tiankui',0x98)}
XIUWEI_LIMIT_SOURCE=ROOT/'static/welfare/5295b5be7fc2414b8e0291d9bfba2493_tabs_growth_resources.json'
XIUWEI_CALL=re.compile(r'\s*LuaAddActorXiuwei\(\s*([1-9]\d*)\s*(\*\s*GetItemBatchUseCount\(\))?\s*\)\s*;?\s*')
XIUWEI_CONDITION=re.compile(r'\s*if\s+LuaCanAddActorXiuwei\(\s*([1-9]\d*)\s*(\*\s*GetItemBatchUseCount\(\))?\s*\)\s*then\s+return\s+true\s+else\s+LuaSendNotice\("(?:空余|剩余)修为槽不足"\)\s*return\s+false\s+end\s*')
XIUWEI_REJECT_CONDITION=re.compile(r'\s*if\s+LuaCanAddActorXiuwei\(\s*([1-9]\d*)\s*(\*\s*GetItemBatchUseCount\(\))?\s*\)\s*~=\s*true\s+then\s+LuaSendNotice\("修为获得上限已满，无法阅读。"\)\s*;\s*return\s+false\s+else\s+return\s+true\s+end\s*')


def bound_silver_capacity(money_limits,required=0):
    levels=[r['level']for r in money_limits];caps={r['bag_max_bound']for r in money_limits}
    if levels!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:raise ValueError('unsupported_original_bound_silver_limits')
    return dict(currency='bound_silver',required=required,maximum=next(iter(caps)),min_level=1,max_level=200)


def langwen_smelt_capacity(money_limits):
    # Original GetRemainScore23687DE uses MoneyLimitInfo+E8 minus the
    # type19 balance returned by2C54120 (money component+10+19*8).
    levels=[r['level']for r in money_limits]
    caps={struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0xe8)[0]for r in money_limits}
    if levels!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:raise ValueError('unsupported_original_langwen_smelt_limits')
    return dict(currency='langwen_smelt_points',required=0,maximum=next(iter(caps)),min_level=1,max_level=200)


def qingmei_capacity(money_limits):
    #6CD is zero-based; original nMoney_16_Max is the type15 cap at+C8.
    levels=[r['level']for r in money_limits]
    caps={struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0xc8)[0]for r in money_limits}
    if levels!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:raise ValueError('unsupported_original_qingmei_limits')
    return dict(currency='qingmei_tokens',required=0,maximum=next(iter(caps)),min_level=1,max_level=200)


def gift_money_capacity(money_limits,money_type,required=0):
    # 原MoneyLimitInfo一基字段nMoney_7_Max/+80、nMoney_10_Max/+98，对应6CD零基6、9。
    currency,offset=CAPPED_MONEY[money_type]
    caps={struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),offset)[0]for r in money_limits}
    if [r['level']for r in money_limits]!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:
        raise ValueError('unsupported_original_gift_money_limits')
    return dict(currency=currency,required=required,maximum=next(iter(caps)),min_level=1,max_level=200)


def compile_simple(row,items,bindings,*,money_limits=None):
    script=row['other_effect'];offset=0;goods=[];wallets=[];scales=set();binding_repair=False;binding_enum=False
    condition=row['condition'];capacity=None
    if condition:
        check=re.fullmatch(r'\s*return\s+LuaCanAddActorMoney\(\s*(1|6|9)\s*,\s*([1-9]\d*)\s*\)\s*;?\s*',condition)
        if check is None or money_limits is None:raise ValueError('unrecovered_reward_condition')
        money_type,required=map(int,check.groups())
        capacity=bound_silver_capacity(money_limits,required)if money_type==1 else gift_money_capacity(money_limits,money_type,required)
    while offset<len(script):
        match=CALL.match(script,offset)
        if match is None:raise ValueError('not_a_complete_fixed_reward_script')
        fn,tid,count,scale,bound=match.groups();tid=int(tid);count=int(count)
        if count<=0:raise ValueError('nonpositive_fixed_reward')
        if bound=='2':
            if fn!='AddGoods':raise ValueError('unrecovered_currency_binding_enum')
            # The existing third AddGoods argument controls binding. Numeric
            # BIND_GET=2 and a Lua truthy binding flag both require bound items.
            bound='true';binding_enum=True
        if bound=='ture':
            # These original bundle rows are BIND_GET sources. Correct their
            # misspelled true only where the existing source policy already
            # guarantees bound rewards; no unknown identifier is evaluated.
            if fn!='AddGoods'or bindings.get(row['id'])!=2:raise ValueError('unknown_binding_token')
            bound='true';binding_repair=True
        scales.add(bool(scale))
        if fn=='AddGoods':
            goods.append(f'AddGoods({tid},{count}'+(''if bound is None else ','+bound)+')')
        else:
            if tid not in MONEY and tid not in CAPPED_MONEY or bound=='false':raise ValueError('unrecovered_currency_rule')
            currency=MONEY[tid]if tid in MONEY else CAPPED_MONEY[tid][0]
            wallets.append(dict(currency=currency,count=count))
        offset=match.end()
    if not scales or len(scales)!=1:raise ValueError('mixed_or_empty_batch_semantics')
    # Reuse the original source restrictions and binding validation. The
    # placeholder validates a currency-only source and is never delivered.
    virtual=';'.join(goods)if goods else f'AddGoods({row["id"]},1,true)'
    result=compile_row(dict(row,other_effect=virtual,condition=''),items,bindings)
    if not goods:result['grants']=[]
    batch=next(iter(scales))
    if capacity and batch:raise ValueError('unrecovered_batch_money_condition')
    if capacity is None and any(g['currency']=='bound_silver'for g in wallets):
        if money_limits is None:raise ValueError('original_bound_silver_capacity_missing')
        capacity=bound_silver_capacity(money_limits)
    if batch and not 1<=row['batch_max']<=65535:raise ValueError('invalid_original_batch_limit')
    result.update(script=script,mode='native_simple_rewards',batch_max=row['batch_max']if batch else 1,
                  wallet_grants=wallets)
    if binding_repair:result['binding_token_repair']='ture_to_true_for_original_bind_get_source'
    if binding_enum:result['binding_token_normalization']='numeric_bind_get_2_to_true'
    if condition:result['condition']=condition
    if capacity:result['wallet_capacity_checks']=[capacity]
    for money_type,(currency,_) in CAPPED_MONEY.items():
        if any(g['currency']==currency for g in wallets)and not(capacity and capacity['currency']==currency):
            if money_limits is None:raise ValueError('original_gift_money_capacity_missing')
            result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(money_limits,money_type))
    if any(g['currency']=='qingmei_tokens'for g in wallets):
        if money_limits is None:raise ValueError('original_qingmei_capacity_missing')
        result.setdefault('wallet_capacity_checks',[]).append(qingmei_capacity(money_limits))
    if any(g['currency']=='langwen_smelt_points'for g in wallets):
        if money_limits is None:raise ValueError('original_langwen_smelt_capacity_missing')
        result.setdefault('wallet_capacity_checks',[]).append(langwen_smelt_capacity(money_limits))
    return result


def compile_xiuwei(row,items,bindings,limits):
    call=XIUWEI_CALL.fullmatch(row['other_effect'])
    if call is None:raise ValueError('not_a_complete_fixed_xiuwei_script')
    count=int(call[1]);batch=bool(call[2]);condition=row['condition']
    if condition:
        check=XIUWEI_CONDITION.fullmatch(condition)or XIUWEI_REJECT_CONDITION.fullmatch(condition)
        if check is None or int(check[1])!=count or bool(check[2])!=batch:
            raise ValueError('unrecovered_or_mismatched_xiuwei_condition')
    if row['extra_type']!=0:raise ValueError('additional_xiuwei_source_effect')
    if batch and not 1<=row['batch_max']<=65535:raise ValueError('invalid_original_xiuwei_batch_limit')
    caps={r['maximum']for r in limits}
    if [r['level']for r in limits]!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:
        raise ValueError('unsupported_original_xiuwei_limits')
    result=compile_row(dict(row,other_effect=f'AddGoods({row["id"]},1,true)',condition=''),items,bindings)
    result.update(script=row['other_effect'],grants=[],mode='native_simple_rewards',batch_max=row['batch_max']if batch else 1,
        wallet_grants=[dict(currency='xiuwei',count=count)],
        wallet_capacity_checks=[dict(currency='xiuwei',required=0,maximum=next(iter(caps)),min_level=1,max_level=200)])
    if condition:result['condition']=condition
    return result


def apply_simple_rules(doc):
    # Same complete original snapshot used by the fixed-box compiler.
    path=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
    events=[json.loads(line)['payload']for line in path.read_text(encoding='utf8').splitlines()]
    done=[e for e in events if e.get('kind')=='gift_resource_done']
    if len(done)!=1 or done[0]['errors']:raise ValueError('Incomplete fixed reward source')
    bindings={r['id']:r['binding']for e in events if e.get('kind')=='gift_item_binding_rows'for r in e['rows']}
    rows={str(r['id']):r for e in events if e.get('kind')=='gift_item_rows'for r in e['rows']}
    if len(rows)!=done[0]['matched']or len(bindings)!=done[0]['count']:raise ValueError('Fixed reward source count mismatch')
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original item lifetime evidence missing')
    growth=json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())
    if not growth['read_only']or not growth['capture_complete']:raise ValueError('Original Xiuwei limit evidence incomplete')
    policies={**audit['item_policies'],**consumer_rewards()['extra_item_policies']}
    for key,policy in policies.items():
        tid=int(key)
        if tid in bindings and bindings[tid]!=policy['binding']:raise ValueError('Original reward binding snapshots disagree')
        bindings[tid]=policy['binding']
    lifetime=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
    pending=reward_item_roots(ROOT/'static/mall');seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None:
            row=rows.get(key)
            if row is None:continue
            missing_binding=doc['unsupported'].get(key,{}).get('reason')=='unknown_reward_binding'
            numeric_binding=re.search(r'AddGoods\(\s*\d+\s*,\s*\d+\s*,\s*2\s*\)',row['other_effect'])
            if not missing_binding and not numeric_binding and 'ture'not in row['other_effect']and 'GetItemBatchUseCount()'not in row['other_effect']and 'LuaAddActorMoney'not in row['other_effect']and 'LuaAddActorXiuwei'not in row['other_effect']:continue
            try:
                rule=compile_xiuwei(row,items,bindings,growth['tables']['xiuwei_limits'])if 'LuaAddActorXiuwei'in row['other_effect']else compile_simple(row,items,bindings,money_limits=audit['money_limits'])
            except ValueError:continue  # Unsupported script stays in the audit list.
            checked=[key,*[str(g['template_id'])for g in rule['grants']]]
            if any(k not in policies or any(policies[k][f]for f in lifetime)for k in checked):continue
            if policies[key]['binding']!=bindings[row['id']]:raise ValueError('Original fixed source binding changed')
            doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        pending.update(str(g['template_id'])for g in reward_grants(rule))
