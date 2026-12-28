"""Native multi-body-type switch protocol (QSUIBodyTypeSwitchPanel, 0x8c29..0x8c2e).

Binary-verified against WeGame 2026-12-28 DX12 (stChange_body_cs_pkg):
- 0x8c29 CS_MSGID_CHANGE_BODY_QUERY     (C->S): >i iReserved
- 0x8c2a CS_MSGID_CHANGE_BODY_SYNC      (S->C): >i iRet + stChangeBodyInfo:
    >i iBody_data_num (0..3)
    iBody_data_num * (>iii: iBody_type, iBody_status, iFree_change_face_num)
    >q llLast_change_body_timestamp
    >i iChange_body_num
- 0x8c2b CS_MSGID_CHANGE_BODY_UNLOCK_REQ (C->S): >i iGender (0=成男, 1=成女, 2=少女)
- 0x8c2c CS_MSGID_CHANGE_BODY_UNLOCK_RSP (S->C): >ii (iRet, iGender)
- 0x8c2d CS_MSGID_CHANGE_BODY_CHANGE_REQ (C->S): >i iFace_slot_id
- 0x8c2e CS_MSGID_CHANGE_BODY_CHANGE_RSP (S->C): >i iRet
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import tempfile

from build_create_role_probe import Reader
import native_face_plan
from native_items import NormalItem, response
from native_purchase_store import (
    PurchaseError,
    RoleEditPending,
    commit_role_edit,
    purchase_save_guard,
    transaction_lock,
)
from native_role_face import GENDER_CHANGE_PILLS, gender_result
from native_role_store import encode_roles, load_roles
from native_system_chat import build_system_chat
from skill_protocol import request_body

QUERY_REQ = 0x8c29
SYNC_RSP = 0x8c2a
UNLOCK_REQ = 0x8c2b
UNLOCK_RSP = 0x8c2c
CHANGE_REQ = 0x8c2d
CHANGE_RSP = 0x8c2e
REQUESTS = (QUERY_REQ, UNLOCK_REQ, CHANGE_REQ)

REJECTED = -120008
SCHEMA = 'tianya-offline-body-types'
BODY_TYPES = (0, 1, 2)
BODY_NAMES = {0: '默认成男', 1: '默认成女', 2: '默认少女'}

# ChangeBodyChangeBodyTable raw CD is 1800s (30 min); symbolic 5s in live mode.
RAW_COOLDOWN = 1800
LIVE_COOLDOWN = 5

# Complete career -> supported body types mapping (matches QSUIBodyTypeSwitchPanel rules).
CAREER_GENDERS = {career: (0, 1, 2) for career in (0, 1, 2, 3, 4, 5, 8, 9, 12, 13)}
CAREER_GENDERS.update({
    6: (0,),       # 少林: 成男
    7: (1, 2),     # 天香: 成女、少女
    10: (0, 1),    # 从龙: 成男、成女
    11: (2,),      # 雪衣: 少女
})

_CHILD_MODEL_CACHE = None


def _live_mode():
    return os.environ.get('TD_FAST_MOVEMENT') == '1'


def _cooldown():
    return LIVE_COOLDOWN if _live_mode() else RAW_COOLDOWN


def state_path(role_store, actor):
    return Path(role_store).parent / ('role_body_types_%d.json' % actor)


def role_gender(role):
    return struct.unpack_from('>i', bytes.fromhex(role['model']))[0]


def _default_state(role):
    g = role_gender(role)
    unlocked = [g] if g in BODY_TYPES else [0]
    return {
        'schema': SCHEMA,
        'version': 1,
        'actor': role['actor_id'],
        'unlocked': unlocked,
        'free_face': {'0': 0, '1': 0, '2': 0},
        'last_change_time': 0,
        'change_num': 0,
    }


def _validate(state, role):
    if type(state) is not dict or state.get('schema') != SCHEMA or state.get('version') != 1:
        raise ValueError('invalid body type state')
    actor = role['actor_id']
    if state.get('actor') != actor:
        raise ValueError('body type state actor mismatch')
    cur = role_gender(role)
    unlocked = sorted(set(int(v) for v in state.get('unlocked', []) if v in BODY_TYPES))
    if cur in BODY_TYPES and cur not in unlocked:
        unlocked = sorted(set(unlocked) | {cur})
    raw_free = state.get('free_face') or {}
    free_face = {str(g): max(0, int(raw_free.get(str(g), 0))) for g in BODY_TYPES}
    return {
        'schema': SCHEMA,
        'version': 1,
        'actor': actor,
        'unlocked': unlocked,
        'free_face': free_face,
        'last_change_time': max(0, int(state.get('last_change_time', 0))),
        'change_num': max(0, int(state.get('change_num', 0))),
    }


def load(role_store, role):
    path = state_path(role_store, role['actor_id'])
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return _default_state(role)
    try:
        return _validate(json.loads(raw.decode('utf-8')), role)
    except Exception:
        return _default_state(role)


def save(role_store, role, state):
    clean = _validate(state, role)
    data = json.dumps(clean, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
    path = state_path(role_store, role['actor_id'])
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
    return clean


def is_unlocked(role_store, role, gender):
    if gender not in BODY_TYPES:
        return False
    return gender in load(role_store, role)['unlocked']


def free_face_count(role_store, role, gender):
    if gender not in BODY_TYPES:
        return 0
    return int(load(role_store, role)['free_face'].get(str(gender), 0))


def consume_free_face(role_store, role, gender):
    st = load(role_store, role)
    key = str(gender)
    cnt = int(st['free_face'].get(key, 0))
    if cnt <= 0:
        return False
    st['free_face'][key] = cnt - 1
    save(role_store, role, st)
    return True


def _wire_timestamp(last_change_time):
    """Map stored last_change_time so the client's `1800 - now + ts` reflects active CD."""
    if not last_change_time:
        return 0
    cd = _cooldown()
    if cd < RAW_COOLDOWN:
        return max(0, int(last_change_time) - (RAW_COOLDOWN - cd))
    return int(last_change_time)


