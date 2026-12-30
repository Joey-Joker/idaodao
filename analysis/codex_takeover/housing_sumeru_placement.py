"""Owned Sumeru room furniture and its original warehouse transactions."""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
import json
from math import cos, isfinite, sin
from pathlib import Path
import re
import struct

from housing_placement_protocol import (
    CREATE_ROW, ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE, SUMERU_CREATE, SUMERU_MOVE, SUMERU_RECYCLE,
    EntityCreate, create_entity, decode_edit, edit_reply, entity_update, pack_create_entity,
)
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat
import housing_sumeru_gifts as room_gifts
from housing_villa_catalog import furniture


SOURCE = Path(__file__).resolve().parent / 'static/mall/housing_edit_wire_and_star_furniture_verified_20261120.json'
DRESSER_SOURCE = SOURCE.with_name('dresser_and_makeup_ink_original_20261120.json')
MAX_PLACED = 100  # XYERR_SUMERU_COLLECT_ENTITY_NUM_LIMIT
EDIT_HISTORY = 128
NOT_LOADED = -7820516
INVALID_POSITION = -7820503
ROOM_FULL = -7820504
NOT_PLACEABLE = -7820513
WAREHOUSE_SHORTAGE = -7812559
ENTITY_NOT_FOUND = -7812512
INVALID_PARENT = -7811206
IN_INTERACTION = -7811209


@cache
def resources():
    source = json.loads(SOURCE.read_bytes())
    dresser_source = json.loads(DRESSER_SOURCE.read_bytes())
    dressers = {tid: dresser_source['sumeru_placeables'][tid]
                for tid in (str(route['furniture']) for route in dresser_source['purchased_book_routes'])}
    placeables = source['placeables'] | dressers
    return source['original_sumeru'], {int(tid): row for tid, row in placeables.items()}


def room_surface(actor):
    from housing_furniture import SUMERU_DIRECTION

    room, _ = resources()
    angle = SUMERU_DIRECTION / 2
    # The surface is a scene object, independent of the owner's warehouse.
    return EntityCreate(0x7200000000000000 | (actor & 0x00ffffffffffffff), room['base_entity'], 0,
                        tuple(room['placement_center']), (0., 0., sin(angle), cos(angle)),
                        0, 10, 0, 0, 0, bytes(4))


def _in_room(row):
    from housing_furniture import SUMERU_DIRECTION

    room, _ = resources()
    if not all(isfinite(value) for value in (*row.position, *row.rotation)):
        return False
    x, y, _ = row.position
    center_x, center_y, _ = room['placement_center']
    width, depth = room['extent']
    dx, dy = x - center_x, y - center_y
    c, s = cos(SUMERU_DIRECTION), sin(SUMERU_DIRECTION)
    return abs(dx*c + dy*s) <= width/2 and abs(-dx*s + dy*c) <= depth/2


def _decode_layout(state):
    rows = (create_entity(CREATE_ROW.unpack(bytes.fromhex(encoded))) for encoded in state.get('entities', ()))
    return {row.rid: row for row in rows}


def _valid_parent(entities, rid, parent, base):
    visited = {rid}
    while parent not in (0, base):
        if parent in visited or parent not in entities:
            return False
        visited.add(parent)
        parent = entities[parent].parent
    return True


