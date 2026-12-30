"""Original Xinfa2 lock, reset and decompose codecs and offline rules.

Wire numbering follows the ten XINFA2_MSGID_* pairs 0x456c..0x457f:
  0x456c TENGXIN, 0x456e DECOMPOSE, 0x4570 RESET, 0x4572 YANXI_ACTIVATE,
  0x4574 YANXI_BREAKTHROUGH, 0x4576 NINGXIN_SELECT, 0x4578 MILESTONE_CLAIM,
  0x457a CHENGWU, 0x457c LOCK, 0x457e HUAJUAN_COMBINE.
0x457c/0x457d lock (`>iB` new_bag position + lock flag) and 0x456e/0x456f
batch decompose (`>i` count + count * `>i` new_bag positions) were captured
directly from the client session; the other slots follow the same numbering.

Resource rules:
  XinFa2HuajuanTable.m_bAutoLock == TRUE for type-2 (镇派) scrolls, so every
  镇派 derived heart book starts locked=1; the client sends 0x457c with flag 0
  to unlock before research/decompose.
  XinFa2ResetDecomposeTable: reset costs 150305 归照 x1 and returns 100% of
  yanxi materials; decompose removes the book, grants reward 1910184/1910185
  (5 bound 151103/151203 fragments) and returns 100% of yanxi materials.
  Money return rate is 0 for both.
"""
import copy
import struct

from skill_protocol import request_body, response
from xinfa_protocol import info

LOCK_REQ, LOCK_RSP = 0x457c, 0x457d
DECOMPOSE_REQ, DECOMPOSE_RSP = 0x456e, 0x456f
RESET_REQ, RESET_RSP = 0x4570, 0x4571
REQUESTS = frozenset((LOCK_REQ, DECOMPOSE_REQ, RESET_REQ))

REWARD_FRAGMENTS = {1910184: 151103, 1910185: 151203}


def decode_request(mid, inner, actor):
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('Xinfa2 lock/reset/decompose actor mismatch')
    body = request_body(mid, inner)
    if mid == LOCK_REQ:
        if len(body) != 5:
            raise ValueError('Xinfa2 lock request size')
        position, flag = struct.unpack('>iB', body)
        if flag not in (0, 1):
            raise ValueError('Xinfa2 lock flag invalid')
        return dict(mid=mid, action='lock', position=position, lock=flag, instance_uid=0)
    if mid == DECOMPOSE_REQ:
        # Captured from live client traffic: >i count + count * >i new_bag positions.
        if len(body) < 4:
            raise ValueError('Xinfa2 decompose request size')
        count, = struct.unpack_from('>i', body)
        if not 1 <= count <= 256 or len(body) != 4 + 4 * count:
            raise ValueError('Xinfa2 decompose request size')
        positions = list(struct.unpack_from('>' + str(count) + 'i', body, 4))
        if any(pos < 0 for pos in positions):
            raise ValueError('Xinfa2 decompose position invalid')
        return dict(mid=mid, action='decompose', positions=positions,
                    position=positions[0], instance_uid=0, lock=0)
    # Reset carries a new_bag position and optionally the instance UID shown by
    # the client (XYERR_XINFA2_INSTANCE_UID_INVALID guards stale rows).
    if len(body) == 12:
        position, uid = struct.unpack('>iQ', body)
    elif len(body) == 10:
        pos, uid = struct.unpack('>HQ', body)
        position = pos
    elif len(body) == 13:
        position, uid, extra = struct.unpack('>iQB', body)
        if extra not in (0, 1):
            raise ValueError('Xinfa2 reset flag invalid')
    elif len(body) == 16:
        position, uid, extra = struct.unpack('>iQi', body)
        if extra < 0:
            raise ValueError('Xinfa2 reset value invalid')
    elif len(body) == 4:
        position, uid = struct.unpack('>i', body), 0
    elif len(body) == 2:
        position, uid = struct.unpack('>H', body), 0
    else:
        raise ValueError('Xinfa2 reset request size')
    return dict(mid=mid, action='reset', position=position, instance_uid=uid, lock=0)


def lock_response(position, locked, error=0):
    return response(LOCK_RSP, struct.pack('>iiB', error, position, locked))


def reset_response(position, error=0):
    return response(RESET_RSP, struct.pack('>ii', error, position) + bytes(16))


def decompose_response(positions, error=0):
    if isinstance(positions, int):
        positions = [positions]
    return response(DECOMPOSE_RSP,
                    struct.pack('>ii', error, len(positions))
                    + b''.join(struct.pack('>i', pos) for pos in positions))


def failure_response(request, error=-120008):
    pos = request.get('position', 0)
    if request['mid'] == LOCK_REQ:
        return lock_response(pos, 0, error)
    if request['mid'] == DECOMPOSE_REQ:
        positions = request.get('positions') or [pos]
        return decompose_response(positions, error)
    if request['mid'] == RESET_REQ:
        return reset_response(pos, error)
    return []


def _huajuan_type(sid):
    from xinfa_catalog import rows, integer
    found = [integer(r, 'm_nAllowedHuajuanType')
             for r in rows('XinFa2UpgradeTable') if integer(r, 'm_nXinfa2ID') == sid]
    if len(found) != 1 or found[0] not in (1, 2):
        raise ValueError('XYERR_XINFA2_HUAJUAN_TYPE_MISMATCH')
    return found[0]


def _config(huajuan_type):
    from xinfa_catalog import rows, integer
    found = [r for r in rows('XinFa2ResetDecomposeTable')
             if integer(r, 'm_nHuajuanType') == huajuan_type]
    if len(found) != 1:
        raise ValueError('XYERR_XINFA2_RESET_DECOMPOSE_CFG_NOT_FOUND')
    return found[0]


