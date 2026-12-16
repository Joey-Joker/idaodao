"""地盘掠夺战的原箱子交互和资源拾取。"""
import copy
from dataclasses import replace
import struct

import entity_protocol as entity
import family_manor
import family_manor_battle as battle
import family_manor_guards as guards
import family_manor_raid as raid
import family_manor_raid_guards as commanders
import family_manor_treasure as treasure
from actor_activity_state import DAY
from intro_protocol import build_generic_event
from native_purchase_store import Offer, PurchaseError, commit_family_saves, purchase_save_guard, transaction_lock
from native_system_chat import build_system_chat
from skill_protocol import request_body, response


TEMPLATE = 30202037  # 原 NpcDropTableClient 3003 及 EntityTable
RANGE = 200
VIEW = 20_000
OPEN, CLOSE_REQ, PICK_REQ, PICK_RSP, CLOSE_RSP = range(0x3b61, 0x3b66)
PICK_ALL_REQ, PICK_ALL_RSP = 0x3b81, 0x3b82
PICK_REQUESTS = (CLOSE_REQ, PICK_REQ, PICK_ALL_REQ)
OFFSETS = ((0, 0), (80, 0), (0, 80), (-80, 0), (0, -80))
TREASURE_WAVE = len(OFFSETS)


def _close(find):
    return response(CLOSE_RSP, struct.pack('>i', find))


def _open(find, chest, items):
    header = struct.pack('>iiQi', find, TEMPLATE, chest.actor, len(items))
    rows = b''.join(struct.pack('>iiiiB', slot, 1, template, count, 1)
                    for slot, (template, count) in items.items())
    return response(OPEN, header + rows)