def validate(state, warehouse, actor):
    if state == {}:
        return
    if type(state) is not dict or set(state) not in ({'entities','receipts'},{'entities','receipts','gifts','gift_entities'}):
        raise ValueError('Invalid Sumeru furniture state')
    layouts, receipts = state['entities'], state['receipts']
    if type(layouts) is not list or len(layouts) > MAX_PLACED:
        raise ValueError('Invalid Sumeru furniture count')
    if any(type(row) is not str or len(row) != CREATE_ROW.size*2
           or re.fullmatch('[0-9a-f]+', row) is None for row in layouts):
        raise ValueError('Invalid Sumeru furniture record')
    entities = _decode_layout(state)
    if len(layouts) != len(entities):
        raise ValueError('Duplicate Sumeru furniture identity')
    if 'gifts' in state:
        room_gifts.validate(state,entities)
    gifted = set(state.get('gift_entities',()))
    base = room_surface(actor).rid
    for row in entities.values():
        if (not row.rid or row.rid == base
                or (row.rid not in gifted and (row.template not in resources()[1] or row.template not in warehouse))
                or not _in_room(row)
                or not _valid_parent(entities, row.rid, row.parent, base)):
            raise ValueError('Invalid Sumeru furniture placement')
    if any(count > int(furniture()[tid]['iPutMaxNum']) for tid,count in Counter(e.template for e in entities.values()).items()):
        raise ValueError('须弥山室同款物件超过原摆放上限')
    if type(receipts) is not dict or len(receipts) > EDIT_HISTORY:
        raise ValueError('Invalid Sumeru edit receipts')
    for token, encoded in receipts.items():
        if (type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None
                or type(encoded) is not str or not 32 <= len(encoded) <= 3240
                or len(encoded) % 2 or re.fullmatch('[0-9a-f]+', encoded) is None):
            raise ValueError('Invalid Sumeru edit receipt')
        wire = bytes.fromhex(encoded)
        size, mid, selector, error = struct.unpack_from('>IIIi', wire)
        sizes = (16,) if mid in (SUMERU_MOVE + 1, SUMERU_RECYCLE + 1) else ()
        if mid == SUMERU_CREATE + 1 and len(wire) >= 20:
            count, = struct.unpack_from('>i', wire, 16)
            if 1 <= count <= MAX_PLACED:
                sizes = (20 + count*16,)
        if size != len(wire) or size not in sizes or mid != selector or error:
            raise ValueError('Invalid Sumeru edit receipt fields')


def scene_snapshot(state, actor):
    surface = room_surface(actor)
    entities = _decode_layout(state)
    return entity_update(ENTITY_ADD, (surface, *_parent_first(entities, entities.values())))


def warehouse_snapshot(state):
    from housing_furniture import warehouse_packet

    placed = Counter(row.template for row in _decode_layout(state.sumeru_furniture).values())
    stock = state.furniture.copy()
    for tid in room_gifts.unlocked(state.sumeru_furniture):
        stock[tid] = int(furniture()[tid]['iPutMaxNum']) - placed[tid]
    return warehouse_packet(stock, full=True, room_placements=placed)


def placed_entity(state, rid):
    return _decode_layout(state.sumeru_furniture).get(rid)


def fengshui_count(entities, threshold):
    catalog = furniture()
    return sum(int(catalog[row.template]['iPutFengshuiValue']) > threshold
               for row in entities)


def bonsai_count(entities):
    catalog = furniture()
    return sum(catalog[row.template]['enumSecondType'] == 'E_LandScape_Bonsai'
               for row in entities)


def dresser_count(entities):
    catalog = furniture()
    return sum(catalog[row.template]['enumSecondType'] == 'E_Furniture_Interact'
               for row in entities)


def record_placed_achievement_lower_bound(state, entities):
    from achievement_catalog import event_requirements, referenced_requirement_ids
    from achievement_events import record

    entities = tuple(entities)
    rows = [row for row in event_requirements().get(207, ())
            if row['dwAchvReqId'] in referenced_requirement_ids()]
    if rows:
        counts = {row['iAchvReqParam1']: fengshui_count(entities, row['iAchvReqParam1']) for row in rows}
        for row in rows:
            key = str(row['dwAchvReqId'])
            current = state.achievements.get('counters', {}).get(key, 0)
            recovered = counts[row['iAchvReqParam1']]
            if recovered > current:
                record(state, 207, (row['iAchvReqParam1'],), amount=recovered - current,
                       requirement_ids={row['dwAchvReqId']})

    bonsai_rows = [row for row in event_requirements().get(226, ())
                   if row['dwAchvReqId'] in referenced_requirement_ids() and row['iAchvReqParam1'] == 15]
    if bonsai_rows and bonsai_count(entities):
        for row in bonsai_rows:
            key = str(row['dwAchvReqId'])
            current = state.achievements.get('counters', {}).get(key, 0)
            if current < 1:
                record(state, 226, (15,), requirement_ids={row['dwAchvReqId']})

    dresser_rows = [row for row in event_requirements().get(226, ())
                    if row['dwAchvReqId'] in referenced_requirement_ids() and row['iAchvReqParam1'] == 20]
    if dresser_rows:
        recovered = dresser_count(entities)
        for row in dresser_rows:
            key = str(row['dwAchvReqId'])
            current = state.achievements.get('counters', {}).get(key, 0)
            if recovered > current:
                record(state, 226, (20,), amount=recovered - current,
                       requirement_ids={row['dwAchvReqId']})


