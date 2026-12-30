"""Original shipyard entry and persistent sail refit for owned ships."""

from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import struct

from native_items import build_update
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, purchase_save_guard, transaction_lock
from native_ship_owner import hull_items
from native_ship_parts import CAPACITY, SAIL_SLOT, parts, qualifies_for_sail, sail_catalog
from native_system_chat import build_system_chat
from native_travel_catalog import tables, transfer_location
from npc_protocol import build_npc_function_response, decode_npc_function_request
from skill_protocol import request_body, response


REFIT_REQ, REFIT_RSP = 0x6F8D, 0x6F8E
YARD_EXIT_REQ, YARD_EXIT_RSP = 0x6FA5, 0x6FA6
MAX_EQUIPMENT_CHANGES = 30
REFIT_UNAVAILABLE = -1
REFIT_NOTICE = '请在船坞内为自己的船只改造，桐油彩漆和配件已保留。'
PAINT_USE_NOTICE = '桐油彩漆需要在船坞改造界面选择船帆配色。'
PAINT_ITEM = 9100501
_REFIT_HEADER = struct.Struct('>Qi')
_REFIT_ROW = struct.Struct('>Iii')  # Part warehouse position, ship slot, appearance ID.

# NpcFuncTreeCfgTable and NpcFuncEventGroupTable joined to original DesignerStats and TransferId.
HAIHE_YARD_MENU = 6008200
HAIHE_YARD_NPC = 60082
YARDS = {
    6008100: (10010, 14329, 60081, 126214, 92477, 500001),
    HAIHE_YARD_MENU: (10021, 77, HAIHE_YARD_NPC, 61011, 163840, 500002),
    6008300: (10002, 5719, 60083, 300500, 230050, 500003),
}
YARD_MAPS = frozenset(route[5] for route in YARDS.values())


def add_world_npcs(catalog):
    from static.dungeons.build_all_entry_world import merge_world_catalog

    worlds = {}
    for menu, (mid, instance, tid, x, y, dock) in YARDS.items():
        point = dict(instance_id=instance, template_id=tid, position=dict(x=x, y=y))
        npc = dict(id=tid, name='海政司官员', type=1, level=70, avatar_id=10000180, selectable=1)
        roots = [] if menu == HAIHE_YARD_MENU else [menu]
        worlds[mid] = (dict(map_id=mid, npcs=[point], definitions={str(tid): npc}),
                       dict(npcs={str(tid): dict(unconditional_roots=roots, unconditional_leaves=roots)}))
    return merge_world_catalog(catalog, worlds)


def haihe_access(coordinator):
    # NpcFuncCond 160 is type 33, which requires the absence of the visitor buff.
    from native_family import FAMILY_VISITOR_BUFF

    entry = coordinator.active[0].entry_skills
    return (entry is None or entry.state is None
            or not entry._buff(entry.state, coordinator.role['actor_id'], FAMILY_VISITOR_BUFF, entry.clock()))


def enter_yard(coordinator, inner):
    store = coordinator.active[2].store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        request = decode_npc_function_request(inner, store.actor)
    except ValueError:
        return []
    mid, instance, tid, _, _, dock = YARDS[request['function_id']]
    actor, menu = request['npc'], request['function_id']
    with transaction_lock(store):
        world, travel = coordinator.npcs, coordinator.travel
        point = world.interaction_point(actor)
        if (not coordinator.scene_ready or coordinator.instances.context or store.state.travel['pending']
                or store.state.powers[0][0] <= 0 or request['params'] or world.talking != actor
                or point is None or (world.map_id, point['instance_id'], point['template_id']) != (mid, instance, tid)
                or (menu == HAIHE_YARD_MENU and not haihe_access(coordinator))):
            return [build_npc_function_response(actor, menu, error=-1)]
        target = transfer_location(tables()[1][dock])
        token, context = coordinator.instances._reservation(dock, target, inner)
        try:
            return travel.change_instance(target, context, token, [build_npc_function_response(actor, menu, error=0)])
        except (OSError, PurchaseError) as error:
            coordinator.active[2].emit('shipyard_entry_save_failed', actor=store.actor, reason=str(error))
            return [build_npc_function_response(actor, menu, error=-1)]


