"""Register owned hulls and project the original dock records."""

from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from native_items import NormalItem
from native_ship_parts import SAIL_SLOT, parts
from native_system_chat import build_system_chat
from skill_protocol import request_body, response


SAVE_VERSION = 236
REFIT_SAVE_VERSION = 238
REGISTER, REGISTER_RSP = 0x6F87, 0x6F88
QUERY, QUERY_RSP, SYNC = 0x6F91, 0x6F92, 0x6F93
MAX_SHIPS, MAX_SLOTS, MAX_NAME_BYTES = 3, 30, 47
SOURCE = Path(__file__).with_name('static') / 'mall/original_ship_hulls_20261121.json'
SOURCE_SHA256 = 'db4b6cfd9487d727ca1febf7fccabebc4b3b08d131f02e373c657ab619bef01d'
SHIP_SLOT = struct.Struct('>iBiQi')
_REGISTER = struct.Struct('>II')
_BASE_INFO = struct.Struct('>QII')
_SYNC_STATS = bytes(297 + 32)  # Fixed native attribute/power arrays with no sailing counters.


@cache
def hull_items():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('船体原始配置发生变化')
    return {int(tid): row for tid, row in json.loads(raw)['hulls'].items()}


def _name(value):
    if (type(value) is not str or not value.strip() or not 1 <= len(value.encode('utf-8')) <= MAX_NAME_BYTES
            or any(ord(ch) < 32 or ch in '<>\x7f' for ch in value)):
        raise ValueError('船名无效或超出长度。')
    return value


def validate(ships):
    if type(ships) is not dict or len(ships) > MAX_SHIPS:
        raise ValueError('船坞存档船只数量无效')
    names, receipts = set(), set()
    for key, boat in ships.items():
        if (len(key) != 16 or key != f'{int(key, 16):016x}' or not int(key, 16)
                or type(boat) is not dict or boat.keys() - {'sail'} != {'item', 'name', 'created', 'request'}
                or type(boat['item']) is not int or boat['item'] not in hull_items()
                or type(boat['created']) is not int or not 0 < boat['created'] < 2**31
                or type(boat['request']) is not str or len(boat['request']) != 64
                or boat['request'] != f"{int(boat['request'], 16):064x}"):
            raise ValueError('船只存档字段无效')
        if 'sail' in boat:
            sail = boat['sail']
            slot = next(row for row in hull_items()[boat['item']]['equips'] if row[0] == SAIL_SLOT)
            if (slot[1] or type(sail) is not dict or sail.keys() != {'guid', 'dye'}
                    or type(sail['guid']) is not int or not 0 < sail['guid'] < 2**64
                    or type(sail['dye']) is not int or not 0 < sail['dye'] < 2**31):
                raise ValueError('船帆栏位或配色存档无效')
        name = _name(boat['name'])
        if name in names or boat['request'] in receipts:
            raise ValueError('船只名称或登记回执重复')
        names.add(name)
        receipts.add(boat['request'])


def _ship_data(actor, rid, boat, warehouse=()):
    if boat is None:
        return _BASE_INFO.pack(0, 0, 1) + bytes(1 + 16 + MAX_SLOTS * SHIP_SLOT.size + 12 + 329 + 4)
    config = hull_items()[boat['item']]
    name = boat['name'].encode('utf-8') + bytes(1)
    equips = config['equips']
    sail = boat.get('sail')
    installed = next(item for item in warehouse if item.guid == sail['guid']) if sail else None
    slots = b''.join(
        SHIP_SLOT.pack(slot, locked, parts()[installed.template_id]['part'], installed.guid, sail['dye'])
        if installed is not None and slot == SAIL_SLOT else SHIP_SLOT.pack(slot, locked, part, 0, dye)
        for slot, locked, part, dye in equips)
    slots += bytes((MAX_SLOTS - len(equips)) * SHIP_SLOT.size)
    return (_BASE_INFO.pack(rid, config['hull'], len(name)) + name
            + struct.pack('>Qii', actor, boat['created'], len(equips)) + slots
            + struct.pack('>iq', 0, 0) + bytes(32 + 297 + 4))