def _parent_first(entities, rows):
    def depth(row):
        count = 0
        while row.parent in entities:
            count += 1
            row = entities[row.parent]
        return count

    return sorted(rows, key=depth)


def edit_room(housing, mid, inner):
    from housing_furniture import MAX_COUNT, warehouse_packet

    actor, store = housing.mall.actor, housing.store
    try:
        command = decode_edit(mid, actor, inner)
    except ValueError:
        return []
    with transaction_lock(store):
        if not housing._owned_room_is_loaded() or store.state.travel['pending'] is not None:
            return [edit_reply(mid, error=NOT_LOADED)]
        try:
            store.assert_current_save()
        except PurchaseError as error:
            return [edit_reply(mid, error=NOT_LOADED),
                    build_system_chat(str(error), server_time=int(store.wall_clock()))]
        token = sha256(housing.nonce.encode() + inner).hexdigest()
        state = store.state.sumeru_furniture
        old = state.get('receipts', {}).get(token)
        if old is not None:
            return [bytes.fromhex(old)]
        if not command.entities or command.merged:
            return [edit_reply(mid, error=NOT_PLACEABLE)]

        draft = deepcopy(store.state)
        entities = _decode_layout(state)
        unlocked = room_gifts.unlocked(state)
        gifted = set(state.get('gift_entities',()))
        record_placed_achievement_lower_bound(draft, entities.values())
        base = room_surface(actor).rid
        changed = {}
        mappings = []
        seen = {entity if mid == SUMERU_RECYCLE else entity.rid for entity in command.entities}
        if 0 in seen or len(seen) != len(command.entities):
            return [edit_reply(mid, error=ENTITY_NOT_FOUND)]
        if mid != SUMERU_CREATE and housing.interaction.protected_entity in seen:
            return [edit_reply(mid, error=IN_INTERACTION)]
        if mid == SUMERU_CREATE:
            if seen & entities.keys() or base in seen:
                return [edit_reply(mid, error=ENTITY_NOT_FOUND)]
            stock = draft.furniture
            quantities = Counter(entity.template for entity in command.entities)
            catalog = furniture()
            if len(entities) + len(seen) > MAX_PLACED:
                return [edit_reply(mid, error=ROOM_FULL)]
            if any(tid not in unlocked and tid not in resources()[1] for tid in quantities):
                return [edit_reply(mid, error=NOT_PLACEABLE)]
            placed = Counter(entity.template for entity in entities.values())
            if any(placed[tid] + count > int(catalog[tid]['iPutMaxNum']) for tid, count in quantities.items()):
                return [edit_reply(mid, error=ROOM_FULL)]
            if any(stock.get(tid, 0) < count for tid, count in quantities.items() if tid not in unlocked):
                return [edit_reply(mid, error=WAREHOUSE_SHORTAGE)]
            if any(not _in_room(row) for row in command.entities):
                return [edit_reply(mid, error=INVALID_POSITION)]
            if any(row.fengshui != 0 for row in command.entities):
                return [edit_reply(mid, error=WAREHOUSE_SHORTAGE)]
            used = store.inventory_guids(draft) | entities.keys() | seen | {base}
            for row in command.entities:
                rid = store.allocate_guid(draft, used)
                mappings.append((row.rid, rid))
                entities[rid] = replace(row, rid=rid)
                if row.template in unlocked:
                    gifted.add(rid)
            new_ids = dict(mappings)
            placed_rows = []
            for _, rid in mappings:
                row = entities[rid]
                entities[rid] = replace(row, parent=new_ids.get(row.parent, row.parent))
                placed_rows.append(entities[rid])
            if any(not _valid_parent(entities, row.rid, row.parent, base) for row in placed_rows):
                return [edit_reply(mid, error=INVALID_PARENT)]
            for tid, count in quantities.items():
                if tid not in unlocked:
                    stock[tid] -= count
                changed[tid] = stock.get(tid,0)
            from achievement_events import record
            for row in command.entities:
                attributes = catalog[row.template]
                fengshui = int(attributes['iPutFengshuiValue'])
                if fengshui > 3:
                    record(draft, 207, (3,))
                if fengshui > 5:
                    record(draft, 207, (5,))
                if attributes['enumSecondType'] == 'E_LandScape_Bonsai':
                    record(draft, 226, (15,))
                if attributes['enumSecondType'] == 'E_Furniture_Interact':
                    record(draft, 226, (20,))
            update = entity_update(ENTITY_ADD, _parent_first(entities, placed_rows))
        elif mid == SUMERU_MOVE:
            if not seen <= entities.keys():
                return [edit_reply(mid, error=ENTITY_NOT_FOUND)]
            if any(not _in_room(row) for row in command.entities):
                return [edit_reply(mid, error=INVALID_POSITION)]
            for row in command.entities:
                entities[row.rid] = EntityCreate(row.rid, entities[row.rid].template, row.parent,
                    row.position, row.rotation, row.mask, row.scale, row.attach_index,
                    entities[row.rid].fengshui, row.mirror, row.color)
            if any(not _valid_parent(entities, row.rid, row.parent, base) for row in command.entities):
                return [edit_reply(mid, error=INVALID_PARENT)]
            update = entity_update(ENTITY_MOVE, _parent_first(entities, command.entities))
        else:
            if not seen <= entities.keys():
                return [edit_reply(mid, error=ENTITY_NOT_FOUND)]
            if any(row.parent in seen and rid not in seen for rid, row in entities.items()):
                return [edit_reply(mid, error=INVALID_PARENT)]
            # 同一种可摆物件可能在开礼前已从别业仓库借出，按每件的原来源归还。
            counts = Counter(entities[rid].template for rid in command.entities if rid not in gifted)
            if any(draft.furniture[tid] + count > MAX_COUNT for tid, count in counts.items()):
                return [edit_reply(mid, error=ROOM_FULL)]
            for tid, count in counts.items():
                draft.furniture[tid] += count
                changed[tid] = draft.furniture[tid]
            removal = _parent_first(entities, (entities[rid] for rid in command.entities))
            for rid in command.entities:
                changed.setdefault(entities[rid].template,0)
                gifted.discard(rid)
                del entities[rid]
            update = entity_update(ENTITY_REMOVE, tuple(row.rid for row in reversed(removal)))

        reply = edit_reply(mid, mappings=mappings)
        receipts = dict(state.get('receipts', {}))
        receipts[token] = reply.hex()
        if len(receipts) > EDIT_HISTORY:
            del receipts[next(iter(receipts))]
        draft.sumeru_furniture = {
            'entities': [pack_create_entity(row).hex() for row in entities.values()],
            'receipts': receipts,
        }
        if 'gifts' in state:
            draft.sumeru_furniture.update(gifts=state['gifts'],gift_entities=sorted(gifted))
        store._commit(draft)
        packets = [reply, update]
        if changed:
            placed = Counter(row.template for row in entities.values())
            for tid in unlocked.intersection(changed):
                changed[tid] = int(furniture()[tid]['iPutMaxNum']) - placed[tid]
            packets.append(warehouse_packet(changed, full=False, room_placements=placed))
        return packets
