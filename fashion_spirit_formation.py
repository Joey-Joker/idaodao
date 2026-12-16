"""聚灵、福灵的原法阵派发和 EventTag 状态。"""
import hashlib
import json
import math
from dataclasses import dataclass
from functools import lru_cache

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import NpcSpawn, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure

JULING = 20200933
FULING = 20201297
REST = 20201299
LEAVE = 20200814
ROOTS = {
    JULING: ((20200941, 20200942, 20200943), 20200934),
    FULING: ((20201308,), 20201298),
    REST: ((20201309,), 20201300),
}
NPC = 20186068
REST_MARKER = 401417
# tablebin_decomp.bin 原NPC记录在1605908917起970字节。
DIGESTS = {
    JULING: '2c27d30b1118041299d54dc53cd1c3b3e8b195193627ca0262d13b9e9c1a6333',
    20200934: 'a9546ff0dd4bb8ac2af9d5118aae0d2fb4d63f114edb590ab0bfd41c441dd6e2',
    20200941: 'c06ed4f107e4ea6cde7a7fc92273fa3c35d24777bae5173b6072d872e632994e',
    20200942: 'ea815711aaee4e04154a57164f497fc2d71ef59e4cf9d6fd9320106e02c3c5d7',
    20200943: 'cf835339c298efce80d03c45d5fc85deed58a59ea85fcb429d587107957d8e6a',
    FULING: '87793a3ba486b016d54cb51b49e59c97018a4ebd49ecbdfcb02a374fe17b0365',
    20201298: '8071001f467551d70df1472566dab31b2263591b74b7ea744e4696dcb60ed6f4',
    REST: '92b98a51cc3c469c8b27f1c6ab8663001bfddcd09ac0e4d98149f060ec4ddd6b',
    20201300: 'ff904e1138afee743898d364a78af928a5d98b045d5b915d12fd3caf0a1d0ac4',
    20201308: 'a7ac438527a9febc47b4dc5d0152fb73f9a9fcb9dde3eeac55044eca1f04c714',
    20201309: 'bd2da0772d21c8603fb19176911f02ed1c54a9b38f981086f14aff89503c320a',
    LEAVE: '9cf7b7afb58cdbe925be5cf3a75c2e99e1e120c3fe8b642fd0d9597b3ae93f5a',
}


@dataclass(frozen=True)
class FormationDraft:
    serial: int
    group: dict
    packets: tuple[bytes, ...]
    terminal: dict
    context: dict


def entry_rows(rows, root):
    chants, effect = ROOTS[root]
    out = {}
    for sid in (root, *chants, effect, *((LEAVE,) if root == REST else ())):
        row = rows[sid]
        raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
        if hashlib.sha256(raw).hexdigest() != DIGESTS[sid]:
            raise ValueError('Original spirit formation skill changed: ' + str(sid))
        out[sid] = dict(row, literal_book_source=True)
    return out


@lru_cache(maxsize=len(ROOTS))
def tag_effect(root):
    from literal_skill_books import material

    # 只在已确认的三个回调内把 EventTag 绑定到服务器刚创建的法阵。
    row = entry_rows(material()['rows'], root)[ROOTS[root][1]]
    frames = []
    for frame in row['functions']['PreCastFunc']['frames']:
        operations = []
        for op in frame['operations']:
            if op['operation_name'] == 'AddBuff':
                source, target, *tail = op['arguments']
                if (source['value'], target['value']) != ('EventSource', 'EventTag'):
                    raise ValueError('Original spirit formation EventTag binding changed')
                op = dict(op, arguments=[source, dict(target, value='EventTarget'), *tail])
            operations.append(op)
        frames.append(dict(frame, operations=operations))
    return dict(row, functions=dict(row['functions'], PreCastFunc=dict(row['functions']['PreCastFunc'], frames=frames)))


