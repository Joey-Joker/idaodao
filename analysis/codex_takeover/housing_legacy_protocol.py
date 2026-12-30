"""Native land replies and transactions for construction at 工部女史."""

from copy import deepcopy
import struct

import housing_construction as construction
import housing_deed_placement as placement
import housing_land_auction as auction
import housing_land_directory as land_directory
from housing_land_directory import LAND_BROWSE_REQ, LAND_BROWSE_RSP, LAND_INFO_REQ
from housing_wallpaper import HOUSE_NOT_FOUND
from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
from native_system_chat import build_system_chat
from skill_protocol import request_body, response
from vitality_protocol import build_change
from vitality_state import VitalityInsufficient, consume

LAND_BID_REQ, LAND_BID_RSP = 0x6C47, 0x6C48
LAND_BID_QUERY_REQ, LAND_BID_QUERY_RSP = 0x6C49, 0x6C4A
ACTOR_BID_QUERY_REQ, ACTOR_BID_QUERY_RSP = 0x6C4B, 0x6C4C
HOUSE_PLACE_REQ, HOUSE_PLACE_RSP = 0x6C55, 0x6C56
HOUSE_BUILD_REQ, HOUSE_BUILD_RSP = 0x6C57, 0x6C58
HOUSE_UPGRADE_REQ, HOUSE_UPGRADE_RSP = 0x6C59, 0x6C5A
HOUSE_CANCEL_REQ, HOUSE_CANCEL_RSP = 0x6C5D, 0x6C5E
HOUSE_SPEED_REQ, HOUSE_SPEED_RSP = 0x6C5F, 0x6C60
HOUSE_LIST_REQ = 0x6C61

LAND_BID_UNAVAILABLE = -190020
LAND_NOT_OWNED = -190006
HOUSE_ALLOC_FAILED = -190102
HOUSE_NUM_EXCEED_LIMIT = -190103
HOUSE_TYPE_NOT_FOUND = -190104
HOUSE_MATERIAL_NOT_ENOUGH = -190107
HOUSE_STATUS_INCORRECT = -190108
HOUSE_DUPLICATED_SPEED_UP = -190110
HOUSE_VITALITY_NOT_ENOUGH = -190114
HOUSE_ACTOR_LEVEL_NOT_ENOUGH = -190115
HOUSE_POINTS_NOT_ENOUGH = -190116

REQUESTS = frozenset((LAND_BROWSE_REQ, LAND_INFO_REQ, LAND_BID_REQ, LAND_BID_QUERY_REQ, ACTOR_BID_QUERY_REQ,
                      placement.MAP_LAND_REQ, HOUSE_PLACE_REQ, HOUSE_BUILD_REQ, HOUSE_UPGRADE_REQ, HOUSE_CANCEL_REQ, HOUSE_SPEED_REQ,
                      HOUSE_LIST_REQ))

_HOUSE_START = struct.Struct(">iQ")
_HOUSE_RID = struct.Struct(">Q")
_FS_PREFIX = struct.Struct(">Biii")
_MAX_MATERIAL_TAGS = 16
_EMPTY_HOUSE = bytes(89)  # Empty stHouseInfo accepted by 3A7A7E0. The client reads iResult first on failure.


def handle(mall, mid, inner, *, world, identity, scene_map=None):
    try:
        body = request_body(mid, inner)
    except ValueError:
        return []
    if int.from_bytes(inner[16:24], 'big') != mall.actor:
        return []
    try:
        return _handle_body(mall, mid, body, world, identity, scene_map)
    except struct.error:
        return []


