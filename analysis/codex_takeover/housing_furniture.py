"""商城图影的原家园解锁、仓库同步与制作事务。"""
from copy import deepcopy
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from native_item_lifetime import activate
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from skill_protocol import request_body, response
from housing_placement_protocol import (
    RID, SUMERU_EDIT, SUMERU_ENTER, SUMERU_EXIT, SUMERU_SCHEME_QUERY, SUMERU_WAREHOUSE,
    VILLA_ACTOR_LAND_QUERY, VILLA_EDIT, VILLA_ENTER, VILLA_ENTER_BODY, decode_edit, decode_exit,
    decode_room_owner, edit_reply, empty_room_scheme_reply, enter_reply, exit_reply,
    owner_sync, villa_land_error,
)
from vitality_protocol import build_change, build_lack_notice, build_sync
from vitality_state import VitalityInsufficient, VitalityStateError, consume


BLUEPRINTS = {
    **{item: 3021 + item - 182589 for item in range(182589, 182593)},
    182612: 3427,
    182613: 3428,
    **{item: 3429 + item - 182631 for item in range(182631, 182637)},
}
BLUEPRINT_BY_FURNITURE = {tid: item for item, tid in BLUEPRINTS.items()}
# FurnitureCreateTable_All: iYinPiao, material IDs and counts.
RECIPES = {
    **{tid: (3000, ((550003, 4), (550013, 4))) for tid in range(3021, 3025)},
    **{tid: (600, ((550013, 7), (550002, 1))) for tid in range(3427, 3435)},
}
MAX_COUNT = 65535  # The native placement UI reads the low word of iNum_in_warehouse.
SUMERU_ROOM_MAP = 10071  # SumeruCollectCommTable, transfer 246033.
SUMERU_PLANE = 517316
SUMERU_TRANSFER = 246033
SUMERU_DIRECTION = -0.2652
VILLA_NO_LAND = -7812506  # XYERR_VILLA_ACTOR_NO_VILLA
VILLA_LAND_NOT_FOUND = -7812528  # XYERR_VILLA_LAND_NOT_FOUND
SIM_NOTICE = '蓝图小筑或须弥山室内无法解锁别业物件，请少侠前往大世界中使用。'
OWNED_REQUEST = 0x72BF
CRAFT_REQUEST = 0x7279
ITEM_USE = 0x3E80
BOOK_RECIPE_SOURCE = Path(__file__).resolve().parent / 'static/mall/villa_book_craft_original_recipes_20261119.json'
RARE_RECIPE_SOURCE = BOOK_RECIPE_SOURCE.with_name('villa_book_rare_recipes_original_20261119.json')
LEVEL_RECIPE_SOURCE = BOOK_RECIPE_SOURCE.with_name('villa_level_craft_original_recipes_20261202.json')


@cache
def book_recipes():
    source = json.loads(BOOK_RECIPE_SOURCE.read_bytes())
    if source['schema'] != 'original-estate-book-furniture-recipes-v1':
        raise ValueError('Invalid original estate furniture recipes')
    from housing_template_books import unlock_books

    result = {int(tid):(row['fee'],row['materials'],row['book']) for tid,row in source['recipes'].items()}
    extra = unlock_books()
    for book, entry in extra['items'].items():
        for tid in entry['furniture']:
            row = extra['recipes'][str(tid)]
            result[tid] = (int(row['original_attributes']['iYinPiao']), row['materials'], int(book))
    return result


@cache
def rare_recipes():
    source = json.loads(RARE_RECIPE_SOURCE.read_bytes())
    if source['schema'] != 'original-estate-book-rare-furniture-recipes-v1':
        raise ValueError('Invalid original rare estate furniture recipes')
    return {int(tid):(row['vitality'],row['materials'],row['book']) for tid,row in source['recipes'].items()}


