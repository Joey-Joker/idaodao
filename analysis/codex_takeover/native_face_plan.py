"""Native face-model slot and plan protocol plus isolated per-role storage.

Evidence from the current client binary (see static/mall and analysis/protect/out):
- 0x1ce8 CS_MSGID_FACE_MODEL_SYNC: server->client; decoder 0x38f4770 reads
  i32 slot_count(0..15), slot_count BE i32 FaceSlot ids, i32 plan_count(0..15),
  then plan records decoded by 0x38f4350: three BE i32 fields, a BE length
  prefixed C string (1..32 bytes with one terminal NUL) and a variable
  ActorModel decoded by 0x3931930.  FaceSlotTable rows nId=1..3 are
  nLockType="E_FS_LOCK_TYPE_FREE" with nPrice=0; those are the default slots.
- 0x1ce9/0x1ceb/0x1cef requests: a single BE i32 id (client senders 0x2ef7850,
  0x2efb1d0, 0x2e968a0; decoders 0x38f24d0 for unlock, equivalent for others).
- 0x1ced PLAN_RENAME_REQ: BE i32 key plus a 32-byte NUL-terminated name
  (client sender 0x2e990b0 sends fixed 0x24 bytes).
- 0x1cea/0x1cec/0x1cf0 results: two BE i32 values {iRet, id} (decoder 0x38f3320).
- 0x1cee PLAN_RENAME_RSP: {iRet, id, string} (decoder 0x3b59350).
The client only registers handlers for 0x1ce8 and the four responses; no
CS_MSGID_FACE_MODEL request is ever sent, so the server must push the sync.
"""
from pathlib import Path
import json
import os
import struct
import tempfile

from build_create_role_probe import Reader
from native_items import response
from skill_protocol import request_body

SYNC = 0x1ce8
SLOT_UNLOCK, SLOT_UNLOCK_RESULT = 0x1ce9, 0x1cea
PLAN_DELETE, PLAN_DELETE_RESULT = 0x1ceb, 0x1cec
PLAN_RENAME, PLAN_RENAME_RESULT = 0x1ced, 0x1cee
PLAN_SWITCH, PLAN_SWITCH_RESULT = 0x1cef, 0x1cf0
REQUESTS = (SLOT_UNLOCK, PLAN_DELETE, PLAN_RENAME, PLAN_SWITCH)
REJECTED = -120008

SCHEMA = 'tianya-offline-face-plans'
MAX_SLOTS = 15
NAME_LIMIT = 32
# FaceSlotTable free rows nId 1..3; locked rows have no verified price locally.
DEFAULT_SLOTS = (1, 2, 3)


def plan_path(role_store, actor):
    return Path(role_store).parent / ('role_face_plans_%d.json' % actor)


def name_wire(name):
    """BE length-prefixed C string (total including terminal NUL <= 32)."""
    if type(name) is not bytes or len(name) >= NAME_LIMIT or b'\0' in name:
        raise ValueError('invalid face plan name')
    return struct.pack('>I', len(name) + 1) + name + b'\0'


def read_plan_name(reader):
    """Read the plan name of 0x11db/0x1ced.

    The canonical schema uses a length-prefixed string (decoder 0x3ae0b50),
    while the client's fixed 0x60c reset request writes a 32-byte C string
    (sender 0x1b63d30 with strncpy_s at 0x1b63e9f).  Both consume the tail.
    """
    start = reader.pos
    try:
        name = reader.string()
        if reader.pos == len(reader.data):
            return name
    except ValueError:
        pass
    reader.pos = start
    raw = reader.take(32)
    end = raw.find(b'\0')
    if end < 0:
        raise ValueError('unterminated face plan name')
    reader.end()
    return raw[:end]


def _validate_model(hex_text):
    if type(hex_text) is not str:
        raise ValueError('invalid face plan model')
    data = bytes.fromhex(hex_text)
    if data.hex() != hex_text:
        raise ValueError('invalid face plan model')
    reader = Reader(data)
    reader.model()
    reader.end()
    return data


def _validate_name(hex_text):
    if type(hex_text) is not str:
        raise ValueError('invalid face plan name')
    name = bytes.fromhex(hex_text)
    if name.hex() != hex_text or len(name) >= NAME_LIMIT or b'\0' in name:
        raise ValueError('invalid face plan name')
    return name


