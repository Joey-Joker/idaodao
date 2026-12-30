"""入戏的戏台绑定、吟梦与戏台响应。"""
import copy
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from dataclasses import dataclass, field

from cooldown_protocol import CooldownRow, build_cooldown_instance
from fashion_pendant_resources import RUXI as ROOT
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe, decode_cast_request

SING = 20164141
READY = 400281
PERFORMER = 400284
AUDIENCE = 400283
LIGHT = 400290
REACTIONS = (20164144, 20164145, 20164146, 20164152)
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/ruxi_original_sing.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '39026492252f6e5072e556eb567f8dfe478346c2d37b3e603e783411e6566e78':
        raise ValueError('Original Ruxi performance definitions changed')
    return json.loads(raw)


def definitions():
    return {int(bid): row for bid, row in source()['buffs'].items()}


def cooldown_packet(remaining):
    row = source()['actions'][str(SING)]
    ms = int(row['cdLength'])
    return build_cooldown_instance([CooldownRow(1, row['group_at8'], min(remaining, ms), ms)])


@dataclass
class StageView:
    scope: tuple
    target: int
    spawned: bool = False
    pose: int | None = None
    light: int | None = None
    visuals: list = field(default_factory=list)


@dataclass(frozen=True)
class Permit:
    scope: tuple
    group: dict
    entry: object
    serial: int
    until: float


class AudiencePacket(bytes):
    def __new__(cls, packet, lease, group, view, *, spawn=False, effect=None, source=None):
        result = super().__new__(cls, packet)
        result.lease, result.group, result.view = lease, group, view
        result.spawn, result.effect, result.source = spawn, effect, source
        return result


