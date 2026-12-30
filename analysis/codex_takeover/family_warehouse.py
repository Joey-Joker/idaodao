"""Guild storage. Bag and shared slot changes commit together."""
from collections import Counter, OrderedDict
import copy
from dataclasses import replace
import secrets
import struct

import family_commission
from build_create_role_probe import cs
from equipment_protocol import decode_sort, equipment_quantity
from native_inventory_transfer import MoveRejected, _count, compatible_stacks, move_stack
from native_items import EquipmentItem, NormalItem, build_result, build_update, decode_drop, decode_transfer, item_wire
from original_bag_layout import allocation_slots, total_slots, valid_item_position
from skill_protocol import request_body, response


GET_REQ, GET_RSP = 0x4e85, 0x4e86
INCENTIVE_NOTICE = 0x4e87
AUTH_REQ, AUTH_RSP = 0x25ab, 0x25ac
SET_RATE_REQ, SET_RATE_RSP = 0x25bb, 0x25bc
GET_RATES_REQ, GET_RATES_RSP = 0x25e6, 0x25e7
PAGES = range(0x15, 0x1a)
INCENTIVE = 0x1a
CONTAINERS = range(PAGES.start, INCENTIVE + 1)
PAGE_SIZE = 64
INCENTIVE_SLOTS = 24
TOTAL_SLOTS = PAGE_SIZE * len(PAGES) + INCENTIVE_SLOTS
MAX_THRESHOLD = 2**31 - 1
ACTIVITY_COUNT = 11
MAX_RATE = 10
ACTIVITY_KEYS = {str(index) for index in range(ACTIVITY_COUNT)}
# 原Lua常量表 641C0A8 的 E_FAT_FAMILY_BUILDING_QUEST，值在641C0B0。
COMMISSION_ACTIVITY = 0


def initial():
    return dict(auth={}, families={}, reward_rates={})


