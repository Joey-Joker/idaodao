"""双人时装玩法的等候、合演和退场状态。"""
import copy

from fashion_multi_interact import BELLS, OPERA, TEETERBOARD_COMPETITIVE, TEETERBOARD_LEISURE, TEETERBOARD_MODES
from fashion_skill_protocol import build_skill_change
import fashion_teeterboard_competitive as competitive
import fashion_zengyou as zengyou
from native_buff_protocol import build_buff_remove
from skill_behavior_protocol import with_behavior
from skill_protocol import build_cast_visual_probe

TEETERBOARD_ENTRIES = (20182647, 20182648)
TEETERBOARD_POSES = (400473, 400474)
COMPETITIVE_ENTRIES = (20182627, 20182631)
COMPETITIVE_LEAVE = 20182630
COMPETITIVE_COUNTDOWN = 400452
COMPETITIVE_SOLO = 400453
ENTRIES = {20182791: OPERA, 20182792: OPERA, 20201288: BELLS, 20201289: BELLS,
           **dict.fromkeys(COMPETITIVE_ENTRIES, TEETERBOARD_COMPETITIVE),
           **dict.fromkeys(TEETERBOARD_ENTRIES, TEETERBOARD_LEISURE)}
WAIT = {OPERA: 400619, BELLS: 401390, TEETERBOARD_COMPETITIVE: 400451, TEETERBOARD_LEISURE: 400471}
PLAY = {OPERA: 400629, BELLS: 401394}
LEAD = {OPERA: 2, BELLS: 1}
PERFORM = {OPERA: 20182793, BELLS: 20201290}
BIND = 1080
ANIMATION_LOCK = 1002


class PoseRejected(ValueError):
    pass


def waiting_seat(group, actor, root):
    from fashion_multi_performance import bound_live

    if root == zengyou.ROOT:
        return zengyou.waiting_seat(group, actor)
    seat = group['room'].slot_of(actor)
    performance = group.get('duet_seats', {}).get(actor)
    if seat not in (1, 2) or performance is None:
        return None
    entry, scope, pose = performance['entry'], performance['scope'], performance['pose']
    state = entry.state
    if (entry.scope == scope and state is not None and pose is not None and pose[0] == WAIT[root]
            and bound_live(entry, state, pose, entry.clock())):
        return scope, seat, pose
    return None


def partner_seat(manager, group, room, seat):
    """Only the live instance of the two occupied places can start a duet."""
    other = room.occupants()[3-seat]
    if not other:
        return None
    if group.get('duet') is not None:
        raise ValueError('另一位角色仍在退出上一次演出')
    saved = group['duet_seats'][other]
    team = manager._online_team()
    if team is None:
        raise ValueError('另一位角色已离开演出场景')
    if not team.registry.interaction_invites.live_scope(saved['scope']):
        raise ValueError('另一位角色已离开演出场景')
    return saved


def prepare(manager, group, room, entry, state, context, root, slot, flow, direction, now, authored):
    previous = partner_seat(manager, group, room, slot)
    if previous is None:
        return None, ()
    partner = previous['scope'][0]
    if root in TEETERBOARD_MODES:
        other_entry = previous['entry']
        wait, serial = previous['pose']
        remaining = (other_entry.state['buffs'].get(str(partner), {}).get(str(wait))
                     if other_entry.scope == previous['scope'] else None)
        if remaining is None or remaining['serial'] != serial or remaining['until'] <= other_entry.clock():
            raise ValueError('另一位角色已结束等候')
        actors = (entry.actor, partner) if slot == 1 else (partner, entry.actor)
        phase = dict(root=root, actors=actors, ends=group['until'], clear_at=now)
        if root == TEETERBOARD_COMPETITIVE:
            countdown = state['buffs'][str(entry.actor)][str(COMPETITIVE_COUNTDOWN)]
            phase.update(starter=entry.actor, start_at=countdown['until'], registry=manager._online_team().registry)
        return phase, ()
    leader, follower = (entry.actor, partner) if slot == LEAD[root] else (partner, entry.actor)
    follower_gender = entry.profile['_role_gender'] if follower == entry.actor else previous['gender']
    song = authored['rows'][str(PERFORM[root])]
    from native_entry_skills import args

    context = dict(context, target=follower, owned_duet_target=dict(gender=follower_gender))
    duration = None
    child = None
    for frame in song['functions']['LogicFunc']['frames']:
        if not entry.condition(frame['conditions'], state, context):
            continue
        for operation in frame['operations']:
            values = args(operation)
            if operation['operation_name'] == 'AddBuff' and int(values[2]) == PLAY[root]:
                duration = int(values[3])
            elif operation['operation_name'] == 'CastSkill':
                child = (int(values[2]), int(values[3]))
    if duration is None or child is None:
        raise ValueError('当前角色组合无法合演')
    clear = authored['rows'][str(child[0])]['functions']['LogicFunc']['frames'][0]['operations']
    if {int(args(action)[-1]) for action in clear} != {WAIT[root]}:
        raise ValueError('原合演准备状态已改变')
    heading = direction if leader == entry.actor else previous['direction']
    visual = build_cast_visual_probe(song['id'], leader, flow, routine=0x101, caster_direction=heading, target=follower)
    behavior = song['behaviorID']
    for frame in song['functions']['PreCastFunc']['frames']:
        if entry.condition(frame['conditions'], state, context):
            behavior = int(args(frame['operations'][0])[0])
            visual = with_behavior(visual, behavior)
    bind_ms = max(authored['behaviors'][str(behavior)]['bind_ms'])
    phase = dict(root=root, actors=(leader, follower), ends=now + duration/1000,
                 clear_at=now + child[1]/1000, animation_until=now + bind_ms/1000)
    return phase, (visual,)


