"""Live-mode 游侠寻宝工具 (2100001 天水蝶 & 2100002 昆仑玉) scan & point marker runtime.

Uses the verified native treasure wire codecs in `identity_treasure_protocol.py`:
- 0x47E2 TREASURE_MSGID_FIND_RESULT_NTF        (天水蝶: district treasure counts)
- 0x47E3 TREASURE_MSGID_POS_SEARCH_RESULT_NTF  (昆仑玉: search circle at player XY + radius)
- 0x47E7 TREASURE_MSGID_POINT_FOUND_NTF        (昆仑玉: exact golden treasure marker XY)
- 0x47E6 TREASURE_MSGID_VANISH                 (clear marker after dig)
- 0x47E5 TREASURE_MSGID_DIG_RESULT             (dig completion acknowledgement)
"""
from copy import deepcopy
import math
import os
import secrets
import time

import identity_treasure_protocol as wire
from identity_treasure_catalog import TreasureRuleError, catalog as treasure_catalog
from native_buff_protocol import build_buff_add, build_buff_remove
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
from native_system_chat import build_system_chat
from skill_behavior_protocol import with_behavior
from skill_protocol import build_cast_visual_probe

TIANSHUI_DIE = 2100001  # 天水蝶
KUNLUN_YU = 2100002     # 昆仑玉
SCAN_ITEMS = frozenset((TIANSHUI_DIE, KUNLUN_YU))
# Binary-verified 12-28 tables & client engine (EffectBehavior::OnEnd @ 0x4902d0):
# - SkillLogical 2501000 (游侠「探测」—"可达到昆仑玉同样的效果", m_eSkillType=0, empty bar title)
#   points to SkillBehavior 10601004 (usage=1 DEFAULT, XunBaoActStart_Attack + body_024_a on Root,
#   post_flags=c0 01000000 01000000 -> bFollowBone=1, bDestroyOnEnd=1: ZERO ground residue when
#   ended/interrupted!). By contrast, 98501 sets bDestroyOnEnd=0 + bDetach=1 which leaks body_024_a
#   permanently on the ground.
# - SkillBehavior 10601006 (paired XunBaoActFinish_Attack, anim dur=1.517s, body_025_a/body_026_a
#   both bDestroyOnEnd=1) cleanly stands the character back up after 10601004's 1.47s ground pulse
#   and triggers EffectBehavior::OnEnd (0x4902d0) to destroy body_024_a immediately.
# - Buff 3125 -> BuffBehavior 1112 「挖宝使用昆仑玉的表现」: PC/ACT/kunlunyu 音效.
KUNLUN_SKILL_ID = 2501000
KUNLUN_START_BEHAVIOR_ID = 10601004
KUNLUN_FINISH_BEHAVIOR_ID = 10601006
KUNLUN_BUFF_ID = 3125
KUNLUN_BUFF_MS = 1500
_BUFF_SERIAL_BASE = 0x71000000
_FLOW_BASE = 0x7200
_BUFF_SEQ = 0
_ACTIVE_BUFFS: dict[int, tuple[float, int, int]] = {}

SCAN_DURATION = 900      # 15 min (TreasureCfgTable.iPosScanDuration)
MAP_DURATION = 3600      # 60 min (TreasureCfgTable.iMapScanDuration)
DIG_DISTANCE = 1500      # 15m in cm (TreasureCfgTable.iDigDistance)

# Per-(actor, map_id) active scan target:
# { (actor, map_id): {'x': int, 'y': int, 'expires': int, 'scans': int, 'found': bool} }
_ACTIVE_TARGETS: dict[tuple[int, int], dict] = {}


def _live_mode() -> bool:
    return os.environ.get('TD_FAST_MOVEMENT') == '1'


