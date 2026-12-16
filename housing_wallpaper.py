"""Permanent wallpaper collection and original housing catalogue packets."""

import json
from functools import cache
from hashlib import sha256
from pathlib import Path
import struct

from housing_placement_protocol import FURNITURE_RECORD
from skill_protocol import request_body, response

OWNED_REQUEST, OWNED_REPLY, OWNED_NOTIFICATION = 0x6CA5, 0x6CA6, 0x6CA9
OWNED_LAND_QUERY, OWNED_LAND_REPLY = 0x6C37, 0x6C38
CHANGE_REQUEST, CHANGE_REPLY = 0x6CA7, 0x6CA8
HOUSE_NOT_FOUND = -190101
FURNITURE_SLOT_INVALID = -190234
NOT_COLLECTED = -190303
HOUSE_NOT_SUPPORTED = -190304
STYLE_UNCHANGED = -190306
WALLPAPERS = frozenset((1, 2, 3, 5, 7, 8))
SOURCE = Path(__file__).resolve().parent / 'static/mall/housing_wallpaper_original_source_20261119.json'
PLACEMENT = SOURCE.with_name('housing_wallpaper_change_native_contract_20261119.json')
PLACEMENT_SHA256 = '5bb6e3b31c2f8c09758d8dd4436e8cb1a99b9f72057c6a8bd800c8bf6856713f'
_CHANGE = struct.Struct('>Qii')


@cache
def house_styles():
    source = PLACEMENT.read_bytes()
    if sha256(source).hexdigest() != PLACEMENT_SHA256:
        raise ValueError('原家园墙纸槽位数据发生变化')
    return json.loads(source)['house_templates']


def installed(house):
    if len(house) == 3:
        return 0, b''
    rid, template, _, wallpaper = house
    config = house_styles()[str(template)]
    style = config['wallpaper_styles'][str(wallpaper)]
    value = style['fengshui']
    # Wallpaper is a fixture of the house. Keep its identity stable across styles.
    furniture = (0x6D << 48) | (rid & ((1 << 48) - 1))
    return value, FURNITURE_RECORD.pack(config['slot'], 0, furniture, style['furniture_template'], 0, 0, value)


def apply_gift_rules(catalog):
    source = json.loads(SOURCE.read_bytes())
    definitions = source['items']
    if (source['schema'] != 'mall-housing-wallpaper-original-v1'
            or set(definitions) != {str(240000 + wallpaper) for wallpaper in WALLPAPERS}):
        raise ValueError('Invalid original wallpaper item source')
    for key, definition in definitions.items():
        item = definition['item']
        wallpaper = definition['wallpaper_id']
        if (str(item['id']) != key or item['id'] != 240000 + wallpaper
                or item['other_effect'] != f'ItemWallpaper({wallpaper})'
                or item['condition'] != f'return CanItemWallpaper({wallpaper})==0'
                or not (item['use_num'] == item['batch_max'] == 1 and definition['raw_binding'] == 0)
                or item['sex'] != [1, 2, 3] or item['careers'] != [-1]):
            raise ValueError('Invalid original wallpaper unlock rule')
        catalog['items'][key] = dict(id=item['id'], name=item['name'], min_level=item['min_level'],
            max_level=item['max_level'], binding=definition['raw_binding'], cooldown_ms=round(item['cooldown']),
            script=item['other_effect'], mode='native_wallpaper', wallpaper=wallpaper, grants=[])
        catalog['unsupported'].pop(key, None)


def validate(owned):
    if (type(owned) is not list or any(type(wallpaper) is not int for wallpaper in owned)
            or owned != sorted(set(owned)) or set(owned) - WALLPAPERS):
        raise ValueError('Invalid housing wallpaper collection')


def unlock(state, wallpaper):
    from native_purchase_store import PurchaseError

    if wallpaper in state.wallpapers:
        raise PurchaseError('该墙纸已收藏，道具未消耗。')
    state.wallpapers = sorted([*state.wallpapers, wallpaper])


def _body(owned):
    return struct.pack(f'>i{len(owned)}i', len(owned), *owned)


def notification(state):
    return response(OWNED_NOTIFICATION, _body(state.wallpapers))


def get_owned(store, inner):
    body = request_body(OWNED_REQUEST, inner)
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    if len(body) != 4:
        raise ValueError('Invalid wallpaper collection query')
    return [response(OWNED_REPLY, _body(store.state.wallpapers))]


def legacy_house_request(mall, mid, inner, *, scene_map=None):
    store = mall.store
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    if mid == OWNED_LAND_QUERY:
        from housing_land_auction import owned_info
        struct.unpack('>B', body)
        return [owned_info(store)]
    return change(mall, scene_map, *_CHANGE.unpack(body))


def _result(code):
    return response(CHANGE_REPLY, struct.pack('>i', code))


def change(mall, scene_map, rid, slot, style):
    from housing_construction import HOUSE_SYNC
    from housing_deed_placement import house_packet
    from housing_land_auction import SAVE_FAILED, WORLD_FILE, encode_world, world_state
    from housing_legacy_scene import assets, placement_packets
    from native_purchase_store import PurchaseError, _replace_purchase_bytes, purchase_save_guard, transaction_lock

    store = mall.store
    with transaction_lock(store), purchase_save_guard:
        try:
            state = world_state(store)
            selected = next(((key, house) for key, house in state['houses'].items()
                             if house[0] == rid and state['lots'][key][0] == store.actor), None) if state else None
            if selected is None or scene_map is None:
                return [_result(HOUSE_NOT_FOUND)]
            key, house = selected
            parcel = int(key)
            entry = assets()[0].get(str(scene_map), {}).get(str(parcel >> 32))
            if entry is None or entry[0] != parcel:
                return [_result(HOUSE_NOT_FOUND)]
            config = house_styles()[str(house[1])]
            if slot != config['slot']:
                return [_result(FURNITURE_SLOT_INVALID)]
            if style:
                if not 1 <= style <= 9:
                    return [_result(HOUSE_NOT_SUPPORTED)]
                if style not in store.state.wallpapers:
                    return [_result(NOT_COLLECTED)]
            current = house[3] if len(house) == 4 else 0
            if style == current:
                return [_result(STYLE_UNCHANGED)]
            store.assert_current_save()
            house[3:] = [style] if style else []
            furnishings = state.get('furnishings', {}).get(key, {})
            data = house_packet(store.actor, parcel, house, furnishings=furnishings)
            packets = [response(HOUSE_SYNC, struct.pack('>i', 1) + data),
                       *placement_packets(scene_map, parcel, house, store.actor, furnishings=furnishings)]
            _replace_purchase_bytes(store.path.parent / WORLD_FILE, encode_world(state))
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_wallpaper_change_rejected', actor=store.actor, house=rid, reason=str(error))
            return [_result(SAVE_FAILED)]
        return [_result(0), *packets]
