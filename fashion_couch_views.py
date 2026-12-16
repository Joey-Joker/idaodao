"""享榻床体、舞者与本人实际发送后的公共动作。"""
from dataclasses import dataclass
import math

from fashion_pendant_resources import XIANGTA as ROOT
from fashion_xiangsi_trees import Packet, SummonViews
from native_buff_protocol import build_buff_add
from native_raid_team import TeamRejected
from npc_protocol import build_npc_leave

POSES = (400263, 400264)


class CouchCue(bytes):
    def __new__(cls, raw, entry, scope, group):
        cue = super().__new__(cls, raw)
        cue.entry, cue.scope, cue.group = entry, scope, group
        cue.cancellation = entry.cancellation_serial
        cue.spell = int.from_bytes(raw[12:16], 'big')
        cue.show = group['couch'].get('show') if cue.spell == 20164134 else None
        cue.published = False
        return cue


@dataclass
class _Action:
    lease: object
    cue: CouchCue
    owner_key: tuple
    until: float
    recipients: dict


class CouchViews(SummonViews):
    def __init__(self, registry):
        super().__init__(registry, key='couch', birth=400261, mark_statuses=lambda _: (),
                         include_owner=False)
        self.placements = {}
        self.actions = {}
        self.serial = 0

    def register(self, owner, group, clock):
        actor, = group['actors']
        own = group['couch']
        own['actor'] = actor
        self.placements[actor] = own, group['scope']
        self.actions.pop(actor, None)
        super().register(owner, group, clock)

    def live(self, actor):
        binding = super().live(actor)
        if binding is not None:
            _, group = binding
            own = group['couch']
            placement = self.placements.get(actor)
            if (placement is not None and placement[0] is own and placement[1] == group['scope']
                    and own['entry'].scope == group['scope']):
                return binding
        return None

    def retract(self, owner, group):
        actor, = group['actors']
        binding = self.groups.get(actor)
        if binding is None or binding[0] is not owner or binding[1] is not group:
            return None
        self.actions.pop(actor, None)
        self.placements.pop(actor, None)
        return super().retract(owner, group)

    def current_birth(self, own, now):
        binding = self.live(own['actor'])
        if binding is None or binding[1]['couch'] is not own:
            return None
        remaining = math.ceil((binding[1]['until'] - now) * 1000)
        return (build_buff_add(own['actor'], self.birth, own['actor'], 1, remaining)
                if remaining > 0 else None)

    def marks(self, own):
        return ()

    def pose_visible(self, lease, viewer, subject, pose):
        if pose.id not in POSES or pose.anchor != ROOT or pose.source != subject.scope[0]:
            return False
        for actor in self.groups:
            group = self.visible_group(lease, viewer, actor)
            if group is None:
                continue
            entry = group['couch']['entry']
            if (subject.scope == group['scope'] and subject.generation == id(entry)
                    and (entry, pose.id, pose.serial) in group['owned_buffs']):
                row = entry.state['buffs'].get(str(entry.actor), {}).get(str(pose.id))
                if row is not None and row['serial'] == pose.serial and self.registry.clock() < row['until']:
                    return True
        return False

    def birth_releasable(self, lease, actor):
        view = self.views.get(lease.token, {}).get(actor)
        if view is None:
            return True
        parent = view.couch_parent
        return not self.peers.has_summon_pose(lease, parent['scope'][0], ROOT, POSES)

    def _source(self, lease, entry, cue):
        actor, = cue.group['actors']
        binding = self.live(actor)
        if (binding is None or binding[0] is not lease or binding[1] is not cue.group
                or cue.entry is not entry or cue.group['couch']['entry'] is not entry
                or entry.scope != cue.scope or cue.scope != cue.group['scope']
                or entry.cancellation_serial != cue.cancellation
                or cue.spell == 20164134 and (cue.show is None
                    or cue.group['couch'].get('show') is not cue.show)):
            return None
        try:
            source = self.peers._view(lease)
        except TeamRejected:
            return None
        if source.scope == cue.scope and source.generation == id(entry) and source.alive:
            return source
        return None

    def _recipient(self, lease, actor, view, group, source, owner_key):
        if (self.views.get(lease.token, {}).get(actor) is not view
                or not view.visible or not view.spawned or not view.birth):
            return None
        entered = self.peers.shown_entries.get(lease.token, {}).get(owner_key)
        if entered is None:
            return None
        try:
            viewer = self.peers._view(lease)
        except TeamRejected:
            return None
        if (self.peers._visible(source, viewer)
                and self.visible_group(lease, viewer, actor) is group):
            return viewer.key(lease), entered
        return None

    def publish_action(self, lease, entry, cue):
        with self.registry.lock:
            self.registry._peer(lease, owner=True)
            if cue.published:
                return
            cue.published = True
            source = self._source(lease, entry, cue)
            if source is None:
                return
            actor, = cue.group['actors']
            owner_key = source.key(lease)
            recipients = {}
            for token, views in self.views.items():
                view = views.get(actor)
                peer = self.registry.peers.get(token)
                if token == lease.token or view is None or peer is None:
                    continue
                binding = self._recipient(peer.lease, actor, view, cue.group, source, owner_key)
                if binding is not None:
                    recipients[token] = view, binding
            if recipients:
                self.serial += 1
                self.actions.setdefault(actor, {})[self.serial] = _Action(
                    lease, cue, owner_key, self.registry.clock() + 1., recipients)

    def _changes(self, lease, actor, view):
        binding = self.groups.get(actor)
        if binding is not None:
            view.couch_parent = binding[1]
        packets = super()._changes(lease, actor, view)
        actions = self.actions.get(actor, {})
        for serial, action in tuple(actions.items()):
            cue = action.cue
            source = self._source(action.lease, cue.entry, cue)
            if (self.registry.clock() >= action.until or source is None
                    or source.key(action.lease) != action.owner_key):
                del actions[serial]
                continue
            recipient = action.recipients.get(lease.token)
            if recipient is not None:
                captured_view, captured_entry = recipient
                if (captured_view is not view or self._recipient(
                        lease, actor, view, cue.group, source, action.owner_key) != captured_entry):
                    del action.recipients[lease.token]
                elif serial not in view.cues:
                    packets.append(Packet(bytes(cue), lease, actor, view, 'cue', delivery=self, mark=serial))
            if not action.recipients:
                del actions[serial]
        if not actions:
            self.actions.pop(actor, None)
        return packets

    def send(self, lease, connection, packet):
        with self.registry.lock:
            if not self.registry.interaction_invites.live_scope(packet.view.scope):
                return
            return super().send(lease, connection, packet)


