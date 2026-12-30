"""琉璃身的取消动作及当前状态图标的主动解除。"""
from copy import deepcopy
from functools import cache
import hashlib
import json
from pathlib import Path

from native_buff_protocol import build_buff_remove


ROOT = 20200957
CANCEL = 20200981
POSE = 401079
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_liuli_cancel_original.json'
SOURCE_SHA = '4c643eab846696b9365b74507bc208895b035106530404e32e057e5b8878b99c'


@cache
def cancel_row():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Original Liuli cancel skill changed')
    return json.loads(raw)['row']


def owns(row, actor):
    return (row['id'] == POSE and row['source'] == actor
            and row.get('literal_book_source') == ROOT and row.get('literal_book_anchor') == ROOT)


def dismiss(entry, scope, serial):
    from fashion_temporary_skills import changes

    before = entry.state
    if before is None or entry.scope != scope:
        return []
    actor = entry.actor
    row = before['buffs'].get(str(actor), {}).get(str(POSE))
    if row is None or row['serial'] != serial or row['until'] <= entry.clock() or not owns(row, actor):
        return []
    after = deepcopy(before)
    del after['buffs'][str(actor)][str(POSE)]
    after['version'] += 1
    packets = [build_buff_remove(actor, POSE, serial), *changes(entry, before, after)]
    entry.state = after
    return packets
