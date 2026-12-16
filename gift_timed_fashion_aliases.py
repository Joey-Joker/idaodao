"""原礼包限时外观与衣柜原件的233字段等价关系；不改绑定或属性。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/mall/gift_timed_fashion_equivalence_20261203.json'
SOURCE_SHA256='92556779ae99d0c5b1ac08aa708a14bd628ad3b59b9fd9e04eab0339bbde2469'
CHOICE_SOURCE=SOURCE.with_name('gift_timed_choice_equivalence_20261203.json')
CHOICE_SHA256='5b9f8431902a5b9585707d0097d8ac1aba62e134f185c019b54d0d9294a903f6'

@cache
def choice_resources():
    raw=CHOICE_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CHOICE_SHA256:
        raise ValueError('Original timed choice fashion resources changed')
    doc=json.loads(raw)
    if doc['schema']!='original233-timed-choice-gifts-v1':
        raise ValueError('Unsupported timed choice fashion schema')
    return doc

@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original gift timed fashion equivalence changed')
    doc=json.loads(raw)
    if doc['schema']!='original233-gift-timed-fashion-equivalence-v1':
        raise ValueError('Unsupported gift timed fashion equivalence schema')
    choices=choice_resources()['pairs']
    aliases={};lifetimes={}
    for key,pair in (doc['pairs']|choices).items():
        row=pair['original']['row'];canonical=pair['canonical']['row'];fashion=pair['fashion']
        differences={f for f in row if row[f]!=canonical[f]}
        allowed={'dwStringID','szName','szExplain','enumExpireType','nExpireDuration'}
        if key in choices:
            # 仅作收藏映射；实体道具仍用原CommonReward及自身绑定枚举。
            allowed.add('enumBinding')
        if (differences-allowed
                or row['enumExpireType']!=3 or row['nExpireDuration']<=0
                or any(row[f]for f in('enumExpireType2','nExpireDuration2','ExpireCronArray','ExpireCron2Array','dwCountLimitID'))):
            raise ValueError('Unrecovered original gift timed fashion effect: '+key)
        aliases[key]=dict(template_id=row['dwStringID'],canonical_template=canonical['dwStringID'],
            fashion_id=fashion['fashion_id'],name=row['szName'],kind=fashion['type_string'],
            positions=row['szPositionArray'],duration=row['nExpireDuration'],
            raw_sha256=pair['original']['slice_sha256'],canonical_raw_sha256=pair['canonical']['slice_sha256'])
        lifetimes[key]=dict(expire_type=3,expire_duration=row['nExpireDuration'],expire_type2=0,
            expire_duration2=0,expire_cron_bytes=0,expire_cron2_bytes=0)
    return aliases,lifetimes
