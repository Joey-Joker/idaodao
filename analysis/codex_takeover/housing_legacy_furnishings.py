"""Furniture installed in the original fixed slots of a placed house."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from housing_placement_protocol import FURNITURE_RECORD, LEGACY_SET, decode_legacy_edit, legacy_edit_reply
from housing_wallpaper import house_styles, installed
from native_items import NormalItem
from original_bag_layout import allocation_slots
from skill_protocol import response


SOURCE = Path(__file__).with_name('static') / 'mall/snow_furniture_legacy_and_sumeru_room_20261120.json'
SOURCE_SHA256 = '21bf86e56db837b2834812fa3f9dbcdd2659eec06efb43262aa21625e5c7c5ac'
ITEM_INVALID = -190233
SLOT_INVALID = -190234
NOT_OWNER = -190235
SLOT_BUSY = -190236
SLOT_EMPTY = -190237
BAG_FULL = -1183


@cache
def original_templates():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('原雪千寻家具槽位数据发生变化')
    return {row['template']: row for row in json.loads(raw)['old_house_furniture']['template_rows']}


@cache
def catalog():
    rows = original_templates().values()
    return {row['template']: (row['deterministic_legacy_item_feng_shui'],
             {(s['appearance'], str(s['fid'])): s['level'] for s in row['compatible_insert_slots']})
            for row in rows}


def furniture_rid(house_rid, guid):
    return (0x6E << 48) | int.from_bytes(sha256(struct.pack('>QQ', house_rid, guid)).digest()[:6], 'big')


def decorations(house, furnishings):
    value, wallpaper = installed(house)
    rows = [wallpaper] if wallpaper else []
    appearance = house_styles()[str(house[1])]['appearance_id']
    for slot in sorted(furnishings, key=int):
        tid, guid, _ = furnishings[slot]
        fengshui, available = catalog()[tid]
        rid = furniture_rid(house[0], guid)
        rows.append(FURNITURE_RECORD.pack(int(slot), available[appearance, slot], rid, tid, tid, guid, fengshui))
        value += fengshui
    return value, struct.pack('>i', len(rows)) + b''.join(rows)


def validate_saved(furnishings, state):
    from native_purchase_store import PurchaseError, integer

    if type(furnishings) is not dict or furnishings.keys() - state['houses'].keys():
        raise PurchaseError('旧家具没有对应的房屋')
    inventory_ids = set()
    variants = catalog()
    for parcel, rows in furnishings.items():
        if type(rows) is not dict or len(rows) > 249:
            raise PurchaseError('旧房屋家具存档超出原容量')
        appearance = house_styles()[str(state['houses'][parcel][1])]['appearance_id']
        actor = state['lots'][parcel][0]
        for slot, item in rows.items():
            if type(item) is not list or len(item) != 3:
                raise PurchaseError('旧房屋家具记录无效')
            tid, guid, flags = item
            integer(tid, 1, 2**32 - 1, '旧家具模板')
            integer(guid, 1, 2**64 - 1, '旧家具道具编号')
            integer(flags, 0, 255, '旧家具绑定标记')
            if tid not in variants or (appearance, slot) not in variants[tid][1] or (actor, guid) in inventory_ids:
                raise PurchaseError('旧房屋家具槽位或道具编号不匹配')
            inventory_ids.add((actor, guid))


def handle(session, map_id, mid, inner):
    from housing_construction import HOUSE_SYNC
    from housing_deed_placement import house_packet
    from housing_land_auction import SAVE_FAILED, world_state
    from housing_legacy_scene import assets, placement_packets
    from native_purchase_store import FamilySavePending, PurchaseError, commit_family_saves, purchase_save_guard, transaction_lock

    mall = session.active[2]
    store = mall.store
    try:
        rid, fid, *source = decode_legacy_edit(mid, store.actor, inner)
    except ValueError:
        return []
    maps = assets()[0]
    scene_plots = maps.get(str(map_id), {})
    if not scene_plots:
        return [legacy_edit_reply(mid, NOT_OWNER)]

    with transaction_lock(store), purchase_save_guard:
        try:
            state = world_state(store)
            selection = next(((land, house) for land, house in state['houses'].items()
                              if house[0] == rid and state['lots'][land][0] == store.actor), None) if state else None
            if selection is None:
                return [legacy_edit_reply(mid, NOT_OWNER)]
            key, house = selection
            parcel = int(key)
            entry = scene_plots.get(str(parcel >> 32))
            if entry is None or entry[0] != parcel:
                return [legacy_edit_reply(mid, NOT_OWNER)]
            slot = str(fid)
            installed_items = state.setdefault('furnishings', {}).setdefault(key, {})
            draft = deepcopy(store.state)
            if mid == LEGACY_SET:
                if slot in installed_items:
                    return [legacy_edit_reply(mid, SLOT_BUSY)]
                container, position = source
                item = next((i for i in draft.items if i.container == container and i.position == position), None)
                if (container != 2 or type(item) is not NormalItem or item.template_id not in catalog()
                        or item != NormalItem(item.template_id, item.guid, 1, position, flags=item.flags)):
                    return [legacy_edit_reply(mid, ITEM_INVALID)]
                appearance = house_styles()[str(house[1])]['appearance_id']
                if (appearance, slot) not in catalog()[item.template_id][1]:
                    return [legacy_edit_reply(mid, SLOT_INVALID)]
                installed_items[slot] = [item.template_id, item.guid, item.flags]
                draft.items.remove(item)
                fengshui = catalog()[item.template_id][0]
                from achievement_events import record
                record(draft, 226, (original_templates()[item.template_id]['kind'],))
                if fengshui > 3:
                    record(draft, 207, (3,))
                if fengshui > 5:
                    record(draft, 207, (5,))
            else:
                if slot not in installed_items:
                    return [legacy_edit_reply(mid, SLOT_EMPTY)]
                tid, guid, flags = installed_items[slot]
                occupied = {item.position for item in draft.items}
                position = next((pos for pos in allocation_slots(tid, draft.bag_slots) if pos not in occupied), None)
                if position is None:
                    return [legacy_edit_reply(mid, BAG_FULL)]
                draft.items.append(NormalItem(tid, guid, 1, position, flags=flags))
                del installed_items[slot]
                if not installed_items:
                    del state['furnishings'][key]

            data = house_packet(store.actor, parcel, house, furnishings=installed_items)
            replies = [legacy_edit_reply(mid, 0), *mall.snapshot_packets(draft),
                       response(HOUSE_SYNC, struct.pack('>i', 1) + data),
                       *placement_packets(map_id, parcel, house, store.actor, furnishings=installed_items)]
            try:
                commit_family_saves(store.path.parent, [(store, draft)], estate_state=state)
            except FamilySavePending:
                mall.emit('legacy_furniture_journal_pending', actor=store.actor, house=rid, slot=fid)
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_furniture_change_rejected', actor=store.actor, house=rid, slot=fid, reason=str(error))
            return [legacy_edit_reply(mid, SAVE_FAILED)]
        mall._restore()
        if mid != LEGACY_SET:
            session.housing.bath.detached(furniture_rid(rid, guid))
        return replies
