"""东陵羽林宫原生消息结构。"""
import struct

from static.dungeons.entry_protocol import _request
from yulingong_catalog import node_at, node_status

QUERY = 0x4395
QUERY_REPLY = 0x4396
RECON = 0x4397
RECON_REPLY = 0x4398
CHALLENGE = 0x4399
CHALLENGE_REPLY = 0x439A
FINISH = 0x439B
QUIT = 0x439C
QUIT_REPLY = 0x439D
FORGE_DATA = 0x43E3
FORGE_DO = 0x43E4
FORGE_SAVE = 0x43E6
SMELTER_REQUESTS = frozenset((FORGE_DO, FORGE_SAVE))
IMPRINT_GET = 0x43B1
IMPRINT_SELECT = 0x43B3
IMPRINT_RESET = 0x43B5
IMPRINT_REQUESTS = frozenset((IMPRINT_GET, IMPRINT_SELECT, IMPRINT_RESET))
REQUESTS = frozenset((QUERY, RECON, CHALLENGE, QUIT, *SMELTER_REQUESTS, *IMPRINT_REQUESTS))


def decode(data, mid, actor):
    # Native UI request coordinates are zero-based; catalog positions are one-based.
    if mid == QUERY:
        return {'level': struct.unpack('>i', _request(data, mid, actor, 4))[0]}
    if mid == RECON:
        level, camp_pos, node_pos = struct.unpack('>3i', _request(data, mid, actor, 12))
        return dict(level=level, camp_pos=camp_pos + 1, node_pos=node_pos + 1)
    if mid == CHALLENGE:
        level, camp_pos, node_pos, double_drop, training = struct.unpack(
            '>4iB', _request(data, mid, actor, 17))
        if training not in (0, 1):
            raise ValueError('东陵羽林宫训练模式标记错误')
        return dict(level=level, camp_pos=camp_pos + 1, node_pos=node_pos + 1,
                    double_drop=double_drop, training=bool(training))
    if mid == QUIT:
        return {'reserved': struct.unpack('>i', _request(data, mid, actor, 4))[0]}
    if mid == FORGE_DO:
        bag_type, bag_pos, forge_type, target_attr = struct.unpack(
            '>iiBi', _request(data, mid, actor, 13))
        return dict(bag_type=bag_type, bag_pos=bag_pos,
                    forge_type=forge_type, target_attr=target_attr)
    if mid == FORGE_SAVE:
        bag_type, bag_pos, is_save = struct.unpack('>iiB', _request(data, mid, actor, 9))
        if is_save not in (0, 1):
            raise ValueError('战牌冶炼保存标记错误')
        return dict(bag_type=bag_type, bag_pos=bag_pos, is_save=bool(is_save))
    if mid == IMPRINT_GET or mid == IMPRINT_RESET:
        level, camp_pos = struct.unpack('>2i', _request(data, mid, actor, 8))
        return dict(level=level, camp_pos=camp_pos)
    if mid == IMPRINT_SELECT:
        level, camp_pos, index = struct.unpack('>3i', _request(data, mid, actor, 12))
        return dict(level=level, camp_pos=camp_pos, index=index)
    raise ValueError('未知东陵羽林宫请求')


def packet(mid, body):
    return struct.pack('>III', 12 + len(body), mid, mid) + body


def challenge_request(actor, level, camp_pos, node_pos, double_drop=0, training=False):
    if type(actor) is not int or not 0 < actor < 2**64:
        raise ValueError('Owned Yulingong actor required')
    if any(type(value) is not int for value in (level, camp_pos, node_pos, double_drop)):
        raise ValueError('Yulingong challenge fields must be integers')
    if type(training) is not bool or not 1 <= level < 2**31 or not 1 <= camp_pos <= 6 or not 1 <= node_pos <= 5 or double_drop not in (0, 1):
        raise ValueError('Yulingong challenge fields are outside the native request range')
    body = struct.pack('>4iB', level, camp_pos - 1, node_pos - 1, double_drop, training)
    return struct.pack('>IIIIQI', 28 + len(body), CHALLENGE, 0, 0, actor, CHALLENGE) + body


def _ints(values):
    return struct.pack('>' + 'i' * len(values), *values)