def _handle_body(mall, mid, body, world, identity, scene_map):
    if mid == HOUSE_LIST_REQ:
        return construction.query(mall, *struct.unpack('>Qi', body), scene_map=scene_map, world=world)
    if mid == LAND_BROWSE_REQ:
        return land_directory.browse(body, mall, world)
    if mid == LAND_INFO_REQ:
        return land_directory.info(body, auction.world_state(mall.store), int(mall.store.wall_clock()))
    if mid == ACTOR_BID_QUERY_REQ:
        struct.unpack(">i", body)
        state = auction.world_state(mall.store)
        return [response(ACTOR_BID_QUERY_RSP, auction.account_bids(mall.store, state, int(mall.store.wall_clock())))]
    if mid == LAND_BID_REQ:
        land, price = struct.unpack(">Qq", body)
        result = auction.bid(mall, land, price, level=mall.role['level'])
        return [response(LAND_BID_RSP, struct.pack(">Qi", land, result)), *([mall.money()] if result == 0 else [])]
    if mid == LAND_BID_QUERY_REQ:
        land, = struct.unpack(">Q", body)
        state = auction.world_state(mall.store)
        result = LAND_BID_UNAVAILABLE if state is None else 0 if land in land_directory.parcels() else auction.BAD_LAND
        data = auction.bid_info(state, land, int(mall.store.wall_clock()))
        return [response(LAND_BID_QUERY_RSP, struct.pack(">i", result) + data)]
    if mid == HOUSE_PLACE_REQ:
        return placement.place(mall, *struct.unpack(">Qii", body), scene_map=scene_map, world=world)
    if mid == placement.MAP_LAND_REQ:
        return placement.map_info(mall.store, body)
    if mid in (HOUSE_CANCEL_REQ, HOUSE_SPEED_REQ):
        rid, = _HOUSE_RID.unpack(body)
        return _mutate(mall, mid, identity, scene_map, world, rid=rid)
    offset = _HOUSE_START.size if mid == HOUSE_BUILD_REQ else _HOUSE_RID.size
    use_fs, item_id, quantity, tag_count = _FS_PREFIX.unpack_from(body, offset)
    if use_fs not in (0, 1) or not 0 <= tag_count <= _MAX_MATERIAL_TAGS:
        return []
    material_values = struct.unpack(f">{tag_count + 2}i", body[offset + _FS_PREFIX.size:])
    # Preserve wire metadata; it cannot substitute for inventory/catalog properties.
    fs_material = dict(item_id=item_id, quantity=quantity, tags=material_values[:-2],
                       quality=material_values[-2], value_level=material_values[-1])
    if mid == HOUSE_UPGRADE_REQ:
        rid, = _HOUSE_RID.unpack_from(body)
        return _mutate(mall, mid, identity, scene_map, world, rid=rid, use_fs=use_fs, fs_material=fs_material)
    house, land = _HOUSE_START.unpack_from(body)
    if not land and not _near_city_clerk(world):
        return [_reply(mid, HOUSE_ALLOC_FAILED), build_system_chat('请在开封或杭州的工部女史处建造房屋。',
                                                                   server_time=int(mall.store.wall_clock()))]
    return _mutate(mall, mid, identity, scene_map, world, house=house, land=land, use_fs=use_fs,
                   fs_material=fs_material)


def _near_city_clerk(world):
    from housing_deed_exchange import NPC, original
    from native_world_npcs import npc_actor_id

    location = original()['points'].get(str(world.map_id))
    if location is None:
        return False
    point = world.interaction_point(npc_actor_id(world.map_id, location['point']['instance_id']))
    return point is not None and point['template_id'] == NPC


def _reply(mid, result, info=_EMPTY_HOUSE):
    return response(mid + 1, struct.pack('>i', result) + info)


