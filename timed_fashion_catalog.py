"""只读原资源等价的限时收藏兼容表，不授予或改变收藏状态。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/mall/timed_fashion_aliases.json'

@lru_cache(maxsize=1)
def aliases():
    data=json.loads(SOURCE.read_bytes())
    if data['schema']!='verified-timed-fashion-compatibility-v1'or data['version']!=1:raise ValueError('Invalid timed fashion compatibility schema')
    for name,digest in data['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError('Timed fashion compatibility source changed: '+name)
    from fashion_advance_catalog import resources
    from gift_timed_fashion_aliases import resources as gift_resources
    return data['items'] | resources()[1] | gift_resources()[0]

def enabled_ids():return frozenset(map(int,aliases()))
