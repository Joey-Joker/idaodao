"""Publish committed fashion follow groups to each client's native manager."""

from dataclasses import dataclass, replace
import math

from fashion_youyu_protocol import ADD, REMOVE, FollowUnit, follow_all, follow_modify


# QSFashionInteractConfig.xml mKnotOffset, decoded from the shipped SFC.
KNOT_X, KNOT_Y = 0, 60


@dataclass(frozen=True)
class State:
    token: str
    mode: str
    actors: tuple[int, ...]
    motion: bytes | None = None


class Packet(bytes):
    def __new__(cls, raw, owner, group, mode, before, after):
        packet = super().__new__(cls, raw)
        packet.owner, packet.group, packet.mode = owner, group, mode
        packet.before, packet.after = before, after
        return packet


def updates(owner, before, group, mode, views):
    """Moves are projected from fresh predecessor poses in the new manager."""
    packets = []
    state = before

    def append(raw, after):
        nonlocal state
        packets.append(Packet(raw, owner, group, mode, state, after))
        state = after

    if state is not None and (group is None or state.token != group.token):
        head = state.actors[0]
        append(follow_modify(head, head, REMOVE, knot_x=KNOT_X, knot_y=KNOT_Y,
                             x=0, y=0, direction=0), None)
    if group is None:
        return packets

    actors = tuple(member.lease.actor for member in group.members)
    head = actors[0]
    for actor in reversed(state.actors[1:] if state is not None else ()):
        if actor not in actors:
            remaining = tuple(member for member in state.actors if member != actor)
            append(follow_modify(head, actor, REMOVE, knot_x=KNOT_X, knot_y=KNOT_Y,
                                 x=0, y=0, direction=0), replace(state, actors=remaining, motion=None))
    for actor, view in zip(actors[1:], views[1:], strict=True):
        if state is not None and actor in state.actors:
            continue
        # The first ADD creates the native group before its first D41.
        attached = (head,) if state is None else state.actors
        after = State(group.token, mode, (*attached, actor))
        raw = follow_modify(head, actor, ADD, knot_x=KNOT_X, knot_y=KNOT_Y,
                            x=view.position[0], y=view.position[1], direction=view.direction)
        append(raw, after)
    if mode == 'new':
        # D41 supplies an absolute destination under each follower's RID.
        # Native new-mode heading adds pi before building the facing vector.
        rows = [FollowUnit(head, *views[0].position[:2], (views[0].direction - math.pi) % math.tau)]
        for actor, predecessor in zip(actors[1:], views[:-1], strict=True):
            angle = predecessor.direction
            x, y = predecessor.physical[:2]
            dx, dy = math.cos(angle), math.sin(angle)
            rows.append(FollowUnit(actor, round(x - KNOT_X * dy - KNOT_Y * dx),
                                   round(y + KNOT_X * dx - KNOT_Y * dy), (angle - math.pi) % math.tau))
        motion = follow_all(rows, knot_x=KNOT_X, knot_y=KNOT_Y)
        if motion != state.motion:
            append(motion, replace(state, motion=motion))
    return packets
