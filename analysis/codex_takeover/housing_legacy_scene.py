"""Original public scene listings and appearance updates for placed houses."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

import housing_legacy_keeper as keeper
from housing_legacy_furnishings import decorations
from housing_legacy_permissions import snapshot as permission_snapshot
from skill_protocol import request_body, response


LIST_REQ, LIST_SYNC = 0x5187, 0x5188
BUILDING_ENTER = 0x5189
INFO_REQ, INFO_RSP = 0x518B, 0x518C
REQUESTS = (LIST_REQ, INFO_REQ)
HOME_TYPE = 1
INFO_LIMIT = 20
SOURCE = Path(__file__).with_name('static') / 'mall/legacy_public_house_scene_assets_20261121.json'
SOURCE_SHA256 = '60a866c53b9678ed4f0514c5eea79be6c969c4da92dd9c9932693300bc40439a'
_LIST_HEADER = struct.Struct('>BH')
_INFO_REQUEST = struct.Struct('>Bii')
_INFO_REPLY = struct.Struct('>BiB')
_BUILDING = struct.Struct('>iiiBBQQ')
_HOME_IDS = struct.Struct('>QQQ')


@cache
def assets():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('原家园场景模型数据发生变化')
    data = json.loads(raw)
    return data['maps'], data['models']


def public_map(session):
    if session.scene_ready and session.travel:
        progress = session.active[2].store.state.travel
        if not progress['pending'] and not progress['instance']:
            return session.npcs.map_id
    return None


def _summary(slot, land, level, house):
    rid, appearance = (house[0], assets()[1][str(house[1])]) if house else (0, 0)
    return _BUILDING.pack(int(slot), appearance, level, int(bool(house)), HOME_TYPE, land, rid)


def _detail(map_id, slot, land, level, house, owner, furnishings):
    return (_summary(slot, land, level, house)
            + _HOME_IDS.pack(land, house[0], owner) + decorations(house, furnishings)[1]
            + struct.pack('>iQ12x', 0, keeper.actor_id(map_id, land)))


def placement_packets(map_id, parcel, house, owner, *, world=None, furnishings=None):
    if map_id is None:
        return []
    slot = str(parcel >> 32)
    entry = assets()[0].get(str(map_id), {}).get(slot)
    if entry is None or entry[0] != parcel:
        return []
    packets = keeper.register(world, map_id, parcel, house, owner) if world is not None else None
    return [*(packets or ()), response(BUILDING_ENTER, _detail(map_id, slot, parcel, entry[1], house, owner,
                                                              furnishings or {}))]


def handle(session, mid, inner):
    from housing_land_auction import world_state

    store = session.active[2].store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        body = request_body(mid, inner)
    except ValueError:
        return []
    if not body or body[0] != HOME_TYPE:
        return None
    requested = ()
    if mid == LIST_REQ:
        if len(body) != 1:
            return []
    else:
        if len(body) < _INFO_REQUEST.size:
            return []
        _, mode, count = _INFO_REQUEST.unpack_from(body)
        if mode not in (0, 1, 2) or not 0 <= count <= INFO_LIMIT or len(body) != _INFO_REQUEST.size + count * 4:
            return []
        requested = dict.fromkeys(str(slot) for slot in struct.unpack_from(f'>{count}i', body, _INFO_REQUEST.size))

    map_id = public_map(session)
    if map_id is None:
        return []
    slots = assets()[0].get(str(map_id), {})
    state = world_state(store) if slots else None
    houses = state['houses'] if state else {}
    furnishings = state.get('furnishings', {}) if state else {}
    sharing = state.get('sharing', {}) if state else {}
    if mid == LIST_REQ:
        # The original handler uses its own empty-slot assets when the list is empty.
        rows = []
        entered = []
        if any(str(land) in houses for land, _ in slots.values()):
            for slot, (land, level) in slots.items():
                key = str(land)
                house = houses.get(key)
                rows.append(_summary(slot, land, level, house))
                if house:
                    owner = state['lots'][key][0]
                    packets = keeper.register(session.npcs, map_id, land, house, owner)
                    if packets is not None:
                        entered.extend(packets)
                        entered.append(response(BUILDING_ENTER, _detail(map_id, slot, land, level, house, owner,
                                                                       furnishings.get(key, {}))))
                    lists = sharing.get(key)
                    if lists and (owner == store.actor or any(str(store.actor) in actors for actors in lists.values())):
                        entered.append(permission_snapshot(house[0], lists))
        listed = response(LIST_SYNC, _LIST_HEADER.pack(HOME_TYPE, len(rows)) + b''.join(rows))
        return [listed, *entered]

    rows = []
    qualifying_requirements = set()
    from achievement_catalog import event_requirements, referenced_requirement_ids
    requirements = [row for row in event_requirements().get(224, ())
                    if row['dwAchvReqId'] in referenced_requirement_ids()]
    for slot in requested:
        if slot in slots:
            land, level = slots[slot]
            key = str(land)
            if key in houses:
                house = houses[key]
                owner = state['lots'][key][0]
                rows.append(_detail(map_id, slot, land, level, house, owner, furnishings.get(key, {})))
                if owner != store.actor:
                    qualifying_requirements.update(
                        row['dwAchvReqId'] for row in requirements
                        if house[2] == row['iAchvReqParam1']
                        and all(row[f'iAchvReqParam{i}'] == 0 for i in range(2, 7)))
    result = response(INFO_RSP, _INFO_REPLY.pack(HOME_TYPE, mode, len(rows)) + b''.join(rows))
    if qualifying_requirements:
        from achievement_events import record
        from native_purchase_store import transaction_lock

        with transaction_lock(store):
            store.assert_current_save()
            current = store.state.achievements.get('counters', {})
            missing = {rid for rid in qualifying_requirements if not current.get(str(rid), 0)}
            if missing:
                proposed = deepcopy(store.state)
                for requirement_id in missing:
                    param = next(row['iAchvReqParam1'] for row in requirements
                                 if row['dwAchvReqId'] == requirement_id)
                    record(proposed, 224, (param,), requirement_ids={requirement_id})
                store._commit(proposed)
                session.active[2]._restore()
    return [result]
