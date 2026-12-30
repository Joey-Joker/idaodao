"""Owned legacy parcels use their original world anchors and travel cooldown."""

from functools import cache
from hashlib import sha256
import json
from math import tau
from pathlib import Path
import struct

from housing_land_directory import parcels
from native_system_chat import build_system_chat
from skill_protocol import request_body, response


SAVE_VERSION = 240
CD_REQ, CD_RSP = 0x6C4F, 0x6C50
TELEPORT_REQ, TELEPORT_RSP = 0x6C51, 0x6C52
REQUESTS = (CD_REQ, TELEPORT_REQ)
LAND_NOT_OWNED = -190006
TELEPORT_BUSY = -129009
CD_ROW = struct.Struct('>Qiii')
SOURCE = Path(__file__).with_name('static') / 'mall/legacy_public_land_teleport_anchors_20261121.json'
SOURCE_SHA256 = '4d55d0e01913b670d401410c625cd54ce88bae9650d813534b413192f34a4498'


@cache
def catalog():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('原地皮传送坐标发生变化')
    return json.loads(raw)


def target(parcel):
    mid, x, y, z, sector = catalog()['positions'][str(parcel)]
    return dict(map_id=mid, x=x, y=y, z=z, layer=0, direction=sector*tau/8)


def validate_cooldowns(saved):
    if type(saved) is not dict or len(saved) > 2:
        raise ValueError('旧地皮传送冷却存档无效')
    for key, last in saved.items():
        if (key not in catalog()['positions'] or type(last) is not int
                or not 0 < last < 2**31-3600):
            raise ValueError('旧地皮传送冷却时间无效')


def validate_pending(pending):
    data = pending['legacy_land_cd']
    if (type(data) is not dict or data.keys() != {'parcel', 'cooldowns'}
            or type(data['parcel']) is not int or pending.get('scope', 'world') != 'world'
            or pending['costs'] or pending['skip_cd']):
        raise ValueError('旧地皮传送凭据无效')
    parcel = data['parcel']
    validate_cooldowns(data['cooldowns'])
    if (str(parcel) not in data['cooldowns'] or pending['teleport_id'] != (parcel & 0xffffffff)
            or pending['target'] != target(parcel)):
        raise ValueError('旧地皮传送凭据与原地皮不符')


def _cd_row(parcel, last):
    next_time = last + catalog()['original_cooldown_seconds'][parcels()[parcel][2]] if last else 0
    return CD_ROW.pack(parcel, last, next_time, 0)


def _result(parcel, error, last=0):
    return response(TELEPORT_RSP, struct.pack('>i', error) + _cd_row(parcel, last))


def handle(coordinator, mid, inner):
    from housing_land_auction import world_state
    from native_purchase_store import PurchaseError, transaction_lock

    mall = coordinator.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        body = request_body(mid, inner)
    except ValueError:
        return []
    if (mid == CD_REQ and body != bytes(4)) or (mid == TELEPORT_REQ and len(body) != 8):
        return []
    with transaction_lock(store):
        state = world_state(store)
        progress = store.state.travel
        previous = progress.get('legacy_land_cd', {})
        owned = {key for key, lot in state['lots'].items()
                 if lot[0] == store.actor and lot[4] and key in catalog()['positions']} if state else set()
        if mid == CD_REQ:
            rows = [_cd_row(int(key), previous.get(key, 0)) for key in sorted(owned)]
            return [response(CD_RSP, struct.pack('>i', len(rows))+b''.join(rows))]

        parcel, = struct.unpack('>Q', body)
        key = str(parcel)
        if key not in owned:
            return [_result(parcel, LAND_NOT_OWNED)]
        last = previous.get(key, 0)
        token = sha256(mall.nonce.encode() + inner).hexdigest()
        if progress['history'].get(token) == 'complete':
            return [_result(parcel, 0, last)]
        if (not coordinator.scene_ready or progress['pending'] or progress['instance']
                or store.state.powers[0][0] <= 0):
            return [_result(parcel, TELEPORT_BUSY, last)]
        now = int(store.wall_clock())
        duration = catalog()['original_cooldown_seconds'][parcels()[parcel][2]]
        if last and now < last + duration:
            return [_result(parcel, TELEPORT_BUSY, last)]
        ledger = {key: when for key, when in previous.items() if key in owned}
        ledger[key] = now
        try:
            store.assert_current_save()
            packets = coordinator.travel.story_transfer(parcel & 0xffffffff, target(parcel), token=token,
                legacy_land_cd={'parcel': parcel, 'cooldowns': ledger})
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_land_teleport_failed', actor=store.actor, land=parcel, reason=str(error))
            return [build_system_chat('地皮传送暂时无法保存，请重试。', server_time=now),
                    _result(parcel, TELEPORT_BUSY, last)]
        return [_result(parcel, 0, now), *packets]