class DancerViews(SummonViews):
    def __init__(self, registry):
        super().__init__(registry, key='dancer', birth=400265, mark_statuses=lambda _: (),
                         include_owner=False)

    def register_show(self, owner, group, records, clock):
        own = group['couch']
        show = own['show']
        for actor, record in zip(show[0], records, strict=True):
            if actor != record['actor']:
                raise ValueError('舞者记录与本次享乐身份不一致')
            dancer = dict(record, parent=group, placement=own, show=show)
            proxy = dict(actors=(actor,), scope=group['scope'],
                         until=min(group['until'], show[1]), dancer=dancer)
            super().register(owner, proxy, clock)

    def live(self, actor):
        binding = super().live(actor)
        if binding is None:
            return None
        owner, proxy = binding
        own = proxy['dancer']
        parent = own['parent']
        bed, = parent['actors']
        bed_binding = self.registry.couch_views.live(bed)
        if (bed_binding is not None and bed_binding[0] is owner and bed_binding[1] is parent
                and parent['couch'] is own['placement']
                and parent['couch'].get('show') is own['show']
                and parent['scope'] == proxy['scope']
                and self.groups[actor][2]() < min(parent['until'], own['show'][1])):
            return binding
        return None

    def retract(self, owner, group):
        actor, = group['actors']
        binding = self.groups.get(actor)
        if binding is None or binding[0] is not owner or binding[1] is not group:
            return None
        return super().retract(owner, group)

    def retract_show(self, owner, group, show):
        for actor in show[0]:
            binding = self.groups.get(actor)
            if (binding is not None and binding[0] is owner
                    and binding[1]['dancer']['parent'] is group
                    and binding[1]['dancer']['show'] is show):
                self.retract(owner, binding[1])

    def current_birth(self, own, now):
        return own['birth_packet']

    def marks(self, own):
        return ()

    def _changes(self, lease, actor, view):
        binding = self.groups.get(actor)
        if binding is not None:
            view.couch_show = binding[1]['dancer']['show']
        return super()._changes(lease, actor, view)

    def poll(self, lease, scope, sample):
        packets = super().poll(lease, scope, sample)
        return sorted(packets, key=lambda packet: (packet.action == 'leave'
                      and packet.actor == packet.view.couch_show[0][0]))

    def depart(self, lease, scope):
        male_leaves = {build_npc_leave(actor)
                       for actor, view in self.views.get(lease.token, {}).items()
                       if view.scope == scope and view.spawned and actor == view.couch_show[0][0]}
        packets = super().depart(lease, scope)
        return sorted(packets, key=lambda packet: packet in male_leaves)

    def send(self, lease, connection, packet):
        with self.registry.lock:
            if not self.registry.interaction_invites.live_scope(packet.view.scope):
                return
            if packet.action == 'leave' and packet.actor == packet.view.couch_show[0][0]:
                female = self.views.get(lease.token, {}).get(packet.view.couch_show[0][1])
                if female is not None and female.spawned and not female.visible:
                    return
            return super().send(lease, connection, packet)
