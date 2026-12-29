"""Native 万金倍返 · 聚宝盆 protocol (QSUIJuBaoPenPanel, 0x8db9..0x8dce).

Binary-verified against WeGame 2026-12-28 DX12 (stJubaopen_cs_pkg):
- 0x8db9 CS_JUBAOPEN_QUERY_REQ                 (C->S): >i iCfg_id
- 0x8dba CS_JUBAOPEN_QUERY_RSP                 (S->C): >i iRet + stJubaopenInfo
- 0x8dbd CS_JUBAOPEN_INVEST_REQ                (C->S): >iiQIi (cfg_id, currency, expected_progress, amount, redpacket_item_id)
- 0x8dbe CS_JUBAOPEN_INVEST_RSP                (S->C): >i iRet + stJubaopenInfo + >B bIs_investor
- 0x8dbf CS_JUBAOPEN_SET_WISH_REQ              (C->S): >ii (cfg_id, wish_id)
- 0x8dc0 CS_JUBAOPEN_SET_WISH_RSP              (S->C): >i iRet + stJubaopenInfo
- 0x8dc1 CS_JUBAOPEN_INVESTORS_REQ             (C->S): >i iCfg_id
- 0x8dc2 CS_JUBAOPEN_INVESTORS_RSP             (S->C): >i iRet + stJubaopenInfo + >i event_num + events[]
- 0x8dc3 CS_JUBAOPEN_OPEN_REQ                  (C->S): >i iCfg_id
- 0x8dc4 CS_JUBAOPEN_OPEN_RSP                  (S->C): >i iRet + stJubaopenInfo + >BiQ (bWon, iReward_id, ullReturn_points)
- 0x8dc5 CS_JUBAOPEN_ALL_INVESTORS_REQ         (C->S): >iI (cfg_id, dwPage)
- 0x8dc6 CS_JUBAOPEN_ALL_INVESTORS_RSP         (S->C): >iiIBi + investors[] + >II (dwPage, dwTotal_pages)
- 0x8dc9 CS_JUBAOPEN_WHEEL_REQ                 (C->S): >ii (cfg_id, expected_count)
- 0x8dca CS_JUBAOPEN_WHEEL_RSP                 (S->C): >ii (iRet, iSlot) + stJubaopenInfo
- 0x8dcb CS_JUBAOPEN_CLAIM_INVESTOR_REQ        (C->S): >i iCfg_id
- 0x8dcc CS_JUBAOPEN_CLAIM_INVESTOR_RSP        (S->C): >i iRet + stJubaopenInfo
- 0x8dcd CS_JUBAOPEN_CLAIM_SERVER_PROGRESS_REQ (C->S): >ii (cfg_id, iNode_index)
- 0x8dce CS_JUBAOPEN_CLAIM_SERVER_PROGRESS_RSP (S->C): >ii (iRet, iNode_index) + stJubaopenInfo
"""
from copy import deepcopy
from functools import cache
import json
import os
from pathlib import Path
import secrets
import struct
import tempfile
import time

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

QUERY_REQ, QUERY_RSP = 0x8db9, 0x8dba
INVEST_REQ, INVEST_RSP = 0x8dbd, 0x8dbe
SET_WISH_REQ, SET_WISH_RSP = 0x8dbf, 0x8dc0
INVESTORS_REQ, INVESTORS_RSP = 0x8dc1, 0x8dc2
OPEN_REQ, OPEN_RSP = 0x8dc3, 0x8dc4
ALL_INVESTORS_REQ, ALL_INVESTORS_RSP = 0x8dc5, 0x8dc6
WHEEL_REQ, WHEEL_RSP = 0x8dc9, 0x8dca
CLAIM_INVESTOR_REQ, CLAIM_INVESTOR_RSP = 0x8dcb, 0x8dcc
CLAIM_SERVER_PROGRESS_REQ, CLAIM_SERVER_PROGRESS_RSP = 0x8dcd, 0x8dce
TEST_IDC_INFO_REQ, TEST_IDC_INFO_RSP = 0x5238, 0x5239

