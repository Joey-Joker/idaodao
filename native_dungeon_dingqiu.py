"""11512:1 丁裘。Only source-backed facts are three waves and four mob-only traps.

Thresholds, wave size, bounty scaling, trap radius and effect values are offline
choices because the recovered references do not specify them.
"""
from dataclasses import replace
import copy
import math
from uuid import uuid4

from native_dungeon_hazard import HazardHit

from native_dungeon_packets import build_npc_move, build_npc_walk_speed, build_unit_powers
from native_dungeon_dingqiu_state import actor as _actor, initial as initial_state
from native_dungeon_units import position, prepare_death
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn

MAP_ID = 11512
MAP_IDS = (11512, 11520)
BOSS_ID = 1
WAVE_THRESHOLDS = (70, 40, 10)
WAVE_TEMPLATES = (20112519, 20112520, 20112521)
WAVE_HP = (18000, 30000, 45000)
WAVE_DINGLI = (3000, 5000, 8000)
WAVE_DEFENSE = (400, 800, 1400)
WAVE_SIZE = 2
MOB_SPEED = 650
MOB_FOLLOW_DISTANCE = 450
MOB_REACH = 500
MOB_DAMAGE_PERCENT = (2, 3, 4)
TRAP_STEP_RADIUS = 900
TRAP_MOB_RADIUS = 2500
TRAP_ARMOR_FACTOR = .4
TRAP_SPIKE_DAMAGE = 9000
TRAP_ENHANCEMENT_FACTOR = 1.5
TRAP_POISON_SECONDS = 5
TRAP_POISON_FRACTION = .1
TRAP_POINTS = (
    (20112548, '青龙陷阱', 218615, 89868, 'armor_break'),
    (20112549, '白虎陷阱', 222179, 89896, 'spikes'),
    (20112550, '朱雀陷阱', 222189, 92453, 'spawn_enhancement'),
    (20112551, '玄武陷阱', 218655, 92449, 'poison'),
)