@cache
def level_recipes():
    raw = LEVEL_RECIPE_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != '8fda61aec187dd1adfceca6f246085119d5e14757da6f28bd9ffe2952587fdb5':
        raise ValueError('别业原始等级制作配方不符')
    return {int(tid): (row['fee'], row['materials'])
            for tid, row in json.loads(raw)['recipes'].items()}


def warehouse_packet(furniture, *, full, room_placements=None, land_placements=None):
    # A zero-count row is an unlocked recipe. LuaVWhIsUnlock checks row
    # presence, while placement looks up its separate warehouse quantity.
    placed = room_placements if room_placements is not None else land_placements
    if placed is None:
        placed = {}
    rows = b''.join(struct.pack('>HBII', tid, 0, qty, placed.get(tid, 0)) for tid, qty in sorted(furniture.items()))
    return response(0x72C0 if full else 0x72C1,
                    struct.pack('>BI', int(room_placements is not None), len(furniture)) + rows)


def create_result(error, created=()):
    ids = b''.join(struct.pack('>I', tid) for tid, _ in created)
    counts = b''.join(struct.pack('>I', amt) for _, amt in created)
    return response(0x727A, struct.pack('>iI', error, len(created)) + ids + counts)


class HousingFurniture:
    def __init__(self, mall, nonce, emit, *, is_sumeru, team_provider=lambda: None):
        from housing_legacy_bath import Bath
        from housing_furniture_interaction import FurnitureInteraction

        self.mall = mall
        self.store = mall.store
        self.nonce = nonce
        self.emit = emit
        self.is_sumeru = is_sumeru
        self.team_provider = team_provider
        self.interaction = FurnitureInteraction(self)
        self.bath = Bath()
        from housing_villa_scene import VillaScene

        self.villa = VillaScene(self)

    def snapshot(self):
        from housing_villa_placement import warehouse_snapshot

        return warehouse_snapshot(self.store.state, store=self.store)

    def _owned_room_is_loaded(self):
        context = self.store.state.travel['instance']
        return (
            context is not None
            and (context['map_id'], context['plane_id'], context['id']) ==
                (SUMERU_ROOM_MAP, SUMERU_PLANE, self.mall.actor)
            and context['phase'] == 'active'
        )

    def room_loaded(self, map_id):
        packets = self.villa.loaded(map_id)
        if map_id == SUMERU_ROOM_MAP and self._owned_room_is_loaded():
            from housing_sumeru_placement import scene_snapshot, warehouse_snapshot

            return [*packets, owner_sync(self.mall.actor, SUMERU_DIRECTION),
                    scene_snapshot(self.store.state.sumeru_furniture, self.mall.actor),
                    warehouse_snapshot(self.store.state)]
        return packets

    def room_request(self, mid, inner, travel):
        if mid == VILLA_ENTER:
            return self.villa.enter(inner, travel)
        if mid not in (SUMERU_ENTER, SUMERU_EXIT, SUMERU_SCHEME_QUERY):
            return None
        actor = self.mall.actor
        try:
            if mid == SUMERU_EXIT:
                decode_exit(actor, inner)
            else:
                owner = decode_room_owner(mid, actor, inner)
        except ValueError:
            return []
        if mid == SUMERU_SCHEME_QUERY:
            return [empty_room_scheme_reply(travel.role)] if owner == actor else []
        token = sha256(self.nonce.encode() + inner).hexdigest()
        with transaction_lock(self.store):
            self.store.assert_current_save()
            progress = self.store.state.travel
            pending = progress['pending']
            if progress['history'].get(token) == 'complete' or (pending and pending['token'] == token):
                return []
            if mid == SUMERU_ENTER:
                if owner != actor or progress['instance'] or pending or self.store.state.powers[0][0] <= 0:
                    return [enter_reply(owner, error=-1)]
                from native_travel_catalog import tables, transfer_location
                target = transfer_location(tables()[1][SUMERU_TRANSFER])
                context = dict(id=actor, plane_id=SUMERU_PLANE, map_id=SUMERU_ROOM_MAP,
                    origin=travel.current_location(), location=target, created=int(self.store.wall_clock()),
                    phase='loading', session=self.nonce, hp={}, dead=[], casts=[])
                return travel.change_instance(target, context, token, (enter_reply(owner),))
            if pending or not self._owned_room_is_loaded():
                return [exit_reply(error=-1)]
            return travel.change_instance(progress['instance']['origin'], None, token, (exit_reply(),))

    def handle_request(self, mid, inner):
        import housing_villa_directory
        import housing_villa_transfer
        import housing_villa_union
        import housing_villa_attention
        import housing_villa_bid_cancel
        import housing_villa_protocol
        import housing_villa_scale
        import housing_villa_status
        import housing_villa_dig_protocol
        import housing_villa_grass
        import housing_villa_ground

        if mid in housing_villa_directory.REQUESTS:
            return housing_villa_directory.handle(self, mid, inner)
        if mid in housing_villa_transfer.REQUESTS:
            return housing_villa_transfer.handle(self, mid, inner)
        if mid in housing_villa_union.REQUESTS:
            return housing_villa_union.handle(self, mid, inner)
        if mid in housing_villa_attention.REQUESTS:
            return housing_villa_attention.handle(self, mid, inner)
        if mid == housing_villa_bid_cancel.wire.BID_CANCEL:
            return housing_villa_bid_cancel.handle(self, inner)
        if mid == housing_villa_protocol.BUILDING_QUERY:
            return self.villa.building_query(inner)
        if mid == housing_villa_grass.REQUEST:
            return housing_villa_grass.handle(self, inner)
        if mid == housing_villa_ground.REQUEST:
            return housing_villa_ground.handle(self, inner)
        if mid == housing_villa_dig_protocol.REQUEST:
            from housing_villa_dig import handle

            return handle(self, inner)
        if mid in VILLA_EDIT or mid in (housing_villa_scale.REQUEST, housing_villa_status.REQUEST):
            from housing_villa_placement import edit_land

            return edit_land(self, mid, inner)
        if mid in (VILLA_ACTOR_LAND_QUERY, VILLA_ENTER):
            actor = self.mall.actor
            if int.from_bytes(inner[16:24], 'big') != actor:
                return []
            try:
                body = request_body(mid, inner)
            except ValueError:
                return []
            if mid == VILLA_ACTOR_LAND_QUERY and body == RID.pack(actor):
                from housing_villa_auction import owned_info
                from housing_villa_progression import ensure_unlocks

                ensure_unlocks(self.store)
                return [owned_info(self.store)]
            if mid == VILLA_ENTER and len(body) == VILLA_ENTER_BODY.size:
                return [villa_land_error(mid, actor, VILLA_LAND_NOT_FOUND)]
            return []
        if mid in SUMERU_EDIT:
            from housing_sumeru_placement import edit_room

            return edit_room(self, mid, inner)
        if mid == SUMERU_WAREHOUSE:
            if int.from_bytes(inner[16:24], 'big') != self.mall.actor:
                return []
            try:
                valid = request_body(mid, inner) == bytes(1)
            except ValueError:
                return []
            if valid and self._owned_room_is_loaded():
                from housing_sumeru_placement import warehouse_snapshot

                return [warehouse_snapshot(self.store.state)]
            return []
        if mid not in (ITEM_USE, CRAFT_REQUEST, OWNED_REQUEST):
            return None
        if mid == ITEM_USE and (len(inner) < 29 or inner[28] not in (3, 7, 8)):
            return None
        if int.from_bytes(inner[16:24], 'big') != self.mall.actor:
            return []
        if mid == OWNED_REQUEST:
            body = request_body(mid, inner)
            if body not in (bytes(1), bytes(11)):
                return None
            from housing_villa_progression import ensure_unlocks

            ensure_unlocks(self.store)
            return [self.snapshot()]
        tag = 'unlock' if mid == ITEM_USE else 'craft'
        token = 'furniture.' + tag + '.' + sha256(self.nonce.encode() + inner).hexdigest()
        with transaction_lock(self.store):
            if mid == ITEM_USE:
                return self._unlock(decode_use(inner), token)
            return self._craft(request_body(mid, inner), token)

    def _unlock(self, request, token):
        before = self.store.state
        old = before.receipts.get(token)
        callback = request['callback']
        if old is not None:
            line = self.store._receipt_lines(old)[0]
            tid = line['template_id']
            return [*self.mall.snapshot_packets(), self.snapshot(), build_used(tid, 1, line['flags']),
                    build_result(3, 0, tid, callback)]
        slot = request['container'], request['position']
        item = self.mall.items.bag.items.get(slot)
        if type(item) is not NormalItem or item.template_id not in BLUEPRINTS:
            return None
        blueprint = item.template_id
        tid = BLUEPRINTS[blueprint]
        action = request['action']
        try:
            if (action != 3 or slot[0] != 2 or request['batch'] not in (0, 1)
                    or request['target_type'] != 0 or any(request['target'])
                    or request['reward'] or request['slots'] or request['amounts'] or item.subtype):
                raise PurchaseError('该家具图纸一次只能使用一张。')
            if self.is_sumeru():
                raise PurchaseError(SIM_NOTICE)
            if tid in before.furniture:
                raise PurchaseError('该家具已经解锁，图纸未消耗。')
            if len(before.receipts) >= MAX_RECEIPTS:
                raise PurchaseError('家具解锁记录已满。')
            activate(item, self.store.wall_clock())
            self.store.assert_current_save()
            proposed = deepcopy(before)
            if item not in proposed.items:
                raise PurchaseError('背包已更新，请重新选择图纸。')
            proposed.items.remove(item)
            if item.count > 1:
                proposed.items.append(replace(item, count=item.count - 1))
            proposed.furniture[tid] = 0
            bound = int(bool(item.flags & 1))
            marker = Offer(f'furniture.unlock.{tid}', blueprint, 1, 'points', 0, bound)
            proposed.receipts[token] = {'lines': [dict(asdict(marker), quantity=1)]}
            self.store._commit(proposed)
        except (ValueError, OSError) as error:
            self.emit('furniture_unlock_rejected', item=blueprint, reason=str(error))
            message = '家具解锁保存失败，图纸未消耗。' if isinstance(error, OSError) else str(error)
            return [build_system_chat(message, server_time=int(self.store.wall_clock())),
                    build_result(action, -120008, blueprint, callback)]
        self.mall._restore()
        self.emit('furniture_unlocked', item=blueprint, furniture=tid)
        notice = response(0x7278, struct.pack('>iII', 0, 1, tid))
        return [*self.mall.snapshot_packets(), warehouse_packet({tid: 0}, full=False), notice,
                build_used(blueprint, 1, bound), build_result(3, 0, blueprint, callback)]

    def _craft(self, body, token):
        if len(body) < 5:
            raise ValueError('short furniture create request')
        count = struct.unpack_from('>I', body)[0]
        if not 1 <= count <= 4000 or len(body) != 5 + count * 8 or body[-1] not in (0, 1):
            raise ValueError('invalid furniture create count, length or material flag')
        ids = struct.unpack_from(f'>{count}I', body, 4)
        amounts = struct.unpack_from(f'>{count}I', body, 4 + count * 4)
        lines = list(zip(ids, amounts))
        catalog = book_recipes()
        rare = rare_recipes()
        levels = level_recipes()
        has_level = any(tid in levels for tid in ids)
        has_rare = any(tid in rare for tid in ids)
        if not has_rare and not has_level and not any(tid in RECIPES or tid in catalog for tid in ids):
            return None
        before = self.store.state
        if token in before.receipts:
            vitality = [build_sync(**before.identity['vitality'])] if has_rare else []
            return [*self.mall.snapshot_packets(), self.mall.money(), *vitality, self.snapshot(), create_result(0, lines)]
        try:
            if len(set(ids)) != len(ids):
                raise PurchaseError('家具制作列表无效。')
            if len(before.receipts) >= MAX_RECEIPTS:
                raise PurchaseError('家具制作记录已满。')
            self.store.assert_current_save()
            proposed = deepcopy(before)
            unbound_only = bool(body[-1])
            fee = 0
            vitality_cost = 0
            materials = {}
            for tid, amount in lines:
                if tid not in proposed.furniture:
                    raise PurchaseError('请先解锁对应家具图纸。')
                if not 1 <= amount <= MAX_COUNT - proposed.furniture[tid]:
                    raise PurchaseError('家具制作数量超出仓库限制。')
                if tid in RECIPES:
                    cost, supplies = RECIPES[tid]
                    book, bound = BLUEPRINT_BY_FURNITURE[tid], 0
                elif tid in catalog:
                    cost, supplies, book = catalog[tid]
                    bound = 1
                elif tid in rare:
                    energy, supplies, book = rare[tid]
                    vitality_cost += energy * amount
                    cost, bound = 0, 1
                elif tid in levels:
                    cost, supplies = levels[tid]
                else:
                    raise PurchaseError('家具暂无可用的制作配方。')
                proposed.furniture[tid] += amount
                fee += amount * cost
                for material, units in supplies:
                    materials[material] = materials.get(material, 0) + units * amount
                if tid == ids[0] and not has_level:
                    marker = Offer(f'furniture.craft.{tid}',book,1,'points',0,bound)
                    # The receipt token hashes the entire request. One valid
                    # item marker is enough to recognize any exact replay.
                    proposed.receipts[token] = {'lines':[dict(asdict(marker),quantity=amount)]}
            if has_level:
                proposed.receipts[token] = {'lines': [], 'furniture_craft': [list(row) for row in lines],
                                            'unbound_only': unbound_only}
            for currency in ('silver',) if unbound_only else ('bound_silver', 'silver'):
                debit = min(proposed.wallets.get(currency, 0), fee)
                if debit:
                    proposed.wallets[currency] -= debit
                    fee -= debit
            if fee:
                raise PurchaseError('家具制作费用不足。')
            for material, units in materials.items():
                self.store._consume_exchange_items(proposed, material, units, unbound_only=unbound_only)
            if vitality_cost:
                from native_identity import vitality_schedule
                from identity_vitality_policy import player_schedule

                vitality = proposed.identity['vitality']
                if not vitality:
                    raise PurchaseError('角色活力尚未就绪，材料未扣除。')
                proposed.identity['vitality'] = consume(
                    vitality,vitality_cost,int(self.store.wall_clock()),player_schedule(proposed,vitality_schedule()))
            self.store._commit(proposed)
        except VitalityInsufficient:
            self.emit('furniture_craft_rejected', reason='vitality not enough')
            return [build_lack_notice(1),create_result(-1)]
        except (PurchaseError, VitalityStateError, OSError) as error:
            self.emit('furniture_craft_rejected', reason=str(error))
            message = '家具制作保存失败，材料与费用未扣除。' if isinstance(error, OSError) else str(error)
            return [build_system_chat(message, server_time=int(self.store.wall_clock())), create_result(-1)]
        self.mall._restore()
        modified = {tid: proposed.furniture[tid] for tid in ids}
        self.emit('furniture_crafted', rows=lines)
        from housing_villa_placement import warehouse_snapshot

        vitality = []
        if vitality_cost:
            vitality = [build_sync(**proposed.identity['vitality']),build_change(-vitality_cost)]
        return [*self.mall.snapshot_packets(), self.mall.money(), *vitality,
                warehouse_snapshot(proposed, updated=modified, store=self.store), create_result(0, lines)]
