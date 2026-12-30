"""房间表演的入位、状态和退场。"""
import copy
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from random import Random

from cooldown_protocol import CooldownRow, build_cooldown_instance
import fashion_multi_duet as duet
import fashion_dance_mat as dance_mat
from fashion_multi_duet import COMPETITIVE_LEAVE
import fashion_picnic as picnic
import fashion_small_ensemble as ensemble
import fashion_zengyou as zengyou
import fashion_teeterboard_competitive as competitive
from fashion_multi_interact import (BELLS, CANDY, DANCE_MAT, DRUMS, MOON_BOW, MOON_PAVILION, MOON_SPHERE, OPERA,
                                    STAR_SPHERE, SWING, TEETERBOARD_COMPETITIVE, TEETERBOARD_LEISURE,
                                    TEETERBOARD_MODES, free_slots, moon_pavilion_source, star_source)
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_behavior_protocol import with_behavior
from skill_protocol import build_cast_visual_probe, decode_cast_request

DANCE_POSES = {dance_mat.START: 401440, 20201329: 401478}
DANCE_END = {20201314: 1, 20201330: 2}
DANCE_CLOSE = 20201314
DANCE_ROTATE = 20201319
DANCE_OUTRO = 401477
DANCE_RIGHT_BUTTONS = 401443
MOON_OBSERVE = 20201285
STAR_OBSERVE = 20201282
MOON_LEAVE = 20201283
MOON_POSE = 401387
MOON_BOW_JOIN = 20201467
MOON_BOW_LEAVE = 20201468
MOON_BOW_POSE = 401728
MOON_BOW_EXIT_MARKER = 401729
MOON_PAVILION_SEATS = {20201798: 402217, 20201799: 402218, 20201800: 402219}
MOON_PAVILION_LEAVE = 20201801
CANDY_JOIN = 20201041
CANDY_LEAVE = 20201042
CANDY_EXIT_MARKER = 401093
CANDY_POSES = range(401103, 401109)
COMPETITIVE_WIN = 20182656
COMPETITIVE_BALANCE = 400457
TEETERBOARD_INVITE = 20182649
TEETERBOARD_LEAVE = 20182652
TEETERBOARD_EXIT = 20182653
TEETERBOARD_PANDA_WORK = 400454
TEETERBOARD_PANDA_POSES = (400477, 400478)
SWING_LEAVE = 20162044
START = {20182794: OPERA, 20201291: BELLS, 20162041: SWING, 20162042: SWING,
         20200804: DRUMS, MOON_OBSERVE: MOON_SPHERE, STAR_OBSERVE: STAR_SPHERE,
         MOON_BOW_JOIN: MOON_BOW, CANDY_JOIN: CANDY, zengyou.SIT: zengyou.ROOT, zengyou.JOIN: zengyou.ROOT,
         **dict.fromkeys(MOON_PAVILION_SEATS, MOON_PAVILION),
         **dict.fromkeys(ensemble.SEATS, ensemble.ROOT),
         **dict.fromkeys(picnic.TABLE_SEATS, picnic.TABLE),
         **dict.fromkeys(DANCE_POSES, DANCE_MAT), **duet.ENTRIES}
LEAVE = {20182796: OPERA, 20201293: BELLS, SWING_LEAVE: SWING,
         20200805: DRUMS, MOON_LEAVE: MOON_SPHERE, MOON_BOW_LEAVE: MOON_BOW, CANDY_LEAVE: CANDY,
         MOON_PAVILION_LEAVE: MOON_PAVILION, zengyou.LEAVE: zengyou.ROOT, zengyou.GUEST_LEAVE: zengyou.ROOT,
         ensemble.LEAVE: ensemble.ROOT,
         picnic.LEAVE: picnic.TABLE,
         COMPETITIVE_LEAVE: TEETERBOARD_COMPETITIVE, TEETERBOARD_LEAVE: TEETERBOARD_LEISURE,
         **dict.fromkeys(DANCE_END, DANCE_MAT)}
ACTIONS = (START | LEAVE | {DANCE_ROTATE: DANCE_MAT, TEETERBOARD_INVITE: TEETERBOARD_LEISURE}
           | dict.fromkeys(ensemble.PLAY, ensemble.ROOT)
           | dict.fromkeys((*competitive.RESULTS, competitive.INVITE_PANDA), TEETERBOARD_COMPETITIVE))
SWING_POSE = 400047
SWING_DISMOUNT = 400063
DRUM_POSE = 400884
POSES = {OPERA: 400629, BELLS: 401394, SWING: SWING_POSE, DRUMS: DRUM_POSE,
         MOON_SPHERE: MOON_POSE, STAR_SPHERE: MOON_POSE, MOON_BOW: MOON_BOW_POSE,
         zengyou.ROOT: zengyou.SOLO}
# MultiInteractSlotTable 的场地槽位 0 指定关场施放，等候和演出共用退场。
CLOSE_ACTIONS = {400619: 20182796, 400629: 20182796,
                 401390: 20201293, 401394: 20201293, DRUM_POSE: 20200805,
                 MOON_POSE: MOON_LEAVE, MOON_BOW_POSE: MOON_BOW_LEAVE,
                 **dict.fromkeys(zengyou.GUEST_POSES, zengyou.GUEST_LEAVE),
                 duet.WAIT[TEETERBOARD_COMPETITIVE]: COMPETITIVE_LEAVE,
                 **dict.fromkeys(picnic.TABLE_SEATS.values(), picnic.LEAVE),
                 **dict.fromkeys((duet.WAIT[TEETERBOARD_LEISURE], *duet.TEETERBOARD_POSES), TEETERBOARD_LEAVE),
                 **dict.fromkeys(CANDY_POSES, CANDY_LEAVE)}
