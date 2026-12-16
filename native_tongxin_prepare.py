"""同心准备邀请，绑定当前两名在线队员和各自的场景。"""

from dataclasses import dataclass, replace
import struct

from native_raid_team import MAX_OUTBOX, PeerLease, TeamRejected
from skill_protocol import request_body, response
from skill_support import SKILL_RESTRICTED


REQUEST = 0x6472
RESULT = 0x6473
NOTICE = 0x6474
PREPARE = 1
MIN_LEVEL = 80
READY_SECONDS = 60
MEMBER = struct.Struct('>QBBB')


def prepare_notice(members, ready, *, quitter=None):
    # stPrepare_ntf: iAction, iCount, then ullRid/bState/bHas_create_tongxin/bBQuit.
    rows = b''.join(MEMBER.pack(member.actor, member in ready, 0, member is quitter) for member in members)
    return response(NOTICE, struct.pack('>ii', PREPARE, len(members)) + rows)


@dataclass(frozen=True)
class Preparation:
    members: tuple[PeerLease, PeerLease]
    scenes: tuple[tuple[int, int, str], tuple[int, int, str]]
    revision: int
    expires: float
    ready: frozenset[PeerLease] = frozenset()


class TongxinPreparation:
    def __init__(self, registry):
        self.registry = registry
        self.pending = {}

    @staticmethod
    def _scene(peer):
        return peer.member['map_id'], peer.member.get('instance', 0), peer.scene

    def _current(self, lease, scene):
        peer = self.registry.peers.get(lease.token)
        return (peer is not None and peer.lease is lease and peer.connection.fileno() >= 0
                and peer.ready and peer.member['hp'] > 0 and self._scene(peer) == scene)

    def expire(self):
        now = self.registry.clock()
        for team_id, state in tuple(self.pending.items()):
            room = self.registry.rooms.get(team_id)
            current = tuple(self._current(lease, scene) for lease, scene in zip(state.members, state.scenes))
            if (room is not None and room.revision == state.revision and room.members == state.members
                    and all(current) and now < state.expires):
                continue
            del self.pending[team_id]
            if len(state.ready) == len(state.members):
                continue
            quitter = next((lease for lease, live in zip(state.members, current) if not live), None)
            if quitter is None:
                quitter = next(lease for lease in state.members if lease not in state.ready)
            packet = prepare_notice(state.members, state.ready, quitter=quitter)
            self.registry._deliver([(lease, [packet]) for lease, live in zip(state.members, current)
                                   if live and len(self.registry.peers[lease.token].outbox) < MAX_OUTBOX])

    def handle(self, lease, packet):
        try:
            action, ready, quit_ = struct.unpack('>iBB', request_body(REQUEST, packet))
        except (ValueError, struct.error):
            return []
        if int.from_bytes(packet[16:24], 'big') != lease.actor:
            return []
        rejected = [response(RESULT, struct.pack('>I', SKILL_RESTRICTED))]
        if action != PREPARE or (ready, quit_) not in ((0, 0), (1, 0), (0, 1)):
            return rejected
        accepted = response(RESULT, bytes(4))
        with self.registry.lock:
            self.expire()
            try:
                room = self.registry._room(lease)
                if len(room.members) != 2:
                    return rejected
                first, second = (self.registry._peer(member) for member in room.members)
                scenes = self._scene(first), self._scene(second)
                if (scenes[0][:2] != scenes[1][:2] or min(first.member['level'], second.member['level']) < MIN_LEVEL
                        or not all(self._current(member, scene) for member, scene in zip(room.members, scenes))):
                    return rejected
                state = self.pending.get(room.team_id)
                if state is None:
                    if ready or quit_:
                        return rejected
                    state = Preparation(room.members, scenes, room.revision, self.registry.clock() + READY_SECONDS)
                elif ready and lease in state.ready:
                    return [accepted]
                elif len(state.ready) == len(state.members):
                    return rejected
                elif ready:
                    state = replace(state, ready=state.ready | {lease})
                elif not quit_:
                    return [accepted, prepare_notice(state.members, state.ready)]
                notification = prepare_notice(state.members, state.ready, quitter=lease if quit_ else None)
                self.registry._deliver([(member, [notification]) for member in state.members if member is not lease])
            except TeamRejected:
                return rejected
            if quit_:
                del self.pending[room.team_id]
            else:
                self.pending[room.team_id] = state
            return [accepted, notification]
