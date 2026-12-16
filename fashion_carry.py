"""抱情和携情的原姿态及双方实例绑定。"""
from functools import lru_cache
from pathlib import Path
import hashlib
import json

import fashion_holding_hands as hands

ROOT = 20163001
RELEASE = 20163002
GATE = 400501
LINK = 'carry_peer'
CARRIERS = frozenset((300014, 300016, 400064, 400066, 400068))
PASSENGERS = frozenset((300015, 300017, 400065, 400067, 400069))
POSES = CARRIERS | PASSENGERS
STATUSES = ((54, 1),)
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/carry_original_sources.json'
SOURCE_SHA = 'ab49ca7afadb4780f54213f4ebe7a749961c6206cab9afacf9ef64f7cad1cf6a'


@lru_cache(maxsize=1)
def material():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Original carry source changed')
    return json.loads(raw)


@lru_cache(maxsize=11)
def verify_buff(buff):
    from literal_skill_books import buff_material

    raw = json.dumps(buff_material()[buff], sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != material()['buff_sha'][str(buff)]:
        raise ValueError('Original carry Buff changed')


def member(state, actor):
    return hands.member(state, actor, key=LINK)


def bind(state, source, target):
    verify_buff(GATE)
    pairs = tuple(state['buffs'][str(s.lease.actor)] for s in (source, target))
    first, second = (next(row for row in pair.values() if row['id'] in POSES and row['literal_book_anchor'] == ROOT)
                     for pair in pairs)
    if (first['id'] in CARRIERS) == (second['id'] in CARRIERS):
        raise ValueError('Original carry roles must be complementary')
    hands.bind(first, second, source, target, key=LINK)
    for rows, pose in zip(pairs, (first, second), strict=True):
        rows[str(GATE)]['carry_pose_serial'] = pose['serial']


def gate_matches(row, pose):
    return pose is not None and row.get('carry_pose_serial') == pose['serial'] and row['source'] == pose['source']