def _validate(state, actor):
    if type(state) is not dict or state.get('schema') != SCHEMA or state.get('version') != 1:
        raise ValueError('invalid face plan store')
    if set(state) != {'schema', 'version', 'actor', 'unlocked', 'plans'}:
        raise ValueError('invalid face plan store fields')
    if type(actor) is not int or not 0 < actor < 2**64 or state['actor'] != actor:
        raise ValueError('invalid face plan actor')
    unlocked = state['unlocked']
    if type(unlocked) is not list or len(unlocked) > MAX_SLOTS:
        raise ValueError('invalid unlocked face slots')
    for slot in unlocked:
        if type(slot) is not int or not 0 < slot <= MAX_SLOTS:
            raise ValueError('invalid unlocked face slot')
    if unlocked != sorted(set(unlocked)):
        raise ValueError('invalid unlocked face slot order')
    plans = state['plans']
    if type(plans) is not list or len(plans) > MAX_SLOTS:
        raise ValueError('invalid face plans')
    seen = set()
    for plan in plans:
        if type(plan) is not dict or set(plan) != {'slot', 'origin', 'shared', 'name', 'model'}:
            raise ValueError('invalid face plan record')
        slot = plan['slot']
        if type(slot) is not int or slot not in unlocked or slot in seen:
            raise ValueError('invalid face plan slot')
        seen.add(slot)
        if type(plan['origin']) is not int or not -2**31 <= plan['origin'] < 2**31:
            raise ValueError('invalid face plan origin')
        if type(plan['shared']) is not bool:
            raise ValueError('invalid face plan shared flag')
        _validate_name(plan['name'])
        _validate_model(plan['model'])
    return state


def raw(role_store, actor):
    path = plan_path(role_store, actor)
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _default(actor):
    return {'schema': SCHEMA, 'version': 1, 'actor': actor,
            'unlocked': list(DEFAULT_SLOTS), 'plans': []}


def load(role_store, actor):
    blob = raw(role_store, actor)
    if blob is None:
        return _default(actor)
    if len(blob) > 65536:
        raise ValueError('oversized face plan store')
    return _validate(json.loads(blob.decode('utf-8')), actor)


def encode(state, actor):
    _validate(state, actor)
    return json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')


def write(role_store, actor, state):
    data = encode(state, actor)
    path = plan_path(role_store, actor)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass


def restore(role_store, actor, raw):
    path = plan_path(role_store, actor)
    if raw is None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        return
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False) as f:
            tmp = Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass


def with_plan(state, slot, name, model):
    _validate_name(name.hex())
    _validate_model(model.hex())
    plans = [plan for plan in state['plans'] if plan['slot'] != slot]
    plans.append({'slot': slot, 'origin': 0, 'shared': False,
                  'name': name.hex(), 'model': model.hex()})
    plans.sort(key=lambda plan: plan['slot'])
    updated = dict(state, plans=plans)
    return _validate(updated, state['actor'])


def encode_sync(state):
    unlocked, plans = state['unlocked'], state['plans']
    body = struct.pack('>i', len(unlocked))
    body += b''.join(struct.pack('>i', slot) for slot in unlocked)
    body += struct.pack('>i', len(plans))
    for plan in plans:
        body += struct.pack('>iii', plan['slot'], plan['origin'], 1 if plan['shared'] else 0)
        body += name_wire(bytes.fromhex(plan['name'])) + bytes.fromhex(plan['model'])
    return body


def sync_packet(role, role_store):
    state = load(role_store, role['actor_id'])
    return response(SYNC, encode_sync(state))


def _decode_rename(body):
    if len(body) == 36:
        key, = struct.unpack_from('>i', body, 0)
        raw = body[4:36]
        end = raw.find(b'\0')
        if end < 0:
            raise ValueError('unterminated rename name')
        return key, raw[:end]
    if len(body) >= 8:
        key, = struct.unpack_from('>i', body, 0)
        reader = Reader(body[4:])
        name = reader.string()
        reader.end()
        return key, name
    raise ValueError('short rename request')


def _failure(mid, error, key, name=b''):
    result = {SLOT_UNLOCK: SLOT_UNLOCK_RESULT, PLAN_DELETE: PLAN_DELETE_RESULT,
              PLAN_SWITCH: PLAN_SWITCH_RESULT}.get(mid, PLAN_RENAME_RESULT)
    body = struct.pack('>ii', error, key)
    if mid == PLAN_RENAME:
        try:
            body += name_wire(name)
        except ValueError:
            body += name_wire(b'')
    return [response(result, body)]


