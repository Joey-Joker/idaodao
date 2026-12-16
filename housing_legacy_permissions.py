"""Original old-house sharing lists and furniture authorization."""

from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct
from uuid import uuid4

from housing_land_directory import parcels
from skill_protocol import request_body, response


QUERY, QUERY_REPLY, SET, SET_REPLY = range(0x6C8B, 0x6C8F)
REQUESTS = (QUERY, SET)
DOOR, FURNITURE = 0, 1
WRONG_TYPE = -190240
SHARE_LIMIT = -190241
DUPLICATE_ACTOR = -190242
NO_RELATION = -190243
NO_PERMISSION = -190244
HOUSE_NOT_FOUND = -190101
SOURCE = Path(__file__).with_name('static') / 'mall/legacy_house_permissions_original_20261121.json'
SOURCE_SHA256 = '37482d70d426f24dccf493b81e77e87492d04072d45ebe5cb80c9dcd2a3f4123'
_SET_HEADER = struct.Struct('>Qii')
_SET_REPLY = struct.Struct('>Qi')


@cache
def original():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('旧家园共享原始配置发生变化')
    return json.loads(raw)


def capacity(house):
    values = original()['limits_as_base_and_bonuses'][str(house[1])]
    return values[0] + (values[house[2]] if house[2] else 0)


def validate_saved(sharing, world):
    from native_purchase_store import PurchaseError

    if type(sharing) is not dict or sharing.keys() - world['houses'].keys():
        raise PurchaseError('旧家园共享记录没有对应房屋')
    for parcel, lists in sharing.items():
        if type(lists) is not dict or lists.keys() - {'0', '1'}:
            raise PurchaseError('旧家园共享类型无效')
        max_members = capacity(world['houses'][parcel])
        owner = world['lots'][parcel][0]
        for members in lists.values():
            if type(members) is not dict or len(members) > max_members:
                raise PurchaseError('旧家园共享人数超过房屋上限')
            for peer, grant in members.items():
                if (not peer.isascii() or not peer.isdecimal() or len(peer) > 20 or peer[0] == '0'
                        or not 0 < int(peer) < 2**64 or int(peer) == owner
                        or type(grant) is not str or len(grant) != 32
                        or any(x not in '0123456789abcdef' for x in grant)):
                    raise PurchaseError('旧家园共享对象或授权编号无效')


def grant_token(world, parcel, kind, actor):
    return world.get('sharing', {}).get(str(parcel), {}).get(str(kind), {}).get(str(actor))


def snapshot(rid, lists):
    body = struct.pack('>Qi', rid, 2)
    for kind in (DOOR, FURNITURE):
        actors = [int(peer) for peer in lists.get(str(kind), ())]
        body += struct.pack(f'>ii{len(actors)}Q', kind, len(actors), *actors)
    return response(QUERY_REPLY, body)


def _reply(rid, error=0):
    return response(SET_REPLY, _SET_REPLY.pack(rid, error))


def handle(session, mid, inner):
    from housing_land_auction import SAVE_FAILED, WORLD_FILE, encode_world, world_state
    from housing_legacy_scene import public_map
    from native_purchase_store import PurchaseError, _replace_purchase_bytes, purchase_save_guard, transaction_lock

    mall = session.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        body = request_body(mid, inner)
        if mid == QUERY:
            rid, = struct.unpack('>Q', body)
        else:
            rid, kind, count = _SET_HEADER.unpack_from(body)
            if not 0 <= count <= 100 or len(body) != _SET_HEADER.size + 8*count:
                return []
            peers = struct.unpack_from(f'>{count}Q', body, _SET_HEADER.size)
    except (ValueError, struct.error):
        return []

    with transaction_lock(store), purchase_save_guard:
        try:
            world = world_state(store)
            target = next(((parcel, house) for parcel, house in world['houses'].items()
                           if house[0] == rid), None) if world else None
            if target is None:
                return [] if mid == QUERY else [_reply(rid, HOUSE_NOT_FOUND)]
            parcel, house = target
            owner = world['lots'][parcel][0] == store.actor
            sharing = world.get('sharing', {}).get(parcel, {})
            if mid == QUERY:
                ground, plane, _ = parcels()[int(parcel)]
                return [snapshot(rid, sharing)] if owner or (not plane and ground == public_map(session)) else []
            if not owner:
                return [_reply(rid, NO_PERMISSION)]
            if kind not in (DOOR, FURNITURE):
                return [_reply(rid, WRONG_TYPE)]
            if count > capacity(house):
                return [_reply(rid, SHARE_LIMIT)]
            if len(set(peers)) != count:
                return [_reply(rid, DUPLICATE_ACTOR)]
            eligible = {peer for group in store.state.social['jinlan'].values()
                        for peer in group['members'] if peer != store.actor}
            if not eligible.issuperset(peers):
                return [_reply(rid, NO_RELATION)]
            store.assert_current_save()
            key = str(kind)
            previous = sharing.get(key, {})
            updated = {str(peer): previous[str(peer)] if str(peer) in previous else uuid4().hex for peer in peers}
            if updated != previous:
                sharing = {**sharing, key: updated}
                world.setdefault('sharing', {})[parcel] = sharing
                _replace_purchase_bytes(store.path.parent / WORLD_FILE, encode_world(world))
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_house_sharing_save_failed', actor=store.actor, house=rid, reason=str(error))
            return [] if mid == QUERY else [_reply(rid, SAVE_FAILED)]
        return [_reply(rid), snapshot(rid, sharing)]