def smelt_result(ret, guid, bag_type, bag_pos, success=True):
    return packet(FORGE_DO + 1, struct.pack('>iBQii', ret, success, guid, bag_type, bag_pos))


def save_result(ret, guid, bag_type, bag_pos):
    return packet(FORGE_SAVE + 1, struct.pack('>iQii', ret, guid, bag_type, bag_pos))


def smelter_rejected(mid):
    # 完整失败体仍包含成功字段；非零iRet使历史接收器提前转入错误入口。
    if mid == FORGE_DO:
        return smelt_result(-1, 0, 0, 0, success=False)
    if mid == FORGE_SAVE:
        return save_result(-1, 0, 0, 0)
    raise ValueError('未知战牌冶炼请求')


def imprint_result(mid, req, result):
    values = [req['level'], req['camp_pos']]
    if mid == IMPRINT_GET:
        candidates = result['candidates']
        if len(candidates) > 3 or any(len(pair) != 2 for pair in candidates):
            raise ValueError('羽林宫印记候选超出客户端协议')
        values.extend((0, len(candidates)))
        values.extend(value for pair in candidates for value in pair)
    elif mid == IMPRINT_SELECT:
        pair = result['pair']
        if len(pair) != 2:
            raise ValueError('羽林宫印记项必须包含两个整数')
        values.extend((req['index'], 0, *pair))
    elif mid == IMPRINT_RESET:
        values.append(0)
    else:
        raise ValueError('未知羽林宫印记请求')
    return packet(mid + 1, _ints(values))


def imprint_rejected(mid, request):
    values = [request['level'], request['camp_pos']]
    if mid == IMPRINT_SELECT:
        values.append(request['index'])
    values.append(-1)
    # 原 encoder 在业务失败时仍编码完整候选数量或印记项。
    if mid == IMPRINT_GET:
        values.append(0)
    elif mid == IMPRINT_SELECT:
        values.extend((0, 0))
    return packet(mid + 1, _ints(values))


def _node(status, challenge_cnt, quality, affixes=(), *, highest_score=0, boss_value=0):
    if len(affixes) > 40:
        raise ValueError('羽林宫节点词缀超过客户端协议上限')
    return _ints((status, challenge_cnt, quality, len(affixes), *affixes, highest_score, boss_value))


def _camp(nodes, imprint_num, imprints, selected, candidates):
    # 0x0390d640：节点与印记计数独立，临时候选无计数且固定三项。
    if len(nodes) > 5 or len(imprints) > 9 or len(candidates) != 3:
        raise ValueError('羽林宫营地数组长度超出客户端协议')
    body = _ints((len(nodes),)) + b''.join(nodes)
    body += _ints((imprint_num, len(imprints)))
    body += b''.join(_ints(pair) for pair in imprints)
    body += _ints((selected,)) + b''.join(_ints(pair) for pair in candidates)
    return body


def _challenge_count(route_id, camp_pos, node_pos, info, local):
    count = info['attempts'] if info is not None else 0
    cycle = local.get('cycles', {}).get(str(route_id)) if local is not None else None
    node = node_at(route_id, camp_pos, node_pos)
    if cycle is not None and node is not None and int(node['Cnt']) > 0:
        from yulingong_cycles import FAILURE_LIMIT
        count = FAILURE_LIMIT - cycle['boss_failures'].get(str(node['Id']), 0)
    return count


