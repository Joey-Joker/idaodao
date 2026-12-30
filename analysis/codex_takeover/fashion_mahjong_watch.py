"""雀牌桌观战快照及其连接生命周期。"""

from dataclasses import dataclass, field
import struct

import fashion_mahjong_round as rounds
from native_raid_team import MAX_OUTBOX
from skill_protocol import response


WATCH, SNAPSHOT, LEAVE, LEFT = range(0x7C0B, 0x7C0F)
ALLOW, ALLOWED = 0x7C0F, 0x7C10
LIVE_MESSAGES = {
    rounds.PREPARE_DEADLINE, rounds.PREPARED, rounds.BEGIN, rounds.DICE, rounds.DEALT,
    rounds.CHANGE_START, rounds.CHANGED, rounds.LACK_START, rounds.LACKS, rounds.TURN,
    rounds.DISCARDED, rounds.GANGED, rounds.WON, rounds.POINTS, rounds.END, rounds.AUTO_CHANGED,
}
PLAYING = {'play', 'self_claim', 'auto_play', 'claim', 'rob_claim'}


def snapshot(room, viewer, target, match=None, *, error=0):
    if error:
        return response(SNAPSHOT, struct.pack('>QQQiiii', room, viewer, target, 0, 0, 0, error))
    body = struct.pack('>QQQiii', room, viewer, target, len(match.players),
                       match.players.index(match.current), 108 - len(match.wall))
    for index, actor in enumerate(match.players):
        cards = match.hands[actor]
        hands = cards if actor == target else [0] * len(cards)
        pengs = [meld[0] for meld in match.melds[actor] if len(meld) == 3]
        gangs = [meld[0] if actor == target or (actor, meld[0]) not in match.concealed_gangs else 0
                 for meld in match.melds[actor] if len(meld) == 4]
        wins = match.winning_cards[actor][-20:]
        thrown = match.discards[actor][-25:]
        body += struct.pack('>Q12i', actor, int(actor in match.ready), index, match.lacks[actor],
                            len(pengs), len(gangs), len(wins), len(thrown), match.scores[actor],
                            0, int(actor in match.won), len(hands), int(actor in match.automatic))
        tiles = (*hands, *pengs, *gangs, *wins, *thrown)
        body += struct.pack(f'>{len(tiles)}i', *tiles)
    return response(SNAPSHOT, body + bytes(4))


@dataclass(frozen=True)
class Watch:
    registry: object
    lease: object
    scope: tuple
    view: object
    target: object
    updates: list = field(default_factory=list, compare=False)

    @property
    def group(self):
        return self.view.group

    def peer(self):
        registry = self.registry
        peer = registry.peers.get(self.lease.token)
        if peer is None or peer.lease is not self.lease or peer.connection.fileno() < 0:
            return None
        group = self.group
        invitations = registry.interaction_invites
        view = invitations.inbox.get(self.lease.token, {}).get(group['room'].host)
        target = registry.peers.get(self.target.token)
        if (view is not self.view or view.visible_room is None or not invitations._current(view, peer)
                or target is None or target.lease is not self.target or not target.ready or target.connection.fileno() < 0
                or target.member['hp'] <= 0 or (target.member['map_id'], target.member.get('instance', 0)) != (self.scope[1], self.scope[3])
                or group['mahjong_leases'].get(self.target.actor) is not self.target
                or self.target.actor not in group.get('mahjong_watch_allowed', ())
                or 'mahjong_round' not in group):
            return None
        return peer

    def detach(self):
        with self.registry.lock:
            watchers = self.group['mahjong_watchers']
            if watchers.get(self.lease.token) is self:
                del watchers[self.lease.token]
            self.updates.clear()


def close(manager):
    watch = manager.mahjong_watch
    manager.mahjong_watch = None
    watch.detach()
    return response(LEFT, bytes(4))


def poll(manager, scope, team, *, leaving=False):
    watch = manager.mahjong_watch
    if watch is None:
        return []
    if (leaving or scope != watch.scope or team is None or team.lease is not watch.lease
            or watch.group['mahjong_watchers'].get(watch.lease.token) is not watch
            or watch.peer() is None):
        packet = close(manager)
        return [packet] if scope == watch.scope else []
    packets = watch.updates[:]
    watch.updates.clear()
    return packets


def request(manager, team, scope, mid, first, second):
    if mid == LEAVE:
        watch = manager.mahjong_watch
        if watch is not None and watch.group['room'].host == first and second == scope[0]:
            return [close(manager)]
        return [response(LEFT, struct.pack('>i', rounds.NOT_IN_ROOM))]
    target = second
    if first != scope[0] or team is None or manager.mahjong_seat is not None:
        return [snapshot(0, scope[0], target, error=rounds.NOT_IN_ROOM)]
    visible = team.registry.interaction_invites.inbox.get(team.lease.token, {}).values()
    view = next((view for view in visible if view.guest_scope == scope and view.group['room'].kind == 288
                 and target in view.group.get('mahjong_leases', {})), None)
    if view is None:
        return [snapshot(0, scope[0], target, error=rounds.NOT_IN_ROOM)]
    group = view.group
    room = group['room'].host
    match = group.get('mahjong_round')
    if match is None or match.phase not in PLAYING:
        return [snapshot(room, scope[0], target, error=rounds.WRONG_PLAY_PHASE)]
    lease = group['mahjong_leases'][target]
    watch = Watch(team.registry, team.lease, scope, view, lease)
    if watch.peer() is None:
        return [snapshot(room, scope[0], target, error=rounds.NOT_IN_ROOM)]
    packets = [snapshot(room, scope[0], target, match)]
    if manager.mahjong_watch is not None:
        packets.insert(0, close(manager))
    manager.mahjong_watch = watch
    group.setdefault('mahjong_watchers', {})[team.lease.token] = watch
    return packets


def publish(group, out):
    for watch in tuple(group.get('mahjong_watchers', {}).values()):
        peer = watch.peer()
        if peer is None:
            watch.detach()
            continue
        packets = [packet for packet in out.get(watch.target.actor, ())
                   if int.from_bytes(packet[4:8], 'big') in LIVE_MESSAGES]
        if len(watch.updates) + len(packets) > MAX_OUTBOX:
            watch.detach()
        else:
            watch.updates.extend(packets)
