"""原250种琅纹右键转入现有管理库存；扣实例和回执由养成事务提交。"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
from native_langwen import state
from native_longzhu import normalize

SOURCE=Path(__file__).resolve().parent/'static/equipment_growth/langwen_item_use250_20261206.json'
SOURCE_SHA256='0ea575dce64901a3e26319dbf55d72abe1e4ecc2df7033845e0003c87a0a1e0a'


@lru_cache(maxsize=1)
def item_rules():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Original Langwen item use resources changed')
    return json.loads(raw)['items']


def quote_import(role,progress,command,now):
    tid=command['template_id'];count=command['count'];rule=item_rules()[str(tid)]
    if type(count)is not int or not 1<=count<=rule['batch_max']:raise ValueError('琅纹使用数量超出原批量上限')
    if role['level']<rule['min_level']or(rule['max_level']and role['level']>rule['max_level']):
        raise ValueError('琅纹使用等级不符')
    source=next((i for i in role['inventory']if i['guid']==command['guid']),None)
    if (source is None or source['template_id']!=tid or source['container']!=2 or
            source['subtype']!=0 or source['flags']not in(0,1)or source['count']<count):
        raise ValueError('琅纹实例或数量已变化')
    proposed=normalize(progress,role['career']);value=state(proposed);bag=dict(value['bag'])
    total=bag.get(tid,0)+count
    if total>=2**31:raise ValueError('琅纹库存数量超出原消息范围')
    bag[tid]=total
    value['bag']=[[item,amount]for item,amount in sorted(bag.items())]
    proposed['langwen']=value;state(proposed)
    return dict(progress=proposed,consumes=[dict(guid=command['guid'],count=count)])