PERFORMANCE_ROOTS = frozenset((*POSES, DANCE_MAT, CANDY, MOON_PAVILION, picnic.TABLE, ensemble.ROOT)) | TEETERBOARD_MODES
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_multi_solo_original.json'
SWING_SOURCE = SOURCE.with_name('fashion_swing_original.json')
DANCE_SOURCE = SOURCE.with_name('fashion_dance_mat_original_actions.json')
DRUM_SOURCE = SOURCE.with_name('fashion_drum_original_actions.json')
MOON_SOURCE = SOURCE.with_name('fashion_moon_sphere_original_actions.json')
MOON_BOW_SOURCE = SOURCE.with_name('fashion_moon_bow_original_actions.json')
CANDY_SOURCE = SOURCE.with_name('fashion_candy_original_actions.json')
DUET_SOURCE = SOURCE.with_name('fashion_multi_duet_original.json')
TEETERBOARD_SOURCE = SOURCE.with_name('teeterboard_leisure_original.json')
COMPETITIVE_SOURCE = SOURCE.with_name('teeterboard_competitive_original.json')
LOCK = 1002
STRIKE_TYPES = {'ST_DEFAULT': 0, 'ST_TYPE_1': 1, 'ST_TYPE_2': 2}


@lru_cache(maxsize=1)
def source():
    data = dict(rows={}, buffs={}, behaviors={})
    for path, digest in ((SOURCE, '29e7ebb11c549ec08e0b2235eb57329336f679cec8af9aa5cb9be826e6bd1665'),
                         (SWING_SOURCE, '3fada4cabf5092f7512b6a611f4a9668e3bd605c9c3d0c5799ede8eee97e2f2c'),
                         (DANCE_SOURCE, 'c417bc57f46bfd776002f90d7a3fbe167c0f433012d1379714c58c7681fadd4a'),
                         (DRUM_SOURCE, '0592609df41d11d46d0ec4f3c271f1759d541dd3afcf80bc6060e704808f98cf'),
                         (MOON_SOURCE, 'a7625a4b68a6b26e70a25286b205a54ea477b12472e96b37c99aae8990ba1008'),
                         (MOON_BOW_SOURCE, '2e23d3ec3eb1ab7165c418ff523b56cf70401e58d3b5955196ce4a72b4d8fb4f'),
                         (CANDY_SOURCE, 'fd80cfba8e0a84b4a31c9e9a8bf30a0271888aa0bd450e27c9c4f33da6aeb657'),
                         (DUET_SOURCE, 'c6a95981df43b0731ad91116a238675595ef719e9d2d4739061d4e2ad181f586')):
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Original multi-interact definitions changed: ' + path.name)
        authored = json.loads(raw)
        for section in ('rows', 'buffs', 'behaviors'):
            data[section].update(authored[section])
        if path == DANCE_SOURCE:
            data['right_slot_actions'] = tuple(authored['right_slot_actions'])
        if path == MOON_BOW_SOURCE:
            data['moon_bow_leave_ms'] = tuple(authored['leave_grant']['ms_by_gender'])
    picnic_rows = picnic.source()
    star_rows = star_source()
    pavilion_rows = moon_pavilion_source()
    ensemble_rows = ensemble.source()
    zengyou_rows = zengyou.source()
    for section in ('rows', 'buffs', 'behaviors'):
        data[section].update(picnic_rows[section])
        data[section].update(star_rows[section])
        data[section].update(pavilion_rows[section])
        data[section].update(ensemble_rows[section])
        data[section].update(zengyou_rows[section])
    for path, digest in ((TEETERBOARD_SOURCE, 'c53e4f73dfba651c6131674cc542aa883db777385f0ccf49dadaabd620202b2e'),
                         (COMPETITIVE_SOURCE, '2c9ae881afb4c51b2143b2b2d49b306c7c54a1042c9e4dedaf6f480320b5fd72')):
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Original teeterboard seat actions changed: ' + path.name)
        authored = json.loads(raw)
        data['rows'].update((sid, record['row']) for sid, record in authored['skills'].items())
        data['buffs'].update((bid, record['definition']) for bid, record in authored['buffs'].items())
        data['behaviors'].update(authored['behaviors'])
        if path == COMPETITIVE_SOURCE:
            data['panda_return_delay_ms'] = authored['panda_return']['delay_ms']
    return data


def definitions():
    return {int(bid): row for bid, row in source()['buffs'].items()}


def bind(entry, store, sender, point, layer, host, born, now):
    return dict(entry=entry, store=store, sender=sender, point=point, layer=layer,
                birth_buffs={str(bid): dict(id=bid, serial=serial, native=True, source=host,
                                           layers=1, until=now + ms / 1000 if ms else math.inf)
                             for serial, (bid, ms) in enumerate(born.items(), 1)})


