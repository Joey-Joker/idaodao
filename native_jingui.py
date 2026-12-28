"""Native 游侠寻珍 · 寻珍/珍品洛阳铲 protocol (QSUIRangerLotteryPanel, 0x8d05..0x8d10).

Binary-verified against WeGame 2026-12-28 DX12 (stJingui_cs_pkg):
- 0x8d05 CS_MSGID_JINGUI_DATA_REQ      (C->S): >i iReserve
- 0x8d06 CS_MSGID_JINGUI_DATA_RSP      (S->C): >i iRet + stJinguiData
- 0x8d07 CS_MSGID_JINGUI_DRAW_REQ      (C->S): >ii (iDraw_count, iItem_id)
- 0x8d08 CS_MSGID_JINGUI_DRAW_RSP      (S->C): >ii (iRet, iResult_num) + iResult_num*>i + stJinguiData
- 0x8d0b CS_MSGID_JINGUI_RECORD_REQ    (C->S): >i iStart_index
- 0x8d0c CS_MSGID_JINGUI_RECORD_RSP    (S->C): >iiii (iRet, iStart_index, iTotal_count, iList_data_num) + N*>iii
- 0x8d0d CS_MSGID_JINGUI_LIST_REQ      (C->S): >ii (iSvr_id, iStart_index)
- 0x8d0e CS_MSGID_JINGUI_LIST_RSP      (S->C): >iiiii (iRet, iSvr_id, iStart_index, iTotal_count, iList_data_num) + N*stJinguiListItem
- 0x8d0f CS_MSGID_JINGUI_BROADCAST_REQ (C->S): >i iAfter_seq
- 0x8d10 CS_MSGID_JINGUI_BROADCAST_RSP (S->C): >iiii (iRet, iMin_seq, iMax_seq, iList_num) + N*(>ii, tdr_str, >ii)
"""
from copy import deepcopy
from functools import cache
import json
import os
from pathlib import Path
import secrets
import struct
import tempfile

from native_items import response
from native_jubaopen import encode_tdr_str
from native_purchase_store import (
    Offer,
    PurchaseError,
    purchase_save_guard,
    transaction_lock,
)
from native_system_chat import build_system_chat
from skill_protocol import request_body

DATA_REQ, DATA_RSP = 0x8d05, 0x8d06
DRAW_REQ, DRAW_RSP = 0x8d07, 0x8d08
RECORD_REQ, RECORD_RSP = 0x8d0b, 0x8d0c
LIST_REQ, LIST_RSP = 0x8d0d, 0x8d0e
BROADCAST_REQ, BROADCAST_RSP = 0x8d0f, 0x8d10

REQUESTS = (DATA_REQ, DRAW_REQ, RECORD_REQ, LIST_REQ, BROADCAST_REQ)

ERR_GENERIC = -120008
ERR_DIANQUAN_NOT_ENOUGH = -120008
DEFAULT_CFG_ID = 1
SCHEMA = 'tianya-offline-jingui'
SERVER_SCHEMA = 'tianya-offline-jingui-server'
CONFIG_PATH = Path(__file__).resolve().parent / 'static/activities_1228.json'

# Realistic offline shared pool capacities per group_id (cfg_id=1: groups 101..120).
# Preserves all 20 official groups from JinguiRewardTable.xml with generous top-prize stock.
GROUP_TOTALS = {
    101: 3,     # 大悲赋典注×15 (super)
    102: 10,    # 大悲赋典注×5
    103: 5,     # 缘材·镇派×5 (super)
    104: 20,    # 大悲赋典注×3
    105: 50,    # 大悲赋典注×1
    106: 30,    # 缘材·镇派×1
    107: 120,   # 珍品洛阳铲×1 (2100125)
    108: 5,     # 衍心注解×1000
    109: 10,    # 衍心注解×500
    110: 20,    # 衍心注解×250
    111: 40,    # 衍心注解×100
    112: 80,    # 衍心注解×75
    113: 120,   # 衍心注解×50
    114: 200,   # 衍心注解×25
    115: 300,   # 衍心注解×15
    116: 450,   # 衍心注解×10
    117: 600,   # 衍心注解×5
    118: 800,   # 衍心注解×3
    119: 1000,  # 衍心注解×2
    120: 1137,  # 衍心注解×1
}


