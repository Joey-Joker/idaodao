"""原419份图案道具及三展示位配置；期限来自各道具，不按图案猜时长。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/gifts/head_print_item_resources_20261205.json'
SOURCE_SHA256='bfc2df02a554b6c92f60a61ecc947338a98b570516eed37312376149237c54e5'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original head print item resources changed')
    doc=json.loads(raw)
    if doc['schema']!='original-head-print-items-v1':
        raise ValueError('Unsupported head print item resources')
    return doc


def apply_rules(catalog,rows,policies,items):
    source=resources()
    for key,entry in source['items'].items():
        row,policy=entry['item'],entry['policy']
        if rows[key]!=row or policies[key]!=policy or items[key]['kind']!='normal':
            raise ValueError('Original head print item or policy changed: '+key)
    for key in source['additional_ids']:
        entry=source['items'][key];row=entry['item']
        catalog['items'][key]=dict(id=int(key),name=row['name'],min_level=row['min_level'],max_level=row['max_level'],
            binding=entry['policy']['binding'],cooldown_ms=round(row['cooldown']),script=row['other_effect'],
            mode='native_head_print',head_print=int(entry['style']['nID']),head_print_seconds=entry['seconds'],
            head_print_notice=entry['notice'],grants=[])
        catalog['unsupported'].pop(key,None)