def exit_yard(coordinator, inner):
    store = coordinator.active[2].store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        body = request_body(YARD_EXIT_REQ, inner)
    except ValueError:
        return []
    if body != bytes(1):
        return []
    with transaction_lock(store):
        context = coordinator.instances.context
        if (not coordinator.scene_ready or not context or context['phase'] != 'active'
                or context['map_id'] not in YARD_MAPS or context['map_id'] != context['plane_id']
                or coordinator.travel.location['map_id'] != context['map_id'] or store.state.travel['pending']):
            return [response(YARD_EXIT_RSP, struct.pack('>i', -1))]
        try:
            token = coordinator.instances._exit_token(inner)
            return coordinator.travel.change_instance(context['origin'], None, token,
                                                      [response(YARD_EXIT_RSP, bytes(4))])
        except (OSError, PurchaseError) as error:
            coordinator.active[2].emit('shipyard_exit_save_failed', actor=store.actor, reason=str(error))
            return [response(YARD_EXIT_RSP, struct.pack('>i', -1))]


def _reply(ship, error, rows=()):
    return response(REFIT_RSP, struct.pack('>iQi', error, ship, len(rows))
                    + b''.join(_REFIT_ROW.pack(*row) for row in rows))


def _active_row(boat, warehouse, default):
    if 'sail' not in boat:
        return (CAPACITY, SAIL_SLOT, default)
    current = boat['sail']
    item = next(item for item in warehouse if item.guid == current['guid'])
    return (item.position, SAIL_SLOT, current['dye'])


def paint_purchase_available(state):
    """本地已支持的自有船帆付费配色是否有可执行目标。"""
    ships = {int(key, 16) for key, boat in state.ships.items()
             if any(slot == SAIL_SLOT and not locked
                    for slot, locked, _, _ in hull_items()[boat['item']]['equips'])}
    if not ships:
        return False
    sails, colors = sail_catalog()
    for item in state.ship_parts:
        if item.ship_part['ship'] and item.ship_part['ship'] not in ships:
            continue
        sail = sails.get(parts()[item.template_id]['part'])
        if sail is None or not qualifies_for_sail(sail, state.sailing_achievements):
            continue
        if any(colors[dye]['cost_item'] == PAINT_ITEM and colors[dye]['cost_quantity'] > 0
               and dye not in item.ship_part['dyes'] for dye in sail['dyes']):
            return True
    return False