REQUESTS = (
    QUERY_REQ,
    INVEST_REQ,
    SET_WISH_REQ,
    INVESTORS_REQ,
    OPEN_REQ,
    ALL_INVESTORS_REQ,
    WHEEL_REQ,
    CLAIM_INVESTOR_REQ,
    CLAIM_SERVER_PROGRESS_REQ,
    TEST_IDC_INFO_REQ,
)

ERR_GENERIC = -120008
ERR_SHORT_DIANQUAN = -68529  # 0xfffef44f checked in 0x12ee498

SCHEMA = 'tianya-offline-jubaopen'
SERVER_SCHEMA = 'tianya-offline-jubaopen-server'
PAGE_SIZE = 12
CONFIG_PATH = Path(__file__).resolve().parent / 'static/activities_1228.json'


@cache
def config():
    doc = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    return doc['jubaopen']


def encode_tdr_str(text: str, max_bytes: int = 32) -> bytes:
    """Encode a NUL-terminated TDR string (1 <= len <= max_bytes, last byte NUL)."""
    s = str(text or '')
    raw = s.encode('utf-8')
    while len(raw) >= max_bytes:
        s = s[:-1]
        raw = s.encode('utf-8')
    raw = raw.replace(b'\x00', b'') + b'\x00'
    return struct.pack('>I', len(raw)) + raw


def _role_path(role_store, actor):
    return Path(role_store).parent / f'role_jubaopen_{actor}.json'


def _server_path(role_store):
    return Path(role_store).parent / 'server_jubaopen.json'