class Audience:
    def __init__(self, registry):
        self.registry = registry
        self.stages = {}
        self.views = {}
        self.permits = {}

    def current(self, lease, scope):
        peer = self.registry.peers.get(lease.token)
        return (peer is not None and peer.lease is lease and peer.ready and peer.connection.fileno() >= 0
                and peer.member['hp'] > 0
                and (lease.actor, peer.member['map_id'], peer.scene, peer.member.get('instance', 0)) == scope)

    def register(self, lease, group):
        self.stages[lease.actor] = (lease, group)
        self.views.setdefault(lease.token, {})[lease.actor] = StageView(
            group['scope'], group['actors'][0], spawned=True)

    def retract(self, group):
        owner = group['scope'][0]
        binding = self.stages.get(owner)
        if binding is not None and binding[1] is group:
            del self.stages[owner]

    def live(self, lease, group, now):
        stage = group['ruxi']
        manager = stage['manager']
        return (self.current(lease, group['scope']) and manager.groups.get(ROOT) is group
                and manager._scope() == group['scope'] and now < group['until']
                and manager.c.active[0].entry_skills is stage['entry']
                and manager.c.active[2].store is stage['store']
                and ROOT in manager.c.profile.get('_literal_book_skills', ())
                and manager.terrain.sender is stage['sender']
                and stage['store'].state.powers[0][0] > 0
                and stage['store'].state.travel['pending'] is None)

    def performer(self, group, now):
        entry = group['ruxi']['entry']
        if entry.scope != group['scope']:
            return None
        pose = entry.state['buffs'].get(str(entry.actor), {}).get(str(PERFORMER))
        if pose is not None and pose['until'] > now and (entry, PERFORMER, pose['serial']) in group['owned_buffs']:
            return pose
        return None

    def position(self, group):
        actor, map_id, scene, _ = group['scope']
        return group['ruxi']['manager'].terrain.player_sample(scene, actor, map_id)

    @staticmethod
    def close_view(actor, view):
        packets = [build_buff_remove(actor, PERFORMER, view.pose)] if view.pose is not None else []
        return [*packets, build_npc_leave(view.target)]

    def publish_visual(self, manager, lease, scope, group, visual):
        from native_raid_team import MAX_OUTBOX

        actor = group['scope'][0]
        for token, visible in self.views.items():
            view = visible.get(actor)
            peer = self.registry.peers.get(token)
            if (token != lease.token and view is not None and view.spawned and view.target == group['actors'][0]
                    and peer is not None and self.current(peer.lease, view.scope) and len(view.visuals) < MAX_OUTBOX):
                view.visuals.append(AudiencePacket(visual, peer.lease, group, view,
                                                   source=(manager, lease, scope)))

    def permit_packets(self, manager, lease, scope, eligible, now):
        permit = self.permits.get(lease.token)
        if permit is not None:
            origin = permit.group['scope'][0]
            binding = self.stages.get(origin)
            valid = (permit.scope == scope and self.current(lease, scope) and now < permit.until
                     and binding is not None and binding[1] is permit.group and self.live(*binding, now)
                     and manager.c.active[0].entry_skills is permit.entry and self.performer(permit.group, now) is not None)
            if valid and (permit.until - now > 1 or origin not in eligible):
                return []
            del self.permits[lease.token]
        packets = [build_buff_remove(lease.actor, AUDIENCE, permit.serial)] if permit and permit.scope == scope else []
        if eligible:
            origin = min(eligible, key=eligible.get)
            _, group = self.stages[origin]
            entry = manager.c.active[0].entry_skills
            entry.serial = (entry.serial + 1) & 0xffffffff
            grant = source()['actions']['20164143']['functions']['LogicFunc']['frames'][0]['operations'][0]
            duration = int(grant['arguments'][3]['value'])
            self.permits[lease.token] = Permit(scope, group, entry, entry.serial, now + duration / 1000)
            buff = build_buff_add(lease.actor, AUDIENCE, origin, entry.serial, duration)
            packets.append(AudiencePacket(buff, lease, group, self.views[lease.token][origin],
                                          effect=(AUDIENCE, entry.serial)))
        return packets

    def poll(self, manager, lease, scope, sample):
        from fashion_youyu_peers import VISIBLE_RADIUS

        now = manager.clock()
        before = self.views.get(lease.token, {})
        visible = {}
        eligible = {}
        packets = []
        if scope is not None and self.current(lease, scope):
            for actor, (owner, group) in self.stages.items():
                original = group['scope']
                if (original[1], original[3]) != (scope[1], scope[3]) or not self.live(owner, group, now):
                    continue
                stage = group['ruxi']
                view = before.get(actor)
                near = (view is not None and view.scope == scope) if sample is None else (
                    sample['position'][3] == stage['layer']
                    and math.dist(sample['physical_position'], stage['point']) <= VISIBLE_RADIUS)
                if owner is not lease and not near:
                    continue
                target, = group['actors']
                if view is not None and view.scope == scope and view.spawned and view.target != target and owner is not lease:
                    packets.extend(self.close_view(actor, view))
                if view is None or view.scope != scope or view.target != target:
                    view = StageView(scope, target, spawned=owner is lease)
                visible[actor] = view
                if not view.spawned:
                    packets.append(AudiencePacket(stage['spawn'], lease, group, view, spawn=True))
                    for serial, (bid, expires) in enumerate(stage['births'], 1):
                        if now < expires:
                            source_actor = actor if bid == 400291 else target
                            buff = build_buff_add(target, bid, source_actor, serial, math.ceil((expires - now) * 1000))
                            packets.append(AudiencePacket(buff, lease, group, view, effect=(PERFORMER, view.pose)))
                pose = self.performer(group, now)
                if owner is not lease:
                    position = self.position(group)
                    if pose is not None and sample is not None and position is not None and sample['position'][3] == position['position'][3]:
                        distance = math.dist(sample['physical_position'], position['physical_position'])
                        if distance <= source()['actions']['20164143']['selection']['range']:
                            eligible[actor] = distance
                    if view.pose != (pose['serial'] if pose else None):
                        if view.pose is not None:
                            packets.append(build_buff_remove(actor, PERFORMER, view.pose))
                        view.pose = pose['serial'] if pose else None
                        if pose is not None:
                            buff = build_buff_add(actor, PERFORMER, actor, view.pose, math.ceil((pose['until'] - now) * 1000))
                            packets.append(AudiencePacket(buff, lease, group, view))
                light = stage.get('light')
                live = light is not None and now < light[1]
                if view.light != (light[0] if live else None):
                    if view.light is not None:
                        packets.append(build_buff_remove(target, LIGHT, view.light))
                    view.light = light[0] if live else None
                    if live:
                        buff = build_buff_add(target, LIGHT, actor, view.light, math.ceil((light[1] - now) * 1000))
                        packets.append(AudiencePacket(buff, lease, group, view, effect=(LIGHT, view.light)))
                packets.extend(view.visuals)
                view.visuals.clear()
        for actor, view in before.items():
            if actor in visible or view.scope != scope or not view.spawned or actor == lease.actor:
                continue
            packets.extend(self.close_view(actor, view))
        if visible:
            self.views[lease.token] = visible
        else:
            self.views.pop(lease.token, None)
        return packets + self.permit_packets(manager, lease, scope, eligible, now)

    def send(self, lease, connection, packet):
        from native_local_server import wire

        with self.registry.lock:
            if self.registry._peer(lease, owner=True).connection is not connection:
                raise ValueError('入戏同步必须使用角色当前连接')
            owner = packet.group['scope'][0]
            binding = self.stages.get(owner)
            view = self.views.get(lease.token, {}).get(owner)
            now = self.registry.clock()
            if (binding is None or binding[1] is not packet.group or view is not packet.view
                    or not self.live(*binding, now) or not self.current(lease, view.scope)):
                return
            if packet.source is not None:
                manager, source_lease, scope = packet.source
                if manager._scope() != scope or not self.current(source_lease, scope):
                    return
            if packet.effect is not None:
                bid, serial = packet.effect
                if bid == PERFORMER:
                    pose = self.performer(packet.group, now)
                    if pose is None or pose['serial'] != serial or view.pose != serial:
                        return
                elif bid == AUDIENCE:
                    permit = self.permits.get(lease.token)
                    if (permit is None or permit.serial != serial or permit.group is not packet.group
                            or now >= permit.until or self.performer(packet.group, now) is None):
                        return
                else:
                    light = packet.group['ruxi']['light']
                    if light[0] != serial or now >= light[1] or view.light != serial:
                        return
            if packet.spawn != view.spawned:
                connection.sendall(wire(packet))
                if packet.spawn:
                    view.spawned = True

    def depart(self, lease, scope):
        permit = self.permits.pop(lease.token, None)
        packets = [build_buff_remove(lease.actor, AUDIENCE, permit.serial)] if permit and permit.scope == scope else []
        for owner, view in self.views.pop(lease.token, {}).items():
            if owner == lease.actor or view.scope != scope or not view.spawned:
                continue
            packets.extend(self.close_view(owner, view))
        self.stages.pop(lease.actor, None)
        return packets