def _map_info(route_id, slots, cleared_nodes, local=None):
    camps = []
    local_nodes = local['nodes'] if local is not None else {}
    local_camps = local['camps'] if local is not None else {}
    cycle = local.get('cycles', {}).get(str(route_id)) if local is not None else None
    round_nodes = cycle['cleared_nodes'] if cycle is not None else None
    for camp_pos in range(1, 7):
        camp_slots = slots[(camp_pos - 1) * 5:camp_pos * 5]
        count = max((index + 1 for index, node in enumerate(camp_slots) if node), default=0)
        nodes = []
        for node_pos, node in enumerate(camp_slots[:count], 1):
            if not node:
                nodes.append(_node(0, 0, 0))
                continue
            info = local_nodes.get(str(node))
            status = node_status(route_id, camp_pos, node_pos, cleared_nodes, round_nodes=round_nodes)
            count = _challenge_count(route_id, camp_pos, node_pos, info, local)
            final = local.get('final', {}).get(f'{route_id}:{node}') if local is not None else None
            if final is not None:
                nodes.append(_node(status, count, 0, final['affixes'],
                                   highest_score=final['highest_score'], boss_value=final['boss_value']))
            else:
                nodes.append(_node(status, count, info['quality'], info['affixes'])
                             if info is not None else _node(status, count, 0))
        camp = local_camps.get(f'{route_id}:{camp_pos - 1}')
        if camp is None:
            camps.append(_camp(nodes, 0, (), 0, ((0, 0),) * 3))
        else:
            candidates = camp['candidates']
            if len(candidates) > 3:
                raise ValueError('羽林宫印记候选超出客户端协议')
            padded = tuple(candidates) + ((0, 0),) * (3 - len(candidates))
            # 本地规则：已购买数量含一组待选；spent是费用，不作为印记数量。
            purchased = len(camp['imprints']) + int(bool(candidates))
            camps.append(_camp(nodes, purchased, camp['imprints'], camp['selected'], padded))
    body = _ints((route_id, len(camps))) + b''.join(camps)
    body += _ints((0,))
    return body


def query(route_id, route_level, cleared_nodes, stamina, slots, master_node_ids,
          *, forge_level=0, forge_score=0, local=None):
    """Serialize a compact process snapshot; all variable sections are count-prefixed."""
    passed = [int(any(node in cleared_nodes for node in ids)) for ids in master_node_ids]
    if len(passed) > 20:
        raise ValueError('羽林宫层数超过客户端协议上限')
    passed_count = max((index + 1 for index, value in enumerate(passed) if value), default=0)
    body = _ints((route_level, passed_count)) + _ints(passed[:route_level])
    body += _map_info(route_id, slots, set(cleared_nodes), local)
    season = local.get('season') if local is not None else None
    rewarded = int(season is not None and 'claim' in season['claims'])
    body += _ints((stamina, rewarded, 0, 0))
    # stForge_data: two integers, byte, uint64, two integers, then two
    # parallel integer arrays sharing a byte count (maximum four entries).
    body += forge_data(forge_level, forge_score, forge=local['forge'] if local is not None else None)[12:]
    return packet(QUERY_REPLY, body)


def forge_data(level, total_score, *, forge=None):
    pending = forge['pending'] if forge is not None else None
    if pending is None:
        body = struct.pack('>iiBQiiB', level, total_score, 0, 0, 0, 0, 0)
    else:
        attributes = (sorted(pending['attributes'].items(), key=lambda pair: int(pair[0]))
                      if pending['forge_type'] == 3 else ())
        if len(attributes) > 4:
            raise ValueError('羽林宫冶炼候选属性超过4项')
        body = struct.pack('>iiBQiiB', level, total_score, pending['forge_type'], pending['guid'],
                           pending['target_attr'], pending['value'], len(attributes))
        body += _ints([int(attr) for attr, _ in attributes])
        body += _ints([tier for _, tier in attributes])
    return packet(FORGE_DATA, body)


def recon(level, camp_pos, node_pos, node_id, cleared, *, code=0, info=None, local=None):
    if code:
        node = _node(0, 0, 0)
    else:
        cycle = local.get('cycles', {}).get(str(level)) if local is not None else None
        round_nodes = cycle['cleared_nodes'] if cycle is not None else None
        status = node_status(level, camp_pos, node_pos, cleared, round_nodes=round_nodes)
        count = _challenge_count(level, camp_pos, node_pos, info, local)
        node = (_node(status, count, info['quality'], info['affixes'])
                if info is not None else _node(status, count, 0))
    # Public helpers receive catalog coordinates and serialize native UI coordinates.
    return packet(RECON_REPLY, _ints((level, camp_pos - 1, node_pos - 1, code)) + node)


def challenge_reply(level, camp_pos, node_pos, code, actor):
    return packet(CHALLENGE_REPLY, struct.pack('>4iQ', level, camp_pos - 1, node_pos - 1, code, actor))


def finished(level, camp_pos, node_pos, won, elapsed, kills, double_drop, training):
    return packet(FINISH, struct.pack('>7iB', level, camp_pos - 1, node_pos - 1, int(won),
                                      elapsed, kills, double_drop, int(training)))


def quit_reply(code=0):
    return packet(QUIT_REPLY, struct.pack('>i', code))
