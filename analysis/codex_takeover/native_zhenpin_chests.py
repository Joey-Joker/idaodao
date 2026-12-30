"""珍品洛阳铲(2100125) 3D 地面宝箱生成与原生 F 键拾取交互（0x821/0xbce/0x3b61..0x3b82）。

0x3b61 (stOpen_parcel_rsp) 与 0x3b64 (PICK_RSP) 行类型（已由 2026-12-28 DX12 0xb3e410 / 0x31b3fc0 核实）：
- item_type=1: 普通道具 (template_id, count, flags=1)
- item_type=3: 货币 (money_type=0 为银两 XYERR_DROP_YINLIANG, count=文, flags=0)
- 单箱最多 0x50 (80) 格。
"""
import copy
import math
import struct
import time

import entity_protocol as entity
from native_items import response
from native_purchase_store import (
    MAX_MONEY,
    Offer,
    PurchaseError,
    purchase_save_guard,
    transaction_lock,
)
from native_system_chat import build_system_chat
from skill_protocol import request_body

TEMPLATE = 30202037  # 原 NpcDropTableClient 宝箱实体模板
RANGE = 500
VIEW = 20_000
OPEN, CLOSE_REQ, PICK_REQ, PICK_RSP, CLOSE_RSP = range(0x3b61, 0x3b66)
PICK_ALL_REQ, PICK_ALL_RSP = 0x3b81, 0x3b82
PICK_BATCH_REQ = 0x3b83
BATCH_CLOSE_REQ = 0x3b85
PICK_REQUESTS = (CLOSE_REQ, PICK_REQ, PICK_ALL_REQ, PICK_BATCH_REQ, BATCH_CLOSE_REQ)
FIND_BASE = 0x5A0000
TYPE_ITEM = 1
TYPE_MONEY = 3


def _close(find_id: int) -> bytes:
    return response(CLOSE_RSP, struct.pack('>i', find_id))


def _encode_drop_info(row: dict) -> bytes:
    """编码 stInfo 联合体（已由 2026-12-28 DX12 0x4b09060 核实）：
    - item_type == 3 (stMoney_drop): >ii (iMoney_type, iCount) 8 字节，无 bBound！
    - item_type == 1/2 (stItem_drop): >iiB (iItem_tid, iCount, bBound) 9 字节。
    """
    if int(row['item_type']) == TYPE_MONEY:
        return struct.pack('>ii', int(row['template_id']), int(row['amount']))
    return struct.pack('>iiB', int(row['template_id']), int(row['amount']), int(row['flags']))


def _open(find_id: int, chest: entity.InteractEntity, slots: dict[int, dict]) -> bytes:
    header = struct.pack('>iiQi', find_id, TEMPLATE, chest.actor, len(slots))
    rows = b''.join(
        struct.pack('>ii', slot, int(row['item_type'])) + _encode_drop_info(row)
        for slot, row in sorted(slots.items())
    )
    return response(OPEN, header + rows)


def _format_summary(rows: list[dict]) -> str:
    silver = 0
    item_totals: dict[int, int] = {}
    item_names: dict[int, str] = {}
    for row in rows:
        if row['item_type'] == TYPE_MONEY:
            silver += int(row['amount'])
        else:
            tid = int(row['template_id'])
            item_totals[tid] = item_totals.get(tid, 0) + int(row['amount'])
            item_names[tid] = str(row.get('name', tid))
    parts = []
    if silver > 0:
        parts.append(f'银两 {silver // 10000}金')
    for tid, amt in item_totals.items():
        parts.append(f'{item_names[tid]}×{amt}')
    return '、'.join(parts)