def handle(mid, inner, role, mall, role_store):
    """Handle CS_MSGID_FACE_MODEL_* requests for the active role."""
    if mid not in REQUESTS or role is None:
        return []
    actor = role['actor_id']
    try:
        if len(inner) < 28 or struct.unpack_from('>Q', inner, 16)[0] != actor:
            raise ValueError('face plan actor')
        body = request_body(mid, inner)
        if mid == PLAN_RENAME:
            key, name = _decode_rename(body)
        else:
            if len(body) != 4:
                raise ValueError('face plan body')
            key, = struct.unpack('>i', body)
            name = b''
    except ValueError:
        return []
    if not 0 < key <= MAX_SLOTS:
        return _failure(mid, REJECTED, key, name)
    from native_purchase_store import PurchaseError, transaction_lock, purchase_save_guard

    store = mall.store
    with transaction_lock(store), purchase_save_guard:
        try:
            state = load(role_store, actor)
            if mid == SLOT_UNLOCK:
                live_mode = os.environ.get('TD_FAST_MOVEMENT') == '1'
                if key not in DEFAULT_SLOTS and not (live_mode and 1 <= key <= MAX_SLOTS):
                    return _failure(mid, REJECTED, key)
                if key not in state['unlocked']:
                    write(role_store, actor,
                          _validate(dict(state, unlocked=sorted((*state['unlocked'], key))), actor))
                    state = load(role_store, actor)
                packets = [response(SLOT_UNLOCK_RESULT, struct.pack('>ii', 0, key))]
                packets.append(response(SYNC, encode_sync(state)))
                return packets
            if mid == PLAN_DELETE:
                plans = [plan for plan in state['plans'] if plan['slot'] != key]
                if len(plans) == len(state['plans']):
                    return _failure(mid, REJECTED, key)
                write(role_store, actor, _validate(dict(state, plans=plans), actor))
                return [response(PLAN_DELETE_RESULT, struct.pack('>ii', 0, key)),
                        response(SYNC, encode_sync(load(role_store, actor)))]
            if mid == PLAN_RENAME:
                if not name:
                    return _failure(mid, REJECTED, key, name)
                plans = []
                found = False
                for plan in state['plans']:
                    if plan['slot'] == key:
                        found = True
                        plan = dict(plan, name=name.hex())
                    plans.append(plan)
                if not found:
                    return _failure(mid, REJECTED, key, name)
                write(role_store, actor, _validate(dict(state, plans=plans), actor))
                return [response(PLAN_RENAME_RESULT,
                                 struct.pack('>ii', 0, key) + name_wire(name)),
                        response(SYNC, encode_sync(load(role_store, actor)))]
            if os.environ.get('TD_FAST_MOVEMENT') == '1':
                plan = next((p for p in state['plans'] if p['slot'] == key), None)
                if plan is None:
                    return _failure(mid, REJECTED, key)
                new_model = bytes.fromhex(plan['model'])
                old_model = bytes.fromhex(role['model'])
                if new_model[:4] != old_model[:4]:
                    return _failure(mid, REJECTED, key)
                from copy import deepcopy
                from hashlib import sha256
                from native_purchase_store import commit_role_edit
                from native_role_face import result as face_result
                from native_role_store import encode_roles, load_roles
                roles = load_roles(role_store) or ()
                current = next((r for r in roles if r['actor_id'] == actor), None)
                if current is None:
                    return _failure(mid, REJECTED, key)
                token = sha256(f'{mall.nonce}:plan:{key}:{int(store.wall_clock())}'.encode('utf-8')).hexdigest()
                updated = dict(current, model=new_model.hex(), face_request=token)
                commit_role_edit(store, deepcopy(store.state), encode_roles([updated if r['actor_id'] == actor else r for r in roles]))
                role.update(model=updated['model'], face_request=updated['face_request'])
                mall._restore()
                return [response(PLAN_SWITCH_RESULT, struct.pack('>ii', 0, key)),
                        face_result(0, new_model, key)]
            # Switching applies another saved model to the current role; local
            # policy does not implement this cross-record commit, reject cleanly.
            return [response(PLAN_SWITCH_RESULT, struct.pack('>ii', REJECTED, key))]
        except (PurchaseError, OSError, ValueError) as error:
            message = ('脸型方案暂时无法处理。' if isinstance(error, OSError) else
                       str(error) or '脸型方案暂时无法处理。')
            from native_system_chat import build_system_chat
            return [*_failure(mid, REJECTED, key, name),
                    build_system_chat(message, server_time=int(store.wall_clock()))]