def cooldowns(manager, actor, now):
    rows = []
    for spell in ACTIONS:
        row = source()['rows'][str(spell)]
        remaining = math.ceil((manager.cooldowns.get((actor, spell), 0) - now) * 1000)
        if remaining > 0:
            ms = int(row['cdLength'])
            rows.append(CooldownRow(1, row['group_at8'], min(remaining, ms), ms))
    gcd = manager.performance_gcd_records.get(actor)
    if gcd is not None and manager.cooldowns.get((actor, 0)) == gcd[0]:
        remaining = math.ceil((gcd[0] - now) * 1000)
        if remaining > 0:
            rows.append(CooldownRow(0, 0, min(remaining, gcd[1]), gcd[1]))
    return [build_cooldown_instance(rows)] if rows else []


def remove_effects(group, state, performance, actor):
    room = group['room']
    packets = [build_buff_remove(room.host, bid, serial) for bid, serial in performance['host_buffs']]
    packets.extend(build_buff_remove(prop, effect['id'], effect['serial'])
                   for prop, effect in performance.get('prop_effects', ()))
    packets.extend(build_skill_change(skill, forget=True, source_type=1) for skill in performance['actions'])
    if (serial := performance.get('right_buttons')) is not None:
        packets.append(build_buff_remove(actor, DANCE_RIGHT_BUTTONS, serial))
    if state is not None:
        owned = state['buffs'].get(str(actor), {})
        for bid, serial in performance['owner_buffs']:
            row = owned.get(str(bid))
            if row is not None and row['serial'] == serial:
                del owned[str(bid)]
                packets.append(build_buff_remove(actor, bid, serial))
    return packets


def restore_balance(group, entry, packets, *, performance=None, source_actor=None):
    room = group['room']
    if room.kind != 2 or room.owner_slot or room.guests:
        return
    if performance is not None:
        active = {effect['id'] for _, effect in performance.get('prop_effects', ())}
        if competitive.PANDA_WORK in active and competitive.TURN not in active:
            group['panda_reset'] = (entry.clock() + source()['panda_return_delay_ms'] / 1000, performance['direction'])
            return
    effects = group['stage']['birth_buffs']
    key = str(COMPETITIVE_BALANCE)
    if key not in effects:
        source_actor = room.host if source_actor is None else source_actor
        entry.serial = (entry.serial + 1) & 0xffffffff
        effects[key] = dict(id=COMPETITIVE_BALANCE, serial=entry.serial, native=True, source=source_actor,
                            layers=1, until=math.inf)
        packets.append(build_buff_add(room.host, COMPETITIVE_BALANCE, source_actor, entry.serial, 0, run_forever=True))


def bound_live(entry, state, binding, now):
    pose, serial = binding
    bound = state['buffs'].get(str(entry.actor), {}).get(str(pose))
    return bound is not None and bound['serial'] == serial and now < bound['until']


def room_close_visual(room, entry, state, performance, now, *, partner_left=False):
    pose, _ = performance['pose']
    if pose == DRUM_POSE and room.slot_of(entry.actor) != 1:
        return []
    leave = CLOSE_ACTIONS.get(pose)
    if leave is None or state is None or not bound_live(entry, state, performance.get('exit_pose', performance['pose']), now):
        return []
    if partner_left:
        leave = COMPETITIVE_WIN if leave == COMPETITIVE_LEAVE else TEETERBOARD_EXIT
    return [build_cast_visual_probe(leave, entry.actor, 0, routine=0x101,
                                    caster_direction=performance['direction'])]


def close_performance(group, entry, state, performance, now, *, animate):
    if not animate or state is None:
        return remove_effects(group, state, performance, entry.actor)
    if performance['pose'][0] not in DANCE_POSES.values():
        visual = room_close_visual(group['room'], entry, state, performance, now)
        return [*visual, *remove_effects(group, state, performance, entry.actor)]

    owned = state['buffs'].get(str(entry.actor), {})
    outro = owned.get(str(DANCE_OUTRO))
    if outro is not None and (DANCE_OUTRO, outro['serial']) in performance['owner_buffs'] and now < outro['until']:
        # 场地已经关闭，正在播放的收势继续按自身状态计时。
        retained = {DANCE_OUTRO, LOCK}
        cleanup = dict(performance, owner_buffs=tuple(row for row in performance['owner_buffs'] if row[0] not in retained))
        return remove_effects(group, state, cleanup, entry.actor)

    active = bound_live(entry, state, performance['pose'], now)
    packets = remove_effects(group, state, performance, entry.actor)
    if not active:
        return packets
    from native_entry_skills import args

    # 房间槽位0对两个已入位角色都派发20201314，独立于手动结束的左右键。
    authored = source()
    row = authored['rows'][str(DANCE_CLOSE)]
    grant, = row['functions']['LogicFunc']['frames'][0]['operations']
    duration = int(args(grant)[3])
    bind_ms = authored['behaviors'][str(row['behaviorID'])]['bind_ms']
    for buff, milliseconds in ((DANCE_OUTRO, duration), (LOCK, bind_ms)):
        serial = entry.serial
        entry.add_buff(state, entry.actor, buff, milliseconds, packets, at=now, literal_book=True)
        if entry.serial != serial:
            effect = state['buffs'][str(entry.actor)][str(buff)]
            effect.update(literal_book_source=DANCE_CLOSE, literal_book_anchor=DANCE_MAT)
    packets.append(build_cast_visual_probe(DANCE_CLOSE, entry.actor, 0, routine=0x101,
                                           caster_direction=performance['direction']))
    return packets


