"""固定AddEquip礼盒：原奖励模板、绑定与开盒前背包空位条件。"""
import hashlib,json,re
from pathlib import Path
from gift_catalog import CALL,compile_row,reward_grants
from gift_reward_roots import reward_item_roots

ROOT=Path(__file__).resolve().parent
EQUIP=re.compile(r'\s*AddEquip\(\s*(\d+)\s*\)\s*;?\s*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
ORIGINAL_BINDING_SOURCE=ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
ORIGINAL_BINDING_SHA256='6f69074d4048c6ef7c943f82fdd612d6e25d9fd9c684cb256e715fd070792bbb'
BASIC_EQUIPMENT_SOURCES=range(17012,17032)


def apply_original_binding_rules(doc):
    raw=ORIGINAL_BINDING_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ORIGINAL_BINDING_SHA256:
        raise ValueError('Original fixed gift binding policies changed')
    policies=json.loads(raw)
    bindings={int(key):row['binding']for key,row in policies.items()}
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    for key,reason in list(doc['unsupported'].items()):
        if reason['reason']!='unknown_reward_binding':continue
        doc['items'][key]=compile_row(rows[key],items,bindings)
        del doc['unsupported'][key]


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


def compile_basic_equipment(row,items,policies):
    tid=row['id'];script=row['other_effect']
    if (tid not in BASIC_EQUIPMENT_SOURCES or row['condition']or row['batch_max']!=1
            or policies[str(tid)]['binding']!=2):
        raise ValueError('Original basic equipment source changed')
    match=EQUIP.fullmatch(script)
    if match is None or int(match[1])!=4029001+tid-17012:
        raise ValueError('Original basic equipment script changed')
    base=compile_equipment(dict(row,condition='return JudgeActorFreeBag(1)'),items,policies)
    base.update(script=script,condition='',required_free_slots=0)
    return base


def apply_equipment_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original equipment gift policies missing')
    pending=reward_item_roots(ROOT/'static/mall');seen=set()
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

    from native_lingshi_catalog import enum_slot, tables
    normal_policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    lingshi={int(row['iItemId']):row for row in tables()['LingshiTable']}
    for tier in range(3):
        for grade,fixed_entries in enumerate(('0;0;0;1;1','0;0;0;2;0','0;0;1;1;0')):
            for slot in range(4):
                key=str(3333401+12*tier+4*grade+slot)
                expected=4020509+200*tier+20*slot-grade
                row=rows[key]
                definition=lingshi[expected]
                policy=normal_policies[key]
                equipment=items[str(expected)]
                if (policy['binding']!=2 or any(policy[field] for field in LIFETIME)
                        or (equipment['kind'],equipment['stack_limit'])!=('equipment',1)
                        or row['batch_max']!=1 or enum_slot(definition['eSlotType'])!=4*tier+slot
                        or definition['iSubEntryInitFixedNum']!=fixed_entries):
                    raise ValueError(f'Changed original Lingshi equipment box {key}')
                rule=compile_row(row,items,{row['id']:policy['binding']})
                grant,=rule['grants']
                if (grant['template_id'],grant['count'],grant['bound'])!=(expected,1,True):
                    raise ValueError(f'Changed original Lingshi equipment grant {key}')
                rule['lingshi_reward']=expected
                doc['items'][key]=rule
                doc['unsupported'].pop(key,None)

    for tid in BASIC_EQUIPMENT_SOURCES:
        key=str(tid)
        doc['items'][key]=compile_basic_equipment(rows[key],items,normal_policies)
        doc['unsupported'].pop(key,None)
