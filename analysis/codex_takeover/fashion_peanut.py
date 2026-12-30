"""掷花生的原召唤、接取窗口与续掷。"""
import copy
import hashlib
import math
from functools import lru_cache
from pathlib import Path
from secrets import randbelow
from xml.etree import ElementTree

from fashion_xiangsi_trees import Packet, SummonViews
from native_facing_fact import project as project_facing
from skill_protocol import build_cast_visual_probe


ROOT = 20163050
MISS = 20163052
CHAIN = 400200
HIDDEN = 400201
NAME = '掷花生'
POLICY = 'original peanut stages and landing weights; one scoped catch with terrain'
LANDING_SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/peanut_skill_rand_pos_original.xml'
LANDING_SHA = '341eddf27c8a5c4d6ebfe6d69b3a7cdfba9ea24c3fd41ca31b67167d111d733a'
RECIPES = {20161022: (20163054, 5000, 6000),
           20161023: (20163055, 4000, 5000),
           20161024: (20163056, 3000, 4000)}


@lru_cache(maxsize=1)
def landing_profiles():
    raw = LANDING_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != LANDING_SHA:
        raise ValueError('Original peanut landing table changed')
    table = ElementTree.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
    profiles = []
    for row in table.findall('SkillRandPosTable/mSkillRandPosRes/mSkillRandPosRes'):
        if int(row.attrib['iBuffId']) != CHAIN:
            continue
        lower, upper = (int(row.attrib[name]) for name in ('iBuffLayerMin', 'iBuffLayerMax'))
        bands = []
        for name in ('iAngleParamArray', 'iDistanceParamArray'):
            values = [int(value.attrib['v']) for value in row.find(name)]
            bands.append(tuple(zip(values[::3], values[1::3], values[2::3], strict=True)))
        profiles.append((lower, upper, *bands))
    return tuple(profiles)


def _roll(bands):
    draw = randbelow(sum(weight for _, _, weight in bands))
    for lower, upper, weight in bands:
        if draw < weight:
            return lower + randbelow(upper - lower)
        draw -= weight
    raise ValueError('Original peanut landing weights did not select a range')


def landing_offset(layers):
    angles, distances = next((angles, distances) for lo, hi, angles, distances in landing_profiles()
                             if lo <= layers <= hi)
    return _roll(angles), _roll(distances)


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    row = books()['rows'][ROOT]
    templates = {tid: dict(name='花生', level=90, hp=(1000, 1000), camp=9, nature=3,
                          buffs=(HIDDEN,), permanent_buffs=(HIDDEN,)) for tid in RECIPES}
    return dict(root=row, name=NAME, policy=POLICY, parents=(20161022,), children=(),
                templates=templates, lease_ms=6000, remove_birth_on_leave=True)


def configure(entry, scope, data):
    from native_entry_skills import args

    context = dict(scope=scope, target=entry.actor, literal_book_root=ROOT)
    before = entry.fresh_state(scope)
    ops = [op for frame in data['root']['functions']['LogicFunc']['frames']
           if entry.condition(frame['conditions'], before, context)
           for op in frame['operations']]
    if not ops:
        raise ValueError('本次掷花生已达到原连掷上限')
    op, = ops
    template = int(args(op)[0])
    _, _, lease_ms = RECIPES[template]
    return dict(data, parents=(template,), lease_ms=lease_ms)


def _continue(manager, group, work, scope, sample):
    from literal_skill_books import before_cast, native_battle

    now = manager.clock()
    entry, store = work['entry'], work['store']
    if (scope != work['scope'] or entry is not manager.c.active[0].entry_skills
            or store is not manager.c.active[2].store or manager.terrain.sender is not work['sender']
            or store.state.travel['pending'] is not None or store.state.powers[0][0] <= 0):
        return True, []
    marker = entry.fresh_state(scope)['buffs'].get(str(entry.actor), {}).get(str(CHAIN))
    if marker is None or marker['serial'] != work['serial'] or now >= marker['until']:
        return True, []
    if now < work['deadline']:
        result = work['ground']
        if result is None:
            result = work['ground'] = manager.terrain.take(work['ticket'])
        if result is None:
            return False, []
        if sample is not None and sample['position'][3] == group['peanut']['layer'] and not native_battle(sample):
            floor, = result['points']
            place = work['place']
            if (floor['ok'] and (floor['x'], floor['y']) == (place['x'], place['y'])
                    and abs(floor['physical_z'] - work['throw_height']) <= 2200):
                data = material()
                context = dict(scope=scope, target=entry.actor, literal_book_root=ROOT,
                               powers=store.state.powers, battle=False)
                before = entry.fresh_state(scope)
                entry.check(data['root'], before, context)
                before_cast(entry, data['root'], before, context)
                job = dict(spell=ROOT, scope=scope, entry=entry, store=store, flow=0,
                           places=[place], heights=[floor], request={'caster_direction': place['direction']},
                           data=data, peanut_chain=True)
                return True, manager._cast(job, sample=sample)
    return True, None


def cancel_work(work):
    if work['ticket'] is not None:
        work['terrain'].cancel_height(work['ticket'])


def wait(manager, group, sample):
    p = group['peanut']
    scope = group['scope']
    now = manager.clock()
    entry, store = p['entry'], p['store']
    phase = p['phase']
    if (entry is not manager.c.active[0].entry_skills or store is not manager.c.active[2].store
            or manager.terrain.sender is not p['sender'] or store.state.travel['pending'] is not None):
        return manager.clear_group(ROOT)
    if phase == 'miss' or (phase == 'throw' and now < p['due']):
        return []
    if phase == 'landing':
        done, packets = _continue(manager, group, p['work'], scope, sample)
        if done and manager.groups.get(ROOT) is group:
            if packets is not None:
                return manager.clear_group(ROOT)
            cancel_work(p.pop('work'))
            return miss(group, now)
        return packets
    result = catch(manager, group, scope, sample)
    if result is None:
        return miss(group, now)
    visual, packets, work = result
    p['work'] = work
    group['until'] = now + p['chain_ms']/1000
    return [visual, *packets]