def refit(coordinator, inner):
    mall = coordinator.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        body = request_body(REFIT_REQ, inner)
    except ValueError:
        return []
    if len(body) < _REFIT_HEADER.size:
        return []
    ship, count = _REFIT_HEADER.unpack_from(body)
    if not 0 <= count <= MAX_EQUIPMENT_CHANGES or len(body) != _REFIT_HEADER.size + count * _REFIT_ROW.size:
        return []
    request = tuple(_REFIT_ROW.iter_unpack(body[_REFIT_HEADER.size:]))
    token = f'ship_refit.{mall.nonce}.{sha256(inner).hexdigest()}'
    key = f'{ship:016x}'
    with transaction_lock(store), purchase_save_guard:
        try:
            store.assert_current_save()
            context = coordinator.instances.context
            boat = store.state.ships.get(key)
            if (boat is None or not coordinator.scene_ready or not context or context['phase'] != 'active'
                    or context['map_id'] not in YARD_MAPS or context['map_id'] != context['plane_id']
                    or coordinator.travel.location['map_id'] != context['map_id'] or store.state.travel['pending']):
                raise PurchaseError(REFIT_NOTICE)
            base_slots = {slot: (locked, dye) for slot, locked, _, dye in hull_items()[boat['item']]['equips']}
            locked, default = base_slots[SAIL_SLOT]
            if token in store.state.receipts:
                return [*mall.snapshot_packets(), build_update(store.state.ship_parts),
                        _reply(ship, 0, [_active_row(boat, store.state.ship_parts, default)])]

            selected = None
            slots = set()
            for position, slot, dye in request:
                if slot not in base_slots or slot in slots:
                    raise PurchaseError('改造请求包含无效或重复栏位。')
                slots.add(slot)
                if slot == SAIL_SLOT:
                    selected = position, dye
                elif position != CAPACITY or dye not in (0, base_slots[slot][1]):
                    raise PurchaseError('该配件栏位的改造尚未接通，未消耗任何道具。')
            if selected is None:
                return [_reply(ship, 0)]
            position, dye = selected
            if locked:
                if position == CAPACITY and dye in (0, default):
                    return [_reply(ship, 0)]
                raise PurchaseError('这艘船的船帆栏位尚未解锁。')

            previous = boat.get('sail')
            item, paint_cost = None, 0
            if position == CAPACITY:
                if dye not in (0, default):
                    raise PurchaseError('原船帆没有该配色。')
                dye = default
            else:
                item = next((part for part in store.state.ship_parts if part.position == position), None)
                sails, colors = sail_catalog()
                sail = sails.get(parts()[item.template_id]['part']) if item else None
                if sail is None:
                    raise PurchaseError('请选择配件仓库中的船帆。')
                if item.ship_part['ship'] not in (0, ship):
                    raise PurchaseError('这件船帆已装配在另一艘船上。')
                if not qualifies_for_sail(sail, store.state.sailing_achievements):
                    raise PurchaseError('当前航海等级或船只名望未达到该船帆的要求。')
                dye = dye or sail['default']
                if dye not in sail['dyes']:
                    raise PurchaseError('该配色不适用于所选船帆。')
                if dye not in item.ship_part['dyes']:
                    paint_cost = colors[dye]['cost_quantity']
            if ((item is None and previous is None) or
                    (item is not None and previous == {'guid': item.guid, 'dye': dye})):
                return [_reply(ship, 0, [(position, SAIL_SLOT, dye)])]
            if len(store.state.receipts) >= MAX_RECEIPTS:
                raise PurchaseError('道具回执已满，未消耗任何道具。')

            draft = deepcopy(store.state)
            if paint_cost:
                try:
                    store._consume_exchange_items(draft, colors[dye]['cost_item'], paint_cost)
                except PurchaseError as error:
                    raise PurchaseError(f'解锁该配色需要 {paint_cost} 份桐油彩漆。') from error
            changed = []
            for index, part in enumerate(draft.ship_parts):
                if item is not None and part.guid == item.guid:
                    dyes = part.ship_part['dyes'] + ([dye] if paint_cost else [])
                    updated = replace(part, ship_part={'ship': ship, 'dyes': dyes})
                elif previous is not None and part.guid == previous['guid']:
                    updated = replace(part, ship_part={'ship': 0, 'dyes': part.ship_part['dyes']})
                else:
                    continue
                draft.ship_parts[index] = updated
                changed.append(updated)
            if item is None:
                del draft.ships[key]['sail']
            else:
                draft.ships[key]['sail'] = {'guid': item.guid, 'dye': dye}
            from native_mall_catalog import SHIP_SAIL_PAINT
            marker = Offer('ship_refit.sail', SHIP_SAIL_PAINT, 1, 'points', 0)
            draft.receipts[token] = {'lines': [dict(asdict(marker), quantity=1)]}
            packets = [*mall.snapshot_packets(draft), build_update(changed),
                       _reply(ship, 0, [(position, SAIL_SLOT, dye)])]
            store._commit(draft)
            mall._restore()
            return packets
        except ValueError as error:
            message = str(error)
        except OSError as error:
            mall.emit('ship_refit_save_failed', actor=store.actor, reason=str(error))
            message = '改造暂时无法保存，桐油彩漆和配件已保留。'
        return [build_system_chat(message, server_time=int(store.wall_clock())),
                _reply(ship, REFIT_UNAVAILABLE)]
