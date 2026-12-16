"""原SkillLogical缓存与运行时定义交叉核验后的+10类别向量。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json

SOURCE=Path(__file__).resolve().parent/'static/mall/fashion_resources/fashion_source_categories_20261118.json'
SHA='00b42a56f50e8c6e21da798e0a7d538a744f51a1ac7642de7cf0800dfcbb5959'


@lru_cache(maxsize=1)
def material():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('Original fashion category source changed')
    return json.loads(raw)['rows']


def additional(row):
    original=material().get(str(row.get('id')))
    if original is None:return None
    if list(row['words'][11:15])!=original['fixed']:raise ValueError('Original fashion fixed categories changed')
    return tuple(original['additional'])
