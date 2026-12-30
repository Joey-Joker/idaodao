"""灵憩·一手好牌的出牌、取牌与场景同步。"""
import copy
import math
import random
from dataclasses import dataclass

from skill_protocol import build_cast_visual_probe, decode_cast_request
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave

ROOT, REVEAL, COLLECT = 20201382, 20201383, 20201384
POSE = 401590
ACTIONS = (REVEAL, COLLECT)
SPAWN_ACTIONS = (20201394, 20201395, 20201396)
NAME = '灵憩·一手好牌'
POLICY = 'original tile rolls and templates, scene-bound tiles'


def owned_pose(entry, state):
    pose = state['buffs'].get(str(entry.actor), {}).get(str(POSE))
    if (pose is not None and pose.get('literal_book_anchor') == ROOT
            and pose['source'] == entry.actor and entry.clock() < pose['until']):
        return pose
    return None


def prepare_reveal(entry, row):
    from literal_skill_books import material

    data = material()['rows']
    routes = row['functions']['LogicFunc']['frames']
    child = int(routes[entry.profile['_role_gender']]['operations'][0]['arguments'][2]['value'])
    frames = data[child]['functions']['LogicFunc']['frames']
    maximum = int(frames[0]['conditions'][0]['arguments'][0]['value'])
    trial = random.Random(0)
    trial.setstate(entry.cosmetic_rng.getstate())
    result = trial.randint(0, maximum)
    for frame in frames[1:]:
        low, high = (int(arg['value']) for arg in frame['conditions'][0]['arguments'])
        if low <= result <= high:
            args = [arg['value'] for arg in frame['operations'][0]['arguments']]
            template, lifetime, birth = map(int, (args[1], args[2], args[14]))
            npc = dict(name='麻将', level=90, hp=(1000, 1000), camp=14, nature=3, buffs=(birth,))
            summon = dict(root=row, name=NAME, parents=(template,), children=(), lease_ms=lifetime * 1000,
                          templates={template: npc}, remove_birth_on_leave=True, policy=POLICY)
            return summon, birth, trial.getstate()
    raise ValueError('原出牌随机区间未覆盖所选值')


@dataclass
class TileView:
    scope: tuple
    removals: tuple
    spawned: bool


class TilePacket(bytes):
    def __new__(cls, raw, lease, actor, view, *, spawn=False):
        packet = super().__new__(cls, raw)
        packet.lease, packet.actor, packet.view, packet.spawn = lease, actor, view, spawn
        return packet


class Tiles:
    """The registry lock serializes tile effects with each collector's commit."""

    def __init__(self, registry):
        self.registry = registry
        self.tiles = {}
        self.views = {}

    def _current(self, lease, scope):
        peer = self.registry.peers.get(lease.token)
        return (peer is not None and peer.lease is lease and peer.ready and peer.connection.fileno() >= 0
                and peer.member['hp'] > 0
                and (lease.actor, peer.member['map_id'], peer.scene, peer.member.get('instance', 0)) == scope)

    def publish(self, lease, group):
        actor, = group['actors']
        self.tiles[actor] = lease, group

    def retract(self, lease, group):
        actor, = group['actors']
        self.tiles.pop(actor, None)
        self.views.get(lease.token, {}).pop(actor, None)

    def select(self, lease, scope, actor):
        view = self.views.get(lease.token, {}).get(actor)
        if view is not None and view.spawned and view.scope == scope and self._current(lease, scope):
            binding = self.tiles.get(actor)
            if binding is not None:
                owner, group = binding
                original = group['scope']
                if self._current(owner, original) and (original[1], original[3]) == (scope[1], scope[3]):
                    return group
        return None

    def poll(self, lease, scope, sample):
        visible = self.views.get(lease.token, {})
        now = self.registry.clock()
        current = {}
        packets = []
        if scope is not None and self._current(lease, scope):
            from fashion_youyu_peers import VISIBLE_RADIUS

            for actor, (owner, group) in self.tiles.items():
                original = group['scope']
                if ((original[1], original[3]) != (scope[1], scope[3]) or not self._current(owner, original)
                        or now >= group['until']):
                    continue
                old = visible.get(actor)
                nearby = old is not None and old.scope == scope
                if sample is not None:
                    nearby = (sample['position'][3] == group['tile_layer']
                              and math.dist(sample['physical_position'], group['tile_position']) <= VISIBLE_RADIUS)
                if owner is lease or nearby:
                    current[actor] = (owner, group)
        updated = {}
        for actor, view in visible.items():
            if actor not in current and view.scope == scope and view.spawned:
                packets.extend((*view.removals, build_npc_leave(actor)))
        for actor, (owner, group) in current.items():
            view = visible.get(actor)
            if view is None or view.scope != scope:
                birth = group['tile_birth']
                view = TileView(scope, (build_buff_remove(actor, birth, 1),), owner is lease)
                if owner is not lease:
                    birth_packet = build_buff_add(actor, birth, actor, 1,
                        math.ceil((group['tile_birth_until'] - now) * 1000))
                    packets.extend((TilePacket(group['tile_spawn'], lease, actor, view, spawn=True),
                                    TilePacket(birth_packet, lease, actor, view)))
            if group.get('collected') and len(view.removals) == 1:
                bid, source, serial, statuses = group['tile_effect']
                if group['tile_collector'] != lease.actor:
                    effect = build_buff_add(actor, bid, source, serial,
                        math.ceil((group['until'] - now) * 1000), statuses=statuses)
                    packets.append(TilePacket(effect, lease, actor, view))
                view.removals += (build_buff_remove(actor, bid, serial),)
            updated[actor] = view
        if updated:
            self.views[lease.token] = updated
        else:
            self.views.pop(lease.token, None)
        return packets

    def send(self, lease, connection, packet):
        from native_local_server import wire

        with self.registry.lock:
            peer = self.registry._peer(lease, owner=True)
            if peer.connection is not connection:
                raise ValueError('麻将同步必须使用角色当前连接')
            view = self.views.get(lease.token, {}).get(packet.actor)
            binding = self.tiles.get(packet.actor)
            if view is not packet.view or binding is None or not self._current(lease, view.scope):
                return
            owner, group = binding
            if not self._current(owner, group['scope']) or self.registry.clock() >= group['until']:
                return
            if packet.spawn and view.spawned or not packet.spawn and not view.spawned:
                return
            connection.sendall(wire(packet))
            if packet.spawn:
                view.spawned = True

    def depart(self, lease, scope):
        owned = {actor for actor, (owner, _) in self.tiles.items() if owner is lease}
        for actor in owned:
            del self.tiles[actor]
        return [packet for actor, view in self.views.pop(lease.token, {}).items()
                if scope == view.scope and actor not in owned and view.spawned
                for packet in (*view.removals, build_npc_leave(actor))]