def stage(manager, worker, root, row, state, context, direction):
    """准备法阵、姿态及结束权限，提交成功后才发布。"""
    from literal_skill_books import context_now

    scope = context['scope']
    if manager._scope() != scope:
        raise ValueError('Original spirit formation owner scope changed')
    terminal = tag_effect(root)
    context = context_now(terminal, context)
    worker.check(terminal, state, context)
    for frame in terminal['functions']['PreCastFunc']['frames']:
        if (any(op['operation_name'] == 'BlockEvent' for op in frame['operations'])
                and worker.condition(frame['conditions'], state, context)):
            raise ValueError('original_cosmetic_PreCastFunc_blocked')
    recipes = []
    casts, costs = worker.operations(row, 'LogicFunc', state, context, [], on_respawn=recipes.append)
    mode, lifetime, marker = ('0', '0', str(REST_MARKER)) if root == REST else ('1', '30', '0')
    if (costs or casts != [terminal['id']] or recipes != [
        ['EventSource', str(NPC), '8', mode, lifetime, 'EventSource', '0', 'EventSource',
         '0', '0', '0', '-1', '-1', '-1', marker, '0', 'EventSource', '0', '0', 'EventTarget', '0']
    ] or context['literal_logic_casts'] != [(terminal['id'], 0)]):
        raise ValueError('Original spirit formation child dispatch changed')
    serial = manager.serial + 1
    seed = f'spirit-formation:{manager.c.session_nonce}:{scope}:{serial}'.encode()
    actor = (2 << 48) | int.from_bytes(hashlib.sha256(seed).digest()[:6], 'big')
    x, y, z, layer = context['wire_position']
    spawn = build_npc_spawn(NpcSpawn(actor, NPC, x, y, z, layer=layer, name='聚五灵法阵',
        direction=direction, level=90, hp=(1000, 1000), camp=14, nature=3, lord_rid=worker.actor))
    packets = [spawn]
    removals = []
    if root == REST:
        packets.append(build_buff_add(actor, REST_MARKER, actor, 1, 0, run_forever=True))
        removals.append(build_buff_remove(actor, REST_MARKER, 1))
    worker.operations(terminal, 'PreCastFunc', state, dict(context, target=actor), packets)
    effects = state['buffs'].pop(str(actor))
    removals.extend(build_buff_remove(actor, b['id'], b['serial']) for b in effects.values())
    group = dict(scope=scope, actors=(actor,), birth_removals=tuple(removals),
                 tag_effects=effects, until=math.inf if mode == '0' else manager.clock() + int(lifetime),
                 scene_prop=(context['position'], tuple(packets), tuple(removals)))
    if root == REST:
        packets.append(build_skill_change(LEAVE, forget=False, source_type=1))
    return FormationDraft(serial, group, tuple(packets), terminal, context)


def install(manager, root, draft):
    replaced = manager.clear_group(root)
    manager.groups[root] = draft.group
    manager.serial = draft.serial
    manager.share_rest_summon(draft.group)
    return [*replaced, *draft.packets]


def revoke(manager, group):
    if group['scope'] == manager._scope() and not manager.c.active[0].entry_skills.handles(LEAVE):
        return [build_skill_change(LEAVE, forget=True, source_type=1)]
    return []


def preserve_exit(manager, packets):
    """自身暂离先结束时，法阵持有的同一个退出入口仍可用。"""
    group = manager.groups.get(REST)
    if group is None or group['scope'] != manager._scope():
        return packets
    forget = build_skill_change(LEAVE, forget=True, source_type=1)
    return [packet for packet in packets if packet != forget]


def leave(manager, packet):
    from copy import copy

    group = manager.groups.get(REST)
    if group is None:
        return None
    scope = manager._scope()
    if group['scope'] != scope or int.from_bytes(packet[16:24], 'big') != scope[0]:
        return []
    entry = manager.c.active[0].entry_skills
    if entry.handles(LEAVE):
        return None
    try:
        request = decode_cast_request(packet)
    except ValueError:
        return []
    flow = request['request_flow']
    key = (scope, LEAVE, flow)
    if key in manager.seen:
        return []
    if (REST not in entry.profile.get('_literal_book_skills', ())
            or manager.c.active[2].store.state.powers[0][0] <= 0
            or manager.c.active[2].store.state.travel['pending'] is not None):
        return [build_cast_failure(LEAVE, flow)]
    actor, = group['actors']
    worker = copy(entry)
    worker.actor = actor
    row = worker.row(LEAVE)
    state = dict(buffs={str(actor): dict(group['tag_effects'])})
    context = dict(target=actor, literal_book_root=REST)
    worker.check(row, state, context)
    removed = []
    worker.operations(row, 'LogicFunc', state, context, removed)
    group['birth_removals'] = tuple(packet for packet in group['birth_removals'] if packet not in removed)
    manager.seen[key] = True
    if len(manager.seen) > 256:
        manager.seen.pop(next(iter(manager.seen)))
    return [build_cast_visual_probe(LEAVE, actor, flow, routine=0x101), *removed, *manager.clear_group(REST)]