def clear(group, replacement_state=None, *, animate=True):
    if 'performance' not in group:
        return []
    entry = group['stage']['entry']
    state = (replacement_state if replacement_state is not None else entry.state) if entry.scope == group['scope'] else None
    performance = group['performance']
    return close_performance(group, entry, state, performance, entry.clock(), animate=animate)


def live(group, entry, state, performance, now, packets):
    if state is None:
        return False
    if bound_live(entry, state, performance['pose'], now):
        if group['room'].kind == zengyou.ROOM:
            return zengyou.advance(group, entry, state, performance, now, packets)
        return duet.advance(group, entry, state, performance, now, packets)
    if 'finish_at' in performance:
        return (performance['pose_until'] <= now < performance['finish_at']
                and bound_live(entry, state, performance['exit_pose'], now))
    return False


def poll(group, now):
    performance = group.get('performance')
    if performance is None:
        reset = group.get('panda_reset')
        if reset is None or now < reset[0]:
            return []
        del group['panda_reset']
        room = group['room']
        panda = room.occupants()[3]
        packets = [build_cast_visual_probe(competitive.PANDA_RESET, panda, 0, routine=0x101,
                                           caster_direction=reset[1], target=room.host)]
        restore_balance(group, group['stage']['entry'], packets, source_actor=panda)
        return packets
    entry = group['stage']['entry']
    state = entry.state if entry.scope == group['scope'] else None
    packets = []
    if live(group, entry, state, performance, now, packets):
        return packets
    if group.get('duet', {}).get('root') in TEETERBOARD_MODES:
        packets.extend(room_close_visual(group['room'], entry, state, performance, now, partner_left=True))
    packets.extend(remove_effects(group, state, performance, entry.actor))
    duet.leave(group, entry.actor)
    del group['performance']
    if group['room'].kind == zengyou.ROOM:
        group.pop('zengyou_pair', None)
    group['room'] = replace(group['room'], owner_slot=0)
    restore_balance(group, entry, packets, performance=performance)
    return [*packets, group['room'].sync()]


def poll_guest(manager, team, scope, *, leaving=False):
    invitation = manager.guest_performance
    if invitation is None:
        return []
    performance = invitation.joined
    group = invitation.group
    entry = performance['entry']
    state = entry.state if entry.scope == invitation.guest_scope else None
    invitations = team.registry.interaction_invites
    packets = []
    now = manager.clock()
    if (not leaving and invitations.current(team.lease, scope, invitation)
            and live(group, entry, state, performance, now, packets)):
        invitations.publish(team.lease.token, group, packets, participant=invitation)
        return packets
    if not leaving and invitation.join_spell in (20162041, 20162042) and (group.get('room_closed') or now >= group['until']):
        from fashion_swing_exit import arm
        arm(manager, group, invitation.guest_scope, entry, performance)
    room_closed = group.get('room_closed') or now >= group['until']
    if room_closed:
        packets.extend(close_performance(group, entry, state, performance, now,
                                         animate=not leaving and scope == invitation.guest_scope))
    else:
        if not leaving and group.get('duet', {}).get('root') in TEETERBOARD_MODES:
            packets.extend(room_close_visual(group['room'], entry, state, performance, now, partner_left=True))
        if (not leaving and invitation.join_spell == zengyou.JOIN and scope == invitation.guest_scope
                and zengyou.waiting_seat(group, group['room'].master) != performance['zengyou_pair']['owner']):
            packets.extend(room_close_visual(group['room'], entry, state, performance, now))
        packets.extend(remove_effects(group, state, performance, entry.actor))
    duet.leave(group, entry.actor)
    group['room'] = group['room'].seat(entry.actor, 0)
    invitation.joined = None
    manager.guest_performance = None
    if not group.get('room_closed'):
        if not room_closed:
            restore_balance(group, entry, packets, performance=performance)
        invitations.publish(team.lease.token, group, packets, participant=invitation, room_changed=True)
    return packets if scope == invitation.guest_scope else []


def random_frame(worker, draw, choices):
    from native_entry_skills import args

    random = Random(0)
    random.setstate(worker.cosmetic_rng.getstate())
    generator, = draw['conditions']
    value = random.randint(0, int(args(generator)[0]))
    for frame in choices:
        predicate, = frame['conditions']
        low, high = map(int, args(predicate))
        if low <= value <= high:
            return frame, random.getstate()
    raise ValueError('原时装随机动作分支缺失')


def rotation(worker, row, state, current, group, packets):
    from native_entry_skills import args

    logic = row['functions']['LogicFunc']
    award, draw, *choices = logic['frames']
    selected, rng = random_frame(worker, draw, choices)
    callback, = selected['operations']
    child = int(args(callback)[2])

    child_row = source()['rows'][str(child)]
    need = child_row['functions']['NeedsStatusFunc']
    # 当前房间的实际主持者已通过检查，继续验证原战斗状态和姿态条件。
    frames = [f for f in need['frames'] if all(c['operation_name'] != 'IsMultiInteractMaster' for c in f['conditions'])]
    checked = dict(child_row, functions=dict(child_row['functions'], NeedsStatusFunc=dict(need, frames=frames)))
    worker.check(checked, state, current)
    award_row = dict(row, functions=dict(row['functions'], LogicFunc=dict(logic, frames=[award])))
    worker.operations(award_row, 'LogicFunc', state, current, packets)
    added, = award['operations']
    bid = int(args(added)[2])
    serial = state['buffs'][str(worker.actor)][str(bid)]['serial']
    bound = tuple((effect, n) for effect, n in group['performance']['owner_buffs'] if effect != bid)
    return child, rng, dict(group['performance'], owner_buffs=(*bound, (bid, serial)))


