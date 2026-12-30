"""Original merchant-only world catalog merge; no borrowed NPC functions."""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json
BASE=Path(__file__).resolve().parent
@lru_cache(maxsize=1)
def _sources():
    d=json.loads((BASE/'static/identity/merchant_services.json').read_text('utf8'))
    if d['schema']!='original-shanggu-system-merchants-v1':raise ValueError('merchant service source schema')
    for p,sha in d['sources'].items():
        if hashlib.sha256((BASE/p).read_bytes()).hexdigest()!=sha:raise ValueError('merchant service original source SHA')
    return d
def merge_world_catalog(existing):
    out=copy.deepcopy(existing)
    for mid,row in _sources()['worlds'].items():
        mid=int(mid);manifest=copy.deepcopy(row['manifest']);functions=copy.deepcopy(row['functions'])
        if mid not in out:out[mid]=(manifest,functions);continue
        old,f=out[mid];indexed={p['instance_id']:p for p in old['npcs']}
        for point in manifest['npcs']:
            previous=indexed.get(point['instance_id'])
            if previous and any(previous[k]!=point[k]for k in('template_id','position')):raise ValueError('merchant original point conflict')
            if previous is None:old['npcs'].append(point)
        for tid,definition in manifest['definitions'].items():old['definitions'].setdefault(tid,definition)
        f['npcs'].update(functions['npcs'])
    return out