def validate(state, owned_family):
    from social_state import _id_key, _integer

    if type(state) is not dict or set(state) != initial().keys():
        raise ValueError('无效帮派仓库存档')
    auth, families = state['auth'], state['families']
    if (type(auth) is not dict or any(p not in '01234' or len(p) != 1 for p in auth)
            or (auth and owned_family is None) or type(families) is not dict):
        raise ValueError('无效帮派仓库授权或明细')
    for rule in auth.values():
        if type(rule) is not list or len(rule) != 2:
            raise ValueError('无效帮派仓库授权')
        _integer(rule[0], 0, 2, 'warehouse.auth.type')
        _integer(rule[1], 0, MAX_THRESHOLD if rule[0] == 2 else 0, 'warehouse.auth.threshold')
    rates = state['reward_rates']
    if type(rates) is not dict or (rates and owned_family is None):
        raise ValueError('无效激励仓库奖励配置')
    for activity, rate in rates.items():
        if activity not in ACTIVITY_KEYS:
            raise ValueError('无效激励仓库活动编号')
        _integer(rate, 1, MAX_RATE, 'warehouse.activity.rate')
    for guild, slots in families.items():
        _id_key(guild, 'warehouse.family')
        if type(slots) is not dict or len(slots) > TOTAL_SLOTS:
            raise ValueError('无效帮派仓库格位')
        for key, entry in slots.items():
            if (not key.isascii() or not key.isdigit() or len(key) > 3 or str(int(key)) != key
                    or int(key) >= TOTAL_SLOTS or type(entry) is not list or len(entry) != 2):
                raise ValueError('无效帮派仓库格位记录')
            _integer(entry[0], 1, 2**63 - 1, 'warehouse.revision')
            if entry[1] is not None:
                item = stored_item(entry[1])
                index = int(key)
                _integer(item.guid, 1, 2**64 - 1, 'warehouse.item.guid')
                _integer(item.template_id, 1, 2**32 - 1, 'warehouse.item.template')
                _integer(item.flags, 0, 255, 'warehouse.item.flags')
                if (item.container, item.position) != (CONTAINERS[index // PAGE_SIZE], index % PAGE_SIZE) or item.flags & 1:
                    raise ValueError('无效帮派仓库物品位置或绑定状态')
                try:
                    item_wire(item)
                except (struct.error, TypeError) as error:
                    raise ValueError('无效帮派仓库物品字段') from error


def stored_item(row):
    try:
        kind = {'normal': NormalItem, 'equipment': EquipmentItem}[row['kind']]
        return kind(**{key: value for key, value in row.items() if key != 'kind'})
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError('无效帮派仓库物品') from error


def slot_changes(actors, guild):
    # A withdrawal leaves a newer empty row so a former member's deposit stays withdrawn.
    latest = {}
    for progress in actors.values():
        for slot, entry in progress['warehouse']['families'].get(guild, {}).items():
            if slot not in latest or latest[slot][0] < entry[0]:
                latest[slot] = entry
    return latest


def rules_for(actors, family):
    # The building level depends on total work. The daily counter does not affect capacity.
    level = family_commission.status(actors, family, 0)['5'][0]
    stored = actors[family['leader']]['warehouse']['auth']
    pages = (level * 8 + PAGE_SIZE - 1) // PAGE_SIZE
    return level * 8, tuple(stored.get(str(page), (0, 0)) for page in range(pages))


def page_packet(container, items, *, error=0):
    size = INCENTIVE_SLOTS if container == INCENTIVE else PAGE_SIZE
    records = b'' if error else b''.join(struct.pack('>H', slot) + item_wire(items.get((container, slot)))
                                         for slot in range(size))
    return response(GET_RSP, struct.pack('>iBi', error, container, 0 if error else size) + records)


def rate_packet(rates):
    body = struct.pack('>iB11i', 0, 0, *(rates.get(str(index), 0) for index in range(ACTIVITY_COUNT)))
    return response(GET_RATES_RSP, body)


def incentive_notice(name, operation, template, count):
    return response(INCENTIVE_NOTICE, cs(name.encode('utf-8')) + struct.pack('>BBII', INCENTIVE, operation, template, count))


def stage_slots(proposed, guild, latest, items, affected):
    from native_purchase_store import row

    revision = 1 + max((entry[0] for entry in latest.values()), default=0)
    slots = proposed.social['warehouse']['families'].setdefault(guild, {})
    for container, slot in affected:
        item = items.get((container, slot))
        slots[str((container - PAGES.start) * PAGE_SIZE + slot)] = [revision, row(item) if item is not None else None]


def reward_guid(used):
    while (guid := ((0x76 << 56) | secrets.randbits(56))) in used:
        pass
    return guid


def place_reward(proposed, item, policies):
    positions = allocation_slots(item, proposed.bag_slots)
    occupied = {existing.position: index for index, existing in enumerate(proposed.items)}
    policy = policies[item.template_id]
    for position in positions:
        if position in occupied:
            index = occupied[position]
            existing = proposed.items[index]
            if compatible_stacks(item, existing) and existing.count + _count(item) <= policy.stack_limit:
                proposed.items[index] = replace(existing, count=existing.count + _count(item))
                return True
    position = next((position for position in positions if position not in occupied), None)
    if position is None:
        return False
    used = {row.guid for row in (*proposed.items, *proposed.equipped, *proposed.installed_bags, *proposed.xinfa_fragments)}
    guid = reward_guid(used) if item.guid in used else item.guid
    proposed.items.append(replace(item, container=2, position=position, guid=guid))
    return True


def draw_activity_rewards(proposed, actors, family, activity, repeats, name, now, policies):
    from family_drunk_mail_protocol import new_mail
    from native_purchase_store import row

    rate = actors[family['leader']]['warehouse']['reward_rates'].get(str(activity), 0)
    if not rate or not family['warehouse_capacity']:
        return ()
    guild = f"{family['id']:016x}"
    latest = slot_changes(actors, guild)
    base = len(PAGES) * PAGE_SIZE
    stored = {(INCENTIVE, int(key) - base): stored_item(entry[1])
              for key, entry in latest.items() if int(key) >= base and entry[1] is not None}
    active = {key: item for key, item in stored.items() if not item.expire_time or item.expire_time > now}
    mailbox = proposed.social['gift_depot']['warehouse_mail']
    mail_ids = {int(key, 16) for key in mailbox}
    awards, affected = Counter(), set()
    mailed = False
    used = {item.guid for item in active.values()}
    for _ in range(repeats):
        if not active or secrets.randbelow(MAX_RATE) >= rate:
            continue
        weights = [_count(active[INCENTIVE, slot]) if (INCENTIVE, slot) in active else 1
                   for slot in range(INCENTIVE_SLOTS)]
        ticket = secrets.randbelow(sum(weights))
        for slot, weight in enumerate(weights):
            if ticket < weight:
                break
            ticket -= weight
        key = INCENTIVE, slot
        item = active.get(key)
        if item is None:
            continue
        if _count(item) == 1:
            del active[key]
            del stored[key]
        else:
            stored[key] = active[key] = replace(item, count=item.count - 1)
            guid = reward_guid(used)
            used.add(guid)
            item = replace(item, count=1, guid=guid)
        awards[item.template_id] += 1
        affected.add(key)
        if not place_reward(proposed, item, policies):
            while (mail_id := (2 << 48) | secrets.randbits(48)) in mail_ids:
                pass
            mail_ids.add(mail_id)
            mailbox[f'{mail_id:016x}'] = [now, row(item), 0, False]
            mailed = True
    if not affected:
        return ()
    stage_slots(proposed, guild, latest, stored, sorted(affected))
    packets = [page_packet(INCENTIVE, stored), *(incentive_notice(name, 1, tid, count) for tid, count in awards.items())]
    if mailed:
        packets.append(new_mail())
    return tuple(packets)


class FamilyWarehouse:
    def __init__(self, social):
        self.social = social
        self.receipts = OrderedDict()

    def handle_request(self, mid, inner):
        from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
        from native_social import SocialError
        from native_system_chat import build_system_chat

        if mid == 0x3e80:
            if len(inner) < 30:
                return None
            action = inner[28]
            if action == 1:
                if len(inner) < 35 or (inner[29] not in CONTAINERS and inner[32] not in CONTAINERS):
                    return None
            elif action not in (2, 5) or inner[29] != INCENTIVE:
                return None
        elif mid == GET_REQ:
            if len(inner) != 29 or inner[28] not in CONTAINERS:
                return None
        elif mid in (SET_RATE_REQ, GET_RATES_REQ):
            if len(inner) <= 28 or inner[28] != 0:
                return None
        elif mid != AUTH_REQ:
            return None
        try:
            body = request_body(mid, inner)
            if struct.unpack_from('>Q', inner, 16)[0] != self.social.actor:
                raise ValueError('帮派仓库请求角色不符')
            if mid == AUTH_REQ:
                page, mode, threshold = struct.unpack('>BBQ', body)
            elif mid == SET_RATE_REQ:
                _, activity, rate = struct.unpack('>BBi', body)
            elif mid == GET_RATES_REQ:
                struct.unpack('>B', body)
            elif mid == 0x3e80:
                command = (decode_transfer(inner) if action == 1 else decode_drop(inner) if action == 2
                           else decode_sort(inner, self.social.actor))
        except (ValueError, struct.error) as error:
            self.social.emit('family_warehouse_bad_request', actor=self.social.actor, mid=mid, reason=str(error))
            return []

        store = self.social.mall.store
        reject = -120008
        try:
            with self.social.lock, transaction_lock(store), purchase_save_guard:
                store.assert_current_save()
                if mid == GET_REQ:
                    return self._page(body[0])
                if mid == AUTH_REQ:
                    return self._set_auth(page, mode, threshold)
                if mid == SET_RATE_REQ:
                    return self._set_rate(inner, activity, rate)
                if mid == GET_RATES_REQ:
                    return self._get_rates()
                if action == 1:
                    return self._transfer(inner, command)
                return self._manage_incentive(inner, command)
        except (SocialError, PurchaseError, OSError, MoveRejected) as error:
            if isinstance(error, OSError):
                notice = '帮派仓库存档读写失败。'
            elif isinstance(error, MoveRejected):
                notice = '所选物品或数量无法移动至该格位。'
            else:
                notice = str(error)
            self.social.emit('family_warehouse_rejected', actor=self.social.actor, mid=mid, reason=str(error))
            if mid == GET_REQ:
                packet = page_packet(body[0], {}, error=reject)
            elif mid == AUTH_REQ:
                packet = response(AUTH_RSP, struct.pack('>i', reject))
            elif mid == SET_RATE_REQ:
                packet = response(SET_RATE_RSP, struct.pack('>iBBi', reject, 0, activity, rate))
            elif mid == GET_RATES_REQ:
                packet = response(GET_RATES_RSP, struct.pack('>iB', reject, 0) + bytes(4 * ACTIVITY_COUNT))
            else:
                packet = build_result(action, reject, 0, command['callback'])
            return [packet, build_system_chat(notice, server_time=int(store.wall_clock()))]

    def _context(self):
        from native_social import SocialError, _world

        store = self.social.mall.store
        actors, families = _world(self.social.root, current_role=self.social.role, current_social=store.state.social)
        for family in families.values():
            member = next((m for m in family['members'] if m['id'] == self.social.actor), None)
            if member is not None:
                return actors, family, member
        raise SocialError('加入帮派并建成仓库后方可使用。')

    def _page(self, container):
        from native_social import SocialError

        actors, family, _ = self._context()
        page = container - PAGES.start
        if container == INCENTIVE:
            self._incentive_access(family)
        elif page >= len(family['warehouse_auth']):
            raise SocialError('该仓库页尚未解锁。')
        slots = slot_changes(actors, f"{family['id']:016x}")
        items = {(container, index % PAGE_SIZE): stored_item(entry[1])
                 for key, entry in slots.items() if (index := int(key)) // PAGE_SIZE == page and entry[1] is not None}
        packets = [page_packet(container, items)]
        if container == INCENTIVE:
            packets.append(rate_packet(actors[family['leader']]['warehouse']['reward_rates']))
        return packets

    def _set_auth(self, page, mode, threshold):
        from native_social import SocialError

        _, family, _ = self._context()
        if self.social.actor != family['leader']:
            raise SocialError('仅帮主可修改仓库权限。')
        if (page >= len(family['warehouse_auth']) or mode not in (0, 1, 2)
                or (mode == 2 and threshold > MAX_THRESHOLD)):
            raise SocialError('无效的仓库页或授权条件。')
        store = self.social.mall.store
        proposed = copy.deepcopy(store.state)
        proposed.social['warehouse']['auth'][str(page)] = [mode, threshold if mode == 2 else 0]
        if proposed.social != store.state.social:
            store._commit(proposed)
        return [response(AUTH_RSP, bytes(4))]

    def _incentive_access(self, family):
        from native_social import SocialError

        if not family['warehouse_capacity']:
            raise SocialError('建成仓库后才能使用激励仓库。')

    def _incentive_manage_access(self, family, member):
        from family_protocol import TREASURY_DUTIES
        from native_social import SocialError

        self._incentive_access(family)
        if member['duty'] not in TREASURY_DUTIES:
            raise SocialError('当前帮派职位没有激励仓库管理权限。')

    def _set_rate(self, request, activity, rate):
        from native_purchase_store import PurchaseStore, commit_family_saves
        from native_social import SocialError, _path

        _, family, member = self._context()
        self._incentive_manage_access(family, member)
        if activity >= ACTIVITY_COUNT or not 0 <= rate <= MAX_RATE:
            raise SocialError('活动编号或奖励概率无效。')
        receipt = (f"{family['id']:016x}", request)
        if receipt not in self.receipts:
            store = self.social.mall.store
            leader = family['leader']
            holder = store if leader == self.social.actor else PurchaseStore(
                _path(self.social.root, leader), leader, store.policies,
                wall_clock=store.wall_clock, mono_clock=store.mono_clock)
            proposed = copy.deepcopy(holder.state)
            rates = proposed.social['warehouse']['reward_rates']
            if rate:
                rates[str(activity)] = rate
            else:
                rates.pop(str(activity), None)
            if proposed.social != holder.state.social:
                if holder is store:
                    store._commit(proposed)
                else:
                    commit_family_saves(self.social.root, [(holder, proposed)])
            self._record(receipt, rate)
        return [response(SET_RATE_RSP, struct.pack('>iBBi', 0, 0, activity, rate))]

    def _get_rates(self):
        actors, family, _ = self._context()
        self._incentive_access(family)
        return [rate_packet(actors[family['leader']]['warehouse']['reward_rates'])]

    def _save_changes(self, proposed, guild, latest, items, affected):
        stage_slots(proposed, guild, latest, items, affected)
        self.social.mall.store._commit(proposed)

    def _record(self, receipt, tid):
        self.receipts[receipt] = tid
        if len(self.receipts) > 256:
            self.receipts.popitem(last=False)

    def _manage_incentive(self, request, command):
        from native_social import SocialError

        actors, family, member = self._context()
        self._incentive_manage_access(family, member)
        store = self.social.mall.store
        guild = f"{family['id']:016x}"
        receipt = (guild, request)
        latest = slot_changes(actors, guild)
        base = len(PAGES) * PAGE_SIZE
        before = {(INCENTIVE, int(key) - base): stored_item(entry[1])
                  for key, entry in latest.items() if int(key) >= base and entry[1] is not None}
        items = dict(before)
        action = command['action']
        tid = self.receipts.get(receipt)
        notices = []
        if tid is None:
            tid = 0
            if action == 2:
                key = (INCENTIVE, command['position'])
                item = items.get(key)
                count = command['count']
                if isinstance(item, EquipmentItem) and count == 0:
                    count = equipment_quantity(count)
                if item is None or not 1 <= count <= _count(item):
                    raise SocialError('该激励仓库格位内没有足够的物品。')
                tid = item.template_id
                if count == _count(item):
                    del items[key]
                else:
                    items[key] = replace(item, count=item.count - count)
                notices.append(incentive_notice(member['name'], 2, tid, count))
            else:
                self._sort_incentive(items, command)
            changed = sorted(key for key in before.keys() | items.keys() if before.get(key) != items.get(key))
            if changed:
                self._save_changes(copy.deepcopy(store.state), guild, latest, items, changed)
            self._record(receipt, tid)
        return [page_packet(INCENTIVE, items), build_result(action, 0, tid, command['callback']), *notices]

    def _sort_incentive(self, items, command):
        from native_social import SocialError

        limits = self.social.mall.items.transfers.stack_limits
        for operation, plans in (('merge', command['merges']), ('swap', command['swaps'])):
            for plan in plans:
                a, b = plan['source_slot'], plan['destination_slot']
                if a >= INCENTIVE_SLOTS or b >= INCENTIVE_SLOTS or a == b:
                    raise SocialError('激励仓库整理格位无效。')
                source, destination = (INCENTIVE, a), (INCENTIVE, b)
                first, second = items.get(source), items.get(destination)
                if operation == 'merge':
                    count = plan['count']
                    if first is None or second is None or not 1 <= count <= _count(first):
                        raise SocialError('激励仓库整理数量无效。')
                    changed, result = move_stack(items, source, destination, count, limits, None)
                    if result != 'merge':
                        raise SocialError('所选物品无法合并。')
                    items.clear()
                    items.update(changed)
                else:
                    for item, key in ((first, destination), (second, source)):
                        if item is None:
                            items.pop(key, None)
                        else:
                            items[key] = replace(item, position=key[1])

    def _transfer(self, request, move):
        from native_social import SocialError

        actors, family, member = self._context()
        capacity, auth = family['warehouse_capacity'], family['warehouse_auth']
        mall = self.social.mall
        store = mall.store
        guild = f"{family['id']:016x}"
        source = move['source'], move['source_slot']
        destination = move['destination'], move['destination_slot']
        affected = tuple(dict.fromkeys((source, destination)))
        if INCENTIVE in (source[0], destination[0]):
            self._incentive_access(family)
            if source[0] != 2 or destination[0] != INCENTIVE:
                raise SocialError('激励仓库的物品通过帮派奖励发放。')
            if destination[1] >= INCENTIVE_SLOTS:
                raise SocialError('激励仓库格位无效。')
        for container, slot in affected:
            if (container == 2 and slot < total_slots(store.state.bag_slots)) or container == INCENTIVE:
                continue
            page = container - PAGES.start
            if container not in PAGES or slot >= PAGE_SIZE or page * PAGE_SIZE + slot >= capacity:
                raise SocialError('该仓库格位尚未解锁或无法存取。')
            mode, threshold = auth[page]
            if (mode == 1 and member['duty'] not in (1, 2, 3)) or (mode == 2 and member['contribution'] < threshold):
                raise SocialError('你没有该仓库页的存取权限。')

        latest = slot_changes(actors, guild)
        items = {(item.container, item.position): item for item in store.state.items}
        for entry in latest.values():
            if entry[1] is not None:
                item = stored_item(entry[1])
                items[item.container, item.position] = item

        receipt = (guild, request)
        tid = self.receipts.get(receipt)
        notices = []
        if tid is None:
            item = items.get(source)
            count = move['count']
            if isinstance(item, EquipmentItem) and count == 0:
                count = equipment_quantity(count)
            if item is None or not 1 <= count <= _count(item):
                raise SocialError('源格位没有足够的物品。')
            tid = item.template_id
            if source == destination:
                return [build_result(1, 0, tid, move['callback'])]
            proposed = copy.deepcopy(store.state)
            other_guids = {i.guid for i in (*proposed.equipped, *proposed.installed_bags, *proposed.xinfa_fragments)}

            def allocate_guid(current):
                used = {item.guid for item in current.values()} | other_guids
                return reward_guid(used)

            items, operation = move_stack(items, source, destination, count,
                                          mall.items.transfers.stack_limits, allocate_guid)
            if destination[0] == INCENTIVE and operation == 'swap':
                raise SocialError('激励仓库已有物品，请选空格或同类可堆叠物品。')
            for key in affected:
                item = items.get(key)
                if item is None:
                    continue
                if key[0] == 2:
                    if not valid_item_position(item, key[1], proposed.bag_slots):
                        raise SocialError('所选背包格位无法容纳该物品。')
                    same_container_guids = other_guids | {i.guid for k, i in items.items() if k != key and k[0] == 2}
                else:
                    if item.flags & 1:
                        raise SocialError('绑定物品无法存入帮派仓库。')
                    same_container_guids = {i.guid for k, i in items.items() if k != key and k[0] in CONTAINERS}
                if item.guid in same_container_guids:
                    items[key] = replace(item, guid=allocate_guid(items))

            proposed.items = [item for key, item in items.items() if key[0] == 2]
            self._save_changes(proposed, guild, latest, items, (key for key in affected if key[0] in CONTAINERS))
            mall._restore()
            self._record(receipt, tid)
            self.social.emit('family_warehouse_transfer', actor=member['id'], family=family['id'], operation=operation)
            if destination[0] == INCENTIVE:
                notices.append(incentive_notice(member['name'], 0, tid, count))

        bag_slots = [key for key in affected if key[0] == 2]
        pages = sorted({key[0] for key in affected if key[0] in CONTAINERS})
        packets = ([build_update([items[k] for k in bag_slots if k in items], clear=[k for k in bag_slots if k not in items])]
                   if bag_slots else [])
        return [*packets, *(page_packet(page, items) for page in pages), build_result(1, 0, tid, move['callback']), *notices]
