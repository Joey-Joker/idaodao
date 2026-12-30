"""固定AddEquip礼盒：原奖励模板、绑定与开盒前背包空位条件。"""
import json,re
from pathlib import Path
from gift_catalog import CALL,compile_row,reward_grants

ROOT=Path(__file__).resolve().parent
EQUIP=re.compile(r'\s*AddEquip\(\s*(\d+)\s*\)\s*;?\s*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')


def compile_equipment(row,items,policies):
    condition=re.fullmatch(r'\s*return\s+JudgeActorFreeBag\(\s*([1-9]\d*)\s*\)\s*;?\s*',row['condition'])
    if condition is None:raise ValueError('unrecovered_equipment_box_condition')
    script=row['other_effect'];offset=0;grants=[];equipment=[]
    while offset<len(script):
        match=EQUIP.match(script,offset)
        if match:
            tid=int(match[1])
            if items.get(str(tid),{}).get('kind')!='equipment':raise ValueError('AddEquip_requires_original_equipment')
            equipment.append(tid);grants.append(f'AddGoods({tid},1)')
        else:
            match=CALL.match(script,offset)
            if match is None:raise ValueError('unsupported_equipment_box_statement')
            grants.append(match[0].strip().removesuffix(';').rstrip())
        offset=match.end()
    if not equipment:raise ValueError('no_equipment_reward')
    bindings={int(k):r['binding']for k,r in policies.items()}
    result=compile_row(dict(row,condition='',other_effect=';'.join(grants)),items,bindings)
    required={str(row['id']),*[str(g['template_id'])for g in result['grants']]}
    if any(k not in policies or any(policies[k][f]for f in LIFETIME)for k in required):
        raise ValueError('unrecovered_equipment_box_lifetime_or_limit')
    result.update(script=script,condition=row['condition'],mode='native_equipment',
                  required_free_slots=int(condition[1]))
    return result


def apply_equipment_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original equipment gift policies missing')
    products=json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
    pending={str(i['template_id'])for p in products for i in p['items']};seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None:
            row=rows.get(key)
            if row is None or 'AddEquip('not in row['other_effect']:continue
            try:rule=compile_equipment(row,items,audit['item_policies'])
            except ValueError:continue
            doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        pending.update(str(g['template_id'])for g in reward_grants(rule))