def catch(manager, group, scope, sample):
    p = group['peanut']
    now = manager.clock()
    x, y, z = p['position']
    if sample is None or sample['position'][3] != p['layer']:
        return None
    px, py, pz = sample['physical_position']
    if math.hypot(px-x, py-y) > 200 or abs(pz-z) > 2200:
        return None
    entry = manager.c.active[0].entry_skills
    store = manager.c.active[2].store
    if store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None:
        return None
    actor, = group['actors']
    before = entry.fresh_state(scope)
    old = before['buffs'].get(str(entry.actor), {}).get(str(CHAIN))
    layers = min(9999, old['layers'] + 1) if old is not None and old['until'] > now else 1
    battle = sample.get('native_status', {}).get('battle', {})
    can_throw = layers < 9999 and battle.get('known') is True and not battle['value']
    state = copy.deepcopy(before)
    worker = copy.copy(entry)
    worker.state = state
    packets = []
    worker.add_buff(state, entry.actor, CHAIN, p['chain_ms'], packets, layers=layers,
                    literal_book=True, source=actor)
    if worker.serial == entry.serial:
        return None
    status = state['buffs'][str(entry.actor)][str(CHAIN)]
    status.update(literal_book_source=ROOT, literal_book_anchor=ROOT)
    state['version'] += 1
    landed = build_cast_visual_probe(p['action'], actor, 0, routine=0x101,
                                     caster_direction=p['direction'], target=entry.actor)
    place = None
    if can_throw:
        bearing, distance = landing_offset(layers)
        facing = project_facing(dict(scope=scope), sample).get('original_native_facing_radians', p['direction'])
        angle = (facing + math.radians(bearing)) % math.tau
        place = dict(key='peanut', x=round(px+distance*math.cos(angle)),
                     y=round(py+distance*math.sin(angle)), layer=p['layer'], direction=angle)
    store._commit(copy.deepcopy(store.state))
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    ticket = None
    if place is not None:
        ticket = manager.terrain.request(scope[2], scope[0], scope[1],
                    [{k: place[k] for k in ('key', 'x', 'y', 'layer')}], sample['position'][2])
    work = dict(group=group, scope=scope, entry=entry, store=store, sender=manager.terrain.sender,
                terrain=manager.terrain, serial=status['serial'], place=place, ticket=ticket, ground=None,
                throw_height=pz, deadline=now+3 if ticket else now)
    p['phase'] = 'landing'
    return landed, packets, work


def miss(group, now):
    p = group['peanut']
    p['phase'] = 'miss'
    group['until'] = now + 2.967
    actor, = group['actors']
    return [build_cast_visual_probe(MISS, actor, 0, routine=0x101, caster_direction=p['direction'])]


class Peanuts(SummonViews):
    def __init__(self, registry):
        super().__init__(registry, key='peanut', birth=HIDDEN, mark_statuses=lambda _: ())
        self.rethrows = {}

    def register(self, owner, group, clock):
        super().register(owner, group, clock)
        actor, = group['actors']
        self.views[owner.token][actor].cues.add('throw')

    def _changes(self, lease, actor, view):
        out = super()._changes(lease, actor, view)
        binding = self.live(actor) if view.visible else None
        if binding is not None:
            _, group = binding
            p = group['peanut']
            for kind, raw in p['cues'].items():
                if kind == 'throw' and p['phase'] != 'throw':
                    continue
                if kind not in view.cues:
                    out.append(Packet(raw, lease, actor, view, 'cue', delivery=self, mark=kind))
        return out

    def finish_miss(self, group, now):
        group['peanut']['cues']['miss'], = miss(group, now)

    def poll_owner(self, manager, lease, scope, sample):
        if scope is None or scope[0] != lease.actor or not self.registry.interaction_invites.live_scope(scope):
            return []
        self.registry._peer(lease, owner=True)
        out = []
        for key, work in tuple(self.rethrows.items()):
            if key[0] != lease.token:
                continue
            group = work['group']
            try:
                done, packets = _continue(manager, group, work, scope, sample)
            except OSError:
                continue
            except ValueError:
                done, packets = True, None
            if done:
                cancel_work(work)
                del self.rethrows[key]
            if packets is None:
                if self.live(key[1]) is not None:
                    self.finish_miss(group, manager.clock())
            else:
                out.extend(packets)

        now = manager.clock()
        for actor in tuple(self.groups):
            binding = self.live(actor)
            if binding is None:
                continue
            owner, group = binding
            p = group['peanut']
            if p['phase'] != 'throw' or now < p['due'] or (group['scope'][1], group['scope'][3]) != (scope[1], scope[3]):
                continue
            if owner is not lease and self.select(lease, scope, actor) is not group:
                continue
            try:
                result = catch(manager, group, scope, sample)
            except OSError:
                continue
            if result is not None:
                visual, packets, work = result
                p['cues']['catch'] = visual
                self.rethrows[lease.token, actor] = work
                out.extend(packets)
        return out

    def depart(self, lease, scope):
        for key, work in tuple(self.rethrows.items()):
            if key[0] == lease.token:
                cancel_work(work)
                del self.rethrows[key]
        return super().depart(lease, scope)