class ZhenpinGroundChests:
    """管理当前场景由珍品洛阳铲挖出的 3D 地面宝箱与拾取窗口。"""

    def __init__(self, treasure):
        self.t = treasure
        self.chests: dict[int, dict] = {}
        self.opened: int | None = None
        self._seq = 0

    def _now(self) -> int:
        clock = getattr(self.t.h, 'clock', None)
        return int(clock()) if callable(clock) else int(time.time())

    def _sample(self):
        terrain = getattr(self.t, 'terrain', None)
        if terrain is None:
            return None
        try:
            return terrain.player_sample(
                self.t.c.npcs.scene,
                self.t.h.mall.actor,
                self.t.c.travel.location['map_id'],
            )
        except Exception:
            return None

    @staticmethod
    def _near(sample, chest: entity.InteractEntity, radius: int) -> bool:
        if sample is None:
            return True
        pos = sample.get('position')
        phys = sample.get('physical_position')
        if not pos or not phys or len(pos) < 4 or len(phys) < 3:
            return True
        if pos[3] != chest.layer:
            return False
        dx = phys[0] - chest.x
        dy = phys[1] - chest.y
        dz = phys[2] - chest.z
        return dx * dx + dy * dy + dz * dz <= radius * radius

    def _hide(self, find_id: int) -> list[bytes]:
        entry = self.chests.pop(find_id, None)
        if entry is None:
            return []
        packets: list[bytes] = []
        if self.opened == find_id:
            self.opened = None
            packets.append(_close(find_id))
        packets.append(entity.build_leave(entry['chest'].actor))
        return packets

    def _deliver_rows(self, rows: list[dict]) -> None:
        """在同一 PurchaseStore 事务中原子发放选中的银两格与道具格。"""
        mall = self.t.h.mall
        store = mall.store
        silver_gain = 0
        merged_items: dict[tuple[int, int], int] = {}
        for row in rows:
            if row['item_type'] == TYPE_MONEY:
                silver_gain += int(row['amount'])
            else:
                key = (int(row['template_id']), int(row['flags']))
                merged_items[key] = merged_items.get(key, 0) + int(row['amount'])
        with transaction_lock(store), purchase_save_guard:
            store.assert_current_save()
            proposed = copy.deepcopy(store.state)
            for (tid, flags), amt in merged_items.items():
                offer = Offer(f'identity.treasure.zhenpin.{tid}', tid, amt, 'points', 0, flags=flags)
                store._offer(offer)
                store._deliver(proposed, offer, 1)
            if silver_gain > 0:
                proposed.wallets['silver'] = min(
                    MAX_MONEY, int(proposed.wallets.get('silver', 0)) + silver_gain
                )
            store._commit(proposed)
            mall._restore()

    def _auto_deliver(self, entry: dict) -> list[bytes]:
        """切图或下线前兜底发放尚未拾取的宝箱物品与银两，避免消耗铲子后白丢奖励。"""
        rem_rows = list(entry['slots'].values())
        if not rem_rows:
            return []
        mall = self.t.h.mall
        try:
            self._deliver_rows(rem_rows)
            entry['slots'].clear()
            return [*mall.snapshot_packets(), mall.money()]
        except (PurchaseError, OSError):
            return []

    def spawn(self, scene: str, map_id: int, layer: int, position, *, loot_rows: list[dict]) -> list[bytes]:
        packets: list[bytes] = []
        base_idx = len(self.chests)
        px, py, pz = round(position[0]), round(position[1]), round(position[2])
        for i, loot in enumerate(loot_rows):
            self._seq += 1
            find_id = FIND_BASE + self._seq
            angle = ((base_idx + i) % 8) * (math.pi / 4.0)
            radius = 90 if (base_idx + i) == 0 else 110
            cx = round(px + radius * math.cos(angle))
            cy = round(py + radius * math.sin(angle))
            chest = entity.InteractEntity(
                TEMPLATE,
                (3 << 48) | find_id,
                find_id,
                cx,
                cy,
                pz,
                pos_type=0,
                layer=layer,
                name='珍品宝箱',
            )
            raw_slots = loot.get('slots') or []
            slots = {
                idx: {
                    'item_type': int(r['item_type']),
                    'template_id': int(r['template_id']),
                    'amount': int(r['amount']),
                    'flags': int(r['flags']),
                    'name': str(r.get('name', r['template_id'])),
                }
                for idx, r in enumerate(raw_slots)
            }
            self.chests[find_id] = {
                'scene': scene,
                'map_id': map_id,
                'chest': chest,
                'slots': slots,
            }
            packets.append(entity.build_parcel_enter(chest, find_id))
        if loot_rows:
            label = '一座「珍品宝箱」' if len(loot_rows) == 1 else f'{len(loot_rows)} 座「珍品宝箱」'
            packets.append(
                build_system_chat(
                    f'挖出了{label}！请靠近按 F 键开启拾取。',
                    server_time=self._now(),
                )
            )
        return packets

    def poll(self) -> list[bytes]:
        if not self.chests:
            return []
        scene = getattr(getattr(self.t.c, 'npcs', None), 'scene', None)
        sample = self._sample()
        packets: list[bytes] = []
        for find_id in tuple(self.chests):
            entry = self.chests[find_id]
            if (scene is not None and entry['scene'] != scene) or not self._near(sample, entry['chest'], VIEW):
                packets.extend(self._auto_deliver(entry))
                packets.extend(self._hide(find_id))
        return packets

    def close(self) -> list[bytes]:
        packets: list[bytes] = []
        for find_id in tuple(self.chests):
            entry = self.chests[find_id]
            self._auto_deliver(entry)
            packets.extend(self._hide(find_id))
        self.opened = None
        return packets

    def handle(self, mid: int, inner: bytes):
        if not self.chests or mid not in (entity.ACTIVATE_REQ, *PICK_REQUESTS):
            return None
        mall = self.t.h.mall
        actor = mall.actor
        now = self._now()

        if mid == entity.ACTIVATE_REQ:
            try:
                rids = entity.decode_activate(inner, actor)
            except ValueError:
                return None
            find_id = next(
                (fid for fid, entry in self.chests.items() if entry['chest'].actor in rids),
                None,
            )
            if find_id is None:
                return None
            entry = self.chests[find_id]
            chest = entry['chest']
            if mall.store.state.powers[0][0] <= 0 or not self._near(self._sample(), chest, RANGE):
                return [build_system_chat('请靠近珍品宝箱后按 F 键拾取。', server_time=now)]
            prev = [_close(self.opened)] if self.opened is not None and self.opened != find_id else []
            self.opened = find_id
            return [
                *prev,
                entity.build_activate_notify(chest.actor, actor, 0),
                _open(find_id, chest, entry['slots']),
            ]

        body = request_body(mid, inner)
        if struct.unpack_from('>Q', inner, 16)[0] != actor:
            return None

        if mid == BATCH_CLOSE_REQ:
            if len(body) < 4:
                return None
            cnt = struct.unpack_from('>i', body, 0)[0]
            if not 0 <= cnt <= 80 or len(body) < 4 + 4 * cnt:
                return None
            fids = [struct.unpack_from('>i', body, 4 + 4 * i)[0] for i in range(cnt)]
            mine = [fid for fid in fids if fid in self.chests]
            if not mine:
                return None
            out = []
            for fid in mine:
                if self.opened == fid:
                    self.opened = None
                out.append(_close(fid))
            return out

        if mid == PICK_BATCH_REQ:
            if len(body) < 4:
                return None
            cnt = struct.unpack_from('>i', body, 0)[0]
            if not 1 <= cnt <= 80 or len(body) < 4 + 8 * cnt:
                return None
            pairs = [struct.unpack_from('>ii', body, 4 + 8 * i) for i in range(cnt)]
            mine = [(fid, sl) for fid, sl in pairs if fid in self.chests]
            if not mine:
                return None
            if mall.store.state.powers[0][0] <= 0:
                return [build_system_chat('请保持存活状态后拾取珍品宝箱。', server_time=now)]
            sample = self._sample()
            picked_entries: list[tuple[int, int, dict]] = []
            seen_keys: set[tuple[int, int]] = set()
            touched_fids: list[int] = []
            for fid, sl in mine:
                if (fid, sl) in seen_keys:
                    continue
                entry = self.chests[fid]
                if not self._near(sample, entry['chest'], RANGE):
                    return [build_system_chat('请靠近珍品宝箱后拾取。', server_time=now)]
                if sl in entry['slots']:
                    seen_keys.add((fid, sl))
                    picked_entries.append((fid, sl, entry['slots'][sl]))
                    if fid not in touched_fids:
                        touched_fids.append(fid)
            if not picked_entries:
                return []
            try:
                self._deliver_rows([row for _, _, row in picked_entries])
            except (PurchaseError, OSError) as error:
                self.t.h.emit('zhenpin_chest_loot_failed', actor=actor, reason=str(error))
                notice = '背包空间不足，珍品宝箱保留在原处。' if str(error) == 'Bag is full' else '拾取保存失败，请重试。'
                return [build_system_chat(notice, server_time=now)]
            out: list[bytes] = []
            for fid, sl, row in picked_entries:
                self.chests[fid]['slots'].pop(sl, None)
                out.append(
                    response(
                        PICK_RSP,
                        struct.pack('>iiB', fid, sl, int(row['item_type'])) + _encode_drop_info(row),
                    )
                )
            for fid in touched_fids:
                if fid in self.chests and not self.chests[fid]['slots']:
                    out.extend(self._hide(fid))
            summary = _format_summary([row for _, _, row in picked_entries])
            out.extend([*mall.snapshot_packets(), mall.money(), build_system_chat(f'拾取珍品宝箱成功！获得 {summary}。', server_time=now)])
            return out

        expected_size = {CLOSE_REQ: 4, PICK_REQ: 8, PICK_ALL_REQ: 28}[mid]
        if len(body) != expected_size:
            return None
        find_id = struct.unpack_from('>i', body)[0]
        if find_id not in self.chests:
            return None
        if mid == CLOSE_REQ:
            if self.opened == find_id:
                self.opened = None
            return [_close(find_id)]
        if self.opened != find_id:
            return []

        entry = self.chests[find_id]
        chest = entry['chest']
        slots = entry['slots']
        if mall.store.state.powers[0][0] <= 0 or not self._near(self._sample(), chest, RANGE):
            return [build_system_chat('请靠近珍品宝箱后拾取。', server_time=now)]

        if mid == PICK_REQ:
            slot = struct.unpack_from('>i', body, 4)[0]
            if slot not in slots:
                return [_open(find_id, chest, slots)]
            selected = {slot: slots[slot]}
        else:
            selected = dict(slots)

        try:
            self._deliver_rows(list(selected.values()))
        except (PurchaseError, OSError) as error:
            self.t.h.emit('zhenpin_chest_loot_failed', actor=actor, reason=str(error))
            notice = '背包空间不足，珍品宝箱保留在原处。' if str(error) == 'Bag is full' else '拾取保存失败，请重试。'
            return [build_system_chat(notice, server_time=now)]

        for slot_key in selected:
            slots.pop(slot_key, None)

        if mid == PICK_REQ:
            slot = next(iter(selected))
            row = selected[slot]
            picked = response(
                PICK_RSP,
                struct.pack('>iiB', find_id, slot, int(row['item_type'])) + _encode_drop_info(row),
            )
        else:
            picked = response(PICK_ALL_RSP, struct.pack('>ii', 0, find_id) + body[4:])

        cleanup = self._hide(find_id) if not slots else []
        summary = _format_summary(list(selected.values()))
        chat = build_system_chat(f'拾取珍品宝箱成功！获得 {summary}。', server_time=now)
        return [picked, *cleanup, *mall.snapshot_packets(), mall.money(), chat]