def _parcel_id(side, wave):
    return (side.day // DAY << 8) | (side.site << 3) | wave


def _available(side, progress, match):
    points = commanders.scene(side.site)['points']
    if side.side == 1:
        killed = commanders.killed(guards.totals(side.instance, side.pair, progress))
        for wave, ((dx, dy), point) in enumerate(zip(OFFSETS, points, strict=True)):
            if wave >= killed:
                break
            taken = match.get('loot', {}).get(str(wave), 0)
            items = {slot: (template, count) for slot, (template, count) in
                     enumerate(zip(raid.LOOT_ITEMS, raid.loot_amounts(match['reserve'], wave), strict=True))
                     if count and not taken & (1 << slot)}
            if items:
                find, chest = _chest(side, wave, point, dx, dy)
                yield find, (wave, chest, items)
    gem = match.get('gem')
    if gem is not None and not gem[2]:
        find, chest = _chest(side, TREASURE_WAVE, points[-1], 0, 160)
        yield find, (TREASURE_WAVE, chest, {0: (treasure.ITEM_BASE+gem[0], 1)})


def _chest(side, wave, point, dx, dy):
    find = _parcel_id(side, wave)
    return find, entity.InteractEntity(TEMPLATE, (3 << 48) | find, find, point['x']+dx, point['y']+dy,
                                       round(point['z']), pos_type=0, layer=point['layer'], name='箱子')


class RaidLoot:
    def __init__(self, instances):
        self.instances = instances
        self.mall = instances.mall
        self.visible = {}
        self.opened = None
        self.gem_ground = False

    def _sample(self):
        npcs = self.instances.npcs
        if npcs.terrain is None:
            return None
        return npcs.terrain.player_sample(npcs.scene, self.mall.actor, npcs.map_id)

    @staticmethod
    def _near(sample, chest, radius):
        return (sample is not None and sample['position'][3] == chest.layer and
                sum((a-b)**2 for a, b in zip(sample['physical_position'], (chest.x, chest.y, chest.z), strict=True))
                <= radius**2)

    def _hide(self, find):
        packets = []
        if find == self.opened:
            self.opened = None
            packets.append(_close(find))
        packets.append(entity.build_leave(self.visible.pop(find)))
        return packets

    def clear(self):
        self.gem_ground = False
        return [packet for find in tuple(self.visible) for packet in self._hide(find)]

    def poll(self, side, progress, match):
        sample = self._sample()
        nearby = {find: chest for find, (_, chest, _) in _available(side, progress, match)
                  if self._near(sample, chest, VIEW)}
        packets = [packet for find in self.visible.keys() - nearby.keys() for packet in self._hide(find)]
        gem = match.get('gem')
        ground = gem is not None and not gem[2]
        if ground and not self.gem_ground:
            packets.append(build_generic_event(1, raid.EVENT, treasure.DROP_NOTICE))
        self.gem_ground = ground
        for find, chest in nearby.items():
            if find not in self.visible:
                packets.append(entity.build_parcel_enter(chest, find))
                self.visible[find] = chest.actor
        return packets

    def handle(self, mid, inner):
        if mid not in (entity.ACTIVATE_REQ, *PICK_REQUESTS):
            return None
        service = self.instances
        context = service.context
        if (context is None or 'manor_match' not in context or context['phase'] != 'active'
                or service.designer_logic != raid.EVENT or service.designer_instance != context['id']
                or self.mall.store.state.travel['pending'] is not None
                or service.npcs.map_id != context['map_id']):
            return None
        side = battle.CombatSide.from_context(context)
        if mid == entity.ACTIVATE_REQ:
            rids = entity.decode_activate(inner, self.mall.actor)
            find = next((find for find, rid in self.visible.items() if rid in rids), None)
            if find is None:
                return None
        else:
            body = request_body(mid, inner)
            size = {CLOSE_REQ: 4, PICK_REQ: 8, PICK_ALL_REQ: 28}[mid]
            if len(body) != size or struct.unpack_from('>Q', inner, 16)[0] != self.mall.actor:
                return []
            find = struct.unpack_from('>i', body)[0]
            if self.opened != find:
                return []
            if mid == CLOSE_REQ:
                self.opened = None
                return [_close(find)]
        store = self.mall.store
        social = service.social
        now = int(store.wall_clock())
        try:
            with social.lock, transaction_lock(store), purchase_save_guard:
                admitted = social.manor_entrant(side.site, raid.KIND, now, closing=True)
                if admitted is None or admitted[0] != side:
                    return self.clear()
                available = dict(_available(*admitted))
                if find not in available:
                    return self._hide(find)
                wave, chest, items = available[find]
                if store.state.powers[0][0] <= 0 or not self._near(self._sample(), chest, RANGE):
                    return [build_system_chat('请靠近掠夺战利品后拾取。', server_time=now)]
                if mid == entity.ACTIVATE_REQ:
                    previous = [_close(self.opened)] if self.opened is not None and self.opened != find else []
                    self.opened = find
                    return [*previous, entity.build_activate_notify(chest.actor, self.mall.actor, 0),
                            _open(find, chest, items)]

                if mid == PICK_REQ:
                    slot = struct.unpack_from('>i', body, 4)[0]
                    if slot not in items:
                        return [_open(find, chest, items)]
                    selected = {slot: items[slot]}
                else:
                    selected = items
                proposed = copy.deepcopy(store.state)
                world = family_manor.world(social.root, {}, now)
                for template, count in selected.values():
                    offer = Offer(f'family.manor.raid.{template}', template, count, 'points', 0, 1)
                    store._offer(offer)
                    store._deliver(proposed, offer, 1)
                if wave == TREASURE_WAVE:
                    gem = treasure.at_raid(world, side.instance)
                    existing = store.inventory_guids(store.state)
                    index, item = next((i, item) for i, item in enumerate(proposed.items) if item.guid not in existing)
                    expires = world['treasure']['checked'] + gem[1]*DAY + treasure.DAILY_CHECK
                    proposed.items[index] = replace(item, expire_time=expires)
                    gem[2:] = [self.mall.actor, item.guid]
                else:
                    ledger = world['raids'][str(side.instance)].setdefault('loot', {})
                    wave_key = str(wave)
                    ledger[wave_key] = ledger.get(wave_key, 0) | sum(1 << slot for slot in selected)
                saved = store.persisted_sha256
                try:
                    commit_family_saves(social.root, [(store, proposed)], manor_state=world)
                except OSError as error:
                    if store.persisted_sha256 == saved:
                        raise
                    # 日志落盘后状态已提交，角色与领地文件由原恢复流程补齐。
                    service.emit('family_manor_raid_loot_journal_pending', actor=self.mall.actor, reason=str(error))
                self.mall._restore()
                if mid == PICK_REQ:
                    picked = response(PICK_RSP, struct.pack('>iiBiiB', find, slot, 1, *selected[slot], 1))
                else:
                    picked = response(PICK_ALL_RSP, struct.pack('>ii', 0, find) + body[4:])
                cleanup = self._hide(find) if selected == items else []
                return [picked, *cleanup, *self.mall.snapshot_packets()]
        except (PurchaseError, OSError) as error:
            service.emit('family_manor_raid_loot_failed', actor=self.mall.actor, reason=str(error))
            notice = '背包空间不足，战利品保留在原处。' if str(error) == 'Bag is full' else '拾取保存失败，请刷新后重试。'
            return [build_system_chat(notice, server_time=now)]
