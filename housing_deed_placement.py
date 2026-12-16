"""Submit an owned deed to a matching legacy parcel and persist the house."""

from copy import deepcopy
import struct

import housing_construction as construction
import housing_land_auction as auction
import housing_land_directory as directory
from housing_deed_item import HOUSE_BY_DEED, SUBTYPE
from housing_legacy_furnishings import decorations
from housing_wallpaper import WALLPAPERS
from native_items import NormalItem
from native_purchase_store import (
    FamilySavePending, PurchaseError, commit_family_saves, integer, purchase_save_guard, transaction_lock,
)
from skill_protocol import response


HOUSE_PLACE_RSP = 0x6C56
MAP_LAND_REQ, MAP_LAND_RSP = 0x6C4D, 0x6C4E
MAP_ROWS_MAX = 40
LAND_NOT_OWNED = -190006
LAND_HAS_HOUSE = -190007
BAD_DEED = -190111
WRONG_SIZE = -190112
HOUSE_SIZE = {'E_HOUSE_TYPE_SMALL': 1, 'E_HOUSE_TYPE_MEDIUM': 2, 'E_HOUSE_TYPE_LARGE': 3}
_MAP_LAND = struct.Struct('>QQiiiiQQBB')
_EMPTY_HOUSE = bytes(89)


def validate_world_houses(state):
    if type(state['houses']) is not dict:
        raise PurchaseError('旧地皮房屋存档无效')
    house_ids = set()
    for key, house in state['houses'].items():
        if key not in state['lots'] or not state['lots'][key][4] or type(house) is not list or len(house) not in (3, 4):
            raise PurchaseError('旧地皮房屋缺少对应的持有记录')
        rid, template, grade = house[:3]
        integer(rid, 1, 2**64 - 1, '旧房屋编号')
        integer(template, 1, 2**31 - 1, '旧房屋模板')
        integer(grade, 0, 6, '旧房屋风水')
        if len(house) == 4 and (type(house[3]) is not int or house[3] not in WALLPAPERS):
            raise PurchaseError('旧房屋墙纸存档无效')
        if rid in house_ids or template not in construction.rows() or (
                HOUSE_SIZE[construction.rows()[template]['house_kind']] != directory.parcels()[int(key)][2]):
            raise PurchaseError('旧地皮房屋模板或编号不匹配')
        house_ids.add(rid)


def house_packet(actor, parcel, house, *, furnishings=None):
    rid, template, grade = house[:3]
    project = dict(rid=rid, house=template, level=construction.PHASES, started=0, speedup=0)
    fengshui, furniture = decorations(house, furnishings or {})
    return construction.house_info(actor, project, grade=grade, land=parcel,
                                   decor=fengshui, furniture=furniture)


def owned_house_packets(store, state, *, rid=None):
    if state is None:
        return []
    furnishings = state.get('furnishings', {})
    return [house_packet(store.actor, int(key), house, furnishings=furnishings.get(key))
            for key, house in state['houses'].items()
            if state['lots'][key][0] == store.actor and (rid is None or house[0] == rid)]


def _result(code, data=_EMPTY_HOUSE):
    return response(HOUSE_PLACE_RSP, struct.pack('>i', code) + data)


def vacant_owned_land_error(state, actor, parcel):
    key = str(parcel)
    lot = state['lots'].get(key) if state is not None else None
    if lot is None or lot[0] != actor or not lot[4]:
        return LAND_NOT_OWNED
    return LAND_HAS_HOUSE if key in state['houses'] else 0


def place(mall, parcel, container, slot, *, scene_map=None, world=None):
    store = mall.store
    with transaction_lock(store), purchase_save_guard:
        try:
            state = auction.world_state(store)
            key = str(parcel)
            if error := vacant_owned_land_error(state, store.actor, parcel):
                return [_result(error)]
            project = store.state.legacy_house['active']
            if project is not None and project.get('land') == parcel:
                return [_result(LAND_HAS_HOUSE)]
            item = next((i for i in store.state.items if i.container == container and i.position == slot), None)
            if (container != 2 or type(item) is not NormalItem or item.subtype not in (0, SUBTYPE)
                    or item.template_id not in HOUSE_BY_DEED or item.count != 1):
                return [_result(BAD_DEED)]
            template = HOUSE_BY_DEED[item.template_id]
            if HOUSE_SIZE[construction.rows()[template]['house_kind']] != directory.parcels()[parcel][2]:
                return [_result(WRONG_SIZE)]
            grade = item.house_deed['fs_level'] if item.subtype == SUBTYPE else 0
            proposed = deepcopy(store.state)
            proposed.items.remove(item)
            project = construction.new_project(store, proposed, template)
            house = [project['rid'], template, grade]
            state['houses'][key] = house
            from achievement_events import record
            record(proposed, 206)
            replies = [_result(0, house_packet(store.actor, parcel, house)), *mall.snapshot_packets(proposed)]
            try:
                commit_family_saves(store.path.parent, [(store, proposed)], estate_state=state)
            except FamilySavePending:
                mall.emit('legacy_house_placement_journal_pending', actor=store.actor, land=parcel)
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_house_placement_rejected', actor=store.actor, land=parcel, reason=str(error))
            return [_result(auction.SAVE_FAILED)]
        mall._restore()
        from housing_legacy_scene import placement_packets
        return replies + placement_packets(scene_map, parcel, house, store.actor, world=world)


def map_info(store, body):
    count, = struct.unpack_from('>i', body)
    if not 0 <= count <= MAP_ROWS_MAX:
        return []
    *requested, map_id = struct.unpack(f'>{count}Qi', body[4:])
    state = auction.world_state(store)
    now = int(store.wall_clock())
    records = []
    parcels = directory.parcels()
    for parcel in dict.fromkeys(requested):
        if parcel not in parcels:
            continue
        ground, plane, _ = parcels[parcel]
        if (plane or ground) != map_id:
            continue
        status, _, lot = auction.view(state, parcel, now)
        owner, price = (lot[0], lot[1]) if status == auction.OWNED else (0, 0)
        house = state['houses'].get(str(parcel)) if owner else None
        rid, template, grade = house[:3] if house else (0, 0, 0)
        decor = decorations(house, state.get('furnishings', {}).get(str(parcel), {}))[0] if house else 0
        records.append(_MAP_LAND.pack(parcel, rid, template, construction.PHASES if house else 0, grade, decor,
                                      owner, price, status, 0))
    return [response(MAP_LAND_RSP, struct.pack('>i', len(records)) + b''.join(records) + struct.pack('>i', map_id))]
