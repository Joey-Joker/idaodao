"""Old-estate dresser seating, accessory lookup and ink unlocks."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import struct

from skill_protocol import response


TEMPLATE = 222007
ACTION_POINT = 1
RADIUS = 200  # HouseActionTypeInfoTable row 201.
QUERY_REPLY = 0x6C9C
EXEC_REPLY = 0x6C9A
UNLOCK_FUNCTION = 4
APPLY_FUNCTION = 5
APPLY_SELECTOR = 3
APPLY_ACCESSORY = 99999
POWDER = 576001
INK = 576002
ALREADY_UNLOCKED = -190288
INVALID_MODEL = -190289
INK_REQUIRED = -190291
POWDER_REQUIRED = -190292
NO_CHANGE = -190293
SOURCE = Path(__file__).with_name('static') / 'mall/legacy_dresser_ink_unlock_original_20261121.json'
SOURCE_SHA256 = 'c259f2077b52c3095b685f8e99a1b5c40e495fa14128ec54a088b69e3e8ca934'
_UNLOCK = struct.Struct('>Q6i')
_ACCESSORY = struct.Struct('>iQii')
_APPLY = struct.Struct('>Q5iQ220s220s')
APPLY_BODY_SIZE = _APPLY.size
# Original stDresserMakeupData (3944250) to stActorFullModel (3931930).
# The final span follows the variable array of facial customization parameters.
_MAKEUP_TO_MODEL = (
    (4, 4, 8), (8, 12, 20), (20, 4, 40), (24, 16, 48), (40, 4, 68),
    (44, 8, 76), (52, 8, 92), (60, 24, 112), (84, 4, 44), (88, 8, 84), (96, 4, 72),
)
_MAKEUP_IDS = (4, 8, 12, 16, 20, 24, 28, 32, 36, 44, 48, 84, 144, 168)
_NON_FLOATS = frozenset((0, 204, *_MAKEUP_IDS))
_COLLECTED_ID_OFFSETS = {'BEARD': 20, 'EYEBROW': 28, 'SKIN': 44, 'EYELINER': 48, 'TATTOO': 60}


@cache
def unlock_rows():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('旧家园妆台彩墨配置发生变化')
    return {int(key): row for key, row in json.loads(raw)['unlock']['rows'].items()}


def validate(saved):
    if (type(saved) is not list or any(type(ident) is not int or ident not in unlock_rows() for ident in saved)
            or sorted(set(saved)) != saved):
        raise ValueError('旧家园妆容解锁存档无效')


def decode_unlock(body):
    rid, template, function, selector, accessory, unlock_type, category = _UNLOCK.unpack(body)
    if (template, function, selector, unlock_type) != (TEMPLATE, UNLOCK_FUNCTION, UNLOCK_FUNCTION, 1):
        raise ValueError('旧家园妆容解锁类型无效')
    return rid, accessory, category


def decode_apply(body):
    rid, template, function, selector, accessory, usage, furniture, makeup, _old = _APPLY.unpack(body)
    if (template, function, selector, accessory, usage, furniture) != (
            TEMPLATE, APPLY_FUNCTION, APPLY_SELECTOR, APPLY_ACCESSORY, 5, rid):
        raise ValueError('旧家园妆台换妆类型无效')
    return rid, makeup


def project_makeup(model, makeup):
    if makeup[:4] != model[:4]:
        raise ValueError('妆台换妆需要保留角色体型')
    for offset in range(4, len(makeup), 4):
        if offset in _NON_FLOATS:
            if offset != 204 and struct.unpack_from('>i', makeup, offset)[0] < -1:
                raise ValueError('妆台外观编号无效')
        elif not isfinite(struct.unpack_from('>f', makeup, offset)[0]):
            raise ValueError('妆台外观参数无效')
    count, = struct.unpack_from('>i', model, 136)
    suffix = 140 + 40 * count
    updated = bytearray(model)
    for start, size, dest in _MAKEUP_TO_MODEL:
        updated[dest:dest + size] = makeup[start:start + size]
    updated[suffix + 4:] = makeup[100:]
    return bytes(updated)


def appearance_sync(actor, model):
    # DA3 selector 38 applies stReset_model to the actor by RID.
    return response(0xDA3, struct.pack('>QBBB', actor, 1, 0, 38) + model)


def query_reply(rid, grade=0, *, actor=0, unlocked=(), error=0):
    header = struct.pack('>iQiiiii', error, rid, TEMPLATE, grade, 0, 0, len(unlocked))
    rows = b''.join(_ACCESSORY.pack(accessory, actor, 0, 0) for accessory in unlocked)
    return response(QUERY_REPLY, header + rows + struct.pack('>iB', 2, 0))


def unlock_reply(rid, accessory, error=0, *, grade=0, owner=False, size=0):
    body = struct.pack('>iQiiiiiBiBii', error, rid, TEMPLATE, UNLOCK_FUNCTION, UNLOCK_FUNCTION,
                       accessory, grade, owner, size, int(not error), 0, 0)
    return response(EXEC_REPLY, body)


def apply_reply(rid, error=0, *, grade=0, owner=False, size=0):
    body = struct.pack('>iQiiiiiiBiBii', error, rid, TEMPLATE, APPLY_FUNCTION, APPLY_SELECTOR,
                       APPLY_ACCESSORY, 5, grade, owner, size, int(not error), 0, 0)
    return response(EXEC_REPLY, body)


def _changed_ids(previous, updated):
    suffix = 140 + 40 * struct.unpack_from('>i', previous, 136)[0]
    offsets = (8, 20, 24, 28, 40, 48, 52, 56, 60, 76, 80, 44, suffix + 48, suffix + 72)
    return {offset: struct.unpack_from('>i', updated, offset)[0] for offset in offsets
            if previous[offset:offset + 4] != updated[offset:offset + 4]}


def _allowed_makeup(state, body_type, changed_ids):
    from native_appearance_unlock import BODY_TYPES, rules

    unlocked = state.legacy_house.get('dresser_unlocks', ())
    changed = ({changed_ids.get(8)}, {value for offset, value in changed_ids.items() if offset != 8})
    for accessory, (model, gender, category, _) in unlock_rows().items():
        if gender == body_type and model in changed[category] and accessory not in unlocked:
            return False
    for record, row in rules().items():
        offset = _COLLECTED_ID_OFFSETS.get(row['eUnlockType'].removeprefix('E_UT_'))
        if (record not in state.appearance_unlocks and changed_ids.get(offset, 0) > 0
                and changed_ids[offset] == int(row[BODY_TYPES[body_type]])):
            return False
    return True


def publish_apply(session, updated, reply):
    role, mall = session.role, session.active[2]
    role.update(model=updated['model'], face_request=updated['face_request'])
    mall._restore()
    return [appearance_sync(mall.actor, bytes.fromhex(role['model'])), reply, *mall.snapshot_packets()]


def apply(session, inner, rid, makeup, grade, owner, size):
    from housing_land_auction import SAVE_FAILED
    from native_purchase_store import PurchaseError, RoleEditPending, commit_role_edit
    from native_role_store import encode_roles, load_roles
    from native_system_chat import build_system_chat

    mall = session.active[2]
    store = mall.store
    token = sha256(mall.nonce.encode() + b':dresser:' + inner).hexdigest()
    reply = apply_reply(rid, grade=grade, owner=owner, size=size)
    try:
        roles = load_roles(session.roles.store) or ()
        current = next((row for row in roles if row['actor_id'] == store.actor), None)
        if current is None:
            raise PurchaseError('找不到妆台使用者的角色存档。')
    except (OSError, ValueError) as error:
        mall.emit('legacy_dresser_apply_save_failed', actor=store.actor, furniture=rid, reason=str(error))
        return [apply_reply(rid, SAVE_FAILED)]
    if current.get('face_request') == token:
        session.housing.bath.dresser_delivery = None
        return publish_apply(session, current, reply)
    previous = bytes.fromhex(current['model'])
    try:
        model = project_makeup(previous, makeup)
    except ValueError:
        return [apply_reply(rid, INVALID_MODEL)]
    if model == previous:
        return [apply_reply(rid, NO_CHANGE)]
    body_type = struct.unpack_from('>i', previous)[0]
    if not _allowed_makeup(store.state, body_type, _changed_ids(previous, model)):
        return [apply_reply(rid, INVALID_MODEL)]
    draft = deepcopy(store.state)
    try:
        store._consume_exchange_items(draft, POWDER, 1)
    except PurchaseError:
        return [apply_reply(rid, POWDER_REQUIRED)]
    updated = dict(current, model=model.hex(), face_request=token)
    try:
        commit_role_edit(store, draft, encode_roles([updated if row is current else row for row in roles]))
    except RoleEditPending as error:
        session.housing.bath.dresser_delivery = updated, reply
        return [build_system_chat(str(error), server_time=int(store.wall_clock()))]
    except (OSError, PurchaseError) as error:
        mall.emit('legacy_dresser_apply_save_failed', actor=store.actor, furniture=rid, reason=str(error))
        return [apply_reply(rid, SAVE_FAILED)]
    return publish_apply(session, updated, reply)


def unlock(mall, rid, accessory, category, grade, owner, size):
    from housing_land_auction import SAVE_FAILED
    from native_purchase_store import PurchaseError

    store = mall.store
    body_type = int.from_bytes(bytes.fromhex(mall.role['model'])[:4], 'big')
    row = unlock_rows().get(accessory)
    if row is None or (body_type, category) != tuple(row[1:3]):
        return [unlock_reply(rid, accessory, INVALID_MODEL)]
    unlocked = store.state.legacy_house.get('dresser_unlocks', [])
    if accessory in unlocked:
        return [unlock_reply(rid, accessory, ALREADY_UNLOCKED)]
    required = row[3]
    draft = deepcopy(store.state)
    try:
        store._consume_exchange_items(draft, INK, required)
    except PurchaseError:
        return [unlock_reply(rid, accessory, INK_REQUIRED)]
    try:
        draft.legacy_house['dresser_unlocks'] = sorted([*unlocked, accessory])
        store.assert_current_save()
        store._commit(draft)
    except (OSError, PurchaseError) as error:
        mall.emit('legacy_dresser_unlock_save_failed', actor=store.actor, furniture=rid, reason=str(error))
        return [unlock_reply(rid, accessory, SAVE_FAILED)]
    mall._restore()
    return [unlock_reply(rid, accessory, grade=grade, owner=owner, size=size), *mall.snapshot_packets(),
            query_reply(rid, grade, actor=store.actor, unlocked=draft.legacy_house['dresser_unlocks'])]