def candy_cast(worker, row, state, current, packets):
    from native_entry_skills import args

    logic = row['functions']['LogicFunc']
    draw, *choices = logic['frames']
    selected, rng = random_frame(worker, draw, choices)
    selected_row = dict(row, functions=dict(row['functions'], LogicFunc=dict(logic, frames=[dict(selected, conditions=[])])))
    (child,), _ = worker.operations(selected_row, 'LogicFunc', state, current, packets)
    child_row = source()['rows'][str(child)]
    worker.check(child_row, state, current)
    worker.operations(child_row, 'LogicFunc', state, current, packets)
    pose, = {int(args(op)[2]) for frame in child_row['functions']['LogicFunc']['frames'] for op in frame['operations']}
    return child_row, pose, rng


def action_root(manager, spell):
    if spell == MOON_LEAVE:
        guest = manager.guest_performance
        if guest is not None and guest.join_spell == STAR_OBSERVE:
            return STAR_SPHERE
        star = manager.groups.get(STAR_SPHERE)
        if star is not None and star['room'].owner_slot:
            return STAR_SPHERE
    return ACTIONS[spell]


def action(manager, packet, scope, spell, flow, *, invitation=None):
    from literal_skill_books import before_cast
    from native_fashion_summons import add_owned_buff, prepare_cast_state
    from native_entry_skills import args

    root = action_root(manager, spell)
    group = invitation.group if invitation is not None else manager.groups.get(root)
    now = manager.clock()
    if group is None or now >= group['until']:
        raise ValueError('当前没有可用的演出场地')
    room, stage = group['room'], group['stage']
    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    learned_root = picnic.ROOT if root == picnic.TABLE else root
    if root in TEETERBOARD_MODES:
        from fashion_shangwan import ROOT as learned_root
    if invitation is None and (stage['entry'] is not entry or stage['store'] is not store
            or stage['sender'] is not manager.terrain.sender or learned_root not in c.profile.get('_literal_book_skills', ())):
        raise ValueError('当前角色无法操作演出')
    if store.state.travel['pending'] is not None or store.state.powers[0][0] <= 0:
        raise ValueError('当前角色无法操作演出')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample else {}
    if battle.get('known') is not True:
        raise ValueError('暂时无法确认角色状态')
    request = decode_cast_request(packet)
    direction = request['caster_direction']
    explicit = int(request['target_raw'], 16) if request['target_type'] in (1, 5) else 0
    if not math.isfinite(direction) or request['target_type'] in (2, 4, 7):
        raise ValueError('演出目标无效')
    authored = source()
    row = authored['rows'][str(spell)]
    before = entry.fresh_state(scope)
    if now < manager.cooldowns.get((entry.actor, spell), 0):
        raise ValueError('当前动作尚在冷却')
    if row['gcd_ms'] and now < manager.cooldowns.get((entry.actor, 0), 0):
        raise ValueError('当前动作尚在冷却')
    current = dict(scope=scope, powers=store.state.powers, battle=battle['value'],
                   literal_book_root=learned_root, target=entry.actor)
    if invitation is not None:
        current['multi_interact_guest'] = True
    starting = spell in START
    rotating = spell == DANCE_ROTATE
    playing = spell in ensemble.PLAY
    finishing_dance = spell in DANCE_END
    entering_duet = spell in duet.ENTRIES
    competing_panda = spell == competitive.INVITE_PANDA
    inviting_panda = spell == TEETERBOARD_INVITE or competing_panda
    reporting_result = spell in competitive.RESULTS
    continuing_match = False
    phase = None
    seat = room.slot_of(entry.actor)
    performance = invitation.joined if invitation is not None else group.get('performance')
    if not starting and seat:
        if not bound_live(entry, before, performance.get('exit_pose', performance['pose']), now):
            raise ValueError('本次演出的姿态已结束')
        if (spell == MOON_BOW_LEAVE and invitation is not None and now < performance['leave_at']
                and spell not in c.profile.get('_literal_book_skills', ())):
            raise ValueError('当前还不能退出拜月')
        if (spell == zengyou.LEAVE and seat != 1) or (spell == zengyou.GUEST_LEAVE and seat != 2):
            raise ValueError('当前席位没有这个离席动作')
    if starting or rotating:
        if starting and (manager.guest_performance is not None or manager.feather_guest is not None
                or any(other['room'].owner_slot for other in manager.groups.values() if 'room' in other)):
            raise ValueError('请先退出当前演出')
        if rotating and (room.master != entry.actor or seat != 2 or 'right_buttons' not in performance):
            raise ValueError('当前没有续旋许可')
        selected = request['selected_target_id']
        distance = (group['public_join']['distance'] if 'public_join' in group and invitation is not None
                    else row['selection']['distanceMax'])
        if spell == dance_mat.START and not (selected or explicit):
            selected = dance_mat.target_hint(manager, scope)
            if selected:
                distance, _ = dance_mat.offer_material()
        elif rotating and not (selected or explicit):
            selected = room.host
        if ((selected or explicit) != room.host or (explicit and explicit != room.host)
                or sample['position'][3] != stage['layer']
                or math.dist(sample['physical_position'], stage['point']) > distance):
            raise ValueError('请选中本次召出的演出场地')
        current['target'] = room.host
        live_births = {bid: effect for bid, effect in stage['birth_buffs'].items() if now < effect['until']}
        for performer in group.get('duet_seats', {}).values():
            live_births.update(performer['host_effects'])
        before['buffs'][str(room.host)] = live_births
        if starting:
            destination, = {int(args(op)[2]) for frame in row['functions']['LogicFunc']['frames']
                            for op in frame['operations'] if op['operation_name'] == 'JoinMultiInteract'}
            if root == DRUMS:
                slots = free_slots(room, spell)
                if not slots:
                    raise ValueError('当前鼓阵没有空位')
                destination = slots[0]
            if room.occupants()[destination]:
                raise ValueError('该位置已有角色')
            if root in duet.PERFORM and any(room.occupants()[i] for i in ((3,) if entering_duet else (1, 2))):
                raise ValueError('当前场地已有其他演出')
        if entering_duet or root in (MOON_PAVILION, ensemble.ROOT, zengyou.ROOT):
            current.update(multi_interact_slots=room.occupants(), multi_interact_destination=destination)
            entry.check(row, before, current)
            for frame in row['functions']['PreCastFunc']['frames']:
                if (any(op['operation_name'] == 'BlockEvent' for op in frame['operations'])
                        and entry.condition(frame['conditions'], before, current)):
                    raise ValueError('当前角色不能使用这个演出位置')
        else:
            # 其余表演的房间与空位限制在上面处理。
            need = row['functions']['NeedsStatusFunc']
            frames = [f for f in need['frames'] if all(c['operation_name'] != 'CanJoinMultiInteract' for c in f['conditions'])]
            checked = dict(row, functions=dict(row['functions'], NeedsStatusFunc=dict(need, frames=frames)))
            entry.check(checked, before, current)
    else:
        if (explicit not in (0, entry.actor) or not seat
                or (spell in DANCE_END and seat != DANCE_END[spell])):
            if reporting_result:
                raise ValueError('当前没有可提交的争竹回合')
            raise ValueError('当前无法邀请唐三' if inviting_panda else '当前无法退出演出')
        if inviting_panda:
            slots = room.occupants()
            panda = slots[3]
            if not panda or slots[3 - seat] or group.get('duet') is not None:
                raise ValueError('当前没有可供唐三使用的卧竹位置')
        if playing and spell not in performance['actions']:
            raise ValueError('当前席位没有这个演奏动作')
        entry.check(row, before, current)
    before_cast(entry, row, before, current)

    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=learned_root)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    visuals = []
    if reporting_result:
        result = competitive.result(group, worker, performance, row, current, flow, authored, now, packets)
        continuing_match = result['effects'] is not None
        next_room = room if continuing_match else room.seat(entry.actor, 0)
        if not continuing_match:
            packets.extend(remove_effects(group, state, performance, entry.actor))
    elif rotating:
        child, rng, performance = rotation(worker, row, state, current, group, packets)
        next_room = room
        visuals = [build_cast_visual_probe(sid, entry.actor, flow, routine=0x101,
                                            caster_direction=direction, target=room.host)
                   for sid in (spell, child)]
    elif playing:
        worker.operations(row, 'LogicFunc', state, current, packets)
        performance = ensemble.update_performance(performance, entry.actor, state, now, packets)
        next_room = room
        visuals.append(build_cast_visual_probe(spell, entry.actor, flow, routine=0x101, caster_direction=direction))
    elif competing_panda:
        worker.operations(row, 'LogicFunc', state, current, packets)
        owned = state['buffs'][str(entry.actor)]
        countdown = owned[str(competitive.PANDA_COUNTDOWN)]
        team = manager._online_team()
        phase = dict(root=root, actors=(entry.actor,), ends=group['until'], clear_at=now,
                     panda=panda, start_at=countdown['until'], registry=team.registry if team is not None else None)
        performance = dict(performance, duet=phase, preparation_cleared=True, prop_effects=(),
                           owner_buffs=(*performance['owner_buffs'], (countdown['id'], countdown['serial'])),
                           actions=(COMPETITIVE_LEAVE,))
        packets.append(build_skill_change(COMPETITIVE_LEAVE, forget=False, source_type=1))
        next_room = room
        visuals.append(build_cast_visual_probe(spell, entry.actor, flow, routine=0x101, caster_direction=direction))
    elif inviting_panda:
        worker.operations(row, 'LogicFunc', state, dict(current, interaction_host=room.host), packets)
        host_effects = state['buffs'].pop(str(room.host))
        pose = duet.TEETERBOARD_POSES[seat - 1]
        duration = max(1, round((group['until'] - now) * 1000))
        worker.serial = add_owned_buff(entry, state, worker.serial, packets, spell, pose, duration, anchor=learned_root)
        worker.add_buff(state, panda, TEETERBOARD_PANDA_WORK, 0, packets, lifetime='cosmetic-scene', literal_book=True)
        worker.add_buff(state, panda, TEETERBOARD_PANDA_POSES[seat - 1], duration, packets,
                        source=room.host, literal_book=True)
        effects = state['buffs'].pop(str(panda))
        binding = (pose, state['buffs'][str(entry.actor)][str(pose)]['serial'])
        performance = dict(performance, pose=binding, owner_buffs=(*performance['owner_buffs'], binding),
                           host_effects=host_effects,
                           host_buffs=tuple((effect['id'], effect['serial']) for effect in host_effects.values()),
                           prop_effects=tuple((panda, effect) for effect in effects.values()))
        next_room = room
        visuals.append(build_cast_visual_probe(spell, entry.actor, flow, routine=0x101, caster_direction=direction))
    elif entering_duet:
        host_draft = state['buffs'][str(room.host)] = copy.deepcopy(live_births)
        if root == TEETERBOARD_COMPETITIVE and not room.occupants()[3 - destination]:
            balanced = host_draft.pop(str(COMPETITIVE_BALANCE), None)
            if balanced is not None:
                packets.append(build_buff_remove(room.host, COMPETITIVE_BALANCE, balanced['serial']))
        worker.operations(row, 'PreCastFunc', state, current, packets)
        host_effects = {bid: b for bid, b in state['buffs'].pop(str(room.host)).items()
                        if b.get('literal_book_source') == spell}
        owned = state['buffs'].get(str(entry.actor), {})
        wait = duet.WAIT[root]
        performance = dict(scope=scope, entry=entry, gender=entry.profile['_role_gender'], direction=direction, pose=None,
                           owner_buffs=tuple((b['id'], b['serial']) for b in owned.values()
                                             if b.get('literal_book_source') == spell),
                           host_buffs=tuple((b['id'], b['serial']) for b in host_effects.values()),
                           host_effects=host_effects, actions=())
        if root == TEETERBOARD_COMPETITIVE:
            performance['terrain'] = manager.terrain
        phase, song = duet.prepare(manager, group, room, entry, state, current, root, destination,
                                   flow, direction, now, authored)
        if phase is None:
            performance['pose'] = (wait, owned[str(wait)]['serial'])
        else:
            worker.serial = duet.apply_pose(worker, state, performance, phase, packets, now=now, expire_wait=False)
        next_room = room.seat(entry.actor, destination)
        visual = build_cast_visual_probe(spell, entry.actor, flow, routine=0x101,
                                         caster_direction=direction, target=room.host)
        if root in TEETERBOARD_MODES and phase is None:
            override, = (op for frame in row['functions']['PreCastFunc']['frames']
                         for op in frame['operations'] if op['operation_name'] == 'ChangeSkillBehavior')
            behavior, strike = args(override)
            visual = with_behavior(visual, int(behavior), strike_type=STRIKE_TYPES[strike])
        visuals.append(visual)
        visuals.extend(song)
    elif starting:
        state['buffs'][str(room.host)] = copy.deepcopy(live_births)
        if root == CANDY:
            action_row, pose, rng = candy_cast(worker, row, state, current, packets)
            visuals.append(build_cast_visual_probe(spell, entry.actor, flow, routine=0x101,
                                                    caster_direction=direction, target=room.host))
        else:
            if spell == zengyou.JOIN:
                worker.operations(row, 'PreCastFunc', state, current, packets)
            worker.operations(row, 'LogicFunc', state, current, packets)
            action_row = row
            if spell == zengyou.JOIN:
                phase = zengyou.guest_pose(worker, state, current, group, now, packets)
                pose = phase['guest_pose'][0]
            elif root == DANCE_MAT:
                pose = DANCE_POSES[spell]
            elif root == picnic.TABLE:
                pose = picnic.TABLE_SEATS[spell]
            elif root == MOON_PAVILION:
                pose = MOON_PAVILION_SEATS[spell]
            elif root == ensemble.ROOT:
                pose = ensemble.SEATS[spell]
            else:
                pose = POSES[root]
        behavior = action_row['behaviorID']
        visual = build_cast_visual_probe(action_row['id'], entry.actor, flow, routine=0x101,
                                         caster_direction=direction, target=room.host)
        for frame in action_row['functions']['PreCastFunc']['frames']:
            if any(cell['operation_name'] == 'CanJoinMultiInteract' for cell in frame['conditions']):
                continue
            if worker.condition(frame['conditions'], state, current):
                override, = frame['operations']
                behavior, strike = args(override)
                behavior = int(behavior)
                visual = with_behavior(visual, behavior, strike_type=STRIKE_TYPES[strike])
        lock_ms = authored['behaviors'][str(behavior)].get('bind_ms')
        if root in (MOON_SPHERE, STAR_SPHERE, MOON_BOW):
            lock_ms = authored['behaviors'][str(behavior)]['bind_ms_by_gender'][entry.profile['_role_gender']]
        if lock_ms is not None:
            worker.serial = add_owned_buff(entry, state, worker.serial, packets, action_row['id'], LOCK, lock_ms, anchor=learned_root)
        owner_buffs = state['buffs'][str(entry.actor)]
        host_buffs = state['buffs'].pop(str(room.host))
        host_effects = {bid: effect for bid, effect in host_buffs.items() if effect.get('literal_book_source') == spell}
        if root == DANCE_MAT:
            pose_ms = authored['behaviors'][str(behavior)]['pose_ms']
            owner_buffs[str(pose)]['until'] = now + pose_ms / 1000
        action_sources = (spell, zengyou.DUET if spell == zengyou.JOIN else action_row['id'])
        performance = dict(pose=(pose, owner_buffs[str(pose)]['serial']),
                           owner_buffs=tuple((b['id'], b['serial']) for b in owner_buffs.values()
                                             if b.get('literal_book_source') in action_sources
                                             and b['id'] not in (400256, 400912)),
                           host_buffs=tuple((b['id'], b['serial']) for b in host_effects.values()),
                           host_effects=host_effects, direction=direction,
                           actions=())
        if root == MOON_BOW:
            gender = entry.profile['_role_gender']
            marker = owner_buffs[str(MOON_BOW_EXIT_MARKER)]
            pose_until = owner_buffs[str(pose)]['until']
            performance.update(exit_pose=(MOON_BOW_EXIT_MARKER, marker['serial']), pose_until=pose_until,
                               finish_at=max(pose_until, now + lock_ms / 1000),
                               leave_at=now + authored['moon_bow_leave_ms'][gender] / 1000)
        elif root == CANDY:
            marker = owner_buffs[str(CANDY_EXIT_MARKER)]
            performance['exit_pose'] = (CANDY_EXIT_MARKER, marker['serial'])
        elif root == ensemble.ROOT:
            performance = ensemble.update_performance(performance, entry.actor, state, now, packets)
        elif spell == zengyou.JOIN:
            phase['guest_entry'] = entry
            performance.update(zengyou_pair=phase, exit_pose=(zengyou.EXIT_MARKER, owner_buffs[str(zengyou.EXIT_MARKER)]['serial']))
        next_room = room.seat(entry.actor, destination)
        if root == DANCE_MAT and destination == 2:
            if room.master == entry.actor:
                worker.serial = (worker.serial + 1) & 0xffffffff
                performance['right_buttons'] = worker.serial
                packets.append(build_buff_add(entry.actor, DANCE_RIGHT_BUTTONS, entry.actor, worker.serial, pose_ms))
            else:
                # 401443还会显示续旋，非主持席只发旋毕。
                performance['actions'] = tuple(sid for sid in authored['right_slot_actions'] if sid != DANCE_ROTATE)
                packets.extend(build_skill_change(skill, forget=False, source_type=1) for skill in performance['actions'])
        visuals.append(visual)
    else:
        worker.operations(row, 'LogicFunc', state, current, packets)
        if not finishing_dance:
            packets.extend(remove_effects(group, state, performance, entry.actor))
        lock_ms = authored['behaviors'][str(row['behaviorID'])].get('bind_ms')
        if lock_ms is not None:
            worker.serial = add_owned_buff(entry, state, worker.serial, packets, spell, LOCK, lock_ms, anchor=learned_root)
        if finishing_dance:
            performance = dict(performance)
            pose, _ = performance['pose']
            owner_buffs = state['buffs'][str(entry.actor)]
            outro = owner_buffs[str(DANCE_OUTRO)]
            owner_buffs[str(pose)]['until'] = outro['until']
            performance['owner_buffs'] += ((DANCE_OUTRO, outro['serial']), (LOCK, worker.serial))
            packets.extend(build_skill_change(skill, forget=True, source_type=1) for skill in performance['actions'])
            performance['actions'] = ()
            if (buttons := performance.pop('right_buttons', None)) is not None:
                packets.append(build_buff_remove(entry.actor, DANCE_RIGHT_BUTTONS, buttons))
        next_room = room if finishing_dance else room.seat(entry.actor, 0)
        visuals.append(build_cast_visual_probe(spell, entry.actor, flow, routine=0x101, caster_direction=direction))

    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    group['room'] = next_room
    if spell == zengyou.JOIN:
        group['zengyou_pair'] = phase
    elif root == zengyou.ROOT and not starting:
        group.pop('zengyou_pair', None)
    if entering_duet or inviting_panda:
        group.setdefault('duet_seats', {})[entry.actor] = performance
        if root == TEETERBOARD_COMPETITIVE and phase is None:
            stage['birth_buffs'].pop(str(COMPETITIVE_BALANCE), None)
            group.pop('panda_reset', None)
        if phase is not None:
            group['duet'] = phase
    elif continuing_match:
        competitive.pass_turn(group, group['duet'], performance, result['target'], result['board'],
                              result['effects'], result['skill'], reply_at=result['reply_at'])
    elif not starting and root in duet.WAIT:
        duet.leave(group, entry.actor)
    if row['cdLength']:
        manager.cooldowns[(entry.actor, spell)] = now + int(row['cdLength']) / 1000
    if row['gcd_ms']:
        until = now + row['gcd_ms'] / 1000
        manager.cooldowns[(entry.actor, 0)] = until
        manager.performance_gcd = (entry.actor, until, row['gcd_ms'])
    if invitation is not None:
        invitation.consumed = True
        if starting:
            invitation.join_spell = spell
        seated = starting or finishing_dance or rotating or playing or inviting_panda or continuing_match
        shared = entering_duet or inviting_panda or continuing_match
        invitation.joined = (performance if shared else dict(performance, entry=entry)) if seated else None
        manager.guest_performance = invitation if seated else None
    elif starting:
        for bid, _ in performance['host_buffs']:
            stage['birth_buffs'].pop(str(bid), None)
        group['performance'] = performance
    elif finishing_dance or rotating or playing or inviting_panda or continuing_match:
        group['performance'] = performance
    else:
        del group['performance']
    if spell == COMPETITIVE_LEAVE or (reporting_result and not continuing_match):
        restore_balance(group, entry, packets, performance=performance)
    if next_room != room:
        packets.append(next_room.sync())
        if invitation is not None:
            invitation.visible_room = next_room.body()
    if rotating or (starting and root == CANDY):
        entry.cosmetic_rng.setstate(rng)
    if reporting_result:
        entry.cosmetic_rng.setstate(result['rng'])
    return [*packets, *visuals, *cooldowns(manager, entry.actor, now)]
