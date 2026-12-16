"""鱼乐泡泡鱼的公共可见性与本人回执后的配对动作。"""
from dataclasses import dataclass
import math

from fashion_xiangsi_trees import Packet, SummonViews
from native_buff_protocol import build_buff_add
from native_raid_team import TeamRejected


class FishCue(bytes):
    def __new__(cls, npc_raw, entry, scope, group, player_visual):
        cue = super().__new__(cls, npc_raw)
        cue.entry, cue.scope = entry, scope
        cue.cancellation = entry.cancellation_serial
        cue.group, cue.player_visual = group, bytes(player_visual)
        cue.published = False
        return cue


@dataclass
class _Action:
    lease: object
    cue: FishCue
    owner_key: tuple
    until: float
    recipients: dict


class FishViews(SummonViews):
    def __init__(self, registry):
        super().__init__(registry, key='fish', birth=400401, mark_statuses=lambda _: (),
                         include_owner=False)
        self.actions = {}
        self.serial = 0

    def register(self, owner, group, clock):
        actor, = group['actors']
        group['fish']['actor'] = actor
        self.actions.pop(actor, None)
        super().register(owner, group, clock)

    def retract(self, owner, group):
        actor, = group['actors']
        binding = self.groups.get(actor)
        if binding is None or binding[0] is not owner or binding[1] is not group:
            return None
        self.actions.pop(actor, None)
        return super().retract(owner, group)

    def current_birth(self, own, now):
        binding = self.live(own['actor'])
        if binding is None or binding[1]['fish'] is not own:
            return None
        remaining = math.ceil((binding[1]['until'] - now) * 1000)
        return build_buff_add(own['actor'], self.birth, binding[0].actor, 1, remaining) if remaining > 0 else None

    def marks(self, own):
        return ()

    def _source(self, lease, entry, cue):
        actor, = cue.group['actors']
        binding = self.live(actor)
        if (binding is None or binding[0] is not lease or binding[1] is not cue.group
                or cue.entry is not entry or cue.group['fish']['entry'] is not entry
                or entry.scope != cue.scope or cue.scope != cue.group['scope']
                or entry.cancellation_serial != cue.cancellation):
            return None
        own = cue.group['fish']
        buff = entry.state['buffs'].get(str(lease.actor), {}).get(str(own['buff']))
        if buff is None or buff['serial'] != own['serial'] or entry.clock() >= buff['until']:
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
                or not view.visible or not view.birth):
            return None
        shown_entry = self.peers.shown_entries.get(lease.token, {}).get(owner_key)
        if shown_entry is None:
            return None
        try:
            viewer = self.peers._view(lease)
        except TeamRejected:
            return None
        if (self.peers._visible(source, viewer)
                and self.visible_group(lease, viewer, actor) is group):
            return viewer.key(lease), shown_entry
        return None

    def publish_action(self, lease, entry, cue):
        """由Owner.response_sent在NPC原包实际发出后调用。"""
        from fashion_youyu_peers import FRESH_SECONDS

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
                if token == lease.token:
                    continue
                view = views.get(actor)
                peer = self.registry.peers.get(token)
                if view is None or peer is None:
                    continue
                binding = self._recipient(peer.lease, actor, view, cue.group, source, owner_key)
                if binding is not None:
                    recipients[token] = view, binding
            if recipients:
                self.serial += 1
                self.actions.setdefault(actor, {})[self.serial] = _Action(
                    lease, cue, owner_key, self.registry.clock() + FRESH_SECONDS, recipients)

    def _changes(self, lease, actor, view):
        packets = super()._changes(lease, actor, view)
        actions = self.actions.get(actor, {})
        now = self.registry.clock()
        for serial, action in tuple(actions.items()):
            cue = action.cue
            source = self._source(action.lease, cue.entry, cue)
            if now > action.until or source is None or source.key(action.lease) != action.owner_key:
                del actions[serial]
                continue
            recipient = action.recipients.get(lease.token)
            if recipient is None:
                continue
            captured_view, binding = recipient
            if (captured_view is not view
                    or self._recipient(lease, actor, view, cue.group, source, action.owner_key) != binding):
                del action.recipients[lease.token]
            else:
                for step, raw in enumerate((cue.player_visual, bytes(cue))):
                    mark = serial, step
                    if mark not in view.cues:
                        packets.append(Packet(raw, lease, actor, view, 'cue', delivery=self, mark=mark))
            if not action.recipients:
                del actions[serial]
        if not actions:
            self.actions.pop(actor, None)
        return packets

    def send(self, lease, connection, packet):
        with self.registry.lock:
            if packet.action == 'cue':
                serial, step = packet.mark
                if step == 1 and (serial, 0) not in packet.view.cues:
                    return
            return super().send(lease, connection, packet)