def _atomic_write(path: Path, payload: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _default_role_state(actor: int) -> dict:
    cfg = config()['cfg']
    return {
        'schema': SCHEMA,
        'version': 1,
        'actor': actor,
        'cfg_id': cfg['id'],
        'point_progress': 0,
        'invest_amounts': [0, 0, 0, 0],
        'opened': 0,
        'return_points': 0,
        'lucky_result': 0,
        'wish_id': 0,
        'free_wish_count': 1,
        'wheel_slots': [],
        'investor_claimed': 0,
        'claimed_server_nodes': [],
    }


def _default_server_state() -> dict:
    return {
        'schema': SERVER_SCHEMA,
        'version': 1,
        'server_point_progress': 0,
        'wish_counts': [0, 0, 0],
        'investors': [],
        'events': [],
    }


def _load_role(role_store, actor: int) -> dict:
    p = _role_path(role_store, actor)
    base = _default_role_state(actor)
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(raw, dict) and raw.get('schema') == SCHEMA and raw.get('actor') == actor:
                base.update(raw)
        except (ValueError, OSError):
            pass
    # Normalize invariants
    inv = list(base.get('invest_amounts') or [0, 0, 0, 0])
    while len(inv) < 4:
        inv.append(0)
    base['invest_amounts'] = [max(0, int(x)) for x in inv[:4]]
    base['point_progress'] = max(0, int(base.get('point_progress', 0)))
    base['opened'] = 1 if base.get('opened') else 0
    base['return_points'] = max(0, int(base.get('return_points', 0)))
    base['lucky_result'] = int(base.get('lucky_result', 0))
    base['wish_id'] = max(0, min(3, int(base.get('wish_id', 0))))
    base['free_wish_count'] = max(0, int(base.get('free_wish_count', 0)))
    # Ensure wheel_slots are unique and valid indices into JubaopenWheelTable
    n_wheel = len(config()['wheel']['rewards'])
    seen = set()
    clean_slots = []
    for s in base.get('wheel_slots') or []:
        si = int(s)
        if 0 <= si < n_wheel and si not in seen and len(clean_slots) < 15:
            seen.add(si)
            clean_slots.append(si)
    base['wheel_slots'] = clean_slots
    base['investor_claimed'] = 1 if base.get('investor_claimed') else 0
    n_sp = len(config()['cfg']['server_progress_targets'])
    base['claimed_server_nodes'] = sorted({
        int(i) for i in (base.get('claimed_server_nodes') or [])
        if 0 <= int(i) < n_sp
    })
    return base


def _load_server(role_store) -> dict:
    p = _server_path(role_store)
    base = _default_server_state()
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(raw, dict) and raw.get('schema') == SERVER_SCHEMA:
                base.update(raw)
        except (ValueError, OSError):
            pass
    base['server_point_progress'] = max(0, int(base.get('server_point_progress', 0)))
    wc = list(base.get('wish_counts') or [0, 0, 0])
    while len(wc) < 3:
        wc.append(0)
    base['wish_counts'] = [max(0, int(x)) for x in wc[:3]]
    base['investors'] = list(base.get('investors') or [])
    base['events'] = list(base.get('events') or [])[-100:]
    return base


def _compute_progress(role_state: dict) -> tuple[int, int, int]:
    """Return (expected_points, pot_level, total_wheel_earned) from JubaopenNodeTable."""
    progress = role_state['point_progress']
    bonus = 0
    pot_level = 1
    wheel_total = 0
    for node in config()['nodes']:
        if progress >= node['need_points']:
            bonus += node['bonus_points']
            wheel_total += node['wheel_add']
            if node['pot_level'] > pot_level:
                pot_level = node['pot_level']
    return progress + bonus, pot_level, wheel_total


def encode_info(role_state: dict, server_state: dict) -> bytes:
    """Encode stJubaopenInfo (binary-verified against 0x149cc00, cutVer >= 2)."""
    cfg = config()['cfg']
    wheel_cfg = config()['wheel']
    expected_points, pot_level, wheel_total = _compute_progress(role_state)
    wheel_slots = role_state['wheel_slots']
    max_spins = len(wheel_cfg['rewards'])
    wheel_avail = max(0, min(wheel_total, max_spins) - len(wheel_slots))
    wish_counts = server_state['wish_counts'][:3]
    claimed_set = set(role_state['claimed_server_nodes'])
    sp_targets = cfg['server_progress_targets']
    sp_bounds = cfg['server_progress_bound_points']
    server_prog = max(server_state['server_point_progress'], role_state['point_progress'])

    parts = [
        struct.pack(
            '>iQQQ4IiBiiii',
            cfg['id'],
            role_state['point_progress'],
            expected_points,
            role_state['return_points'],
            *role_state['invest_amounts'][:4],
            pot_level,
            role_state['opened'],
            role_state['wish_id'],
            role_state['free_wish_count'],
            0,  # iWish_count_ret
            len(wish_counts),
        ),
        struct.pack(f'>{len(wish_counts)}I', *wish_counts),
        struct.pack(f'>i{len(wheel_slots)}i', len(wheel_slots), *wheel_slots),
        struct.pack(
            '>iBiiiqi',
            wheel_avail,
            role_state['investor_claimed'],
            role_state['lucky_result'],
            wheel_cfg['pool_id'],
            0,  # iServer_progress_ret
            server_prog,
            len(sp_targets),
        ),
    ]
    for idx, (need_pts, rew_bound) in enumerate(zip(sp_targets, sp_bounds)):
        parts.append(struct.pack('>iqIB', idx, need_pts, rew_bound, 1 if idx in claimed_set else 0))
    # iPot_node_num = 0 (client reads all 10 milestones directly from JubaopenNodeTable @ 0x12ebf30;
    # and cutVer >= 2 checks iPot_node_num <= 5)
    parts.append(struct.pack('>i', 0))
    return b''.join(parts)


def _record_event(server_state: dict, actor: int, name: str, ev_type: int, value: int):
    events = server_state['events']
    events.append({
        'server_id': 1,
        'actor_rid': actor,
        'name': name,
        'type': int(ev_type),
        'value': int(value),
    })
    if len(events) > 100:
        del events[:-100]


def _ensure_investor(server_state: dict, role: dict, now: int) -> bool:
    actor = role['actor_id']
    for row in server_state['investors']:
        if row['actor_rid'] == actor:
            row['name'] = role['name']
            return False
    server_state['investors'].append({
        'actor_rid': actor,
        'name': role['name'],
        'head_id': 0,
        'head_frame_id': 0,
        'family_rid': 0,
        'family_name': '',
        'family_logo': 0,
        'joined_at': int(now),
    })
    return True


def _sync_wallet_packets(mall):
    return [*mall.snapshot_packets(), mall.account(), mall.money()]


def _emit(mall, coordinator, event, **fields):
    fn = getattr(mall, 'emit', None) or getattr(coordinator, 'emit', None)
    if callable(fn):
        fn(event, **fields)


def build_test_idc_info_response(is_test_idc: int = 0, season_id: int = 0) -> bytes:
    """0x5239 CS_MSGID_ACTOR_TEST_IDC_INFO_RSP (binary-verified @ 0x584787, 8 BE i32s).

    Sets [ChampionshipNet + 0x320] = 1 so ActivityConfigTable HUD entries
    (including 聚宝盆 / 双旦下篇 SetXmasNewYearPart2EntryState @ 0x12ec32b) appear.
    """
    return response(TEST_IDC_INFO_RSP, struct.pack('>8i', int(is_test_idc), int(season_id), 0, 0, 0, 0, 0, 0))


def handle(mid, inner, coordinator, randbelow=secrets.randbelow):
    """Handle all CS_JUBAOPEN_* requests (0x8db9..0x8dce) and 0x5238 IDC gate."""
    role = coordinator.role
    if mid not in REQUESTS or role is None or not coordinator.active:
        return []
    actor = role['actor_id']
    try:
        if len(inner) < 28 or struct.unpack_from('>Q', inner, 16)[0] not in (0, actor):
            raise ValueError('jubaopen actor mismatch')
        body = request_body(mid, inner)
    except ValueError:
        return []

    if mid == TEST_IDC_INFO_REQ:
        if os.environ.get('TD_FAST_MOVEMENT') != '1' or len(body) != 4:
            return []
        return [build_test_idc_info_response()]

    mall = coordinator.active[2]
    store = mall.store
    role_store = coordinator.roles.face.path
    cfg = config()['cfg']
    wheel_cfg = config()['wheel']
    now = int(store.wall_clock())

    if mid == QUERY_REQ:
        if len(body) != 4:
            return []
        st = _load_role(role_store, actor)
        sv = _load_server(role_store)
        return [response(QUERY_RSP, struct.pack('>i', 0) + encode_info(st, sv))]

    if mid == INVEST_REQ:
        if len(body) != 24:
            return []
        cfg_id, currency, _expected_prog, amount, _redpacket_item_id = struct.unpack_from('>iiQIi', body, 0)
        with transaction_lock(store), purchase_save_guard:
            st = _load_role(role_store, actor)
            sv = _load_server(role_store)
            if cfg_id != cfg['id'] or amount == 0 or st['opened']:
                return [response(INVEST_RSP, struct.pack('>i', ERR_GENERIC) + encode_info(st, sv) + b'\x00')]
            wallet_key = 'bound_points' if currency == 1 else 'points'
            try:
                store.assert_current_save()
                proposed = deepcopy(store.state)
                if proposed.wallets.get(wallet_key, 0) < amount:
                    return [response(INVEST_RSP, struct.pack('>i', ERR_SHORT_DIANQUAN) + encode_info(st, sv) + b'\x00')]
                proposed.wallets[wallet_key] -= amount
                store._commit(proposed)
                mall._restore()
            except (PurchaseError, OSError):
                return [response(INVEST_RSP, struct.pack('>i', ERR_GENERIC) + encode_info(st, sv) + b'\x00')]

            st['point_progress'] += amount
            bucket = 1 if currency == 1 else 0
            st['invest_amounts'][bucket] += amount
            sv['server_point_progress'] += amount
            is_investor = 1 if st['point_progress'] >= cfg['investor_points'] else 0
            if amount >= cfg['recent_invest_threshold']:
                _record_event(sv, actor, role['name'], 1, amount)
            if is_investor:
                if _ensure_investor(sv, role, now):
                    _record_event(sv, actor, role['name'], 2, st['point_progress'])
            _atomic_write(_role_path(role_store, actor), st)
            _atomic_write(_server_path(role_store), sv)
            _emit(mall, coordinator, 'jubaopen_invest', actor=actor, amount=amount, currency=wallet_key, progress=st['point_progress'])
            return [
                *_sync_wallet_packets(mall),
                response(INVEST_RSP, struct.pack('>i', 0) + encode_info(st, sv) + struct.pack('>B', is_investor)),
            ]

    if mid == SET_WISH_REQ:
        if len(body) != 8:
            return []
        cfg_id, wish_id = struct.unpack_from('>ii', body, 0)
        with transaction_lock(store), purchase_save_guard:
            st = _load_role(role_store, actor)
            sv = _load_server(role_store)
            if cfg_id != cfg['id'] or wish_id not in (1, 2, 3):
                return [response(SET_WISH_RSP, struct.pack('>i', ERR_GENERIC) + encode_info(st, sv))]
            old_wish = st['wish_id']
            if old_wish != wish_id:
                if st['free_wish_count'] > 0:
                    st['free_wish_count'] -= 1
                if 1 <= old_wish <= 3 and sv['wish_counts'][old_wish - 1] > 0:
                    sv['wish_counts'][old_wish - 1] -= 1
                sv['wish_counts'][wish_id - 1] += 1
                st['wish_id'] = wish_id
                _atomic_write(_role_path(role_store, actor), st)
                _atomic_write(_server_path(role_store), sv)
            return [response(SET_WISH_RSP, struct.pack('>i', 0) + encode_info(st, sv))]

    if mid == INVESTORS_REQ:
        if len(body) != 4:
            return []
        st = _load_role(role_store, actor)
        sv = _load_server(role_store)
        events = sv['events'][-50:]
        parts = [struct.pack('>i', 0), encode_info(st, sv), struct.pack('>i', len(events))]
        for ev in events:
            parts.append(struct.pack('>iQ', int(ev.get('server_id', 1)), int(ev.get('actor_rid', 0))))
            parts.append(encode_tdr_str(ev.get('name', ''), 32))
            parts.append(struct.pack('>BI', int(ev.get('type', 1)) & 0xFF, int(ev.get('value', 0)) & 0xFFFFFFFF))
        return [response(INVESTORS_RSP, b''.join(parts))]

    if mid == ALL_INVESTORS_REQ:
        if len(body) != 8:
            return []
        cfg_id, page = struct.unpack_from('>iI', body, 0)
        sv = _load_server(role_store)
        investors = sv['investors']
        total = len(investors)
        total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page_num = max(1, min(page or 1, total_pages))
        start = (page_num - 1) * PAGE_SIZE
        chunk = investors[start:start + PAGE_SIZE]
        has_more = 1 if start + len(chunk) < total else 0
        parts = [struct.pack('>iiIBi', 0, cfg_id or cfg['id'], total, has_more, len(chunk))]
        for inv in chunk:
            parts.append(struct.pack('>Q', int(inv['actor_rid'])))
            parts.append(encode_tdr_str(inv.get('name', ''), 32))
            parts.append(struct.pack('>iiQ', int(inv.get('head_id', 0)), int(inv.get('head_frame_id', 0)), int(inv.get('family_rid', 0))))
            parts.append(encode_tdr_str(inv.get('family_name', ''), 32))
            parts.append(struct.pack('>iI', int(inv.get('family_logo', 0)), int(inv.get('joined_at', 0)) & 0xFFFFFFFF))
        parts.append(struct.pack('>II', page_num, total_pages))
        return [response(ALL_INVESTORS_RSP, b''.join(parts))]

    if mid == WHEEL_REQ:
        if len(body) != 8:
            return []
        cfg_id, expected_count = struct.unpack_from('>ii', body, 0)
        with transaction_lock(store), purchase_save_guard:
            st = _load_role(role_store, actor)
            sv = _load_server(role_store)
            _, _, wheel_total = _compute_progress(st)
            rewards = wheel_cfg['rewards']
            used = set(st['wheel_slots'])
            avail = max(0, min(wheel_total, len(rewards)) - len(used))
            remaining_slots = [i for i in range(len(rewards)) if i not in used]
            if cfg_id != cfg['id'] or avail <= 0 or not remaining_slots or expected_count != len(st['wheel_slots']):
                return [response(WHEEL_RSP, struct.pack('>ii', ERR_GENERIC, 0) + encode_info(st, sv))]
            slot = remaining_slots[randbelow(len(remaining_slots))]
            tid = rewards[slot]
            try:
                store.assert_current_save()
                proposed = deepcopy(store.state)
                offer = Offer(f'jubaopen.wheel.{slot}.{tid}', tid, 1, 'bound_points', 0, 1)
                store._offer(offer)
                store._deliver(proposed, offer, 1)
                store._commit(proposed)
                mall._restore()
            except (PurchaseError, OSError) as err:
                _emit(mall, coordinator, 'jubaopen_wheel_rejected', actor=actor, slot=slot, tid=tid, reason=str(err))
                return [response(WHEEL_RSP, struct.pack('>ii', ERR_GENERIC, 0) + encode_info(st, sv))]

            st['wheel_slots'].append(slot)
            _atomic_write(_role_path(role_store, actor), st)
            _emit(mall, coordinator, 'jubaopen_wheel_draw', actor=actor, slot=slot, template_id=tid)
            return [
                *_sync_wallet_packets(mall),
                response(WHEEL_RSP, struct.pack('>ii', 0, slot) + encode_info(st, sv)),
            ]

    if mid == CLAIM_INVESTOR_REQ:
        if len(body) != 4:
            return []
        cfg_id, = struct.unpack_from('>i', body, 0)
        with transaction_lock(store), purchase_save_guard:
            st = _load_role(role_store, actor)
            sv = _load_server(role_store)
            if cfg_id != cfg['id'] or st['investor_claimed'] or st['point_progress'] < cfg['investor_points']:
                return [response(CLAIM_INVESTOR_RSP, struct.pack('>i', ERR_GENERIC) + encode_info(st, sv))]
            try:
                store.assert_current_save()
                proposed = deepcopy(store.state)
                for tid, num, bind in cfg['investor_reward_items']:
                    offer = Offer(f'jubaopen.investor.{tid}', tid, num, 'bound_points', 0, bind)
                    store._offer(offer)
                    store._deliver(proposed, offer, 1)
                store._commit(proposed)
                mall._restore()
            except (PurchaseError, OSError) as err:
                _emit(mall, coordinator, 'jubaopen_investor_claim_rejected', actor=actor, reason=str(err))
                return [response(CLAIM_INVESTOR_RSP, struct.pack('>i', ERR_GENERIC) + encode_info(st, sv))]

            st['investor_claimed'] = 1
            _ensure_investor(sv, role, now)
            _atomic_write(_role_path(role_store, actor), st)
            _atomic_write(_server_path(role_store), sv)
            _emit(mall, coordinator, 'jubaopen_investor_claimed', actor=actor)
            return [
                *_sync_wallet_packets(mall),
                response(CLAIM_INVESTOR_RSP, struct.pack('>i', 0) + encode_info(st, sv)),
                build_system_chat('已领取「天刀投资人」永久头顶边框装饰道具，请前往背包使用。', server_time=now),
            ]

    if mid == CLAIM_SERVER_PROGRESS_REQ:
        if len(body) != 8:
            return []
        cfg_id, node_index = struct.unpack_from('>ii', body, 0)
        with transaction_lock(store), purchase_save_guard:
            st = _load_role(role_store, actor)
            sv = _load_server(role_store)
            targets = cfg['server_progress_targets']
            bounds = cfg['server_progress_bound_points']
            server_prog = max(sv['server_point_progress'], st['point_progress'])
            if (
                cfg_id != cfg['id']
                or not 0 <= node_index < len(targets)
                or node_index in st['claimed_server_nodes']
                or server_prog < targets[node_index]
            ):
                return [response(CLAIM_SERVER_PROGRESS_RSP, struct.pack('>ii', ERR_GENERIC, node_index) + encode_info(st, sv))]
            reward_bound = bounds[node_index]
            try:
                store.assert_current_save()
                proposed = deepcopy(store.state)
                proposed.wallets['bound_points'] = min(MAX_MONEY, proposed.wallets.get('bound_points', 0) + reward_bound)
                store._commit(proposed)
                mall._restore()
            except (PurchaseError, OSError):
                return [response(CLAIM_SERVER_PROGRESS_RSP, struct.pack('>ii', ERR_GENERIC, node_index) + encode_info(st, sv))]

            st['claimed_server_nodes'] = sorted(set(st['claimed_server_nodes']) | {node_index})
            _atomic_write(_role_path(role_store, actor), st)
            _emit(mall, coordinator, 'jubaopen_server_progress_claimed', actor=actor, node_index=node_index, bound_points=reward_bound)
            return [
                *_sync_wallet_packets(mall),
                response(CLAIM_SERVER_PROGRESS_RSP, struct.pack('>ii', 0, node_index) + encode_info(st, sv)),
            ]

    if mid == OPEN_REQ:
        if len(body) != 4:
            return []
        cfg_id, = struct.unpack_from('>i', body, 0)
        with transaction_lock(store), purchase_save_guard:
            st = _load_role(role_store, actor)
            sv = _load_server(role_store)
            expected_points, _, _ = _compute_progress(st)
            if cfg_id != cfg['id'] or st['opened'] or expected_points <= 0:
                return [response(OPEN_RSP, struct.pack('>i', ERR_GENERIC) + encode_info(st, sv) + struct.pack('>BiQ', 0, 0, 0))]
            # 10% chance of 2x lucky double settlement (开盆夜幸运锦鲤双倍返还)
            won = 1 if randbelow(10) == 0 else 0
            ret_points = expected_points * (2 if won else 1)
            try:
                store.assert_current_save()
                proposed = deepcopy(store.state)
                proposed.wallets['points'] = min(MAX_MONEY, proposed.wallets.get('points', 0) + ret_points)
                store._commit(proposed)
                mall._restore()
            except (PurchaseError, OSError):
                return [response(OPEN_RSP, struct.pack('>i', ERR_GENERIC) + encode_info(st, sv) + struct.pack('>BiQ', 0, 0, 0))]

            st['opened'] = 1
            st['return_points'] = ret_points
            st['lucky_result'] = 2 if won else 1
            _atomic_write(_role_path(role_store, actor), st)
            _emit(mall, coordinator, 'jubaopen_open', actor=actor, won=won, return_points=ret_points)
            return [
                *_sync_wallet_packets(mall),
                response(OPEN_RSP, struct.pack('>i', 0) + encode_info(st, sv) + struct.pack('>BiQ', won, 0, ret_points)),
            ]

    return []