def react(manager, packet, scope, flow):
    from literal_skill_books import before_cast
    from native_fashion_summons import prepare_cast_state

    team = manager._online_team()
    if team is None:
        raise ValueError('当前无法勉励')
    request = decode_cast_request(packet)
    spell = request['spell_id']
    selected = request['selected_target_id']
    explicit = int(request['target_raw'], 16) if request['target_type'] in (1, 5) else 0
    actor = explicit or selected
    if (not actor or actor == scope[0] or selected not in (0, actor) or request['target_type'] in (2, 4, 7)
            or not math.isfinite(request['caster_direction'])):
        raise ValueError('请选择戏中人')
    audience = team.registry.ruxi_audience
    with team.registry.lock:
        now = manager.clock()
        entry, store = manager.c.active[0].entry_skills, manager.c.active[2].store
        permit = audience.permits.get(team.lease.token)
        binding = audience.stages.get(actor)
        origin = audience.stages.get(permit.group['scope'][0]) if permit is not None else None
        if (not audience.current(team.lease, scope) or store.state.powers[0][0] <= 0
                or store.state.travel['pending'] is not None or permit is None
                or permit.scope != scope or permit.entry is not entry or now >= permit.until
                or origin is None or origin[1] is not permit.group or not audience.live(*origin, now)
                or audience.performer(permit.group, now) is None
                or binding is None or not audience.live(*binding, now)):
            raise ValueError('当前没有勉励许可')
        _, group = binding
        original = group['scope']
        row = source()['actions'][str(spell)]
        sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
        position = audience.position(group)
        if ((original[1], original[3]) != (scope[1], scope[3]) or audience.performer(group, now) is None
                or sample is None or position is None or sample['position'][3] != position['position'][3]
                or math.dist(sample['physical_position'], position['physical_position']) > row['selection']['distanceMax']):
            raise ValueError('请选择范围内的戏中人')
        if any(manager.cooldowns.get((entry.actor, key), 0) > now for key in (0, spell)):
            raise ValueError('勉励尚在冷却')
        before = entry.fresh_state(scope)
        before_cast(entry, row, before, dict(scope=scope, powers=store.state.powers,
                                             literal_book_root=ROOT, target=actor))
        state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
        stage = group['ruxi']
        host = stage['entry']
        ready = host.state['buffs'][str(actor)].get('400282')
        callback = source()['actions']['20164148']
        light = (ready is not None and ready['until'] > now and (host, 400282, ready['serial']) in group['owned_buffs']
                 and position['position'][3] == stage['layer']
                 and math.dist(position['physical_position'], stage['point']) <= callback['selection']['range'])
        store._commit(copy.deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.scope, entry.state, entry.serial = scope, state, serial
        if light:
            operation = callback['functions']['LogicFunc']['frames'][0]['operations'][0]
            duration = int(operation['arguments'][3]['value'])
            stage['light_serial'] += 1
            stage['light'] = (stage['light_serial'], min(group['until'], now + duration / 1000))
        cd, gcd = int(row['cdLength']), row['gcd_ms']
        manager.cooldowns[(entry.actor, spell)] = now + cd / 1000
        manager.cooldowns[(entry.actor, 0)] = now + gcd / 1000
        manager.performance_gcd = (entry.actor, now + gcd / 1000, gcd)
        visual = build_cast_visual_probe(spell, entry.actor, flow, routine=0x101,
                                         caster_direction=request['caster_direction'], target=actor)
        audience.publish_visual(manager, team.lease, scope, group, visual)
        cooldown = build_cooldown_instance([CooldownRow(0, 0, gcd, gcd), CooldownRow(1, row['group_at8'], cd, cd)])
        return [*packets, visual, cooldown]


def poll(manager, group, scope):
    from native_fashion_summons import add_owned_buff

    stage = group['ruxi']
    entry = stage['entry']
    if (entry.scope != scope or manager.c.active[0].entry_skills is not entry
            or manager.terrain.sender is not stage['sender']):
        return []
    state = entry.state
    current = state['buffs'].get(str(entry.actor), {}).get(str(PERFORMER))
    now = manager.clock()
    if current is None or not 0 < current['until'] - now <= 5:
        return []
    binding = (entry, PERFORMER, current['serial'])
    if binding not in group['owned_buffs']:
        return []
    authored = source()
    row = authored['actions'][str(SING)]
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    if (sample is None or sample['position'][3] != stage['layer']
            or math.dist(sample['physical_position'], stage['point']) > row['selection']['distanceMax']):
        return []
    original_ms = dict(authored['actor_buffs'][str(entry.profile['_role_gender'] + 1)])[PERFORMER]
    duration = min(original_ms, math.floor((group['until'] - now) * 1000))
    if now + duration / 1000 <= current['until']:
        return []
    packets = []
    entry.serial = add_owned_buff(entry, state, entry.serial, packets, SING, PERFORMER, duration, anchor=ROOT)
    group['owned_buffs'] = tuple(row for row in group['owned_buffs'] if row != binding) + (
        (entry, PERFORMER, entry.serial),)
    return packets


def sing(manager, packet, scope, flow):
    from literal_skill_books import before_cast
    from native_fashion_summons import add_owned_buff, prepare_cast_state

    group = manager.groups.get(ROOT)
    now = manager.clock()
    if group is None or group['scope'] != scope or now >= group['until']:
        raise ValueError('戏台已消失')
    stage = group['ruxi']
    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    if (stage['entry'] is not entry or stage['store'] is not store
            or stage['sender'] is not manager.terrain.sender
            or ROOT not in c.profile.get('_literal_book_skills', ())
            or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None):
        raise ValueError('当前不能使用吟梦')
    if now < manager.cooldowns.get((entry.actor, SING), 0):
        raise ValueError('吟梦尚在冷却')

    target, = group['actors']
    request = decode_cast_request(packet)
    direction = request['caster_direction']
    selected = request['selected_target_id']
    explicit = int(request['target_raw'], 16) if request['target_type'] in (1, 5) else 0
    if (not math.isfinite(direction) or (selected or explicit) != target
            or (explicit and explicit != target) or request['target_type'] in (2, 4, 7)):
        raise ValueError('请选择本次召出的戏台')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample else {}
    authored = source()
    row = authored['actions'][str(SING)]
    if (battle.get('known') is not True or sample['position'][3] != stage['layer']
            or math.dist(sample['physical_position'], stage['point']) > row['selection']['distanceMax']):
        raise ValueError('无法确认角色在戏台旁')
    before = entry.fresh_state(scope)
    ready = before['buffs'].get(str(entry.actor), {}).get(str(READY))
    if ready is None or (entry, READY, ready['serial']) not in group['owned_buffs']:
        raise ValueError('当前没有吟梦状态')
    current = dict(scope=scope, powers=store.state.powers, battle=battle['value'],
                   literal_book_root=ROOT, target=target)
    entry.check(row, before, current)
    before_cast(entry, row, before, current)

    # 原PreCast要求实际选中的召唤物允许本次召唤者互动。
    # 原Logic由该戏台对自身执行动作，角色表现中的Buff按原模型生效。
    callback, = row['functions']['LogicFunc']['frames'][0]['operations']
    npc_spell = int(callback['arguments'][2]['value'])
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
    bound = []
    for buff, duration in authored['actor_buffs'][str(c.profile['_role_gender'] + 1)]:
        serial = add_owned_buff(entry, state, serial, packets, SING, buff, duration, anchor=ROOT)
        bound.append((entry, buff, serial))
    player_visual = build_cast_visual_probe(SING, entry.actor, flow, routine=0x101,
                                            caster_direction=direction, target=target)
    stage_visual = build_cast_visual_probe(npc_spell, target, flow, routine=0x101)
    ms = int(row['cdLength'])
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, serial
    group['owned_buffs'] += tuple(bound)
    manager.cooldowns[(entry.actor, SING)] = now + ms / 1000
    team = manager._online_team()
    if team is not None:
        with team.registry.lock:
            audience = team.registry.ruxi_audience
            for visual in (player_visual, stage_visual):
                audience.publish_visual(manager, team.lease, scope, group, visual)
    return [*packets, player_visual, stage_visual, cooldown_packet(ms)]