@cache
def config():
    doc = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    jg = doc['jingui']
    cfg = jg['cfgs'][str(DEFAULT_CFG_ID)]
    regions = jg['regions']
    rewards = [r for r in jg['rewards'] if r['cfg_id'] == DEFAULT_CFG_ID]
    by_group = {}
    for r in rewards:
        by_group.setdefault(r['group_id'], []).append(r)
    by_id = {r['id']: r for r in rewards}
    groups_ordered = sorted(by_group.keys())
    return {
        'cfg': cfg,
        'regions': regions,
        'region_ids': [r['id'] for r in regions],
        'rewards': rewards,
        'by_group': by_group,
        'by_id': by_id,
        'groups': groups_ordered,
    }


def _role_path(role_store, actor: int) -> Path:
    return Path(role_store).parent / f'role_jingui_{actor}.json'


def _server_path(role_store) -> Path:
    return Path(role_store).parent / 'server_jingui.json'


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
    return {
        'schema': SCHEMA,
        'version': 1,
        'actor': actor,
        'records': [],
    }


def _default_server_state() -> dict:
    meta = config()
    groups = {}
    for gid in meta['groups']:
        groups[str(gid)] = {
            'draw_cnt': 0,
            'total': GROUP_TOTALS.get(gid, 100),
            'winners': [],
        }
    return {
        'schema': SERVER_SCHEMA,
        'version': 1,
        'cfg_id': DEFAULT_CFG_ID,
        'groups': groups,
        'region_top_hits': {str(rid): 0 for rid in meta['region_ids']},
        'broadcast_seq': 0,
        'broadcasts': [],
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
    base['records'] = list(base.get('records') or [])[-500:]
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
    meta = config()
    groups = base.setdefault('groups', {})
    for gid in meta['groups']:
        key = str(gid)
        if key not in groups:
            groups[key] = {'draw_cnt': 0, 'total': GROUP_TOTALS.get(gid, 100), 'winners': []}
    rth = base.setdefault('region_top_hits', {})
    for rid in meta['region_ids']:
        rth.setdefault(str(rid), 0)
    base['broadcasts'] = list(base.get('broadcasts') or [])[-200:]
    return base


def _encode_list_item(group_id: int, gstate: dict) -> bytes:
    """Encode stJinguiListItem (binary-verified against 0x148c9c0)."""
    winners = gstate.get('winners', [])[-100:]
    parts = [struct.pack('>iiii', group_id, int(gstate['draw_cnt']), int(gstate['total']), len(winners))]
    for w in winners:
        parts.append(struct.pack('>Qii', int(w['actor_rid']), int(w['draw_time']), int(w['item_id'])))
        parts.append(encode_tdr_str(w.get('actor_name', ''), 32))
    return b''.join(parts)


def encode_data(server_state: dict, now: int, *, ticket_cnt: int = 0) -> bytes:
    """Encode stJinguiData (binary-verified against 0x148d390)."""
    meta = config()
    cfg = meta['cfg']
    groups = server_state['groups']
    total_cnt = sum(int(groups[str(g)]['total']) for g in meta['groups'])
    draw_cnt = sum(int(groups[str(g)]['draw_cnt']) for g in meta['groups'])
    start_time = max(1, int(now) - 3600)
    end_time = int(now) + 30 * 86400
    super_ids = cfg['super_reward_ids'][:2]

    parts = [struct.pack('>iiiiii', cfg['id'], start_time, end_time, total_cnt, draw_cnt, len(super_ids))]
    for gid in super_ids:
        parts.append(_encode_list_item(gid, groups[str(gid)]))

    region_ids = meta['region_ids'][:5]
    parts.append(struct.pack('>i', len(region_ids)))
    rth = server_state['region_top_hits']
    for rid in region_ids:
        parts.append(struct.pack('>ii', rid, int(rth.get(str(rid), 0))))
    parts.append(struct.pack('>i', max(0, int(ticket_cnt))))
    return b''.join(parts)


def sync_packet(role_store, now: int) -> bytes:
    """Build an unsolicited 0x8d06 DATA_RSP packet so the client shows the HUD entrance button."""
    sv = _load_server(role_store)
    return response(DATA_RSP, struct.pack('>i', 0) + encode_data(sv, now))


def _pick_group(server_state: dict, randbelow) -> int:
    meta = config()
    groups = server_state['groups']
    # If pool is completely exhausted, reset counts for endless offline play
    remaining = [(gid, max(0, int(groups[str(gid)]['total']) - int(groups[str(gid)]['draw_cnt']))) for gid in meta['groups']]
    total_rem = sum(rem for _, rem in remaining)
    if total_rem <= 0:
        for gid in meta['groups']:
            groups[str(gid)]['draw_cnt'] = 0
        remaining = [(gid, int(groups[str(gid)]['total'])) for gid in meta['groups']]
        total_rem = sum(rem for _, rem in remaining)
    roll = randbelow(total_rem)
    acc = 0
    for gid, rem in remaining:
        if rem <= 0:
            continue
        acc += rem
        if roll < acc:
            return gid
    return meta['groups'][-1]


def _emit(mall, coordinator, event, **fields):
    fn = getattr(mall, 'emit', None) or getattr(coordinator, 'emit', None)
    if callable(fn):
        fn(event, **fields)


def handle(mid, inner, coordinator, randbelow=secrets.randbelow):
    """Handle all CS_MSGID_JINGUI_* requests (0x8d05..0x8d10)."""
    role = coordinator.role
    if mid not in REQUESTS or role is None or not coordinator.active:
        return []
    actor = role['actor_id']
    try:
        if len(inner) < 28 or struct.unpack_from('>Q', inner, 16)[0] not in (0, actor):
            raise ValueError('jingui actor mismatch')
        body = request_body(mid, inner)
    except ValueError:
        return []

    mall = coordinator.active[2]
    store = mall.store
    role_store = coordinator.roles.face.path
    meta = config()
    cfg = meta['cfg']
    now = int(store.wall_clock())

    if mid == DATA_REQ:
        if len(body) != 4:
            return []
        sv = _load_server(role_store)
        return [response(DATA_RSP, struct.pack('>i', 0) + encode_data(sv, now))]

    if mid == DRAW_REQ:
        if len(body) != 8:
            return []
        draw_count, region_id = struct.unpack_from('>ii', body, 0)
        with transaction_lock(store), purchase_save_guard:
            sv = _load_server(role_store)
            st = _load_role(role_store, actor)
            if not 1 <= draw_count <= 10 or region_id not in meta['region_ids']:
                return [response(DRAW_RSP, struct.pack('>ii', ERR_GENERIC, 0) + encode_data(sv, now))]
            cost = cfg['draw_cost_dianquan'] * draw_count
            try:
                store.assert_current_save()
                proposed = deepcopy(store.state)
                if proposed.wallets.get('points', 0) < cost:
                    return [
                        response(DRAW_RSP, struct.pack('>ii', ERR_DIANQUAN_NOT_ENOUGH, 0) + encode_data(sv, now)),
                        build_system_chat(f'点券不足，本次寻珍需要 {cost} 点券。', server_time=now),
                    ]
                proposed.wallets['points'] -= cost
                drawn_ids = []
                drawn_rows = []
                for step in range(draw_count):
                    gid = _pick_group(sv, randbelow)
                    candidates = meta['by_group'][gid]
                    row = candidates[randbelow(len(candidates))]
                    drawn_ids.append(row['id'])
                    drawn_rows.append(row)
                    gstate = sv['groups'][str(gid)]
                    gstate['draw_cnt'] += 1
                    if row['is_top_reward']:
                        gstate['winners'].append({
                            'actor_rid': actor,
                            'actor_name': role['name'],
                            'draw_time': now,
                            'item_id': region_id,
                        })
                        if len(gstate['winners']) > 100:
                            del gstate['winners'][:-100]
                        sv['region_top_hits'][str(region_id)] = int(sv['region_top_hits'].get(str(region_id), 0)) + 1
                    if row['notice_level'] != 'RES_JINGUI_NOTICE_NONE':
                        sv['broadcast_seq'] += 1
                        sv['broadcasts'].append({
                            'seq': sv['broadcast_seq'],
                            'svr_id': 1,
                            'actor_name': role['name'],
                            'reward_id': row['id'],
                            'item_id': region_id,
                        })
                    for gi, grant in enumerate(row['grants']):
                        offer = Offer(
                            f'jingui.draw.{now}.{step}.{gi}.{grant["template_id"]}',
                            grant['template_id'],
                            grant['count'],
                            'bound_points',
                            0,
                            grant['bound'],
                        )
                        store._offer(offer)
                        store._deliver(proposed, offer, 1)
                store._commit(proposed)
                mall._restore()
            except (PurchaseError, OSError) as err:
                _emit(mall, coordinator, 'jingui_draw_rejected', actor=actor, draw_count=draw_count, region_id=region_id, reason=str(err))
                return [response(DRAW_RSP, struct.pack('>ii', ERR_GENERIC, 0) + encode_data(sv, now))]

            for row in drawn_rows:
                st['records'].insert(0, {
                    'reward_id': row['id'],
                    'draw_time': now,
                    'item_id': region_id,
                })
            del st['records'][500:]
            del sv['broadcasts'][:-200]
            _atomic_write(_role_path(role_store, actor), st)
            _atomic_write(_server_path(role_store), sv)
            _emit(mall, coordinator, 'jingui_draw', actor=actor, region_id=region_id, count=draw_count, rewards=drawn_ids)
            body_out = struct.pack(f'>ii{len(drawn_ids)}i', 0, len(drawn_ids), *drawn_ids) + encode_data(sv, now)
            return [
                *mall.snapshot_packets(),
                mall.account(),
                mall.money(),
                response(DRAW_RSP, body_out),
            ]

    if mid == RECORD_REQ:
        if len(body) != 4:
            return []
        start_index, = struct.unpack_from('>i', body, 0)
        st = _load_role(role_store, actor)
        records = st['records']
        total = len(records)
        sidx = max(0, start_index)
        page = records[sidx:sidx + 20]
        parts = [struct.pack('>iiii', 0, sidx, total, len(page))]
        for r in page:
            parts.append(struct.pack('>iii', int(r['reward_id']), int(r['draw_time']), int(r['item_id'])))
        return [response(RECORD_RSP, b''.join(parts))]

    if mid == LIST_REQ:
        if len(body) != 8:
            return []
        svr_id, start_index = struct.unpack_from('>ii', body, 0)
        sv = _load_server(role_store)
        all_groups = meta['groups']
        total = len(all_groups)
        sidx = max(0, start_index)
        page_groups = all_groups[sidx:sidx + 25]
        parts = [struct.pack('>iiiii', 0, svr_id, sidx, total, len(page_groups))]
        for gid in page_groups:
            parts.append(_encode_list_item(gid, sv['groups'][str(gid)]))
        return [response(LIST_RSP, b''.join(parts))]

    if mid == BROADCAST_REQ:
        if len(body) != 4:
            return []
        after_seq, = struct.unpack_from('>i', body, 0)
        sv = _load_server(role_store)
        bcast = [b for b in sv['broadcasts'] if int(b['seq']) > after_seq][-50:]
        min_seq = int(bcast[0]['seq']) if bcast else after_seq
        max_seq = int(sv['broadcast_seq'])
        parts = [struct.pack('>iiii', 0, min_seq, max_seq, len(bcast))]
        for b in bcast:
            parts.append(struct.pack('>ii', int(b['seq']), int(b.get('svr_id', 1))))
            parts.append(encode_tdr_str(b.get('actor_name', ''), 32))
            parts.append(struct.pack('>ii', int(b['reward_id']), int(b['item_id'])))
        return [response(BROADCAST_RSP, b''.join(parts))]

    return []