def _compass_cn(dx: float, dy: float) -> str:
    if abs(dx) < 1 and abs(dy) < 1:
        return '脚下'
    angle = math.degrees(math.atan2(dy, dx)) % 360.0
    # 0=东, 90=北, 180=西, 270=南
    dirs = ('正东', '东北', '正北', '西北', '正西', '西南', '正南', '东南')
    return dirs[int((angle + 22.5) // 45.0) % 8]


def _player_xy(coordinator) -> tuple[int, int]:
    # Prefer live terrain-bridge physical position, fall back to movement/travel position
    if coordinator.active:
        entry_skills = getattr(coordinator.active[0], 'entry_skills', None)
        if entry_skills is not None:
            try:
                snap = entry_skills.authority('snapshot', require_fresh=False)
                pos = snap.get('wire_position') or snap.get('physical_position')
                if pos and len(pos) >= 2:
                    return int(round(pos[0])), int(round(pos[1]))
            except Exception:
                pass
    mv = getattr(coordinator, 'movement', None)
    if mv is not None and getattr(mv, 'position', None):
        return int(round(mv.position[0])), int(round(mv.position[1]))
    loc = getattr(getattr(coordinator, 'travel', None), 'location', None)
    if loc:
        return int(round(loc.get('x', 0))), int(round(loc.get('y', 0)))
    return 0, 0


def _spawn_nearby_target(px: int, py: int, now: int, randbelow=secrets.randbelow) -> dict:
    # Spawn 18m..45m (1800..4500 cm) away in a random direction so players can easily walk & dig
    dist = 1800 + randbelow(2701)
    angle = math.radians(randbelow(360))
    tx = int(round(px + math.cos(angle) * dist))
    ty = int(round(py + math.sin(angle) * dist))
    return {'x': tx, 'y': ty, 'expires': now + SCAN_DURATION, 'scans': 0, 'found': False}


def _districts_for_map(map_id: int) -> list[dict]:
    try:
        regions = treasure_catalog().regions(map_id)
    except TreasureRuleError:
        regions = ()
    counts: dict[int, int] = {}
    for r in regions:
        did = int(r['iDistrictID'])
        counts[did] = counts.get(did, 0) + 1
    if not counts:
        return [{'district_id': 1, 'count': 5}]
    return [{'district_id': did, 'count': max(1, min(9, cnt * 2))} for did, cnt in sorted(counts.items())[:wire.MAX_DISTRICTS]]


def _emit_kunlun_buff(actor: int, now_mono: float | None = None) -> list[bytes]:
    """Emit Skill 2501000 with behavior 10601004 (XunBaoActStart_Attack + body_024_a, bDestroyOnEnd=1) + Buff 3125 audio."""
    global _BUFF_SEQ
    now_m = time.monotonic() if now_mono is None else float(now_mono)
    out: list[bytes] = []
    prev = _ACTIVE_BUFFS.pop(actor, None)
    if prev is not None:
        out.append(build_buff_remove(actor, KUNLUN_BUFF_ID, prev[1]))
    _BUFF_SEQ = (_BUFF_SEQ % 0x0FFF) + 1
    serial = _BUFF_SERIAL_BASE + _BUFF_SEQ
    flow = (_FLOW_BASE + _BUFF_SEQ) & 0xFFFF
    _ACTIVE_BUFFS[actor] = (now_m + KUNLUN_BUFF_MS / 1000.0, serial, flow)
    open_pkt = with_behavior(
        build_cast_visual_probe(KUNLUN_SKILL_ID, actor, flow, routine=0x0101),
        KUNLUN_START_BEHAVIOR_ID,
    )
    out.append(open_pkt)
    out.append(build_buff_add(actor, KUNLUN_BUFF_ID, actor, serial, KUNLUN_BUFF_MS))
    return out


def poll_buffs(actor: int, *, force: bool = False, now_mono: float | None = None) -> list[bytes]:
    """Play paired XunBaoActFinish_Attack (10601006) to stand up & destroy body_024_a, then remove Buff 3125."""
    global _BUFF_SEQ
    entry = _ACTIVE_BUFFS.get(actor)
    if entry is None:
        return []
    expires, serial, _flow = entry
    now_m = time.monotonic() if now_mono is None else float(now_mono)
    if not force and now_m < expires:
        return []
    _ACTIVE_BUFFS.pop(actor, None)
    out: list[bytes] = []
    if not force:
        _BUFF_SEQ = (_BUFF_SEQ % 0x0FFF) + 1
        finish_flow = (_FLOW_BASE + _BUFF_SEQ) & 0xFFFF
        out.append(with_behavior(
            build_cast_visual_probe(KUNLUN_SKILL_ID, actor, finish_flow, routine=0x0101),
            KUNLUN_FINISH_BEHAVIOR_ID,
        ))
    out.append(build_buff_remove(actor, KUNLUN_BUFF_ID, serial))
    return out


def on_dig_committed(actor: int, map_id: int, instance_id: int) -> list[bytes]:
    """Clear any active Kunlun Jade treasure marker and suppress pending stand-up finish after a dig starts."""
    if not _live_mode():
        return []
    out = poll_buffs(actor, force=True)
    entry = _ACTIVE_TARGETS.pop((actor, map_id), None)
    if entry is None:
        return out
    tx, ty = int(entry['x']), int(entry['y'])
    out.extend([
        wire.vanish(map_id, instance_id, tx, ty),
        wire.dig_result(map_id, instance_id, tx, ty, 0),
    ])
    return out


def handle_use_request(coordinator, mid: int, inner: bytes, randbelow=secrets.randbelow):
    """Handle 0x3e80 use of 2100001 (天水蝶) or 2100002 (昆仑玉) in live mode."""
    if not _live_mode() or mid != 0x3e80 or coordinator.role is None or not coordinator.active:
        return None
    req = decode_use(inner)
    if req is None or req['action'] != 3 or req['slots'] or req['container'] != 2:
        return None
    mall = coordinator.active[2]
    store = mall.store
    item = mall.items.bag.items.get((req['container'], req['position']))
    if not isinstance(item, NormalItem) or item.template_id not in SCAN_ITEMS or item.count < 1:
        return None

    actor = coordinator.role['actor_id']
    loc = getattr(getattr(coordinator, 'travel', None), 'location', None) or {}
    map_id = int(loc.get('map_id', 10010))
    instance_id = int(getattr(coordinator, 'instance_id', 0) or 0)
    now = int(store.wall_clock())
    px, py = _player_xy(coordinator)

    # Atomically consume 1 scan item
    with transaction_lock(store), purchase_save_guard:
        try:
            store.assert_current_save()
            proposed = deepcopy(store.state)
            target_idx = next(
                (i for i, it in enumerate(proposed.items)
                 if type(it) is NormalItem and it.container == req['container']
                 and it.position == req['position'] and it.template_id == item.template_id and it.count >= 1),
                None,
            )
            if target_idx is None:
                return [build_result(req['action'], -117004, item.template_id, req['callback'])]
            cur = proposed.items[target_idx]
            if cur.count > 1:
                proposed.items[target_idx] = deepcopy(cur)
                from dataclasses import replace
                proposed.items[target_idx] = replace(cur, count=cur.count - 1)
            else:
                proposed.items.pop(target_idx)
            store._commit(proposed)
            mall._restore()
        except (PurchaseError, OSError):
            return [build_result(req['action'], -120008, item.template_id, req['callback'])]

    packets = [
        *mall.snapshot_packets(),
        build_used(item.template_id, 1, item.flags & 1),
        build_result(req['action'], 0, item.template_id, req['callback']),
    ]

    if item.template_id == TIANSHUI_DIE:
        districts = _districts_for_map(map_id)
        packets.append(wire.map_result(map_id, instance_id, districts, now, now + MAP_DURATION))
        total_spots = sum(d['count'] for d in districts)
        packets.append(build_system_chat(
            f'天水蝶已探明当前地图共有 {total_spots} 处宝藏踪迹，可使用昆仑玉定位具体坐标。',
            server_time=now,
        ))
        return packets

    # 昆仑玉 (2100002): play native Buff 3125 ground-pulse wave animation, then triangulate
    packets.extend(_emit_kunlun_buff(actor))
    key = (actor, map_id)
    entry = _ACTIVE_TARGETS.get(key)
    if entry is None or entry['expires'] <= now or math.hypot(entry['x'] - px, entry['y'] - py) > 50000:
        entry = _spawn_nearby_target(px, py, now, randbelow=randbelow)
        _ACTIVE_TARGETS[key] = entry

    entry['scans'] += 1
    entry['expires'] = now + SCAN_DURATION
    tx, ty = entry['x'], entry['y']
    dx, dy = tx - px, ty - py
    dist = int(round(math.hypot(dx, dy)))
    direction = _compass_cn(dx, dy)

    # Always draw the Kunlun Jade search circle around player
    packets.append(wire.position_result(map_id, instance_id, {
        'error': 0,
        'x': px,
        'y': py,
        'distance': max(200, dist),
        'timestamp': now,
        'expires': entry['expires'],
    }))

    # 2nd scan (two-circle intersection) or already within dig range -> reveal exact golden point!
    if entry['scans'] >= 2 or dist <= DIG_DISTANCE or entry['found']:
        entry['found'] = True
        packets.append(wire.point_found(map_id, instance_id, {
            'x': tx,
            'y': ty,
            'return_time': now,
            'expires': entry['expires'],
        }))
        packets.append(build_system_chat(
            f'昆仑玉已锁定宝藏位置！宝藏在{direction}方向约 {max(1, dist // 100)} 米处（地图已标点），前往使用洛阳铲或珍品洛阳铲即可挖掘。',
            server_time=now,
        ))
    else:
        packets.append(build_system_chat(
            f'昆仑玉感应：宝藏位于{direction}方向约 {max(1, dist // 100)} 米处，移动几步或再次使用昆仑玉即可精确定位。',
            server_time=now,
        ))
    return packets
