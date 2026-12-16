"""用户批准的离线打造学习开放；保持原材料、费用和执行条件。

只提升制作资格并开放原成本/产物完整配方，不发货币、材料、奖励，
不改熟练度、技能经验或完成记录。原237条材料未恢复配方不新增授权。
"""
import hashlib,json
from functools import lru_cache
from pathlib import Path
import identity_craft_catalog as resources
import identity_crafting as crafting

POLICY='offline-complete-original-cost-craft-unlocks-v1'
ROOT=Path(__file__).resolve().parent
MANIFEST=ROOT/'static/equipment_growth/craft_unlock_policy_20261105.json'
MANIFEST_SHA256='29d84afbe2019667e50728fb6dbb055a8350721cbcc4641b2e691e60ca952afd'


@lru_cache(maxsize=1)
def manifest():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:raise ValueError('离线打造开放规则校验失败')
    value=json.loads(raw)
    if value['schema']!=POLICY or value['policy_id']!=POLICY:raise ValueError('离线打造开放规则结构无效')
    for name,digest in value['source_files'].items():
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT/'static')or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('离线打造开放规则的原资源已改变')
    return value


def eligible(catalog_data=None):
    c=resources.catalog()if catalog_data is None else catalog_data
    result=[]
    for rid in c.supported_recipe_ids():
        row=c.recipe(rid);raw=row['raw']
        if raw['enConstructionType']!='CRAFT_CONSTRUCTION_NONE'or int(raw['nConstructionLevel']):continue
        if int(raw['nMoneyType'])not in(0,1)or int(raw['nMoneyCost'])<0:continue
        c.skill(row['skill_type'],row['required_skill_level'])
        result.append(rid)
    if catalog_data is None and result!=manifest()['recipe_ids']:
        raise ValueError('离线打造配方公开清单与原资源不一致')
    return result


def authorize(state,catalog_data=None):
    c=resources.catalog()if catalog_data is None else catalog_data
    result=crafting.validate_crafting(state,catalog_data=c)
    for rid in eligible(catalog_data):
        source=c.recipe(rid);key=str(source['skill_type']);level=source['required_skill_level']
        row=result['skills'].setdefault(key,dict(level=level,exp=0,recipes=[]))
        row['level']=max(row['level'],level)
        row['recipes']=sorted(set(row['recipes'])|{rid})
    return crafting.validate_crafting(result,catalog_data=c)


def book_projection(state,catalog_data=None):
    c=resources.catalog()if catalog_data is None else catalog_data
    return crafting.book_rows(authorize(state,catalog_data),catalog_data=c)


def source_files():
    return {MANIFEST.relative_to(ROOT).as_posix():MANIFEST_SHA256,**manifest()['source_files']}
