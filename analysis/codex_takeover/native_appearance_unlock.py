"""Original material-based appearance unlock and collection messages."""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from skill_protocol import request_body, response


UNLOCK, RESULT, QUERY, SYNC = 0x3E9, 0x3EA, 0x3EB, 0x3EC
REJECTED = 0xFF88B107 - 2**32  # XYERR_APPEARANCE_UNLOCK_INAVLID_ID
SOURCE = Path(__file__).resolve().parent / 'static/mall/appearance_unlock_material_original_20261120.json'
SOURCE_SHA256 = 'c795b2cdbe2d940f899b4e6fa63a2dd3ba1a909873cb5e6d878541b6eac4bb78'
CATEGORIES = ('SKIN', 'TATTOO', 'BEARD', 'PUPIL', 'EYELINER', 'EYEBROW')
BODY_TYPES = ('iMaleUnlockID', 'iFemaleUnlockID', 'iLoliUnlockID')
SKIN_ID = 409
SKIN_ROW = 1


@cache
def rules():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original appearance unlock table has changed')
    data = json.loads(raw)
    return {int(row['iID']): row for row in data['rows'] if int(row['iID']) in data['item_unlock_rows']}


@cache
def achievement_rules():
    from achievement_catalog import catalog
    ids = {a for row in catalog()['definitions'].values() for kind, a, b in row['rewards'] if kind == 12}
    data = json.loads(SOURCE.read_bytes())
    return {int(row['iID']): row for row in data['rows'] if int(row['iID']) in ids}


def validate(unlocks):
    allowed = rules().keys() | achievement_rules().keys()
    if (type(unlocks) is not list or any(type(row) is not int or row not in allowed for row in unlocks)
            or unlocks != sorted(set(unlocks))):
        raise ValueError('Invalid saved appearance collection')


def validate_skin_change(state, old_model, model):
    from native_purchase_store import PurchaseError

    if (struct.unpack_from('>i', model, 44)[0] == SKIN_ID
            and struct.unpack_from('>i', old_model, 44)[0] != SKIN_ID
            and SKIN_ROW not in state.appearance_unlocks):
        raise PurchaseError('请使用晖膏解锁该肤色。')


def collect(store, draft, requested):
    from native_purchase_store import PurchaseError

    change = sorted(set(requested).difference(draft.appearance_unlocks))
    table = rules()
    if any(record not in table for record in change):
        raise PurchaseError('这项妆容的原解锁条件尚未接通。')
    for record in change:
        row = table[record]
        store._consume_exchange_items(draft, int(row['iItemID']), int(row['iItemNum']))
    if change:
        draft.appearance_unlocks = sorted((*draft.appearance_unlocks, *change))
    return bool(change)


def snapshot(state, model):
    by_kind = {key: [] for key in CATEGORIES}
    body_type = BODY_TYPES[struct.unpack_from('>i', model)[0]]
    definitions = {**achievement_rules(), **rules()}
    for record in state.appearance_unlocks:
        row = definitions[record]
        by_kind[row['eUnlockType'].removeprefix('E_UT_')].append(int(row[body_type]))
    return response(SYNC, b''.join(struct.pack(f'>i{len(ids)}i', len(ids), *ids) for ids in by_kind.values()))


def handle(mid, inner, role, mall):
    from native_purchase_store import PurchaseError, transaction_lock
    from native_system_chat import build_system_chat

    if int.from_bytes(inner[16:24], 'big') != role['actor_id']:
        return []
    try:
        body = request_body(mid, inner)
        if len(body) != 4:
            return []
        record, = struct.unpack('>i', body)
    except ValueError:
        return []
    store = mall.store
    model = bytes.fromhex(role['model'])
    if mid == QUERY:
        return [snapshot(store.state, model)]
    try:
        with transaction_lock(store):
            store.assert_current_save()
            draft = deepcopy(store.state)
            changed = collect(store, draft, (record,))
            if changed:
                store._commit(draft)
                mall._restore()
            return [*(mall.snapshot_packets() if changed else []),
                    response(RESULT, struct.pack('>ii', 0, record)), snapshot(store.state, model)]
    except (PurchaseError, OSError) as error:
        message = ('解锁材料不足。' if str(error) == 'Insufficient exchange items' else
                   '妆容解锁暂时无法保存。' if isinstance(error, OSError) else str(error))
        return [response(RESULT, struct.pack('>ii', REJECTED, record)),
                build_system_chat(message, server_time=int(store.wall_clock()))]