def encode_sync(state, *, ret=0):
    unlocked = set(state['unlocked'])
    free_face = state['free_face']
    parts = [struct.pack('>ii', ret, len(BODY_TYPES))]
    for g in BODY_TYPES:
        status = 1 if g in unlocked else 0
        free_cnt = int(free_face.get(str(g), 0))
        parts.append(struct.pack('>iii', g, status, free_cnt))
    parts.append(struct.pack('>qi', _wire_timestamp(state['last_change_time']), int(state['change_num'])))
    return b''.join(parts)


def sync_packet(role, role_store, *, ret=0):
    st = load(role_store, role)
    return response(SYNC_RSP, encode_sync(st, ret=ret))


def _child_default_model():
    global _CHILD_MODEL_CACHE
    if _CHILD_MODEL_CACHE is not None:
        return _CHILD_MODEL_CACHE
    p = Path(__file__).resolve().parent / 'static' / 'companions' / 'offline_child_model.json'
    try:
        raw = bytes.fromhex(json.loads(p.read_text(encoding='utf-8'))['model'])
        r = Reader(raw)
        r.model()
        r.end()
        _CHILD_MODEL_CACHE = raw
        return raw
    except Exception:
        return None


def _default_model_for_gender(role, gender):
    if gender == 2:
        child = _child_default_model()
        if child is not None:
            return child
    base = bytearray.fromhex(role['model'])
    struct.pack_into('>i', base, 0, gender)
    raw = bytes(base)
    r = Reader(raw)
    r.model()
    r.end()
    return raw


def _ensure_face_plan_for_gender(role_store, role, gender, model_bytes, default_name):
    """Ensure a saved face plan exists for `gender`, allocating/unlocking a slot if needed."""
    actor = role['actor_id']
    plans_state = native_face_plan.load(role_store, actor)
    for plan in plans_state['plans']:
        pm = bytes.fromhex(plan['model'])
        if struct.unpack_from('>i', pm)[0] == gender:
            return False
    used_slots = {plan['slot'] for plan in plans_state['plans']}
    unlocked = list(plans_state['unlocked'])
    target_slot = next((s for s in unlocked if s not in used_slots), None)
    if target_slot is None:
        for candidate in range(1, native_face_plan.MAX_SLOTS + 1):
            if candidate not in used_slots:
                target_slot = candidate
                if candidate not in unlocked:
                    unlocked = sorted(set(unlocked) | {candidate})
                break
    if target_slot is None:
        return False
    updated = dict(plans_state, unlocked=unlocked)
    updated = native_face_plan.with_plan(updated, target_slot, default_name.encode('utf-8'), model_bytes)
    native_face_plan.write(role_store, actor, updated)
    return True


def _pick_pill(store):
    for tid in (2490231, 2490232):
        if any(type(it) is NormalItem and it.template_id == tid and it.count > 0 for it in store.state.items):
            return tid
    return None


