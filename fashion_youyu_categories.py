"""已登记原客户端固定200/204的真实+10类别向量，覆盖旧+140误读。"""
from pathlib import Path
from functools import lru_cache
import hashlib,json

SOURCE=Path(__file__).resolve().parent/'static/mall/fashion_resources/37fd5ed9cfd14e87a2e5696205a8b6fe_youyu_skill_categories_v2.json'
SHA='90dbcbd236c3a1456ecbfd49a89c765d2b2bda8d8ec0e1f53c17a3d879ccbeae'
IDS=(20201200,20201204)


@lru_cache(maxsize=1)
def material():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('Original Youyu category source changed')
    return {row['id']:row for row in json.loads(raw)['conditions']['skills']['rows']}


def additional(row):
    original=material()[row['id']]
    if row['words'][11:15]!=original['words'][11:15]:raise ValueError('Original Youyu fixed categories changed')
    return tuple(original['additional_categories'])
