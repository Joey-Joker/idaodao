"""原鉴定脚本及生成组的本地词缀规则；钱物、词缀和回执整笔保存。"""
from copy import deepcopy
from fractions import Fraction
from functools import cache
from hashlib import sha256
from math import gcd,lcm
from pathlib import Path
import json,re

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/offline_equipment_affixes_20261207.json'
SOURCE_SHA256='3fd72364aeadb494a4b15e41eeb4673edafd744d0f9238bd35cf6261e4de5edb'
MODE='offline_equipment_affix'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('原装备鉴定及附加词缀资源改变')
    return json.loads(raw)


@cache
def integer_weights(values):
    ratios=[Fraction(value) for value in values]
    denominator=lcm(*(value.denominator for value in ratios))
    weights=[value.numerator*(denominator//value.denominator) for value in ratios]
    divisor=gcd(*weights)
    if divisor<=0 or any(weight<0 for weight in weights):
        raise ValueError('原装备词缀权重无效')
    return tuple(weight//divisor for weight in weights)


def pick(values,weights,randbelow):
    ticket=randbelow(sum(weights))
    for value,weight in zip(values,weights,strict=True):
        if ticket<weight:
            return value
        ticket-=weight
    raise ValueError('装备鉴定随机票据超界')


def compile_source(row,items,policies,data):
    from gift_catalog import compile_row
    key=str(row['id'])
    script=row['other_effect']
    prefix=data['prefix_rules'].get(key)
    if prefix is not None:
        if not script.startswith(prefix['script']+' '):
            raise ValueError('原话本装备前置奖池不一致')
        script=script[len(prefix['script']):].strip()
    header=re.match(r'local\s+a\s*=\s*LuaRandomInt[(]([0-9]+)[)]\s*',script)
    if header is None:
        raise ValueError('原装备鉴定随机分档缺失')
    size=int(header[1]);offset=header.end();previous=0;entries=[]
    branch=re.compile(r'(if|elseif)\s+a\s*<=\s*([0-9]+)\s+then\s+AddEquipExtra[(]([0-9]+),([0-9]+),([0-9]+)[)]\s*')
    while match:=branch.match(script,offset):
        keyword,limit,tid,gid,third=match.groups()
        limit,tid,gid,third=map(int,(limit,tid,gid,third))
        if (keyword!=('if' if not entries else 'elseif') or not previous<limit<=size
                or third!=0 or str(gid) not in data['generations']):
            raise ValueError('原装备鉴定分支或附加参数改变')
        entries.append(dict(weight=limit-previous,template_id=tid,generation=gid,literal_third_argument=third))
        previous=limit;offset=match.end()
    if script[offset:].strip()!='end' or previous!=size or row['batch_max']!=1:
        raise ValueError('原装备鉴定分档未完整覆盖')
    bindings={int(k):v['binding'] for k,v in policies.items()}
    base=compile_row(dict(row,other_effect=';'.join(f'AddGoods({v["template_id"]},1)' for v in entries)),items,bindings)
    required={key,*(str(v['template_id']) for v in entries)}
    fields=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
    if any(policies[k][f] for k in required if k in policies for f in fields):
        raise ValueError('装备鉴定存在未接入的原期限或限次')
    choices=[]
    for entry,grant in zip(entries,base['grants'],strict=True):
        if items[str(grant['template_id'])]['kind']!='equipment':
            raise ValueError('原装备鉴定目标不是装备')
        grant=dict(grant,equipment_affix_group=entry['generation'],literal_third_argument=entry['literal_third_argument'])
        choices.append(dict(weight=entry['weight'],grants=[grant]))
    base.update(mode=MODE,script=row['other_effect'],grants=[],wallet_grants=[],cached_pools=[],batch_max=1,
        equipment_affix_choices=choices,equipment_affix_total=size,policy=data['local_rule'])
    if prefix is not None:
        for field in ('grants','wallet_grants','cached_pools','cached_wallets','wallet_capacity_checks'):
            if field in prefix:
                base[field]=deepcopy(prefix[field])
    return base


def roll(generation,randbelow):
    data=resources();group=data['generations'][str(generation)]
    ids=[];additions=[]
    for number in (1,2):
        candidates=group[f'iAffix{number}IDArray']
        probability=group[f'iAffix{number}Prob']
        if not candidates or not probability:
            continue
        if probability<1000 and randbelow(1000)>=probability:
            continue
        weights=integer_weights(tuple(data['affixes'][str(aid)]['fProb'] for aid in candidates))
        aid=pick(candidates,weights,randbelow)
        affix=data['affixes'][str(aid)]
        addition=pick(affix['iEquipAdditionIDArray'],integer_weights(tuple(affix['fEquipAdditionWeightArray'])),randbelow)
        ids.append(aid);additions.append(addition)
    return dict(equipment_affixes=ids,equipment_affix_additions=additions,affix_reset_id=0)


def draw(row,randbelow):
    from gift_cached_random_rules import draw_cached
    planned,outcomes,wallets=draw_cached(row,randbelow,include_wallets=True)
    choice=pick(row['equipment_affix_choices'],[v['weight'] for v in row['equipment_affix_choices']],randbelow)
    grant,=choice['grants']
    fields=roll(grant['equipment_affix_group'],randbelow)
    planned.append((dict(grant,**fields),1))
    outcomes.append(dict(equipment_template_id=grant['template_id'],generation=grant['equipment_affix_group'],
        literal_third_argument=grant['literal_third_argument'],**fields))
    return planned,outcomes,wallets


def apply_rules(catalog):
    data=resources()
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key,original in data['sources'].items():
        if rows[key]!=original or key in catalog['items']:
            raise ValueError('原装备鉴定来源改变或重复:'+key)
    if any(items[key]!=row for key,row in data['items'].items()):
        raise ValueError('原装备鉴定目标改变')
    if any(policies[key]!=row for key,row in data['policies'].items()):
        raise ValueError('原装备鉴定绑定或期限改变')
    for key,row in data['sources'].items():
        catalog['items'][key]=compile_source(row,items,policies,data)
        catalog['unsupported'].pop(key,None)