def _yanxi_return(row, rate):
    """Sum the original per-node yanxi item costs for every activated node."""
    from xinfa_catalog import rows, integer
    sid = row['id']
    cycle = row.get('cycle', 0)
    bitmap = row.get('bitmap', [])
    totals = {}
    for source in rows('XinFa2YanxiTable'):
        if integer(source, 'm_nXinfa2ID') != sid:
            continue
        source_cycle = integer(source, 'm_nCycle')
        if source_cycle > cycle:
            continue
        node = integer(source, 'm_nAcupointIdx')
        if source_cycle == cycle and not (node < len(bitmap) and bitmap[node] == 1):
            continue
        tid = integer(source, 'm_nCostItemID')
        count = integer(source, 'm_nCostItemNum')
        if tid and count:
            totals[tid] = totals.get(tid, 0) + count
    if rate != 1:
        from xinfa_catalog import f32
        return {tid: int(f32(f32(count) * f32(rate))) for tid, count in totals.items()
                if int(f32(f32(count) * f32(rate))) > 0}
    return totals


def _equipped_positions(progress, position):
    return [page for page, slots in progress.get('pages_new', {}).items()
            for slot, pos in slots.items() if pos == position]


def _compact_new_bag(progress, removed):
    """Keep new_bag indexes dense after decomposes and shift equipped slots."""
    removed = set(removed)
    old = progress['new_bag']
    new = {}
    remap = {}
    for key in sorted(map(int, old)):
        if key in removed:
            continue
        target = len(new)
        new[str(target)] = old[str(key)]
        remap[key] = target
    progress['new_bag'] = new
    for page, slots in progress.get('pages_new', {}).items():
        progress['pages_new'][page] = {
            slot: remap[pos] for slot, pos in slots.items() if pos in remap
        }


def quote(role, progress, request, wall_now):
    from xinfa_catalog import integer, f32, rows
    new = copy.deepcopy(progress)
    action = request['action']
    bag = new.get('new_bag', {})
    if sorted(map(int, bag)) != list(range(len(bag))):
        raise ValueError('Xinfa2 bag indexes must be dense')
    positions = request.get('positions')
    if positions is None:
        positions = [request['position']]
    if not positions or any(type(pos) is not int or not 0 <= pos < len(bag) for pos in positions):
        raise ValueError('XYERR_XINFA2_SRC_NOT_FOUND')
    positions = list(dict.fromkeys(positions))
    targets = [(pos, bag[str(pos)]) for pos in positions]
    uid = request.get('instance_uid', 0)
    if uid and any(int(row.get('instance_uid', 0)) != uid for _, row in targets):
        raise ValueError('XYERR_XINFA2_INSTANCE_UID_INVALID')
    position = positions[0]
    row = targets[0][1]

    if action == 'lock':
        flag = int(request['lock'])
        if int(row.get('locked', 0)) != flag:
            row['locked'] = flag
            bag[str(position)] = row
        return dict(progress=new, costs={}, materials=[], grants=[],
                    response=lock_response(position, flag),
                    notifications=[info(new)])

    for pos, target in targets:
        if int(target.get('locked', 0)):
            raise ValueError('心法已锁定，请先解锁后再重置或分解')
        if _equipped_positions(new, pos):
            raise ValueError('XYERR_XINFA2_EQUIPPED')

    if action == 'reset':
        cfg = _config(_huajuan_type(row['id']))
        cost_id = integer(cfg, 'm_nResetCostItemID')
        cost_num = integer(cfg, 'm_nResetCostItemNum')
        if not cost_id or cost_num < 1:
            raise ValueError('XYERR_XINFA2_RESET_DECOMPOSE_CFG_NOT_FOUND')
        first = next((r for r in rows('XinFa2YanxiTable')
                      if integer(r, 'm_nXinfa2ID') == row['id']
                      and integer(r, 'm_nCycle') == 1), None)
        if first is None:
            raise ValueError('XYERR_XINFA2_YANXI_CFG_NOT_FOUND')
        returned = _yanxi_return(row, f32(cfg['m_fResetYanxiReturnRate']))
        row['cycle'] = 1
        row['bitmap'] = [0] * (max(integer(r, 'm_nAcupointIdx') for r in rows('XinFa2YanxiTable')
                                   if integer(r, 'm_nXinfa2ID') == row['id']
                                   and integer(r, 'm_nCycle') == 1) + 1)
        bag[str(position)] = row
        return dict(progress=new, costs={}, materials=[dict(template_id=cost_id, count=cost_num)],
                    grants=[dict(template_id=tid, count=count, flags=1)
                            for tid, count in sorted(returned.items())],
                    response=reset_response(position),
                    notifications=[info(new)])

    if action == 'decompose':
        totals = {}
        for _, target in targets:
            cfg = _config(_huajuan_type(target['id']))
            reward_id = integer(cfg, 'm_nDecomposeRewardID')
            fragment = REWARD_FRAGMENTS.get(reward_id)
            if fragment is None:
                raise ValueError('XYERR_XINFA2_RESET_DECOMPOSE_CFG_NOT_FOUND')
            # Original reward pack 1910184/1910185 grants 5 bound fragments.
            totals[fragment] = totals.get(fragment, 0) + 5
            for tid, count in _yanxi_return(target, f32(cfg['m_fDecomposeYanxiReturnRate'])).items():
                totals[tid] = totals.get(tid, 0) + count
        _compact_new_bag(new, set(positions))
        return dict(progress=new, costs={}, materials=[],
                    grants=[dict(template_id=tid, count=count, flags=1)
                            for tid, count in sorted(totals.items()) if count > 0],
                    response=decompose_response(positions),
                    notifications=[info(new)])
    raise ValueError('Unsupported Xinfa2 lock/reset/decompose action')