def dock_sync(store):
    ships = store.state.ships
    return response(SYNC, struct.pack('>i', len(ships)) + b''.join(
        _ship_data(store.actor, int(key, 16), boat, store.state.ship_parts)
        for key, boat in ships.items()) + _SYNC_STATS)


def _register_reply(error, rid=0, model=0):
    return response(REGISTER_RSP, struct.pack('>iQI', error, rid, model))


def handle(coordinator, opcode, inner):
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_ship_refit import YARD_MAPS

    mall = coordinator.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        body = request_body(opcode, inner)
    except ValueError:
        return []
    if opcode == QUERY:
        if len(body) != 8:
            return []
        rid, = struct.unpack('>Q', body)
        boat = store.state.ships.get(f'{rid:016x}')
        return [response(QUERY_RSP, struct.pack('>i', 0 if boat else -1)
                         + _ship_data(store.actor, rid, boat, store.state.ship_parts))]
    if len(body) <= _REGISTER.size or not body.endswith(bytes(1)):
        return []
    position, length = _REGISTER.unpack_from(body)
    if not 1 <= length <= MAX_NAME_BYTES + 1 or len(body) != _REGISTER.size + length:
        return []
    token = sha256(mall.nonce.encode() + inner).hexdigest()
    now = int(store.wall_clock())
    with transaction_lock(store), purchase_save_guard:
        try:
            store.assert_current_save()
            for key, boat in store.state.ships.items():
                if boat['request'] == token:
                    return [*mall.snapshot_packets(), _register_reply(0, int(key, 16), hull_items()[boat['item']]['hull'])]
            context = coordinator.instances.context
            if (not coordinator.scene_ready or not context or context['phase'] != 'active'
                    or context['map_id'] not in YARD_MAPS or context['plane_id'] != context['map_id']
                    or coordinator.travel.location['map_id'] != context['map_id'] or store.state.travel['pending']):
                raise PurchaseError('请在船坞内登记船体。')
            name = _name(body[_REGISTER.size:-1].decode('utf-8'))
            if len(store.state.ships) >= MAX_SHIPS:
                raise PurchaseError('船坞最多可登记三艘船。')
            if any(name == boat['name'] for boat in store.state.ships.values()):
                raise PurchaseError('船坞中已有同名船只。')
            source = next((item for item in store.state.items if item.container == 2 and item.position == position), None)
            if type(source) is not NormalItem or source.template_id not in hull_items():
                raise PurchaseError('所选格子没有可登记的船体。')
            draft = deepcopy(store.state)
            sequence = store.allocate_guid(draft, store.inventory_guids(draft))
            # A local dock identifier is scoped to the owner and durable inventory sequence.
            rid = int.from_bytes(sha256(b'dock-vessel\0' + struct.pack('>QQ', store.actor, sequence)).digest()[:8], 'big')
            if not rid or f'{rid:016x}' in draft.ships:
                raise PurchaseError('无法分配船只编号。')
            draft.ships[f'{rid:016x}'] = {'item': source.template_id, 'name': name, 'created': now, 'request': token}
            draft.items.remove(source)
            if source.count > 1:
                draft.items.append(replace(source, count=source.count - 1))
            packets = mall.snapshot_packets(draft)
            reply = _register_reply(0, rid, hull_items()[source.template_id]['hull'])
            store._commit(draft)
            mall._restore()
            return [*packets, reply]
        except UnicodeDecodeError:
            message = '船名编码无效。'
        except ValueError as error:
            message = str(error)
        except OSError as error:
            mall.emit('ship_hull_save_failed', actor=store.actor, reason=str(error))
            message = '船只暂时无法保存，船体已保留。'
        return [build_system_chat(message, server_time=now), _register_reply(-1)]