def apply_pose(entry, state, performance, phase, packets, *, now, expire_wait):
    worker = copy.copy(entry)
    worker.state = state
    root = phase['root']
    actor = entry.actor
    if performance.get('duet') is not phase:
        if root == TEETERBOARD_LEISURE:
            from fashion_shangwan import ROOT as anchor
            slot = phase['actors'].index(actor)
            pose, source_skill = TEETERBOARD_POSES[slot], TEETERBOARD_ENTRIES[slot]
            effects = [(pose, actor, phase['ends'])]
        elif root == TEETERBOARD_COMPETITIVE:
            from fashion_shangwan import ROOT as anchor
            slot = phase['actors'].index(actor)
            pose, source_skill = WAIT[root], COMPETITIVE_ENTRIES[slot]
            effects = [(pose, actor, phase['ends'])] if performance['pose'] is None else []
            performance['actions'] += (COMPETITIVE_LEAVE,)
            packets.append(build_skill_change(COMPETITIVE_LEAVE, forget=False, source_type=1))
        else:
            anchor, pose, source_skill = root, PLAY[root], PERFORM[root]
            other, = (other for other in phase['actors'] if other != actor)
            effects = [(pose, actor, phase['ends']), (BIND, other, phase['ends'])]
            if phase['animation_until'] > now:
                effects.append((ANIMATION_LOCK, actor, phase['animation_until']))
        for buff, source, ends in effects:
            previous = worker.serial
            worker.add_buff(state, actor, buff, max(1, round((ends-now)*1000)), packets,
                            source=source, at=now, literal_book=True)
            if worker.serial == previous:
                raise PoseRejected('当前角色无法进入合演姿态')
            effect = state['buffs'][str(actor)][str(buff)]
            effect.update(literal_book_source=source_skill, literal_book_anchor=anchor)
            performance['owner_buffs'] += ((buff, effect['serial']),)
        performance['pose'] = (pose, state['buffs'][str(actor)][str(pose)]['serial'])
        performance['duet'] = phase
    if expire_wait and not performance.get('preparation_cleared'):
        owned = state['buffs'].get(str(actor), {})
        wait = COMPETITIVE_SOLO if root == TEETERBOARD_COMPETITIVE else WAIT[root]
        effect = owned.get(str(wait))
        if effect is not None and (wait, effect['serial']) in performance['owner_buffs']:
            packets.append(build_buff_remove(actor, wait, effect['serial']))
            del owned[str(wait)]
        performance['preparation_cleared'] = True
    return worker.serial


def advance(group, entry, state, performance, now, packets):
    phase = group.get('duet')
    if phase is None or entry.actor not in phase['actors']:
        return True
    room = group['room']
    if phase.get('ended') or not all(room.slot_of(actor) for actor in phase['actors']) or now >= phase['ends']:
        return False
    expire_wait = now >= phase['clear_at']
    if performance.get('duet') is phase:
        if expire_wait and not performance.get('preparation_cleared'):
            apply_pose(entry, state, performance, phase, packets, now=now, expire_wait=True)
    else:
        proposed = copy.deepcopy(state)
        next_performance = dict(performance)
        staged = []
        try:
            serial = apply_pose(entry, proposed, next_performance, phase, staged, now=now, expire_wait=expire_wait)
        except PoseRejected:
            return False
        state.update(proposed)
        performance.update(next_performance)
        entry.serial = serial
        packets.extend(staged)
    if phase['root'] == TEETERBOARD_COMPETITIVE:
        competitive.advance(group, phase, entry, performance, now, packets)
    return True


def leave(group, actor):
    seats = group.get('duet_seats')
    if seats is not None:
        phase = group.get('duet')
        if phase is not None and actor in phase['actors']:
            phase['ended'] = True
        seats.pop(actor, None)
        if not seats:
            group.pop('duet', None)
