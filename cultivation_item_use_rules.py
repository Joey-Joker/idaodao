"""三类现有养成导入物品的原等级和冷却，不解释未恢复的玩法字段。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/cultivation/cultivation_item_use_boundaries_20261206.json'
SOURCE_SHA256='3b60020687674f15ae7355580516120d4557484c274737884012c92e00d73f70'

@cache
def item_rules():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Original cultivation item use resources changed')
    result=json.loads(raw)['items']
    from literal_gem_imports import resources as script_imports
    for key,record in script_imports().items():
        row=record['item']
        rule=dict(system='jingmai',min_level=row['nLimitLVMin'],max_level=row['nLimitLVMax'],cooldown_ms=round(row['fCDLength']))
        if key in result and result[key]!=rule:raise ValueError('Original named-gem use boundary changed:'+key)
        result[key]=rule
    return result