def action(manager, packet, scope, spell, flow, *, team):
    from native_fashion_summons import prepare_cast_state

    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    if ROOT not in c.profile.get('_literal_book_skills', ()) or not entry.handles(spell):
        raise ValueError('当前没有可用的出牌姿态')
    if store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None:
        raise ValueError('当前不能使用麻将动作')
    before = entry.fresh_state(scope)
    pose = owned_pose(entry, before)
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    if pose is None or sample is None:
        raise ValueError('无法确认本次出牌姿态或角色位置')
    req = decode_cast_request(packet)
    direction = req['caster_direction']
    if not math.isfinite(direction) or req['target_type'] in (2, 4, 7):
        raise ValueError('麻将动作目标无效')
    explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
    row = entry.row(spell)
    if spell == REVEAL:
        if explicit not in (0, entry.actor):
            raise ValueError('出牌动作只能对自身使用')
        data, birth, rng = prepare_reveal(entry, row)
        key = (scope, spell, flow)
        job = dict(data=data, spell=spell, scope=scope, flow=flow, request=req, entry=entry,
                   store=store, gender=c.profile['_role_gender'], key=key)
        packets = manager._cast_at_sample(job, sample)
        group = manager.groups[REVEAL]
        group.update(tile_birth=birth, pose_serial=pose['serial'], tile_position=tuple(sample['physical_position']),
                     tile_layer=sample['position'][3], tile_birth_until=group['until'])
        if team is not None:
            team.registry.mahjong_tiles.publish(team.lease, group)
        entry.cosmetic_rng.setstate(rng)
        return packets

    actor = explicit or req['selected_target_id']
    own = manager.groups.get(REVEAL)
    group = own if own is not None and own['actors'] == (actor,) else None
    if group is None and team is not None:
        group = team.registry.mahjong_tiles.select(team.lease, scope, actor)
    if (group is None or group.get('collected') or manager.clock() >= group['until']
            or group is own and (group['scope'] != scope or group['pose_serial'] != pose['serial'])):
        raise ValueError('本次麻将已经消失')
    if (sample['position'][3] != group['tile_layer']
            or math.dist(sample['physical_position'], group['tile_position']) > row['selection']['range']):
        raise ValueError('请选择范围内的麻将')
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
    birth = group['tile_birth']
    state['buffs'][str(actor)] = {str(birth): dict(id=birth, group=birth, source=actor, layers=1,
                                                until=group['until'], native=True)}
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    context = dict(scope=scope, powers=store.state.powers, literal_book_root=ROOT, target=actor)
    worker.operations(row, 'LogicFunc', state, context, packets)
    tile_buffs = state['buffs'].pop(str(actor))
    effect, = (buff for key, buff in tile_buffs.items() if key != str(birth))
    from literal_skill_books import buff_material, status_parameters
    statuses = status_parameters(effect['id'], buff_material()[effect['id']])
    visual = build_cast_visual_probe(COLLECT, entry.actor, flow, routine=0x101,
                                     target=actor, caster_direction=direction)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    group['collected'] = True
    group['tile_collector'] = entry.actor
    group['tile_effect'] = (effect['id'], effect['source'], effect['serial'], statuses)
    group['until'] = min(group['until'], effect['until'])
    group['birth_removals'] += (build_buff_remove(actor, effect['id'], effect['serial']),)
    own_leaves = manager.clear_group(REVEAL) if own is not None and own is not group else []
    return [*packets, visual, *own_leaves]