def _mutate(mall, mid, identity, scene_map, world, *, house=None, land=0, rid=None, use_fs=0, fs_material=None):
    store = mall.store
    packets = construction.poll(mall, scene_map=scene_map, world=world)
    with transaction_lock(store), purchase_save_guard:
        now = int(store.wall_clock())
        project = store.state.legacy_house['active']
        starting = mid == HOUSE_BUILD_REQ
        if starting:
            if project:
                return [*packets, _reply(mid, HOUSE_NUM_EXCEED_LIMIT)]
            if house not in construction.rows():
                return [*packets, _reply(mid, HOUSE_TYPE_NOT_FOUND)]
            if land:
                estate = auction.world_state(store)
                if error := placement.vacant_owned_land_error(estate, store.actor, land):
                    return [*packets, _reply(mid, error)]
                size = placement.HOUSE_SIZE[construction.rows()[house]['house_kind']]
                if size != land_directory.parcels()[land][2]:
                    return [*packets, _reply(mid, placement.WRONG_SIZE)]
        elif not project or project['rid'] != rid:
            return [*packets, _reply(mid, HOUSE_NOT_FOUND)]
        elif project['started'] and construction.due(project) <= now:
            # An elapsed timer whose save could not be settled must not be altered.
            return [*packets, _reply(mid, HOUSE_STATUS_INCORRECT)]

        proposed = deepcopy(store.state)
        if mid == HOUSE_CANCEL_REQ:
            proposed.legacy_house['active'] = None
            info = construction.house_info(store.actor, project)
            changes = []
        elif mid == HOUSE_SPEED_REQ:
            if not project['started']:
                return [*packets, _reply(mid, HOUSE_STATUS_INCORRECT)]
            if project['speedup']:
                return [*packets, _reply(mid, HOUSE_DUPLICATED_SPEED_UP)]
            phase = construction.phase(project)
            if proposed.wallets['bound_points'] < phase['speedup_points']:
                return [*packets, _reply(mid, HOUSE_POINTS_NOT_ENOUGH)]
            proposed.wallets['bound_points'] -= phase['speedup_points']
            project = dict(project, speedup=phase['speedup_seconds'])
            proposed.legacy_house['active'] = project
            info = construction.house_info(store.actor, project)
            changes = []
        else:
            if use_fs:
                return [*packets, _reply(mid, HOUSE_STATUS_INCORRECT), build_system_chat(
                    '额外风水材料暂不可提交，请取消勾选后继续建造。', server_time=now)]
            if identity is None:
                return [*packets, _reply(mid, HOUSE_ALLOC_FAILED)]
            if project and project['started']:
                return [*packets, _reply(mid, HOUSE_STATUS_INCORRECT)]
            if starting:
                if identity.role['level'] < construction.rows()[house]['level']:
                    return [*packets, _reply(mid, HOUSE_ACTOR_LEVEL_NOT_ENOUGH)]
                project = construction.new_project(store, proposed, house, land=land)
            phase = construction.phase(project)
            try:
                for tid, count in phase['materials'].items():
                    store._consume_exchange_items(proposed, int(tid), count)
            except PurchaseError:
                return [*packets, _reply(mid, HOUSE_MATERIAL_NOT_ENOUGH)]
            try:
                proposed.identity['vitality'] = consume(proposed.identity['vitality'], phase['vitality'],
                                                        now, identity.schedule)
            except VitalityInsufficient:
                return [*packets, _reply(mid, HOUSE_VITALITY_NOT_ENOUGH)]
            project = dict(project, started=now)
            proposed.legacy_house['active'] = project
            info = construction.house_info(store.actor, project)
            changes = mall.snapshot_packets(proposed)
        try:
            store.assert_current_save()
            store._commit(proposed)
        except (PurchaseError, OSError) as error:
            mall.emit('legacy_house_write_rejected', actor=store.actor, reason=str(error))
            return [*packets, _reply(mid, HOUSE_ALLOC_FAILED), build_system_chat(
                '房屋进度暂时无法保存，请稍后重试。', server_time=now)]
        if mid == HOUSE_SPEED_REQ:
            changes = [mall.money()]
        elif mid != HOUSE_CANCEL_REQ:
            mall._restore()
            changes.extend((identity.vitality_packet(), build_change(-phase['vitality'])))
        return [*packets, _reply(mid, 0, info), *changes]
