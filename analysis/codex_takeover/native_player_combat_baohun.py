"""爆魂诀受到玩家伤害后，从受击位置施放已付款的第二段。"""
from dataclasses import dataclass
import math

from native_career_wudu_baohun import BAOHUN, SECOND, second_phase, issue
from native_career_counter_motion import grounded_path, retreat_points
from native_career_mechanic_state import profile_fingerprint
from native_entry_motion import MAX_DRIFT, QUERY_SECONDS


def split_actions(controller, actions, facts):
    requested = [a for a in actions if a['kind'] == 'authorized_followup' and a.get('source_root') == BAOHUN]
    if not requested:
        return actions
    entry = controller.entry
    armed = controller._base_state['career_semantics']['5']['statuses']['baohun_armed']
    follow, = requested
    cast = controller.owner.casts.get((BAOHUN, armed['flow']))
    if (follow['skill'] != SECOND or follow['reason'] != 'actual_incoming_hit'
        or follow['original_cast_key'] != armed['cast_key'] or follow['generation'] != entry.generation
        or not facts['hit'] or facts['damage'] <= 0 or facts['now'] >= armed['incoming_until']
        or not cast or not cast['charged'] or cast['entry_generation'] != entry.generation
        or cast['entry_controller'] != id(entry)):
        raise ValueError('爆魂受击二段须有本次命中和仍有效的原施放')
    retreat, = [a for a in actions if a['kind'] == 'retreat' and a.get('source_root') == BAOHUN]
    if retreat['relative'] != 'backward' or retreat['distance_cm'] != 300:
        raise ValueError('爆魂受击后撤的动作来源不符')
    controller.baohun_reaction = dict(event=facts['event_id'], flow=armed['flow'], generation=entry.generation,
        scope=tuple(entry.scope), profile=profile_fingerprint(entry.profile), position=tuple(facts['position']),
        direction=facts.get('original_native_facing_radians',cast['request']['caster_direction']))
    return [a for a in actions if a is not follow and a is not retreat]


@dataclass
class Reaction:
    hit: dict
    cast: object
    motion_visual: bytes | None = None
    ticket: object = None
    points: tuple = ()
    deadline: float = 0.


def register(player, relation, hit):
    job = player.manager.transfers.jobs[hit['event']]
    if not job.target_committed or job.request.target is not player.tx.binding or relation.target is not player.lease:
        raise ValueError('爆魂受击二段需要已保存的原玩家命中')
    player.baohun_reaction = Reaction(hit,player.host.casts[(BAOHUN,hit['flow'])])


def discard(player):
    reaction = player.baohun_reaction
    if reaction is not None and reaction.ticket:
        player.host.terrain.cancel_height(reaction.ticket)
    player.baohun_reaction = None


def poll(player):
    reaction = player.baohun_reaction
    hit = reaction.hit
    entry, host = player.entry, player.host
    job = player.manager.transfers.jobs.get(hit['event'])
    if (job is None or entry.generation != reaction.cast['entry_generation'] or entry.scope != hit['scope']
        or hit['profile'] != profile_fingerprint(entry.profile) or host.store.state.powers[0][0] <= 0
        or host.casts.get((BAOHUN,hit['flow'])) is not reaction.cast):
        discard(player)
        return ()

    sample = host._sample()
    if sample is None or sample['position'][3] != hit['position'][3]:
        discard(player)
        return ()
    can_retreat = math.dist(sample['physical_position'][:3],hit['position'][:3]) <= MAX_DRIFT
    direction = hit['direction'] + math.pi
    now = entry.clock()
    packets = []
    if reaction.motion_visual is None:
        if job.status != 'settled' or player.tx.blocked or player.zhenwu_area is not None:
            return ()
        player.manager.transfers._check(job)
        if not job.ack.accepted or job.ack.value['baohun_reaction'] != hit:
            raise ValueError('爆魂受击二段的原伤害回执改变')

        context = entry.authority('snapshot',dict(spell=BAOHUN,flow=hit['flow'],target=0,observe_only=True))
        packet, source = second_phase(entry,reaction.cast,hit['flow'],entry.generation+1,entry.state,context,
                                      hit_position=hit['position'])
        entry.cancel('new_entry')
        entry.generation = source.sequence.plan['generation']
        issued = issue(entry,(reaction.cast,packet,source),incoming=True)
        from native_player_combat_driver import feedback
        reaction.motion_visual = feedback(packet)
        packets.extend(host.accepted(issued))

        if can_retreat:
            wire = sample['position']
            reaction.points = retreat_points(wire,direction,'baohun:'+hit['event'])
            reaction.ticket = host.terrain.request(entry.scope[2],entry.actor,entry.scope[1],list(reaction.points),wire[2])
            reaction.deadline = now + QUERY_SECONDS

    if not can_retreat or not reaction.ticket or now >= reaction.deadline:
        discard(player)
        return packets
    answer = host.terrain.take(reaction.ticket)
    if answer is None:
        return packets
    player.baohun_reaction = None
    try:
        path = grounded_path(host,entry.scope,reaction.points,sample,answer)
    except ValueError as error:
        host.emit('wudu_baohun_retreat_rejected',reason=str(error))
        return packets
    if len(path) > 1:
        from common_motion_protocol import append_events
        from skill_movement_protocol import build_move_event,MovePoint
        event = build_move_event([MovePoint(*v) for v in path],direction)
        packets.append(append_events(reaction.motion_visual,[event]))
    return packets
