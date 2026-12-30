"""原Timeline的多人点名来源及成员已提交花扇消费。"""
import copy

from native_dungeon_azhu import Timeline, Event
from native_azhu_party_yanwu import Path, mark_round, landing_requests, landed_flowers
from native_azhu_party_hazards import contacts, resolve


class OwnerTimeline(Timeline):
    def __init__(self, draft, *, actor, boss_actor, window):
        super().__init__(draft, actor=actor, boss_actor=boss_actor)
        self.window = window
        draft.travel['instance']['mechanics']['version'] = 3
        self.state.setdefault('party_last_actor', None)
        self.party_fans = []
        self.party_flowers = []

    def _at_ns(self, at):
        return self.window.start_ns + round((at - self.window.before['elapsed']) * 1_000_000)

    def _mark(self, at):
        source = self.window.party_snapshot
        marks, last = mark_round(self.draft.travel['instance']['map_id'],
            self.state['generation'], at, source.living(self._at_ns(at)),
            previous_actor=self.state['party_last_actor'])
        self.state['marks'].extend(copy.deepcopy(marks))
        self.state['party_last_actor'] = last
        self.state['next_mark'] += 30000

    def _land(self, mark, at, point):
        source = self.window.party_snapshot
        live = source.living(self._at_ns(at))
        paths = {participant: Path(participant, batch, self.window.start_ns,
                                  self.window.before['elapsed'])
                 for participant, batch in source.paths.items()}
        selected, requests = landing_requests((mark,), at, live, paths)
        if not selected:
            self.state['marks'].remove(mark)
            return
        rows = yield Event('ground', mark['id'], at, points=requests)
        flowers = landed_flowers(selected, requests, rows)
        self.state['marks'].remove(mark)
        self.state['flowers'].extend(copy.deepcopy(flowers))
        self.party_flowers.extend(copy.deepcopy(flowers))

    def _spawn_wave(self, at):
        old = {fan['id'] for fan in self.state['fans']}
        yield from super()._spawn_wave(at)
        self.party_fans.extend(copy.deepcopy(fan) for fan in self.state['fans'] if fan['id'] not in old)


class ReceiverTimeline:
    def __init__(self, draft, *, actor, boss_actor, window):
        self.draft = draft
        self.actor = actor
        self.boss_actor = boss_actor
        self.window = window
        self.state = draft.travel['instance']['mechanics']['state']
        self.events = []
        self.event_ns = {}
        self.complete = False
        self.source = copy.deepcopy(window.read.targets[boss_actor][1])

    def run_history(self, batch, *, start_ns):
        member = self.window.mechanic.member
        from native_azhu_party_yanwu import Participant
        participant = Participant(self.actor, member.lease.token, batch.scope[0], batch.before.epoch)
        s = self.state
        for frame in self.window.party_frames:
            left = max(start_ns, frame.start_ns)
            right = min(batch.after.received_ns, frame.end_ns)
            if left >= right:
                if frame.terminal:
                    s.update(closed=True, reason='exit', stacks=0, stacks_until=0, fan_hits={})
                    break
                continue
            self.source = copy.deepcopy(frame.source)
            begin, end = frame.time_at(left), frame.time_at(right)
            finished = (frame.terminal and right >= frame.start_ns
                        + round((frame.until - frame.elapsed) * 1_000_000))
            s['elapsed'] = begin
            if begin == end:
                if finished:
                    s.update(closed=True, reason='exit', stacks=0, stacks_until=0, fan_hits={})
                    break
                continue
            s['started'] = True
            path = Path(participant, batch, frame.start_ns, frame.elapsed)
            own = dict(generation=s['generation'], actor=self.actor, elapsed=begin,
                       fan_hits=copy.deepcopy(s['fan_hits']), stacks=s['stacks'], stacks_until=s['stacks_until'])
            found = contacts(batch.scope[2], frame.fans, frame.flowers,
                self.window.mechanic.hub.ground['lanterns'], (path,), {self.actor: own},
                left_ms=begin, right_ms=end)
            resolution = resolve({self.actor: own}, found, until_ms=end,
                                 fan_expiry={fan['id']: fan['until'] for fan in frame.fans})
            response = None
            while True:
                try:
                    contact, event = resolution.send(response)
                except StopIteration as result:
                    final = result.value[self.actor]
                    for key in ('elapsed', 'fan_hits', 'stacks', 'stacks_until'):
                        s[key] = copy.deepcopy(final[key])
                    break
                self.events.append(event)
                self.event_ns[event.identity] = contact.at_ns
                avoided = yield event
                response = avoided, self.draft.powers[0][0] > 0
            if self.draft.powers[0][0] <= 0:
                s.update(closed=True, reason='player-death', elapsed=self.events[-1].at,
                         stacks=0, stacks_until=0, fan_hits={})
                break
            if finished:
                s.update(closed=True, reason='exit', stacks=0, stacks_until=0, fan_hits={})
                break
        from native_azhu_party_gold import prune
        prune(s)
        s['position'] = list(batch.after.physical)
        s['received_ns'] = batch.after.received_ns
        s['sample_sequence'] += 1
        self.source = copy.deepcopy(self.window.read.targets[self.boss_actor][1])
        self.complete = True
        return s

    def sync_targets(self, targets):
        targets[self.boss_actor] = copy.deepcopy(self.source)


def create(window, draft):
    from native_azhu_party_receiver import Receiver
    mechanic = window.mechanic
    if type(mechanic) is Receiver:
        cls = ReceiverTimeline
    elif window.party_hub is not None:
        cls = OwnerTimeline
    else:
        return Timeline(draft, actor=window.read.entry.actor, boss_actor=mechanic.boss['actor'])
    return cls(draft, actor=window.read.entry.actor, boss_actor=mechanic.boss['actor'], window=window)
