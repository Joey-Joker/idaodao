"""「师妹·携手」召出和隐藏当前修习师妹。"""
from dataclasses import dataclass
import hashlib
import math
import struct

from build_create_role_probe import cs
from cooldown_protocol import CooldownRow, build_cooldown_instance
from native_skill_cooldowns import binding, build_skill_cooldown
from npc_protocol import NpcSpawn, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request, response


SPELL, TEMPLATE, RESPAWN = 90029, 20300000, 0x3396
NAME = '呼唤师妹'
# 原 MapConfigTable 的 1487 条配置中，m_nTagArray 包含 1 的地图。
# TableBin.sfc:160573603, 解码 SHA256 7991b6898037d5976ff8de5fd4f0725c376faa03c4f67f685c4e0804e557d758。
FORBIDDEN_MAPS = frozenset((10015, 10076, 10079, *range(20001, 20027), 202610,
    240165, 240171, 240173, 240174, 240176, 250001, 250002, 250003, 250004, 250005, 250006,
    250007, 250009, 250010, 250011, 250012, 250013, 250017, 402001, 402002, 403001, 403002,
    405001, 405002, 406001, 406002, 407001, 407002, 409001, 409002, 410001, 410002, 411001,
    411002, 412001, 412002, 413001, 413002, 620539, 800401, 800402, 801001, 801002))


@dataclass(frozen=True)
class Companion:
    scope: tuple
    pupil: int
    actor: int
    npc: NpcSpawn
    appearance: tuple


def _appearance(child):
    fashion = child['fashion']
    return child['name'], child['nickname'], child['model'], tuple(fashion['sets'][fashion['selected']])


def respawn(actor):
    # 3BD43D0 分派到 3BD446A，1C90070 将 RID 保存到角色的 +5CC8。
    return response(RESPAWN, struct.pack('>iQ', 0, actor))


def build_spawn(npc, child, owner, career, gender, owner_name):
    if npc.template_id != TEMPLATE:
        raise ValueError('呼唤师妹的原模板不符')
    spawn = build_npc_spawn(npc)
    body = spawn[12:]
    # 3AEF0CE, 3AEF0E5, 3AEF127 分别读取 stChild_master、stFashion_equip 和 stModel_info。
    shift = len(npc.name.encode('utf-8')) + 1 - 7 + (8 if npc.hp is not None else 0)
    master = struct.pack('>QBBi', owner, career, gender, child['index'])
    master += cs(owner_name.encode('utf-8')) + cs(child['nickname'].encode('utf-8'))
    fashion = child['fashion']
    if not 0 <= fashion['selected'] < len(fashion['sets']):
        raise ValueError('师妹当前时装配置索引无效')
    equips = struct.pack('>35i', *fashion['sets'][fashion['selected']])
    model = bytes.fromhex(child['model'])
    return response(0x58d, body[:225+shift] + master + equips + body[389+shift:599+shift]
                    + model + body[863+shift:])


def _practice(store):
    from child_fashion import project_child
    data = store.state.children
    index = data['practice']
    if index <= 0:
        return None
    row = next((row for row in data['children'] if row['index'] == index), None)
    return project_child(row, store.state.fashion_owned, store.wall_clock()) if row is not None else None


def clear(manager):
    manager.child_delivery.bind()
    return manager.child_delivery.set_target(None)


def poll(manager, scope):
    return manager.child_delivery.poll()


def cast(manager, packet, scope, flow):
    from child_lessons import attending
    from literal_skill_books import before_cast, material, native_battle
    from native_fashion_summons import prepare_cast_state
    from native_purchase_store import transaction_lock

    req = decode_cast_request(packet)
    if not math.isfinite(req['caster_direction']):
        raise ValueError('施放方向无效')
    c = manager.c
    actor, map_id, scene, _ = scope
    manager.child_delivery.bind()
    if manager.child_delivery.binding is None:
        raise ValueError('当前连接无法呼唤师妹')
    if SPELL not in c.profile.get('_literal_book_skills', ()):
        raise ValueError('尚未学会呼唤师妹')
    cd = binding(SPELL)
    group, = cd['groups']
    gcd = int(group['duration_ms'])
    now = manager.clock()
    cooldowns = manager.cooldowns
    if now < max(cooldowns.get((actor, SPELL), 0), cooldowns.get((actor, group['id']), 0)):
        raise ValueError('呼唤师妹尚在冷却')
    store = c.active[2].store
    with transaction_lock(store):
        store.assert_current_save()
        child = _practice(store)
        if child is None:
            raise ValueError('请先设置修习师妹')
        if store.state.powers[0][0] <= 0:
            raise ValueError('当前状态无法呼唤师妹')
        sample = manager.terrain.player_sample(scene, actor, map_id) if manager.terrain else None
        if sample is None:
            raise ValueError('当前场景尚未确认角色位置')
        if native_battle(sample):
            raise ValueError('战斗中无法呼唤师妹')
        if attending(child, int(store.wall_clock())):
            raise ValueError('师妹正在上课')
        if map_id in FORBIDDEN_MAPS:
            raise ValueError('当前地图无法呼唤师妹')

        entry = c.active[0].entry_skills
        row = dict(material()['rows'][SPELL], additional_categories=[49, 297], literal_book_source=True)
        context = dict(scope=scope, literal_book_root=SPELL, powers=store.state.powers, battle=False,
                       position=(*sample['physical_position'], sample['position'][3]),
                       wire_position=tuple(sample['position']))
        before_cast(entry, row, entry.fresh_state(scope), context)
        state, serial, status = prepare_cast_state(entry, row, scope, sample, store)
        ack = build_cast_visual_probe(SPELL, actor, flow, routine=1, caster_direction=req['caster_direction'])
        next_serial = manager.serial
        companion = manager.child_delivery.target
        spawn = None
        visible = companion is not None and companion.scope == scope
        if visible and companion.pupil == child['rid']:
            replacement = None
        else:
            next_serial += 1
            key = repr(('child-companion', c.session_nonce, scope, next_serial)).encode()
            rid = (2 << 48) | int.from_bytes(hashlib.sha256(key).digest()[:6], 'big')
            x, y, z, layer = sample['position']
            npc = NpcSpawn(rid, TEMPLATE, round(x), round(y), round(z), layer,
                           name=child['name'], direction=req['caster_direction'], level=20,
                           hp=(700, 700), camp=14, nature=3)
            spawn = build_spawn(npc, child, actor, c.profile['id'], c.profile['_role_gender'], c.role['name'])
            replacement = Companion(scope, child['rid'], rid, npc, _appearance(child))

        cooldown_packets = [build_skill_cooldown(cd), build_cooldown_instance([CooldownRow(0, group['id'], gcd, gcd)])]
        entry.cancel('other_accepted_cast')
        entry.state, entry.scope, entry.serial = state, scope, serial
        visibility = manager.child_delivery.set_target(replacement, spawn)
        manager.serial = next_serial
        cooldowns[(actor, SPELL)] = now + cd['native_cd_ms'] / 1000
        until = now + gcd / 1000
        cooldowns[(actor, group['id'])] = until
        manager.performance_gcd = actor, until, gcd
        return [*status, ack, *visibility, *cooldown_packets]
