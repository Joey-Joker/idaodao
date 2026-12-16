"""执手双方的原状态、临时松手和实例配对。"""
from functools import lru_cache
import hashlib
import json

ROOT = 20182874
RELEASE = 20182875
LINK = 'hand_peer'
BUFFS = frozenset((400699, 400700, 400708))
STATUS = 55  # StatusTypeTemplate: 2D96811..2D9681D, E_ST_HOLDING_HAND.
STATUSES = ((STATUS, 1),)
_BUFF_DIGESTS = {
    400699: '79128887c4639367a9dadf7f7ddd876abfcc84b9558a85f9c2dab34dcaed1596',
    400700: 'db7cb8a07badd5724f952ecec71775ffef11d655c91da4953f3a197ea900594b',
    400708: 'f2d1e882712a7ceb59b0b3ee103fd982020911cdc398f02573bf4abc5de8d364',
}


@lru_cache(maxsize=3)
def verify_buff(buff):
    from literal_skill_books import buff_material
    row = buff_material()[buff]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != _BUFF_DIGESTS[buff]:
        raise ValueError('Original holding hands Buff changed')


@lru_cache(maxsize=1)
def release_row():
    from static.mall.fashion_resources.parse_skill_logical_source import SOURCE, Reader, entry_row, schema
    with SOURCE.open('rb') as source:
        source.seek(463915)
        raw = source.read(819)
    if hashlib.sha256(raw).hexdigest() != '581c623c96bf9ba422e1e8cf2e87467fe5fb86f00c3e659c1f1399daec834a81':
        raise ValueError('Original holding hands release row changed')
    return entry_row(Reader(raw).record(schema())['fields'])


def member(state, actor, *, key=LINK):
    return next((row for row in state['buffs'].get(str(actor), {}).values() if key in row), None)


def bind(first, second, first_snapshot, second_snapshot, *, key=LINK):
    for row, partner, other in ((first, second, second_snapshot), (second, first, first_snapshot)):
        if row['source'] != other.lease.actor:
            raise ValueError('Original paired Buff source differs from its partner')
        row[key] = (other.lease.token, other.context['scope'], other.entry_id, partner['id'], partner['serial'])


def matches(binding, peer, entry_id, scope, buff_id, serial):
    return binding == (peer.token, scope, entry_id, buff_id, serial)
