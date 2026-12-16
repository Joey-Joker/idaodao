"""原stAffix_card（normal selector15）的两个I32字段；不生成洗练结果。"""
from functools import lru_cache
from pathlib import Path
import json, struct

ROOT = Path(__file__).resolve().parent
SUBTYPE = 15


@lru_cache(maxsize=1)
def templates():
    rows = json.loads((ROOT/'static/affix/affix_item_cfg_scalars_20261111.json').read_bytes())['items']
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    return rows, items


def validate_item(template_id, value):
    rows, items = templates()
    source = rows.get(str(template_id))
    if source is None or source['isMaterialAffix'] or items[str(template_id)]['ext_param_type'] != 34:
        raise ValueError('词缀卡扩展必须属于原词缀卡模板')
    if type(value) is not dict or set(value) != {'reward_tid', 'cost_tid'}:
        raise ValueError('词缀卡扩展字段无效')
    for name in ('reward_tid', 'cost_tid'):
        if type(value[name]) is not int or not 0 <= value[name] < 2**31:
            raise ValueError('词缀卡扩展必须使用原非负I32模板字段')
    if value['reward_tid']:
        target = rows.get(str(value['reward_tid']))
        if target is None or target['isMaterialAffix']:
            raise ValueError('词缀卡候选模板不存在')
    if value['cost_tid'] and items.get(str(value['cost_tid']), {}).get('kind') != 'normal':
        raise ValueError('词缀卡消耗模板不存在')
    return value


def encode(value):
    return struct.pack('>ii', value['reward_tid'], value['cost_tid'])