class Dingqiu:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.instance = runtime.instance
        self.pending = None
        self.retry_at = 0
        self.traps = []
        self.wave_ground = ()
        self.mob_actors = set()
        self.player_position = None
        self.walk = None
        saved = runtime.context.get('dingqiu')
        self.used_traps = set(saved['used_traps']) if saved else set()
        self.serial = uuid4().int
        self.next_damage = 0.
        self.closed = False

    def active(self):
        return (not self.closed and self.r.active() and self.r.document_mechanics is self
                and self.r.instance == self.instance and self.r.boss is self.boss
                and self.r.context['map_id'] in MAP_IDS and self.boss['row']['boss_id'] == BOSS_ID)

    def cleanup(self, *, send_leave=True):
        self.closed = True
        self.pending = None
        self.walk = None
        visible = [node for node in self.traps if node['visible']]
        for node in visible:
            node['visible'] = False
        packets = [build_npc_leave(node['actor']) for node in visible]
        for actor in self.mob_actors:
            node = self.r.dungeon_units.get(actor)
            if node is not None and node['visible']:
                node['visible'] = False
                if send_leave:
                    packets.append(build_npc_leave(actor))
        if self.r.context is not None and 'dingqiu' in self.r.context:
            proposed = copy.deepcopy(self.r.store.state)
            proposed.travel['instance'].pop('dingqiu')
            self.r._commit(proposed)
        return packets

    def _saved_state(self):
        return copy.deepcopy(self.r.context.get('dingqiu', initial_state()))

    def _install_state(self, state):
        self.used_traps = set(state['used_traps'])

    def _commit_state(self, state):
        proposed = copy.deepcopy(self.r.store.state)
        proposed.travel['instance']['dingqiu'] = state
        self.r._commit(proposed)
        self._install_state(state)

    def _restore_effects(self, node):
        state = self.r.context.get('dingqiu')
        if state is None:
            return
        key = str(node['actor'])
        if key in state['armor_break']:
            node['armor_break_until'] = state['armor_break'][key]
        if key in state['poison']:
            node['poison_until'], node['poison_next'] = state['poison'][key]

    def open_stage(self, job, player):
        return None, []

    def inside(self, job, player):
        return None

    def block(self, job, player, plan):
        return None

    def _request_traps(self, now):
        if self.pending is not None or now < self.retry_at:
            return []
        points = [dict(key=f'{self.instance}:dingqiu:trap:{i}', x=x, y=y,
                       layer=self.boss['wire'][3])
                  for i, (_, _, x, y, _) in enumerate(TRAP_POINTS)]
        x, y, _, layer = self.boss['spawn_wire']
        points.extend(dict(key=f'{self.instance}:dingqiu:spawn:{slot}', x=x + offset, y=y + 2700,
                           layer=layer) for slot, offset in enumerate((-350, 350)))
        request_id = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                                            points, self.boss['spawn_wire'][2])
        if request_id is None:
            self.retry_at = now + 1
            return []
        self.pending = dict(id=request_id, keys={p['key'] for p in points}, deadline=now + 9)
        return []

    def _spawn_traps(self, now):
        response = self.r.terrain.take(self.pending['id'])
        if response is None:
            if now < self.pending['deadline']:
                return []
            self.pending = None
            self.retry_at = now + 1
            return []
        pending = self.pending
        self.pending = None
        if response.get('scene', self.r.scene) != self.r.scene:
            self.retry_at = now + 1
            return []
        by_key = {p['key']: p for p in response.get('points', ()) if p.get('ok')}
        if pending['keys'] - by_key.keys():
            self.retry_at = now + 1
            return []
        attrs = self.boss['row']['original_definition']['attributes']
        camp = int(attrs.get('dwGang', 9))
        nature = int(attrs.get('dwAttitude', 3))
        packets = []
        for i, (template, name, x, y, effect) in enumerate(TRAP_POINTS):
            key = f'{self.instance}:dingqiu:trap:{i}'
            point = by_key[key]
            wire = (round(point['x']), round(point['y']), round(point['wire_z']), self.boss['wire'][3])
            physical = (point['x'], point['y'], point['physical_z'], wire[3])
            actor = _actor(f'dingqiu-trap:{self.instance}:{i}')
            node = dict(index=i, actor=actor, template_id=template, name=name, kind=effect,
                        wire=wire, physical=physical, visible=True)
            self.traps.append(node)
            packets.append(build_npc_spawn(NpcSpawn(actor, template, *wire[:3], layer=wire[3],
                name=name, level=self.boss['row']['level'], camp=camp, nature=nature)))
        self.wave_ground = tuple(by_key[f'{self.instance}:dingqiu:spawn:{slot}'] for slot in range(WAVE_SIZE))
        self.r.emit('dungeon_dingqiu_traps_spawned', instance=self.instance, count=len(self.traps))
        return packets

    def _actors(self, wave):
        return tuple(_actor(f'dingqiu-mob:{self.instance}:{wave}:{slot}')
                     for slot in range(WAVE_SIZE))

    def _make_mob(self, wave, slot, actor, saved_hp=None):
        r = self.r
        template = WAVE_TEMPLATES[wave]
        maximum = WAVE_HP[wave]
        dingli = WAVE_DINGLI[wave]
        current, saved_maximum = saved_hp if saved_hp is not None else (maximum, maximum)
        if saved_hp is not None:
            maximum = saved_maximum
        point = self.wave_ground[slot]
        wire = (round(point['x']), round(point['y']), round(point['wire_z']), self.boss['wire'][3])
        physical = (point['x'], point['y'], point['physical_z'], wire[3])
        name = ('江洋大盗（低赏金）', '江洋大盗（中赏金）', '江洋大盗（高赏金）')[wave]
        attrs = dict(nMAX_HP=str(maximum), nMAX_DINGLI=str(dingli), nLevel=str(r.boss['row']['level']),
                     nWAIGONG_DEF=str(WAVE_DEFENSE[wave]), nNEIGONG_DEF=str(WAVE_DEFENSE[wave]))
        row = dict(boss_id=BOSS_ID, template_id=template, name=name, level=r.boss['row']['level'],
                   max_hp=maximum, skills=[], position=dict(map_id=r.context['map_id'], x=wire[0], y=wire[1],
                   z=wire[2], layer=wire[3]), original_definition=dict(attributes=attrs))
        node = dict(row=row, actor=actor, hp=(current, maximum), dingli=(dingli, dingli),
                    wire=wire, physical=physical, spawn_wire=wire, spawn_physical=physical,
                    step=None, aggro=False, phase=0, next_attack=0, skill_ready={},
                    last_move=r.clock(), skill_index=0, target_is_boss=False, enemy=True,
                    visible=True, service=False, wave=wave)
        return node

    def _spawn_wave(self, wave):
        r = self.r
        context = r.store.state.travel['instance']
        nodes = []
        proposed = copy.deepcopy(r.store.state)
        hp = proposed.travel['instance']['hp']
        for slot, actor in enumerate(self._actors(wave)):
            key = str(actor)
            if actor in context['dead']:
                continue
            saved = context['hp'].get(key)
            node = self._make_mob(wave, slot, actor, saved)
            nodes.append(node)
            hp[key] = list(node['hp'])
        if not nodes:
            return []
        r._commit(proposed)
        packets = []
        for node in nodes:
            r.dungeon_units[node['actor']] = node
            self.mob_actors.add(node['actor'])
            self._restore_effects(node)
            packets.extend((build_npc_spawn(NpcSpawn(node['actor'], node['row']['template_id'],
                *node['wire'][:3], layer=node['wire'][3], name=node['row']['name'],
                level=node['row']['level'], hp=node['hp'], camp=int(self.boss['row']['original_definition']['attributes'].get('dwGang', 9)),
                nature=int(self.boss['row']['original_definition']['attributes'].get('dwAttitude', 3)))),
                build_unit_powers(node['actor'], hp=node['hp'], dingli=node['dingli'])))
        self.r.emit('dungeon_dingqiu_wave_spawned', instance=self.instance, wave=wave + 1,
                    templates=[node['row']['template_id'] for node in nodes], actors=[node['actor'] for node in nodes])
        packets.extend(self.r._notice(f'丁裘召出第{wave + 1}波江洋大盗。'))
        return packets

    def _wave_was_started(self, wave):
        context = self.r.context
        return any(str(actor) in context['hp'] or actor in context['dead']
                   for actor in self._actors(wave))

    def _restore_wave(self, wave):
        r = self.r
        packets = []
        for slot, actor in enumerate(self._actors(wave)):
            key = str(actor)
            if actor in r.context['dead'] or key not in r.context['hp'] or actor in r.dungeon_units:
                continue
            node = self._make_mob(wave, slot, actor, r.context['hp'][key])
            r.dungeon_units[actor] = node
            self.mob_actors.add(actor)
            self._restore_effects(node)
            packets.extend((build_npc_spawn(NpcSpawn(actor, node['row']['template_id'],
                *node['wire'][:3], layer=node['wire'][3], name=node['row']['name'],
                level=node['row']['level'], hp=node['hp'], camp=int(self.boss['row']['original_definition']['attributes'].get('dwGang', 9)),
                nature=int(self.boss['row']['original_definition']['attributes'].get('dwAttitude', 3)))),
                build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])))
        return packets

    def _live_mobs(self):
        return [node for actor, node in self.r.dungeon_units.items()
                if actor in self.mob_actors and node['hp'][0] > 0]

    def _poll_walk(self, now, player):
        r = self.r
        nodes = self._live_mobs()
        for node in nodes:
            if node['step'] is not None and now >= node['step']['end_at']:
                node['physical'], node['wire'] = position(node, now)
                node['step'] = None
        if self.walk is not None:
            ticket, deadline, goals = self.walk
            response = r.terrain.take(ticket)
            if response is None and now < deadline:
                return []
            self.walk = None
            if response is None or response['scene'] != r.scene:
                return []
            packets = []
            for point in response['points']:
                if not point['ok'] or point['key'] not in goals:
                    continue
                node = goals[point['key']]
                if node not in nodes or node['step'] is not None:
                    continue
                start = node['physical']
                end = (point['x'], point['y'], point['physical_z'], start[3])
                wire = (round(end[0]), round(end[1]), round(point['wire_z']), start[3])
                distance = math.dist(start[:2], end[:2])
                if distance < 2 or wire == node['wire']:
                    continue
                angle = math.atan2(end[1] - start[1], end[0] - start[0])
                if 'walk_speed' not in node:
                    packets.append(build_npc_walk_speed(node['actor'], MOB_SPEED))
                    node['walk_speed'] = MOB_SPEED
                packets.append(build_npc_move(node['actor'], node['wire'], wire, angle, speed=MOB_SPEED))
                node['step'] = dict(start=start, end=end, wire_end=wire, begin=now, end_at=now + distance / MOB_SPEED)
            return packets
        points = []
        goals = {}
        for node in nodes:
            x, y, _, layer = node['physical']
            if node['step'] is not None or layer != player[3]:
                continue
            dx, dy = player[0] - x, player[1] - y
            distance = math.hypot(dx, dy)
            if distance <= MOB_FOLLOW_DISTANCE:
                continue
            fraction = min(MOB_SPEED, distance - MOB_FOLLOW_DISTANCE) / distance
            key = f'{self.instance}:dingqiu:move:{node["actor"]}'
            points.append(dict(key=key, x=round(x + fraction * dx), y=round(y + fraction * dy), layer=layer))
            goals[key] = node
        if points:
            ticket = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'], points, r.boss['wire'][2])
            if ticket is not None:
                self.walk = ticket, now + 1, goals
        return []

    def _damage_mobs(self, nodes, amount, *, dingqiu_state=None):
        r = self.r
        proposed = copy.deepcopy(r.store.state)
        context = proposed.travel['instance']
        saved_state = dingqiu_state if dingqiu_state is not None else context.get('dingqiu')
        if dingqiu_state is not None:
            context['dingqiu'] = dingqiu_state
        changes = []
        for node in nodes:
            current = context['hp'][str(node['actor'])]
            damage = min(current[0], amount)
            after = [current[0] - damage, current[1]]
            context['hp'][str(node['actor'])] = after
            if after[0] == 0:
                prepare_death(r, proposed, node, r.rng)
                if saved_state is not None:
                    saved_state['armor_break'].pop(str(node['actor']), None)
                    saved_state['poison'].pop(str(node['actor']), None)
            changes.append((node, after))
        if not changes:
            return []
        r._commit(proposed)
        if dingqiu_state is not None:
            self._install_state(dingqiu_state)
        packets = []
        for node, hp in changes:
            node['hp'] = tuple(hp)
            packets.append(build_unit_powers(node['actor'], hp=node['hp']))
            if hp[0] == 0:
                packets.append(build_npc_leave(node['actor']))
                node['visible'] = False
                r.emit('dungeon_auxiliary_defeated', instance=self.instance,
                       actor=node['actor'], name=node['row']['name'])
        return packets

    def _raise_mob_health(self, nodes, dingqiu_state):
        r = self.r
        proposed = copy.deepcopy(r.store.state)
        context = proposed.travel['instance']
        context['dingqiu'] = dingqiu_state
        changes = []
        for node in nodes:
            old_current, old_maximum = context['hp'][str(node['actor'])]
            bonus = max(1, int(old_maximum * (TRAP_ENHANCEMENT_FACTOR - 1)))
            after = [old_current + bonus, old_maximum + bonus]
            context['hp'][str(node['actor'])] = after
            changes.append((node, after))
        r._commit(proposed)
        self._install_state(dingqiu_state)
        packets = []
        for node, hp in changes:
            node['hp'] = tuple(hp)
            node['row']['max_hp'] = hp[1]
            node['row']['original_definition']['attributes']['nMAX_HP'] = str(hp[1])
            packets.append(build_unit_powers(node['actor'], hp=node['hp']))
        return packets

    def _trigger(self, trap, mobs, now):
        packets = []
        state = self._saved_state()
        state['used_traps'] = sorted(self.used_traps | {trap['index']})
        if not mobs:
            self._commit_state(state)
            packets.extend(self.r._notice(f'{trap["name"]}已消耗，范围内没有江洋大盗。'))
        elif trap['kind'] == 'armor_break':
            for node in mobs:
                state['armor_break'][str(node['actor'])] = now + 12
            self._commit_state(state)
            for node in mobs:
                node['armor_break_until'] = now + 12
            packets.extend(self.r._notice('青龙破甲：范围内江洋大盗外内防降低，丁裘不受影响。'))
        elif trap['kind'] == 'spikes':
            packets.extend(self._damage_mobs(mobs, TRAP_SPIKE_DAMAGE, dingqiu_state=state))
            packets.extend(self.r._notice('白虎地刺：只对范围内江洋大盗造成伤害。'))
        elif trap['kind'] == 'spawn_enhancement':
            packets.extend(self._raise_mob_health(mobs, state))
            packets.extend(self.r._notice('朱雀强化：范围内江洋大盗气血提高。'))
        elif trap['kind'] == 'poison':
            for node in mobs:
                state['poison'][str(node['actor'])] = [now + TRAP_POISON_SECONDS, now + 1]
            self._commit_state(state)
            for node in mobs:
                node['poison_until'] = now + TRAP_POISON_SECONDS
                node['poison_next'] = now + 1
            packets.extend(self.r._notice('玄武剧毒：范围内江洋大盗每秒中毒。'))
        self.r.emit('dungeon_dingqiu_trap_triggered', instance=self.instance,
                    trap=trap['kind'], affected=[node['actor'] for node in mobs])
        return packets

    def _poll_traps(self, now, player, previous_player):
        packets = []
        for trap in self.traps:
            if trap['index'] in self.used_traps:
                continue
            if (player[3] != trap['wire'][3] or abs(player[2] - trap['physical'][2]) > 300
                    or math.dist(player[:3], trap['physical'][:3]) > TRAP_STEP_RADIUS):
                continue
            if previous_player is None:
                continue
            if (previous_player[3] == trap['wire'][3]
                    and abs(previous_player[2] - trap['physical'][2]) <= 300
                    and math.dist(previous_player[:3], trap['physical'][:3]) <= TRAP_STEP_RADIUS):
                continue
            mobs = [node for node in self._live_mobs() if node['wire'][3] == trap['wire'][3]
                    and math.dist(position(node, now)[0][:3], trap['physical'][:3]) <= TRAP_MOB_RADIUS]
            packets.extend(self._trigger(trap, mobs, now))
        return packets

    def _poll_poison(self, now):
        packets = []
        for node in tuple(self.r.dungeon_units.values()):
            saved = self.r.context.get('dingqiu')
            ticks = saved['poison'].get(str(node['actor'])) if saved else None
            if ticks is None:
                continue
            until, first = ticks
            if now < first or node['hp'][0] <= 0:
                continue
            count = int(min(now, until) - first) + 1
            state = self._saved_state()
            key = str(node['actor'])
            if first + count > until:
                state['poison'].pop(key)
            else:
                state['poison'][key] = [until, first + count]
            amount = max(1, int(node['hp'][1] * TRAP_POISON_FRACTION))
            packets.extend(self._damage_mobs([node], amount * count, dingqiu_state=state))
            if key in state['poison']:
                node['poison_next'] = first + count
            else:
                node.pop('poison_until', None)
                node.pop('poison_next', None)
        return packets

    def project(self, combatant):
        if combatant.actor_id == self.boss['actor']:
            for wave, threshold in enumerate(WAVE_THRESHOLDS):
                if not self._wave_was_started(wave):
                    floor = min(combatant.hp, combatant.max_hp * threshold // 100)
                    return replace(combatant, hp_floor=max(combatant.hp_floor, floor))
            return combatant
        node = self.r.dungeon_units.get(combatant.actor_id)
        if node is None or node.get('armor_break_until', 0) <= self.r.clock():
            return combatant
        stats = replace(combatant.stats,
            external_defense=combatant.stats.external_defense * TRAP_ARMOR_FACTOR,
            internal_defense=combatant.stats.internal_defense * TRAP_ARMOR_FACTOR,
            typed_defense={kind: value * TRAP_ARMOR_FACTOR for kind, value in combatant.stats.typed_defense.items()})
        return replace(combatant, stats=stats)

    def contacts(self, player):
        now = self.r.clock()
        if not self.active() or not self.boss['aggro'] or now < self.next_damage:
            return ()
        return tuple(node['actor'] for node in self._live_mobs()
                     if node['wire'][3] == player[3]
                     and math.dist(position(node, now)[0][:3], player[:3]) <= MOB_REACH)

    def snapshot(self):
        if not self.active() or not self.traps or self.boss['hp'][0] <= 0:
            return None
        sample = self.r._sample()
        if not sample:
            return None
        now = self.r.clock()
        sites = [dict(key=trap['kind'], label=trap['name'], position=trap['physical'],
                      radius=TRAP_STEP_RADIUS, kind=('green','blue','red','yellow')[trap['index']])
                 for trap in self.traps if trap['index'] not in self.used_traps]
        mobs = self._live_mobs()
        for node in mobs:
            sites.append(dict(key=str(node['actor']), label=node['row']['name'][5:8],
                              position=position(node, now)[0], radius=MOB_REACH, kind='red'))
        waves = sum(self._wave_was_started(i) for i in range(len(WAVE_THRESHOLDS)))
        text = (f'已召唤{waves}/3波，剩余{len(mobs)}人。引到陷阱25米内再踩，空踩也会消耗。'
                '青龙破甲，白虎地刺，玄武下毒，朱雀会强化大盗。')
        return dict(kind='dingqiu', title='文煞·丁裘', text=text, operations=[],
                    geometry=dict(kind='dingqiu', player=sample[0], sites=sites, guidance=text))

    def poll(self):
        if not self.active() or self.boss['hp'][0] <= 0 or self.r.store.state.powers[0][0] <= 0:
            return []
        now = self.r.clock()
        if not self.traps:
            if self.pending is None:
                return self._request_traps(now)
            return self._spawn_traps(now)
        player = self.r.entry_sample(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
        if player is not None:
            player = tuple(player['physical_position']) + (player['position'][3],)
        previous_player = self.player_position
        packets = []
        hp, maximum = self.boss['hp']
        for wave, threshold in enumerate(WAVE_THRESHOLDS):
            if hp * 100 <= threshold * maximum:
                packets.extend(self._restore_wave(wave))
                if not self._wave_was_started(wave):
                    packets.extend(self._spawn_wave(wave))
        packets.extend(self._poll_poison(now))
        if player is not None:
            packets.extend(self._poll_traps(now, player, previous_player))
            self.player_position = player
            packets.extend(self._poll_walk(now, player))
            actors = self.contacts(player)
            if actors:
                percent = sum(MOB_DAMAGE_PERCENT[self.r.dungeon_units[a]['wave']] for a in actors)
                damage = max(1, self.r.store.state.powers[0][1] * percent // 100)
                packets.extend(self.r._attack(player, environment=HazardHit(
                    self, self.serial, actors, player, damage, source_actor=actors[0], interval=2.,
                    environment_note='江洋大盗按赏金和近身人数每两秒结算伤害。')))
        return packets