def handle(mid, inner, coordinator, terrain):
    """Handle 0x8c29 (query), 0x8c2b (unlock body type), 0x8c2d (switch body type)."""
    role = coordinator.role
    if mid not in REQUESTS or role is None or not coordinator.active:
        return []
    actor = role['actor_id']
    try:
        if len(inner) < 28 or struct.unpack_from('>Q', inner, 16)[0] not in (0, actor):
            raise ValueError('body switch actor mismatch')
        body = request_body(mid, inner)
        if len(body) != 4:
            raise ValueError('body switch body length')
        param, = struct.unpack_from('>i', body, 0)
    except ValueError:
        return []

    mall = coordinator.active[2]
    store = mall.store
    role_store = coordinator.roles.face.path

    if mid == QUERY_REQ:
        return [
            sync_packet(role, role_store),
            native_face_plan.sync_packet(role, role_store),
        ]

    if mid == UNLOCK_REQ:
        gender = param
        with transaction_lock(store), purchase_save_guard:
            try:
                if gender not in BODY_TYPES:
                    raise PurchaseError('不支持的体型编号。')
                st = load(role_store, role)
                if gender in st['unlocked']:
                    raise PurchaseError('该体型已解锁，无需重复解锁。')
                pill = _pick_pill(store)
                if pill is None:
                    raise PurchaseError('背包中缺少照性丹。')
                proposed = deepcopy(store.state)
                store._consume_exchange_items(proposed, pill, 1)
                store._commit(proposed)
                mall._restore()
                st['unlocked'] = sorted(set(st['unlocked']) | {gender})
                st['free_face'][str(gender)] = int(st['free_face'].get(str(gender), 0)) + 1
                save(role_store, role, st)
                # Ensure current body type and newly unlocked body type both have ready face plans.
                cur_g = role_gender(role)
                _ensure_face_plan_for_gender(
                    role_store, role, cur_g, bytes.fromhex(role['model']),
                    BODY_NAMES.get(cur_g, '原体型方案'),
                )
                _ensure_face_plan_for_gender(
                    role_store, role, gender, _default_model_for_gender(role, gender),
                    BODY_NAMES.get(gender, '新体型方案'),
                )
                coordinator.roles.face.emit('local_role_body_unlocked', actor=actor, gender=gender, item=pill)
                return [
                    response(UNLOCK_RSP, struct.pack('>ii', 0, gender)),
                    sync_packet(role, role_store),
                    native_face_plan.sync_packet(role, role_store),
                    *mall.snapshot_packets(),
                ]
            except (OSError, ValueError) as error:
                msg = '体型解锁暂时无法保存。' if isinstance(error, OSError) else str(error)
                if msg == 'Insufficient exchange items':
                    msg = '背包中缺少照性丹。'
                return [
                    response(UNLOCK_RSP, struct.pack('>ii', REJECTED, gender)),
                    build_system_chat(msg, server_time=int(store.wall_clock())),
                ]

    # mid == CHANGE_REQ: param is iFace_slot_id
    slot_id = param
    with coordinator.gender_change_guard(), transaction_lock(store), purchase_save_guard:
        try:
            roles = load_roles(role_store) or ()
            current = next((r for r in roles if r['actor_id'] == actor), None)
            if current is None:
                raise PurchaseError('角色已不存在。')
            plans_state = native_face_plan.load(role_store, actor)
            plan = next((p for p in plans_state['plans'] if p['slot'] == slot_id), None)
            if plan is None:
                raise PurchaseError('未找到所选脸型方案，请先前往洗颜保存对应体型脸型。')
            new_model = bytes.fromhex(plan['model'])
            new_gender = struct.unpack_from('>i', new_model)[0]
            old_model = bytes.fromhex(current['model'])
            old_gender = struct.unpack_from('>i', old_model)[0]
            st = load(role_store, current)
            if new_gender not in st['unlocked']:
                raise PurchaseError('请先消耗照性丹解锁该体型。')
            supported = CAREER_GENDERS.get(current['career'], ())
            if new_gender not in supported:
                raise PurchaseError('当前门派不支持切换到所选体型。')
            now = int(store.wall_clock())
            cd = _cooldown()
            if st['last_change_time'] and now < st['last_change_time'] + cd:
                rem = max(1, st['last_change_time'] + cd - now)
                raise PurchaseError(f'体型切换冷却中，请{rem}秒后再试。')
            # Backup current face into a free slot if no plan exists for old_gender yet.
            plan_added = _ensure_face_plan_for_gender(
                role_store, current, old_gender, old_model,
                BODY_NAMES.get(old_gender, '原体型方案'),
            )
            token = sha256(f'{mall.nonce}:body:{slot_id}:{now}:{st["change_num"]}'.encode('utf-8')).hexdigest()
            previous_gender_hex = role['model'][:8]
            updated = dict(current, model=new_model.hex(), face_request=token)
            encoded = encode_roles([updated if r['actor_id'] == actor else r for r in roles])
            proposed = deepcopy(store.state)
            commit_role_edit(store, proposed, encoded)
            role.update(model=updated['model'], face_request=updated['face_request'])
            mall._restore()
            st['last_change_time'] = now
            st['change_num'] = int(st['change_num']) + 1
            save(role_store, role, st)
            coordinator.roles.face.emit(
                'local_role_body_switched',
                actor=actor,
                old_gender=old_gender,
                gender=new_gender,
                slot=slot_id,
            )
            packets = [
                response(CHANGE_RSP, struct.pack('>i', 0)),
                gender_result(0, actor, old_gender, new_model),
                sync_packet(role, role_store),
            ]
            if plan_added:
                packets.append(native_face_plan.sync_packet(role, role_store))
            packets.extend(coordinator.refresh_gender_profile(previous_gender_hex))
            return packets
        except RoleEditPending as error:
            return [
                response(CHANGE_RSP, struct.pack('>i', REJECTED)),
                build_system_chat(str(error), server_time=int(store.wall_clock())),
            ]
        except (OSError, ValueError) as error:
            msg = '体型切换暂时无法保存。' if isinstance(error, OSError) else str(error)
            return [
                response(CHANGE_RSP, struct.pack('>i', REJECTED)),
                build_system_chat(msg, server_time=int(store.wall_clock())),
            ]
