"""种相思的原召树、靠树及源状态。"""
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math

from cooldown_protocol import CooldownRow, build_cooldown_instance
from native_buff_protocol import build_buff_remove
from native_skill_cooldowns import build_skill_cooldown
from skill_protocol import build_cast_visual_probe, decode_cast_request
from world_mob_combat import request_target

ROOT = 20162022
LEAN = 20162023
TRANSFER = 20162026
NPC = 20161005
BIRTH = 300040
POSE = 300037
PERMITS = (400042, 400044)
NPC_MARKS = (300100, 300101, 300102)
NAME = '种相思'
POLICY = 'original Xiangsi tree, EventTag and paired actions'
TREE_BINDING = 'xiangsi_tree'
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/xiangsi_original_actions.json'


@lru_cache(maxsize=1)
def original():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '4a2ab97c8fac2ddefe58bc795c7a633263cf6d1a6a84b0774ef09d7504917d93':
        raise ValueError('Original Xiangsi actions changed')
    return json.loads(raw)


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    row = books()['rows'][ROOT]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != '6392c64ed8787d2b8c08767c03e814770ec7d5a8367ed3ac78871706a255a9c1':
        raise ValueError('Original Xiangsi tree summon changed')
    # 原NPC的DeadEvent通过300040记录的EventTag清除种树角色的两枚许可。
    template = dict(name='相思树', level=90, hp=(1000, 1000), camp=14, nature=3,
                    buffs=(BIRTH,), permanent_buffs=(BIRTH,), owner_sources=(BIRTH,))
    return dict(root=dict(row, literal_book_source=True), name=NAME, parents=(NPC,), children=(),
                lease_ms=120000, templates={NPC: template}, remove_birth_on_leave=True, policy=POLICY)


def cooldown(manager, actor, spell):
    remaining = math.ceil((manager.cooldowns.get((actor, spell), 0) - manager.clock()) * 1000)
    if remaining <= 0:
        return None
    source = binding(spell)
    total = source['native_cd_ms']
    return build_skill_cooldown(source, remaining_ms=min(remaining, total))


def binding(spell):
    total = int(original()['actions'][str(spell)]['row']['cdLength'])
    return dict(id=spell, cd_id=spell, native_cd_ms=total, groups=[dict(id=0, duration_ms=1000., factor=1.)])


def permit(state, actor, buff, now):
    row = state['buffs'].get(str(actor), {}).get(str(buff))
    if (row is not None and row['until'] > now and TREE_BINDING in row
            and row.get('literal_book_anchor') == ROOT
            and row.get('literal_book_source') in ((ROOT, TRANSFER) if buff == PERMITS[0] else (ROOT,))):
        return row
    return None


def transfer_tree(source):
    registry = source.service.registry
    row = permit(source.state, source.lease.actor, PERMITS[1], registry.clock())
    if row is not None:
        actor = row[TREE_BINDING]
        bound = registry.xiangsi.live(actor)
        if bound is not None and bound[0] is source.lease and bound[1]['scope'] == source.context['scope']:
            return actor
    raise ValueError('邀缘至的相思树或许可已失效')


def expire_marks(group, now):
    actor, = group['actors']
    marks = group['xiangsi']['marks']
    packets = []
    for key, row in tuple(marks.items()):
        if now >= row['until']:
            del marks[key]
            packets.append(build_buff_remove(actor, row['id'], row['serial']))
    return packets


def lean(manager, packet, scope, flow):
    team = manager._online_team()
    with team.registry.lock if team is not None else nullcontext():
        return _lean(manager, packet, scope, flow, team)


def _lean(manager, packet, scope, flow, team):
    from literal_skill_books import before_cast
    from native_fashion_summons import prepare_cast_state

    store = manager.c.active[2].store
    entry = manager.c.active[0].entry_skills
    request = decode_cast_request(packet)
    tree = request_target(request)
    explicit = int(request['target_raw'], 16) if request['target_type'] in (1, 5) else 0
    direction = request['caster_direction']
    group = manager.groups.get(ROOT)
    now = manager.clock()
    own_tree = group is not None and group['scope'] == scope and group['actors'] == (tree,)
    trees = team.registry.xiangsi if team is not None else None
    if not own_tree:
        group = trees.select(team.lease, scope, tree) if trees is not None else None
    if (group is None or now >= group['until'] or not math.isfinite(direction)
            or request['target_type'] in (2, 4, 7) or explicit not in (0, tree)):
        raise ValueError('请选择本次召出的相思树')
    owned = group['xiangsi']
    if (not store.state.powers[0][0] or store.state.travel['pending'] is not None
            or own_tree and (owned['entry'] is not entry or owned['store'] is not store
                             or owned['sender'] is not manager.terrain.sender)):
        raise ValueError('相思树所属角色或场景已改变')
    if any(now < manager.cooldowns.get((entry.actor, skill), 0) for skill in (0, LEAN)):
        raise ValueError('靠树动作尚在冷却')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    native = sample.get('native_status', {}).get('battle', {}) if sample else {}
    if (native.get('known') is not True or sample['position'][3] != owned['layer']
            or math.dist(sample['physical_position'], owned['position']) > 700):
        raise ValueError('请靠近相思树')
    row = original()['actions'][str(LEAN)]['row']
    context = dict(scope=scope, literal_book_root=ROOT, target=tree, target_is_player=False, xiangsi_lean=True,
                   battle=native['value'], powers=store.state.powers)
    before = entry.fresh_state(scope)
    allowed = permit(before, entry.actor, PERMITS[0], now)
    if allowed is None or allowed[TREE_BINDING] != tree:
        raise ValueError('靠树许可与当前相思树不符')
    previous_pose = before['buffs'].get(str(entry.actor), {}).get(str(POSE))
    marks = {key: copy.deepcopy(value) for key, value in owned['marks'].items() if value['until'] > now}
    before['buffs'][str(tree)] = marks
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    state, serial, status = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT, target=tree)
    state['buffs'][str(tree)] = marks
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    worker.operations(row, 'LogicFunc', state, context, status)
    pose = state['buffs'].get(str(entry.actor), {}).get(str(POSE))
    if pose is None or pose['source'] != tree or pose == previous_pose:
        raise ValueError('当前无法使用靠树姿态')
    state['version'] += 1
    marks = state['buffs'].pop(str(tree))
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    owned['marks'] = marks
    now = manager.clock()
    manager.cooldowns[(entry.actor, LEAN)] = now + row['cdLength'] / 1000
    manager.cooldowns[(entry.actor, 0)] = now + 1
    manager.performance_gcd = (entry.actor, now + 1, 1000)
    visual = build_cast_visual_probe(LEAN, entry.actor, flow, routine=0x101, caster_direction=direction, target=tree)
    if trees is not None and tree in trees.groups:
        status = [packet for packet in status if not (int.from_bytes(packet[4:8], 'big') in (0x161, 0x162)
                                                     and int.from_bytes(packet[12:20], 'big') == tree)]
        status.extend(trees.poll(team.lease, scope, sample))
    return [visual, *status, cooldown(manager, entry.actor, LEAN),
            build_cooldown_instance([CooldownRow(0, 0, 1000, 1000)])]
