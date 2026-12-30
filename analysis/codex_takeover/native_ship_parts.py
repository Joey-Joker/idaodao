"""Original ship-part items and the character's dock warehouse."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from native_items import NormalItem, build_result, build_update, decode_transfer, decode_use
from native_sailing_atlas import rank
from native_system_chat import build_system_chat


SAVE_VERSION = 237
CONTAINER, CAPACITY, EXTENSION = 13, 180, 9
SAIL_SLOT = 12
SOURCE = Path(__file__).with_name('static') / 'mall/original_ship_part_items_20261121.json'
SOURCE_SHA256 = '1ed23c6e21d3a6956af632b660251f8a4bc2be3fb9580ad814d05ac8b51cf757'
SAIL_SOURCE = SOURCE.with_name('ship_sail_refit_original_contract_20261121.json')
SAIL_SOURCE_SHA256 = '000f062f9dea9470bbb6f656eaae37c2106be30483c0b63f958dac41fb8a4035'
REJECTED = -120008


@dataclass(frozen=True)
class ShipPartItem(NormalItem):
    ship_part: dict = field(kw_only=True)


@cache
def parts():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('船只配件原始配置发生变化')
    return {int(tid): row for tid, row in json.loads(raw)['parts'].items()
            if '右键点击进入配件仓库' in row['explain']}


@cache
def sail_catalog():
    raw = SAIL_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SAIL_SOURCE_SHA256:
        raise ValueError('船帆和配色原始配置发生变化')
    rules = json.loads(raw)
    return ({row['id']: row for row in rules['sail_parts']},
            {row['id']: row for row in rules['sail_dyes']})


def qualifies_for_sail(sail, sailing_achievements):
    level = rank(sailing_achievements)[0]
    # Registered hulls have zero ship fame.
    return level >= sail['part_minimum_sailing_level'] and sail['part_minimum_ship_fame'] == 0


def extension_wire(item):
    """3929CD0/3929D60, ship RID and independently unlocked dye IDs."""
    if type(item) is not ShipPartItem:
        raise ValueError('船只配件必须位于配件仓库')
    data = item.ship_part
    if type(data) is not dict or data.keys() != {'ship', 'dyes'}:
        raise ValueError('缺少配件所属船只或颜色数据')
    ship, dyes = data['ship'], data['dyes']
    if (type(ship) is not int or not 0 <= ship < 2**64 or type(dyes) is not list
            or len(dyes) > 8 or any(type(dye) is not int or not 0 < dye < 2**31 for dye in dyes)
            or len(set(dyes)) != len(dyes)):
        raise ValueError('船只配件扩展数据无效')
    return struct.pack(f'>Qi{len(dyes)}i', ship, len(dyes), *dyes)


def validate_warehouse(items, policies, guids, ships, sailing_achievements):
    if type(items) is not list or len(items) > CAPACITY:
        raise ValueError('配件仓库容量无效')
    occupied = set()
    equipped = {boat['sail']['guid']: (int(rid, 16), boat['sail']['dye'])
                for rid, boat in ships.items() if 'sail' in boat}
    if len(equipped) != sum('sail' in boat for boat in ships.values()):
        raise ValueError('同一配件装在多艘船上')
    for item in items:
        if (type(item) is not ShipPartItem or type(item.template_id) is not int
                or item.template_id not in parts() or item.template_id not in policies
                or type(item.container) is not int or item.container != CONTAINER
                or type(item.position) is not int or not 0 <= item.position < CAPACITY
                or type(item.flags) is not int or item.flags not in policies[item.template_id].allowed_flags
                or type(item.guid) is not int or not 0 < item.guid < 2**64
                or type(item.count) is not int or item.count != 1
                or type(item.subtype) is not int or item.subtype != EXTENSION
                or any(type(value) is not int or value != 0 for value in (
                    item.fish_weight, item.use_count, item.expire_time, item.expire_duration))
                or any(value is not None for value in (item.pet_pro, item.xinfa_fragment,
                                                        item.affix_card, item.house_deed))):
            raise ValueError('配件仓库道具数据无效')
        if item.position in occupied or item.guid in guids:
            raise ValueError('配件仓库格子或物品编号重复')
        extension_wire(item)
        if item.ship_part['ship'] or item.ship_part['dyes'] or item.guid in equipped:
            sails, dyes = sail_catalog()
            sail = sails.get(parts()[item.template_id]['part'])
            unlocked = item.ship_part['dyes']
            if sail is None or any(dye not in sail['dyes'] or not dyes[dye]['cost_item'] for dye in unlocked):
                raise ValueError('配件解锁颜色与原配件不符')
            owner, color = equipped.pop(item.guid, (0, sail['default']))
            if owner != item.ship_part['ship'] or color not in (sail['default'], *unlocked):
                raise ValueError('配件所属船只或当前颜色与船坞记录不符')
            if owner and not qualifies_for_sail(sail, sailing_achievements):
                raise ValueError('配件所在船只尚未满足原航海资格')
        occupied.add(item.position)
        guids.add(item.guid)
    if equipped:
        raise ValueError('船上已装配的道具不在当前角色配件仓库')


def handle(coordinator, inner):
    from native_purchase_store import MAX_RECEIPTS, Offer, purchase_save_guard, transaction_lock

    if len(inner) < 29 or inner[28] not in (1, 3, 7, 8):
        return None
    mall = coordinator.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return None
    if inner[28] == 1:
        transfer = decode_transfer(inner)
        if transfer['source'] != CONTAINER or transfer['destination'] == CONTAINER:
            return None
        return [build_system_chat('配件进入仓库后无法转回普通背包。', server_time=int(store.wall_clock())),
                build_result(1, REJECTED, 0, transfer['callback'])]
    request = decode_use(inner)
    if request['container'] != 2:
        return None
    position, action, callback = request['position'], request['action'], request['callback']
    token = f'ship_part.{mall.nonce}.{sha256(inner).hexdigest()}'
    with transaction_lock(store), purchase_save_guard:
        previous = store.state.receipts.get(token)
        if previous is not None:
            line, = store._receipt_lines(previous)
            tid = line['template_id']
        else:
            source = mall.items.bag.items.get((2, position))
            if type(source) is not NormalItem or source.template_id not in parts():
                return None
            tid = source.template_id
        try:
            store.assert_current_save()
            if previous is not None:
                return [*mall.snapshot_packets(), build_update(store.state.ship_parts),
                        build_result(action, 0, tid, callback)]
            if (action != 3 or request['target_type'] or any(request['target'])
                    or request['batch'] not in (0, 1) or request['reward'] or request['slots']):
                raise ValueError('船只配件须在普通背包中单个右键入库。')
            if coordinator.role['level'] < parts()[tid]['min_level']:
                raise ValueError('角色等级暂未达到该配件的入库要求。')
            if source not in store.state.items:
                raise ValueError('背包格子已变动，请重新选择配件。')
            occupied = {item.position for item in store.state.ship_parts}
            free = next((slot for slot in range(CAPACITY) if slot not in occupied), None)
            if free is None:
                raise ValueError('配件仓库已满，配件仍在背包。')
            if len(store.state.receipts) >= MAX_RECEIPTS:
                raise ValueError('道具回执已满，配件仍在背包。')
            stored_fields = asdict(source)
            stored_fields.update(container=CONTAINER, position=free, subtype=EXTENSION,
                                 ship_part={'ship': 0, 'dyes': []})
            stored = ShipPartItem(**stored_fields)
            draft = deepcopy(store.state)
            draft.items.remove(source)
            draft.ship_parts.append(stored)
            marker = Offer(f'ship_part.{tid}', tid, 1, 'points', 0, source.flags)
            draft.receipts[token] = {'lines': [dict(asdict(marker), quantity=1)]}
            update = build_update([stored], clear=[(2, position)])
            store._commit(draft)
            mall._restore()
        except ValueError as error:
            message = str(error)
        except OSError as error:
            mall.emit('ship_part_save_failed', actor=store.actor, reason=str(error))
            message = '配件暂时无法入库，配件仍在背包。'
        else:
            return [update, build_result(action, 0, tid, callback)]
        return [build_system_chat(message, server_time=int(store.wall_clock())),
                build_result(action, REJECTED, tid, callback)]
